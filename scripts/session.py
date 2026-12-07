#!/usr/bin/env python3
"""
scripts/session.py — 統籌一次音訊轉筆記處理的整條 pipeline

Session 容器把所有產物與輸入都綁在 sessions/<slug>/,避免汙染專案根目錄。

用法:
    python3 scripts/session.py new <audio_file> \\
        [--context "<data-or-file>"] \\
        [--domain <name>] \\
        [--identity "<身份>"] \\
        [--skip-phase-b]     # 僅跑到 Phase A,產出 cleaned.srt 不產 cleaned.md
        [--structured-srt]   # 另外產一份 transcript.cleaned.srt(結構保留型校稿)

Flow:
    1. Build slug YYYY-MM-DD_<sanitized-filename>, mkdir sessions/<slug>/
    2. symlink audio → source.<ext>; write context.txt (and metadata.json skeleton)
    3. groq_transcribe.py → transcript.srt  (IMMUTABLE)
    4. qaqc_srt.py --domain <name> → cleaned.srt  (Phase A only)
       (英文場:srt_clean_md.py --lang en → cleaned.raw.md)
    5. phase B merged → cleaned.md
       (英文場:agy_zhtw.py,agy headless 忠實翻 zh-TW + 校稿)
    6. (optional) qaqc_srt.py --structured → transcript.cleaned.srt  (timecode-safe)
    7. (optional) identity-based notes_<identity>.md
    8. Write final metadata.json (ratios, timings, typo hits, etc.)
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_registry import model as registry_model  # noqa: E402  SSoT: config/models.json
SESSIONS_DIR = PROJECT_ROOT / "sessions"
GROQ_SCRIPT = PROJECT_ROOT / ".claude/skills/good-student-notes/scripts/groq_transcribe.py"
QAQC_SCRIPT = PROJECT_ROOT / "SRT/qaqc_srt.py"
PHASE_B_SCRIPT = PROJECT_ROOT / "scripts/qaqc_phase_b.py"
NORMALIZE_SCRIPT = PROJECT_ROOT / "scripts/normalize_punctuation.py"
SRT_CLEAN_MD_SCRIPT = PROJECT_ROOT / "scripts/lang/srt_clean_md.py"
AGY_ZHTW_SCRIPT = PROJECT_ROOT / "scripts/lang/en/agy_zhtw.py"
# 子程序一律用目前的直譯器:Windows 上 `python3` 常是 WindowsApps 空殼(exit 9009)
PY = sys.executable


def detect_transcript_lang(srt_path: Path) -> str:
    """確定性語言判斷(原則 6):CJK 佔字母+CJK ≥ 30% → zh,否則 en。"""
    text = _srt_to_plain(srt_path)
    cjk = len(re.findall(r"[一-鿿]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return "zh" if cjk >= 0.3 * max(1, cjk + latin) else "en"


# ─── Engine routing(誰在叫我?)──────────────────────────────────────
# 規則:CLI host(Claude Code、Gemini CLI 等)用 OAuth login token 計費,絕不打
# LLM API key,Phase B/Step 3/Step 4 由對話 agent 接手。純 shell/cron 才走 API。
# 詳見 CLAUDE.md「Engine Routing」章節 + memory feedback_auth_model_split.md。

ENGINE_CHOICES = ("auto", "claude", "gemini", "copilot", "api", "none")

# host detection signals → engine。第一個命中就贏。
ENGINE_ENV_SIGNALS = (
    ("claude",  ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_EXECPATH")),
    ("gemini",  ("GEMINI_CLI", "GEMINI_CLI_SESSION", "GOOGLE_GEMINI_CLI")),
    ("copilot", ("GITHUB_COPILOT_CLI", "GH_COPILOT_AGENT", "COPILOT_AGENT_SESSION")),
)


def detect_engine(explicit: str | None = None) -> tuple[str, str]:
    """Return (engine, reason). Explicit non-auto value short-circuits detection."""
    if explicit and explicit != "auto":
        return explicit, f"--engine={explicit}"
    for engine, env_keys in ENGINE_ENV_SIGNALS:
        for k in env_keys:
            if os.environ.get(k):
                return engine, f"detected ${k}"
    return "unknown", "no host signal found"


def resolve_engine(args) -> str:
    """Print the routing decision and return the chosen engine.
    `unknown` defaults to refusing API calls — the user must opt in via --engine api."""
    engine, reason = detect_engine(args.engine)
    if engine == "unknown":
        print(f"[session] engine=unknown ({reason}); Phase B / Step 3 / Step 4 will be "
              f"SKIPPED to avoid burning API quotas. Pass --engine api to opt into "
              f"calling Gemini API explicitly.", file=sys.stderr)
        return "none"
    host_label = os.environ.get("AI_AGENT", "agent CLI" if engine != "api" else "Web/cron")
    print(f"[session] engine={engine} ({reason}, host={host_label})")
    return engine


# ─── Slug ───

def _slugify(name: str) -> str:
    """Convert audio filename stem into a filesystem-friendly slug."""
    s = re.sub(r"[^\w.\- ]", "", name, flags=re.UNICODE)
    s = re.sub(r"\s+", "-", s.strip())
    return s


def build_slug(audio_path: Path, today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    return f"{today.isoformat()}_{_slugify(audio_path.stem)}"


# ─── Context writer ───

def resolve_context(ctx: str | None) -> str:
    """Accept a path, a raw string, or None. Return content (possibly empty)."""
    if not ctx:
        return ""
    p = Path(ctx)
    if p.exists() and p.is_file():
        return p.read_text(encoding="utf-8")
    return ctx


# ─── Char metrics ───

def count_chars(text: str) -> dict:
    no_space = re.sub(r"\s+", "", text)
    chinese = re.findall(r"[一-鿿]", text)
    return {"no_space": len(no_space), "chinese": len(chinese)}


# ─── Srt parsing for metrics ───

def srt_effective_chars(srt_path: Path) -> dict:
    """Return char counts for SRT text portion only (excluding timecodes/indices)."""
    content = srt_path.read_text(encoding="utf-8")
    # Strip index lines (digits only) and timecode lines
    lines = []
    for line in content.splitlines():
        s = line.strip()
        if not s:
            continue
        if re.fullmatch(r"\d+", s):
            continue
        if "-->" in s:
            continue
        lines.append(s)
    joined = " ".join(lines)
    return count_chars(joined)


# ─── Pipeline steps ───

def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    print(f"\n$ {' '.join(cmd)}", file=sys.stderr)
    return subprocess.run(cmd, cwd=str(cwd or PROJECT_ROOT), check=check,
                          capture_output=False)


def vtt_to_srt(vtt: str) -> str:
    """WebVTT(Teams/Stream 文字記錄)→ SRT。確定性(原則 6):
    去 WEBVTT 標頭/NOTE/cue id,去 <v 講者>…</v> 等標籤,時間 '.'→','、補小時。"""
    def _ts(t: str) -> str:
        t = t.strip().replace(".", ",")
        if t.count(":") == 1:
            t = "00:" + t
        return t
    out, n = [], 0
    for block in re.split(r"\r?\n\s*\r?\n", vtt.strip()):
        lines = [l for l in block.splitlines() if l.strip()]
        idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if idx is None:
            continue  # WEBVTT 標頭、NOTE、STYLE
        a, b = lines[idx].split("-->", 1)
        b = b.strip().split()[0]
        text = " ".join(re.sub(r"<[^>]+>", "", l).strip() for l in lines[idx + 1:]).strip()
        if not text:
            continue
        n += 1
        out.append(f"{n}\n{_ts(a)} --> {_ts(b)}\n{text}\n")
    return "\n".join(out)


def new_session(args):
    # 0. Engine routing — 第一件事:確認誰在叫我,印出 routing 決策
    engine = resolve_engine(args)
    if getattr(args, "dry_run", False):
        print(f"[session] --dry-run: engine={engine}, exiting without doing work.")
        return

    audio = Path(args.audio).resolve()
    if not audio.exists():
        print(f"Audio not found: {audio}", file=sys.stderr)
        sys.exit(1)

    SESSIONS_DIR.mkdir(exist_ok=True)
    slug = build_slug(audio)
    sdir = SESSIONS_DIR / slug
    if sdir.exists():
        # If the session already exists, we do NOT overwrite its products; bail.
        print(f"Session already exists: {sdir}", file=sys.stderr)
        print("Remove it first or pick a different date.", file=sys.stderr)
        sys.exit(2)
    sdir.mkdir()

    print(f"[session] created: {sdir}")

    # 1. symlink audio
    ext = audio.suffix
    src_link = sdir / f"source{ext}"
    try:
        os.symlink(audio, src_link)
    except OSError:
        # Fallback to copy on filesystems that can't symlink
        import shutil
        shutil.copy2(audio, src_link)

    # 2. context.txt
    ctx_text = resolve_context(args.context)
    ctx_path = sdir / "context.txt"
    ctx_path.write_text(ctx_text, encoding="utf-8")
    print(f"[session] context.txt: {len(ctx_text)} chars / "
          f"{len(ctx_text.encode('utf-8'))} bytes")

    # 3. Metadata skeleton
    meta = {
        "session_id": slug,
        "source_audio": audio.name,
        "source_size_bytes": audio.stat().st_size,
        "created_at": dt.date.today().isoformat(),
        "domain_candidate": args.domain,
        "identity": args.identity,
    }

    # 4. Groq transcription(或 --transcript 匯入現成 SRT/VTT,跳過 Groq)
    t0 = time.time()
    transcript = sdir / "transcript.srt"
    transcribe_unresolved = []
    if args.transcript:
        src_tr = Path(args.transcript).resolve()
        if not src_tr.exists():
            print(f"Transcript not found: {src_tr}", file=sys.stderr)
            sys.exit(1)
        raw = src_tr.read_text(encoding="utf-8-sig")
        if src_tr.suffix.lower() == ".vtt":
            transcript.write_text(vtt_to_srt(raw), encoding="utf-8")
        else:
            transcript.write_text(raw, encoding="utf-8")
        meta["transcription"] = {"engine": "imported", "source_file": src_tr.name,
                                 "format": src_tr.suffix.lower().lstrip(".")}
        groq_secs = 0.0
        print(f"[session] transcript.srt imported from {src_tr.name} "
              f"({transcript.stat().st_size} bytes) — Groq skipped")
    else:
        # groq_transcribe.py signature: <media> [output_dir] [context_file]
        # We want output to be named transcript.srt (not <stem>.srt), so we handle rename.
        run([PY, str(GROQ_SCRIPT), str(src_link), str(sdir), str(ctx_path), args.lang])
        # groq script outputs <stem>.srt — since we symlinked to source.<ext>, stem = "source"
        groq_out = sdir / "source.srt"
        if groq_out.exists():
            groq_out.rename(transcript)
        if not transcript.exists():
            print(f"[session] ERROR: Groq did not produce transcript.srt", file=sys.stderr)
            meta["error"] = "groq_transcription_failed"
            (sdir / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
            sys.exit(3)
        # 覆蓋率閘門報告(groq_transcribe.py 寫 <stem>.transcribe_report.json)→ 併入 metadata
        groq_report = sdir / "source.transcribe_report.json"
        if groq_report.exists():
            rep = json.loads(groq_report.read_text(encoding="utf-8"))
            groq_report.rename(sdir / "transcribe_report.json")
            transcribe_unresolved = rep.get("unresolved", [])
            meta["transcription"] = {
                "prompt_mode": rep.get("prompt_mode"),
                "coverage_fallback": rep.get("coverage_fallback"),
                "gate_version": rep.get("gate_version"),
                "chunks_selected": {str(c.get("chunk")): c.get("selected") for c in rep.get("chunks", [])},
                "unresolved_chunks": [u["chunk"] for u in transcribe_unresolved],
                "review_ranges": sum(len(u.get("review_ranges", [])) for u in transcribe_unresolved),
                "report": "transcribe_report.json",
            }
            if transcribe_unresolved:
                print(f"[session] ⚠ transcription coverage: chunk(s) {[u['chunk'] for u in transcribe_unresolved]} "
                      f"flagged — see transcribe_report.json (Phase B marker carries the pointer)", file=sys.stderr)
        groq_secs = round(time.time() - t0, 1)
        print(f"[session] transcript.srt saved ({transcript.stat().st_size} bytes, "
              f"{groq_secs}s)")

    original_metrics = srt_effective_chars(transcript)
    lang = args.lang if args.lang != "auto" else detect_transcript_lang(transcript)
    meta["language"] = lang
    print(f"[session] language={lang}")

    # 5. Phase A cleanup
    #    zh → qaqc_srt.py → cleaned.srt
    #    en → srt_clean_md.py --lang en → cleaned.raw.md(原文、去時間軸;翻譯在 Phase B)
    cleaned_srt = sdir / "cleaned.srt"
    cleaned_raw_md = sdir / "cleaned.raw.md"
    if lang == "zh":
        cmd = [PY, str(QAQC_SCRIPT), str(transcript), "-o", str(cleaned_srt)]
        if args.domain:
            cmd += ["--domain", args.domain]
        run(cmd)
        # 不送 prompt 的轉錄會片段性漂移成簡體(gotchas #7/#8)→ 確定性字形正規化(原則 6)。
        # 只碰 cleaned.srt;transcript.srt 不可變(原則 1)。對已是正體的檔案是 no-op。
        s2t = PROJECT_ROOT / "scripts" / "s2t_normalize.py"
        if s2t.exists():
            try:
                run([PY, str(s2t), str(cleaned_srt), "--in-place"])
            except subprocess.CalledProcessError as e:
                print(f"[session] ⚠ s2t_normalize failed ({e}); Phase B must fix 簡體字形 (§ R2.1)",
                      file=sys.stderr)
        phase_a_metrics = srt_effective_chars(cleaned_srt)
    else:
        cleaned_srt = None
        run([PY, str(SRT_CLEAN_MD_SCRIPT), str(transcript), str(cleaned_raw_md), "--lang", "en"])
        phase_a_metrics = count_chars(cleaned_raw_md.read_text(encoding="utf-8"))

    # 6. Structured-preserving polish → transcript.cleaned.srt (optional, zh only)
    transcript_cleaned_srt = None
    if args.structured_srt and lang != "zh":
        print("[session] --structured-srt 目前只支援中文場;英文保留時間軸翻譯走 "
              "scripts/lang/en/srt_zhtw.py", file=sys.stderr)
    elif args.structured_srt:
        transcript_cleaned_srt = sdir / "transcript.cleaned.srt"
        cmd = [PY, str(QAQC_SCRIPT), str(transcript),
               "-o", str(transcript_cleaned_srt),
               "--structured"]
        if args.domain:
            cmd += ["--domain", args.domain]
        if ctx_text:
            cmd += ["--context", str(ctx_path)]
        try:
            run(cmd)
        except subprocess.CalledProcessError as e:
            print(f"[session] structured polish failed: {e}", file=sys.stderr)
            transcript_cleaned_srt = None

    # 7. Phase B merged → cleaned.md
    # (skipped if --stop-at transcribe/phase-a OR --skip-phase-b)
    cleaned_md = sdir / "cleaned.md"
    phase_b_stats = None
    do_phase_b = (not args.skip_phase_b
                  and args.stop_at not in ("transcribe", "phase-a"))
    if do_phase_b and lang != "zh":
        # 英文場:Phase B = 忠實翻譯 zh-TW + 校稿,走 agy headless(OAuth 通道,任何 host 皆可)。
        # 零省略以段落 1:1(E3)驗,工具內建;失敗才交對話 agent。
        args.translate_model = args.translate_model or registry_model("agy.translate_en_zhtw")
        try:
            run([PY, str(AGY_ZHTW_SCRIPT), str(cleaned_raw_md), str(cleaned_md),
                 "--context", str(ctx_path), "--model", args.translate_model])
            phase_b_stats = {"engine": "agy", "model": args.translate_model,
                             "mode": "translate-en-zhTW", "status": "done",
                             "alignment": "paragraph 1:1 (E3)"}
        except subprocess.CalledProcessError as e:
            cleaned_md.write_text(cleaned_raw_md.read_text(encoding="utf-8"), encoding="utf-8")
            phase_b_stats = {"engine": "agy", "status": "failed", "error": str(e)}
            if engine in ("claude", "gemini", "copilot"):
                marker_path = sdir / ".phase_b_pending.json"
                marker_path.write_text(json.dumps({
                    "stage": "phase-b",
                    "engine": engine,
                    "input_file": str(cleaned_raw_md.relative_to(PROJECT_ROOT)),
                    "output_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                    "rules_ref": "CLAUDE.md Gotcha #6(cleaned.md 翻譯例外)+ § 核心鐵律",
                    "context_file": str(ctx_path.relative_to(PROJECT_ROOT)),
                    "instructions": (
                        f"agy 翻譯失敗,Phase B 待 {engine} agent 接手。先重試 "
                        f"`python3 scripts/lang/en/agy_zhtw.py {cleaned_raw_md.name} {cleaned_md.name}`;"
                        "仍失敗則由 agent 親譯:忠實翻成 zh-TW、零省略、段落 1:1、段間插 ## 標題。"
                        "完成後刪本 marker。"),
                    "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                phase_b_stats.update(status="pending_agent_handoff", marker_file=marker_path.name)
                print(f"[session] agy 翻譯失敗,Phase B 待 {engine} agent 接手: "
                      f"{marker_path.relative_to(PROJECT_ROOT)}", file=sys.stderr)

    elif do_phase_b:
        plain = _srt_to_plain(cleaned_srt)
        in_m = count_chars(plain)

        if engine in ("claude", "gemini", "copilot"):
            # Agent CLI 模式:寫 Phase A 純文字到 cleaned.md + 放 marker,等對話 agent 接手
            cleaned_md.write_text(plain, encoding="utf-8")
            target_lo = int(in_m["chinese"] * 0.95)
            target_hi = int(in_m["chinese"] * 1.05)
            marker_path = sdir / ".phase_b_pending.json"
            marker = {
                "stage": "phase-b",
                "engine": engine,
                "input_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                "rules_ref": "CLAUDE.md § 核心鐵律 + § QAQC 標準",
                "ssot_rules": "prompts/qaqc_core_rules.md",
                "input_chinese_chars": in_m["chinese"],
                "target_chinese_chars_min": target_lo,
                "target_chinese_chars_max": target_hi,
                "context_file": str(ctx_path.relative_to(PROJECT_ROOT)),
                "transcribe_review": ("transcribe_report.json" if transcribe_unresolved else None),
                "instructions": (
                    ("轉錄覆蓋率有疑點:先讀 transcribe_report.json 的 unresolved —— gaps 對照音訊確認"
                     "是否真靜音;review_ranges 是另一版在該區間轉出的原文(可能是真語音,也可能是 "
                     "prompt-echo 幻覺),判斷為真語音才補入並記入 corrections.json。"
                     if transcribe_unresolved else "") +
                    f"Phase B 待 {engine} agent 接手。讀 {cleaned_md.name} 純文字版,套 "
                    "CLAUDE.md 的 Phase B 規則(零省略、合併斷行、加標點接續詞、加 ## 標題、"
                    f"中文字數落在 {target_lo}-{target_hi} 區間),寫回 {cleaned_md.name}。"
                    "完成後刪本 marker。"
                ),
                "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            }
            marker_path.write_text(
                json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[session] Phase B 待 {engine} agent 接手:")
            print(f"  marker: {marker_path.relative_to(PROJECT_ROOT)}")
            print(f"  input:  {cleaned_md.relative_to(PROJECT_ROOT)} "
                  f"({in_m['chinese']:,} 中文字)")
            print(f"  target: {target_lo:,}-{target_hi:,} 中文字 (95-105%)")
            phase_b_stats = {
                "engine": engine,
                "status": "pending_agent_handoff",
                "marker_file": marker_path.name,
                "in_chinese_chars": in_m["chinese"],
                "target_min": target_lo,
                "target_max": target_hi,
            }

        elif engine == "api":
            # 純 shell/cron 路徑:打 Gemini API
            tmp_in = sdir / ".phase_b_input.txt"
            tmp_in.write_text(plain, encoding="utf-8")
            try:
                # session.py 已做過 engine routing(原則 5),帶 --force-api 通過守門
                cmd = [PY, str(PHASE_B_SCRIPT), str(tmp_in),
                       "-o", str(cleaned_md), "--mode", "merged", "--force-api"]
                if ctx_text:
                    cmd += ["--context", str(ctx_path)]
                run(cmd)
                out_m = count_chars(cleaned_md.read_text(encoding="utf-8"))
                phase_b_stats = {
                    "engine": "api",
                    "in_chars_no_space": in_m["no_space"],
                    "out_chars_no_space": out_m["no_space"],
                    "ratio_no_space": round(out_m["no_space"] / max(1, in_m["no_space"]), 4),
                    "ratio_chinese": round(out_m["chinese"] / max(1, in_m["chinese"]), 4),
                }
            except subprocess.CalledProcessError as e:
                print(f"[session] Phase B (API) failed: {e} — falling back to Phase A plaintext",
                      file=sys.stderr)
                cleaned_md.write_text(plain, encoding="utf-8")
                phase_b_stats = {"engine": "api", "fallback": "phase_a_plaintext",
                                 "error": str(e)}
            finally:
                if tmp_in.exists():
                    tmp_in.unlink()

        else:  # engine == "none"
            cleaned_md.write_text(plain, encoding="utf-8")
            print(f"[session] engine=none: Phase B skipped, cleaned.md = Phase A plaintext")
            phase_b_stats = {"engine": "none", "status": "skipped"}

    # Phase C / Phase D(原則 9 強制門)標點正規化 + 通順/hook
    # cleaned.md 一旦產出,進 Step 5/6 出版前必須過 Phase C、D(SSoT: qaqc_core_rules.md § R7/§ R8)。
    # 依賴鏈:phase-b → phase-c → phase-d → step-3 → step-4(逐一清除,清一個驗一個)。
    # Phase A/B/C/D 都操作同一份 cleaned.md;Step 3+ 才換產物。
    phase_c_stats = None
    phase_d_stats = None
    do_c = do_phase_b  # 產 cleaned.md 就要過 Phase C
    do_d = do_phase_b and args.stop_at != "phase-c"
    if do_c:
        mc = sdir / ".phase_c_pending.json"
        md_ = sdir / ".phase_d_pending.json"
        if engine in ("claude", "gemini", "copilot"):
            marker = {
                "stage": "phase-c",
                "engine": engine,
                "input_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                "output_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                "rules_ref": "prompts/qaqc_core_rules.md § R7",
                "tool": "scripts/normalize_punctuation.py",
                "depends_on": "phase-b 完成(cleaned.md 已校稿,不是純文字版)",
                "instructions": (
                    f"Phase C 待 {engine} agent 接手。先確認 .phase_b_pending.json 已處理。"
                    "(1) 確定性全形化:跑 `python3 scripts/normalize_punctuation.py "
                    f"{cleaned_md.name} --in-place`(§ R7.1,機械步驟走工具不靠手)。"
                    "(2) 判斷:依 § R7.2 把『前指引導語(…是/就是/說/講說、概念名詞標頭、講者名、"
                    "例如/換句話說)』後的逗號/句號改成全形冒號「：」,引述補『』/「」。"
                    f"驗:`python3 scripts/normalize_punctuation.py {cleaned_md.name} --check` 殘留=0。"
                    "完成後刪本 marker,並把 metadata.json 的 qaqc.phase_c.status 改 done、actor 改自己。"
                ),
                "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            }
            mc.write_text(json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[session] Phase C 待 {engine} agent 接手: {mc.relative_to(PROJECT_ROOT)}")
            phase_c_stats = {"engine": engine, "status": "pending_agent_handoff",
                             "marker_file": mc.name}
            if do_d:
                marker = {
                    "stage": "phase-d",
                    "engine": engine,
                    "input_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                    "output_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                    "rules_ref": "prompts/qaqc_core_rules.md § R8",
                    "depends_on": "phase-c 完成",
                    "instructions": (
                        f"Phase D 待 {engine} agent 接手。先確認 .phase_c_pending.json 已處理。"
                        "依 § R8 在話題轉換/舉例/回扣前文/進入下一點的接縫補『內容指涉型 hook』"
                        "(回指/框架/轉折/列點/過場/復述/收束 七類),而非只補裸連接詞。"
                        "零省略:hook 只插在句間,不得改寫或刪原句;原段落數 == 產物段落數(1:1)。"
                        "完成後刪本 marker,並把 metadata.json 的 qaqc.phase_d.status 改 done、actor 改自己。"
                    ),
                    "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                }
                md_.write_text(json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[session] Phase D 待 {engine} agent 接手: {md_.relative_to(PROJECT_ROOT)}")
                phase_d_stats = {"engine": engine, "status": "pending_agent_handoff",
                                 "marker_file": md_.name}

        elif engine in ("api", "none"):
            # 全形化(§ R7.1)是確定性的,任何 engine 都能直接做;冒號(§ R7.2)/hook(§ R8)
            # 屬判斷,沒有對話 agent 無法完成 → 標 pending,出版閘(prepublish_gate.py)會擋。
            try:
                run([PY, str(NORMALIZE_SCRIPT), str(cleaned_md), "--in-place"])
                phase_c_stats = {"engine": engine, "status": "fullwidth_done_colon_pending",
                                 "note": "§ R7.1 全形化已跑;§ R7.2 冒號需判斷,無 agent 未完成"}
            except subprocess.CalledProcessError as e:
                phase_c_stats = {"engine": engine, "status": "error", "error": str(e)}
            phase_d_stats = {"engine": engine, "status": "skipped_no_agent",
                             "note": "§ R8 hook 需判斷,api/none 無對話 agent"}
            print(f"[session] engine={engine}: 已跑全形化;冒號/hook 需 agent,"
                  "出版前 gate 會擋(原則 9)。")

    # 7.4 圖片理解 + 自動插圖(可選,--images 才啟用;SSoT § S4.5.11)
    # marker 鏈:phase-d → images → image-insert(→ step-3 → step-4)
    images_stats = None
    image_insert_stats = None
    if args.images and do_phase_b:
        img_src = Path(args.images).resolve()
        img_dst = sdir / "images"
        if not img_src.is_dir():
            print(f"[session] --images 不是目錄: {img_src}", file=sys.stderr)
            sys.exit(1)
        img_dst.mkdir(exist_ok=True)
        import shutil as _sh
        copied = 0
        for p in sorted(img_src.iterdir()):
            if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                _sh.copy2(p, img_dst / p.name)
                copied += 1
        print(f"[session] images: {copied} 張 → {img_dst.relative_to(PROJECT_ROOT)}")

        if engine in ("claude", "gemini", "copilot"):
            mi = sdir / ".images_pending.json"
            mi.write_text(json.dumps({
                "stage": "images",
                "engine": engine,
                "input_dir": str(img_dst.relative_to(PROJECT_ROOT)),
                "output_file": str((sdir / "image_notes.json").relative_to(PROJECT_ROOT)),
                "rules_ref": "prompts/publish_qaqc.md § S4.5.11",
                "tool": "scripts/describe_images.py",
                "depends_on": "phase-d 完成",
                "instructions": (
                    f"圖片理解待 {engine} agent 接手。先確認 .phase_d_pending.json 已處理。"
                    f"跑 `python3 scripts/describe_images.py --session {sdir.relative_to(PROJECT_ROOT)}`"
                    "(Antigravity headless;逐張串行、可續跑;連續失敗自動熔斷,"
                    "熔斷後先以最小指令單測引擎再處置,規則見 § S4.5.11)。"
                    "驗:image_notes.json 每張 status=described、五欄位非空。"
                    "工具全數完成會自動刪本 marker。"),
                "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[session] 圖片理解待 {engine} agent 接手: {mi.relative_to(PROJECT_ROOT)}")
            images_stats = {"engine": engine, "status": "pending_agent_handoff",
                            "marker_file": mi.name, "count": copied}

            if args.stop_at != "images":
                mii = sdir / ".image_insert_pending.json"
                mii.write_text(json.dumps({
                    "stage": "image-insert",
                    "engine": engine,
                    "input_file": str((sdir / "cleaned.md").relative_to(PROJECT_ROOT)),
                    "rules_ref": "prompts/publish_qaqc.md § S4.5.11",
                    "tool": "scripts/insert_images.py",
                    "depends_on": "images 完成(image_notes.json 全數 described)",
                    "instructions": (
                        f"自動插圖待 {engine} agent 接手。先確認 .images_pending.json 已清。"
                        "流程:(1) `dedupe_images.py --report`(§ S4.5.12)確認後 `--apply` 去重;"
                        "(2) `insert_images.py --plan` 取內容行清單;"
                        "(3) `propose_anchors.py --session <dir>`(純 py 文字比對+單調 DP,零 LLM)"
                        "產出 anchors_proposed.json;(3b) 開 Claude Haiku subagent(本 stage 規範"
                        "執行者,勿用更大模型)只複核 needs_llm_review=true 的條目(§ S4.5.11)。"
                        "(4) `insert_images.py --apply --anchors <json>`(零省略+單調約束,fail 即 rollback);"
                        "(5) `insert_images.py --verify` 過 → 刪本 marker;"
                        "needs_review 清單向使用者回報複核。"),
                    "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[session] 自動插圖待 {engine} agent 接手: {mii.relative_to(PROJECT_ROOT)}")
                image_insert_stats = {"engine": engine, "status": "pending_agent_handoff",
                                      "marker_file": mii.name}
        else:
            print(f"[session] engine={engine}: 圖片描述/插圖需對話 agent(Haiku anchors),"
                  "已複製圖片但未寫 marker;出版前 gate 會擋未完成的圖片流程。")
            images_stats = {"engine": engine, "status": "skipped_no_agent", "count": copied}

    # 7.5 Step 3: 專有名詞補充 → enhanced.md
    # Runs if --keywords given OR --enhance flag OR stop-at in {enhance, notes}.
    enhanced_md = None
    enhance_stats = None
    do_enhance = (cleaned_md.exists()
                  and args.stop_at not in ("transcribe", "phase-a", "phase-b",
                                           "phase-c", "phase-d")
                  and (args.keywords or args.enhance
                       or (args.identity and args.stop_at == "notes")))
    if do_enhance:
        enhanced_md = sdir / "enhanced.md"

        if engine in ("claude", "gemini", "copilot"):
            # Agent CLI 模式:寫 marker,等對話 agent 接手(在 Phase B 處理完 cleaned.md 之後)
            marker_path = sdir / ".step_3_pending.json"
            marker = {
                "stage": "step-3-enhance",
                "engine": engine,
                "input_file": str(cleaned_md.relative_to(PROJECT_ROOT)),
                "output_file": str(enhanced_md.relative_to(PROJECT_ROOT)),
                "rules_ref": "CLAUDE.md § Step 3 + prompts/qaqc_core_rules.md",
                "keywords_explicit": args.keywords or None,
                "context_file": str(ctx_path.relative_to(PROJECT_ROOT)),
                "depends_on": "phase-b 完成(cleaned.md 已校稿,不是純文字版)",
                "instructions": (
                    f"Step 3 待 {engine} agent 接手。先確認 cleaned.md 已完成 Phase B "
                    "(如果 .phase_b_pending.json 還在,先處理它)。然後讀 cleaned.md,"
                    "標出專有名詞並補充說明,輸出 enhanced.md。完成後刪本 marker。"
                ),
                "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            }
            marker_path.write_text(
                json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[session] Step 3 待 {engine} agent 接手: "
                  f"{marker_path.relative_to(PROJECT_ROOT)}")
            enhance_stats = {"engine": engine, "status": "pending_agent_handoff",
                             "marker_file": marker_path.name}
            enhanced_md = None  # 不要把不存在的檔當 source for Step 4

        elif engine == "api":
            try:
                cmd = [PY, str(PHASE_B_SCRIPT), str(cleaned_md),
                       "-o", str(enhanced_md), "--mode", "enhance", "--force-api"]
                if args.keywords:
                    cmd += ["--keywords", args.keywords]
                if ctx_text:
                    cmd += ["--context", str(ctx_path)]
                run(cmd)
                in_m = count_chars(cleaned_md.read_text(encoding="utf-8"))
                out_m = count_chars(enhanced_md.read_text(encoding="utf-8"))
                enhance_stats = {
                    "engine": "api",
                    "in_chars_no_space": in_m["no_space"],
                    "out_chars_no_space": out_m["no_space"],
                    "ratio_no_space": round(out_m["no_space"] / max(1, in_m["no_space"]), 4),
                    "keywords_explicit": bool(args.keywords),
                }
            except subprocess.CalledProcessError as e:
                print(f"[session] Step 3 enhance (API) failed: {e}", file=sys.stderr)
                enhanced_md = None
                enhance_stats = {"engine": "api", "error": str(e)}

        else:  # none
            print("[session] engine=none: Step 3 skipped")
            enhanced_md = None
            enhance_stats = {"engine": "none", "status": "skipped"}

    # 7.6 Step 4: 立場置入好學生筆記 → notes_<identity>.md
    notes_md = None
    notes_stats = None
    do_notes = (args.identity and args.stop_at == "notes" and cleaned_md.exists())
    if do_notes:
        notes_md = sdir / f"notes_{args.identity}.md"
        source_md = enhanced_md if (enhanced_md and enhanced_md.exists()) else cleaned_md

        if engine in ("claude", "gemini", "copilot"):
            marker_path = sdir / ".step_4_pending.json"
            marker = {
                "stage": "step-4-notes",
                "engine": engine,
                "identity": args.identity,
                "input_file": str(source_md.relative_to(PROJECT_ROOT)),
                "output_file": str(notes_md.relative_to(PROJECT_ROOT)),
                "rules_ref": "CLAUDE.md § 好學生筆記規範 + prompts/qaqc_core_rules.md",
                "context_file": str(ctx_path.relative_to(PROJECT_ROOT)),
                "depends_on": ("step-3-enhance 完成(若有);否則 phase-b 完成"),
                "instructions": (
                    f"Step 4 待 {engine} agent 接手。讀 {source_md.name},以「{args.identity}」"
                    "立場插入專業視角類比區塊(類比/應用/連結),完整保留原文,字數比 95-105%,"
                    f"輸出 {notes_md.name}。完成後刪本 marker。"
                ),
                "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            }
            marker_path.write_text(
                json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[session] Step 4 待 {engine} agent 接手: "
                  f"{marker_path.relative_to(PROJECT_ROOT)}")
            notes_stats = {"engine": engine, "status": "pending_agent_handoff",
                           "marker_file": marker_path.name, "identity": args.identity}
            notes_md = None

        elif engine == "api":
            try:
                cmd = [PY, str(PHASE_B_SCRIPT), str(source_md),
                       "-o", str(notes_md), "--mode", "notes",
                       "--identity", args.identity, "--force-api"]
                if ctx_text:
                    cmd += ["--context", str(ctx_path)]
                run(cmd)
                in_m = count_chars(source_md.read_text(encoding="utf-8"))
                out_m = count_chars(notes_md.read_text(encoding="utf-8"))
                notes_stats = {
                    "engine": "api",
                    "source": source_md.name,
                    "in_chars_no_space": in_m["no_space"],
                    "out_chars_no_space": out_m["no_space"],
                    "ratio_no_space": round(out_m["no_space"] / max(1, in_m["no_space"]), 4),
                }
            except subprocess.CalledProcessError as e:
                print(f"[session] Step 4 notes (API) failed: {e}", file=sys.stderr)
                notes_md = None
                notes_stats = {"engine": "api", "error": str(e)}

        else:  # none
            print("[session] engine=none: Step 4 skipped")
            notes_md = None
            notes_stats = {"engine": "none", "status": "skipped"}

    # 8. Write metadata.json
    meta.update({
        "stop_at": args.stop_at,
        "transcription": {
            "engine": "Groq Whisper large-v3",
            "duration_secs": groq_secs,
            "context_bytes": len(ctx_text.encode("utf-8")),
            "original_chars_no_space": original_metrics["no_space"],
            "original_chinese_chars": original_metrics["chinese"],
            **meta.get("transcription", {}),   # 覆蓋率閘門摘要(prompt_mode / unresolved…)
        },
        "qaqc": {
            "phase_a_chars_no_space": phase_a_metrics["no_space"],
            "phase_a_chinese_chars": phase_a_metrics["chinese"],
            "phase_b": phase_b_stats,
            "phase_c": phase_c_stats,
            "phase_d": phase_d_stats,
            "images": images_stats,
            "image_insert": image_insert_stats,
            "enhance": enhance_stats,
            "notes": notes_stats,
            "structured_srt_produced": transcript_cleaned_srt is not None,
        },
        "artifacts": {
            "source": src_link.name,
            "context": ctx_path.name,
            "transcript_srt": transcript.name,
            "cleaned_srt": cleaned_srt.name if cleaned_srt else None,
            "cleaned_raw_md": cleaned_raw_md.name if cleaned_raw_md.exists() else None,
            "cleaned_md": cleaned_md.name if cleaned_md.exists() else None,
            "enhanced_md": enhanced_md.name if (enhanced_md and enhanced_md.exists()) else None,
            "notes_md": notes_md.name if (notes_md and notes_md.exists()) else None,
            "transcript_cleaned_srt": (transcript_cleaned_srt.name
                                       if transcript_cleaned_srt else None),
        },
    })
    (sdir / "metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n[session] [OK] complete: {sdir}")
    if phase_b_stats:
        print(f"  Phase B ratio_chinese = {phase_b_stats.get('ratio_chinese', 'N/A')}")
    if enhanced_md:
        print(f"  Step 3 enhanced.md produced")
    if notes_md:
        print(f"  Step 4 notes_{args.identity}.md produced")
    print(f"  stopped at: {args.stop_at}")


def _srt_to_plain(srt_path: Path) -> str:
    """Strip SRT indices + timecodes, return concatenated text with newlines between segments."""
    out_lines = []
    for block in srt_path.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.split("\n")
        if len(lines) >= 3:
            out_lines.append("\n".join(lines[2:]))
    return "\n".join(out_lines)


# ─── Main ───

def main():
    ap = argparse.ArgumentParser(
        description="好學生筆記 pipeline 統籌器 — sessions/<slug>/ 容器化所有產物",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    new = sub.add_parser("new", help="Create & run a new session")
    new.add_argument("audio", help="Path to audio/video file")
    new.add_argument("--context", help="Context: a string OR a path to a .txt file")
    new.add_argument("--domain", help="Typo dict domain overlay, e.g. parenting")
    new.add_argument("--identity",
                     help="Step 4 立場 for 好學生筆記 (e.g. 建築師);"
                          " requires --stop-at notes")
    new.add_argument("--keywords",
                     help="Step 3 comma-separated keyword list for 專有名詞補充;"
                          " omit + --enhance to let LLM auto-detect")
    new.add_argument("--enhance", action="store_true",
                     help="Run Step 3 (專有名詞補充) with auto-detected terms")
    new.add_argument("--images",
                     help="圖片資料夾:copy 進 sessions/<slug>/images/ 並啟用"
                          "圖片理解(describe_images.py)+ 自動插圖(insert_images.py)"
                          " stages(§ S4.5.11);marker 鏈 phase-d→images→image-insert")
    new.add_argument("--stop-at",
                     choices=["transcribe", "phase-a", "phase-b",
                              "phase-c", "phase-d", "images", "image-insert",
                              "enhance", "notes"],
                     default="phase-b",
                     help="Stopping point (default: phase-b = cleaned.md). "
                          "Step 2 is the most common終點 for users who just want the "
                          "合併 cleaned.md — don't always run to notes. "
                          "phase-c/phase-d 是 cleaned.md 出版前的強制標點/通順門(§ R7/§ R8)。")
    new.add_argument("--skip-phase-b", action="store_true",
                     help="(Legacy alias of --stop-at phase-a) Skip Phase B; produce cleaned.srt only")
    new.add_argument("--structured-srt", action="store_true",
                     help="Also produce transcript.cleaned.srt via --structured mode")
    new.add_argument("--engine",
                     choices=ENGINE_CHOICES,
                     default="auto",
                     help="Phase B / Step 3 / Step 4 routing. "
                          "auto: detect host via env (CLAUDECODE/GEMINI_CLI/...); "
                          "claude|gemini|copilot: agent接手, 不打 API; "
                          "api: 走 Gemini API (純 shell/cron 用); "
                          "none: 跳過所有 LLM 步驟,只到 Phase A")
    new.add_argument("--lang", choices=["auto", "zh", "en"], default="auto",
                     help="音檔語言(預設 auto:Whisper 自動偵測 + 逐字稿 CJK 比例判斷)。"
                          "en → 原文轉錄、srt_clean_md 清理,Phase B 以 agy headless 翻成 zh-TW")
    new.add_argument("--translate-model", default=None,
                     help="英文場 Phase B 翻譯用的 agy 模型(`agy models` 可列)")
    new.add_argument("--transcript", default=None,
                     help="現成逐字稿(.srt 或 Teams/Stream 的 .vtt)→ 直接當 transcript.srt,"
                          "跳過 Groq 轉錄。VTT 以 vtt_to_srt() 確定性轉換(去 <v 講者> 標籤)。"
                          "自動字幕錯字多,Phase A 字典 + Phase B 校正照常。")
    new.add_argument("--dry-run", action="store_true",
                     help="Just print engine routing decision and exit (no Groq/no API)")

    args = ap.parse_args()
    if args.cmd == "new":
        new_session(args)


if __name__ == "__main__":
    main()
