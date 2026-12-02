#!/usr/bin/env python3
"""describe_images.py — 圖片理解 orchestrator(確定性外殼,LLM 只做看圖判斷)。

SSoT: prompts/publish_qaqc.md § S4.5.11。CLAUDE.md 原則 5/6/9 對齊:
- 引擎:Antigravity CLI headless(OAuth login 通道,原則 5 合法)。
  單引擎;失敗同引擎重試 2 次(退避 5s);連續 N 張失敗即中止整批。
- 色碼(palette_hex)用 PIL 確定性抽取(原則 6)。
- 逐張串行、逐張落盤、可續跑(原則 6/9);已 described 的跳過。

用法:
    python3 scripts/describe_images.py --session sessions/<slug> \
        [--model <config/models.json agy.vision_describe>] [--limit N] [--max-consecutive-fails N]

產物: sessions/<slug>/image_notes.json(list[dict],schema 見 § S4.5.11)
完成: 全部 described → 刪 .images_pending.json、metadata.json 記 images stats。
"""
from __future__ import annotations
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_registry import model as _model  # noqa: E402

# 2026-09-01:Antigravity 會**下架舊 model**(「Gemini 3.5 Flash (Medium)」當天整批失效,
# 錯誤是 `invalid model selection`,批次直接被熔斷)。改為:預設用 slug 形式的 model id,
# 且啟動時對 `agy models` 做一次解析 —— 指定的 model 不在清單就依偏好序自動退而求其次,
# 不讓一次改名擋掉整批描述。
# 2026-11-22:Gemini 4 Hydrogen 上線,圖片 stage 全面改用 hydrogen(單引擎產完整三立場)。
# 2026-12-02(merge):預設 model 與退而求其次的偏好序都改由 config/models.json
# (agy.vision_describe / agy.vision_describe_fallback)決定,本檔不再寫死 model id。


def agy_bin() -> str:
    """agy / antigravity 二進位(Windows 上兩個名字都可能只有其一在 PATH)。"""
    return shutil.which("agy") or shutil.which("antigravity") or "agy"


def resolve_model(want: str) -> str:
    """回傳一個 antigravity 現在真的認得的 model id。清單抓不到就原樣放行(不擋)。

    2026-10-12:列不出清單時原本「靜默」原樣返回 —— 低階模型驅動時看不出自己其實
    跑在未驗證的 model id 上,失敗要到第一張圖才爆。改成仍不擋路,但**出聲**。
    """
    try:
        out = subprocess.run([agy_bin(), "models"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace",
                             timeout=60).stdout
    except Exception as e:  # noqa: BLE001 — 列不出清單就別擋路,讓後續錯誤自然浮出
        print(f"[images] ⚠️ 無法列出 antigravity models({e.__class__.__name__}: {e})"
              f" → 直接沿用「{want}」,未經驗證", file=sys.stderr)
        return want
    ids = {ln.split("	")[0].strip() for ln in out.splitlines() if ln.strip()}
    names = {ln.split("	")[-1].strip() for ln in out.splitlines() if ln.strip()}
    if want in ids or want in names:
        return want
    for cand in _model("agy.vision_describe_fallback"):
        if cand in ids:
            print(f"[images] ⚠️ model「{want}」已不在 antigravity 清單 → 改用 {cand}",
                  file=sys.stderr)
            return cand
    flash = sorted(i for i in ids if "hydrogen" in i) or sorted(i for i in ids if "flash" in i)
    if flash:
        print(f"[images] ⚠️ model「{want}」不存在 → 退用 {flash[0]}", file=sys.stderr)
        return flash[0]
    return want
IMG_EXTS = (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG")
CALL_TIMEOUT_S = 480  # 照片型(非投影片)+ 完整 schema prompt 實測需 >240s 餘裕

# 2026-10-15:三個核心欄位(OCR / 講者立場 / 聽眾立場)的規則補強 —— SSoT § S4.5.11
# 「描述三立場規則」。原版各只要 1-2 句、未指定語言:英文 deck 會被寫成英文視角句,
# 與中文逐字稿的 CJK bigram 比對幾乎無交集,插圖錨點只能靠少數專名撐。
PROMPT_TEMPLATE = """讀取圖片檔 {img_path},然後只輸出一個 JSON 物件(前後不得有任何其他文字、不得用 markdown code fence),欄位:
{{"text_in_image": "【OCR】當頁全部文字的逐字轉錄(規則見下 1)",
  "layout": [{{"region": "區塊位置(如:標題/左欄/右下角)", "content": "該區塊的內容與構圖描述"}}],
  "speaker_view": "【講者立場】(規則見下 2)",
  "audience_view": "【聽眾立場】(規則見下 3)",
  "content_signal": ["3-5 個可在逐字稿中檢索到的錨點詞(專名/產品名/地名/數字),不要通用詞"],
  "caption": "12-20 字的圖片摘要,必須含可定位的具體實體(哪個地點/產品/主題),不要寫『介紹會場環境』這種通用句"}}

1.【OCR 當頁文字】text_in_image 是 OCR,不是摘要:
   - 抄錄當頁「所有」可見文字:標題、內文、項目符號、圖表標籤與數值、程式碼、UI 截圖上的按鈕/欄位/選單、頁尾與頁碼。
   - 原語言原樣(英文就英文、中文就中文),不翻譯、不改寫、不濃縮、不補字;大小寫、數字、符號照抄。
   - 依閱讀順序:由上而下、由左而右;每個文字區塊之間用「 | 」分隔,保留項目符號的層次。
   - 看不清的字寫 [不可辨識],不要猜;當頁沒有任何文字就寫「(無文字)」,不要留空字串。
2.【講者立場】speaker_view 用繁體中文、以講者第一人稱(「我」)寫 2-3 句:
   - 我放這頁要證明/說明的論點是什麼(不是複述頁面文字);
   - 這頁在整場演講裡扮演什麼角色(開場、章節頁、架構圖、示範畫面、案例、總結、資源連結);
   - 我希望聽眾帶走的一個重點,須點名頁面上的具體實體(產品、規範、數字、檔名)。
3.【聽眾立場】audience_view 用繁體中文、以第一次看到這頁的台下聽眾角度寫 2-3 句:
   - 視線第一眼落在哪個區塊、看到什麼;
   - 要看懂這頁需要注意的細節(圖例、箭頭流向、數字、截圖中的關鍵欄位);
   - 可能產生的疑問,或值得記下來的一點。
禁令:不要描述照片的拍攝狀態(上下顛倒、側轉、反光、拍攝角度)——那是拍攝 meta,與內容無關;把預算花在可定位的實體詞上。"""


# ── 確定性:PIL 主色抽取(k-means top-5 hex)──
def extract_palette(img_path: Path, n: int = 5) -> list[str]:
    from PIL import Image
    im = Image.open(img_path).convert("RGB")
    im.thumbnail((200, 200))
    # PIL 自帶 median-cut 量化 = 確定性,免手寫 k-means
    q = im.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    palette = q.getpalette()[: n * 3]
    counts = sorted(q.getcolors(), reverse=True)  # [(count, palette_idx)]
    out = []
    for _cnt, idx in counts[:n]:
        r, g, b = palette[idx * 3 : idx * 3 + 3]
        out.append(f"#{r:02x}{g:02x}{b:02x}")
    return out


# ── JSON 抽取:從 LLM 輸出撈第一個平衡的 {...}(容忍前後 prose / code fence)──
def extract_json(text: str) -> dict | None:
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            c = text[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(text[start : i + 1])
                        except json.JSONDecodeError:
                            break
        start = text.find("{", start + 1)
    return None


REQUIRED_FIELDS = ("text_in_image", "layout", "speaker_view", "audience_view", "caption")


# ── 確定性:從 text_in_image 抽投影片頁碼(deck_page)──
# QC 實測(2026-07-05,0704CC):18/20 張投影自帶「N/48 頁」樣式頁碼,且頁碼序
# 與人工插圖行序完全同序 → 頁碼是免費的單調排序鍵(§ S4.5.11)。
_PAGE_RE = re.compile(r"\b(\d{1,3})\s*/\s*(\d{1,3})\b")


_SEQ_RE = re.compile(r"(\d{2,})\.[a-zA-Z]+$")  # 副檔名前的序號 = 演講時序(≥2 位;含 01.png / happy-01.png / -0232.png)


def extract_deck_page(text: str, filename: str = "") -> int | None:
    """deck_page = 演講時序代理。**優先用檔名序號 `-NNNN`**(擷取/匯出順序,最可靠;
    影片截圖、依序命名的匯出圖皆適用);沒有序號檔名才 fallback 投影片內印頁碼 `N/M`。
    (內印頁碼會被 demo 畫面裡的數字如攻擊回合 1/6、token 數污染,故只當備援。)"""
    m = _SEQ_RE.search(filename)
    if m:
        return int(m.group(1))
    candidates = [(int(a), int(b)) for a, b in _PAGE_RE.findall(text)
                  if int(b) >= 5 and int(a) <= int(b)]  # 排除日期/比例等雜訊
    return candidates[-1][0] if candidates else None


def validate(d: dict) -> list[str]:
    missing = [k for k in REQUIRED_FIELDS if not d.get(k)]
    if not missing and not isinstance(d.get("layout"), list):
        missing.append("layout(須為 list)")
    return missing


# ── EXIF 轉正:手機側拍照帶 orientation tag,LLM 讀原始像素會看到顛倒/側轉的圖。
#    送描述前先 exif_transpose 到 session/.img_norm/ 暫存(原檔不動;原則 1 精神)──
def normalized_copy(img_path: Path, session_dir: Path) -> Path:
    from PIL import Image, ImageOps
    im = Image.open(img_path)
    fixed = ImageOps.exif_transpose(im)
    if fixed.size == im.size and fixed.tobytes() == im.tobytes():
        return img_path  # 無 EXIF 旋轉 → 用原檔
    tmp_dir = session_dir / ".img_norm"
    tmp_dir.mkdir(exist_ok=True)
    out = tmp_dir / img_path.name
    fixed.convert("RGB").save(out, "JPEG", quality=90)
    return out


# ── LLM 呼叫(單一引擎 Antigravity;無 fallback,見上方 docstring)──
def call_antigravity(img_path: Path, session_dir: Path, model: str) -> str:
    """呼叫 antigravity,輸出走「檔案」而非 pipe,並在自己的 process group 裡跑。

    2026-10-12:本函式原本用 subprocess.run(capture_output=True, timeout=…)。
    那個寫法在本 repo 已有實測事故紀錄(見 scripts/lang/en/srt_translate_zhtw.py):
    逾時後 Python 殺掉 antigravity 本身,然後**不帶 timeout 再讀一次 pipe** 收尾 ——
    antigravity 留下持有 stdout 的孫程序時,那一讀永遠回不來,timeout 形同虛設
    (實測單批卡 3,891 秒)。對 12 張一批的圖片理解尤其致命:熔斷器永遠不會觸發,
    因為它要等例外,而程序卡在 read() 上。
    正解與 srt_translate_zhtw.py 一致:檔案重導(pipe 不會滿、不被孫程序卡住)
    + stdin=DEVNULL + start_new_session,逾時殺整個 process group。
    """
    return run_agy(PROMPT_TEMPLATE.format(img_path=img_path), session_dir, model)


def run_agy(prompt: str, session_dir: Path, model: str,
            timeout_s: int = CALL_TIMEOUT_S) -> str:
    """通用 agy headless 呼叫(檔案重導 + process group;見 call_antigravity docstring)。
    anchor_review.py review 也走這支,不另寫一份。"""
    cmd = [agy_bin(), "--model", model, "--add-dir", str(session_dir),
           "--dangerously-skip-permissions", "-p", prompt]
    with tempfile.TemporaryDirectory(prefix="agy_img_") as td:
        o, e = Path(td) / "out.txt", Path(td) / "err.txt"
        with open(o, "wb") as fo, open(e, "wb") as fe:
            proc = subprocess.Popen(cmd, stdout=fo, stderr=fe,
                                    stdin=subprocess.DEVNULL,
                                    start_new_session=True)
            try:
                rc = proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, AttributeError):
                    proc.kill()  # Windows 無 killpg/SIGKILL → 退回殺單一程序
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
                raise RuntimeError(f"antigravity timeout >{timeout_s}s "
                                   f"(已殺整個 process group)")
        err = e.read_text(encoding="utf-8", errors="replace")
        if rc != 0:
            raise RuntimeError(f"antigravity rc={rc}: {err[:300]}")
        return o.read_text(encoding="utf-8", errors="replace")


def describe_one(img_path: Path, session_dir: Path, model: str) -> tuple[dict, str]:
    """回 (描述 dict, 實際引擎字串)。同引擎重試 2 次(指數退避),全掛 raise。"""
    last_err = None
    for attempt in (1, 2):
        try:
            raw = call_antigravity(img_path, session_dir, model)
            d = extract_json(raw)
            if d is None:
                raise RuntimeError(f"無法從輸出抽出 JSON(前 120 字: {raw[:120]!r})")
            missing = validate(d)
            if missing:
                raise RuntimeError(f"缺欄位: {missing}")
            return d, f"antigravity/{model}"
        except Exception as e:  # noqa: BLE001 — 重試是本函式的職責
            last_err = e
            print(f"    [antigravity 第{attempt}次失敗] {e}", file=sys.stderr)
            if attempt == 1:
                time.sleep(5)
    raise RuntimeError(f"antigravity 兩次皆失敗: {last_err}")


# ── 確定性:描述伴讀 images_readme.md(§ S4.5.11「描述伴讀與人機分流」)──
# 讓「自己手排圖」的使用者在放圖前先看見簡報中沒注意到的細節(逐字稿/雙視角/圖中文字)。
# 純確定性:從 image_notes 逐張渲染,不打任何引擎。
README_TEXT_LIMIT = 200  # text_in_image 摘錄上限(字元)


def write_images_readme(session_dir: Path, notes: list[dict]) -> Path:
    """從 image_notes 產 sessions/<slug>/images_readme.md(描述伴讀)。

    每張圖一節:`### <檔名>` + `![](<檔名>)` + caption + speaker_view/audience_view
    (各一行)+ text_in_image 摘錄(≤200 字,code block)。回傳寫出的路徑。
    """
    session_dir = Path(session_dir)
    lines: list[str] = [
        f"# 圖片描述伴讀 — {session_dir.name}",
        "",
        f"共 {len(notes)} 張。放圖前先讀:每張圖的雙視角敘述與圖中文字,",
        "常含簡報當下沒注意到的細節(§ S4.5.11 描述伴讀與人機分流)。",
        "",
    ]
    for n in notes:
        fname = n.get("file", "")
        lines.append(f"### {fname}")
        lines.append("")
        lines.append(f"![]({fname})")
        lines.append("")
        caption = (n.get("caption") or "").strip()
        if caption:
            lines.append(caption)
            lines.append("")
        sv = (n.get("speaker_view") or "").strip()
        av = (n.get("audience_view") or "").strip()
        if sv:
            lines.append(f"- **講者視角**:{sv}")
        if av:
            lines.append(f"- **聽眾視角**:{av}")
        if sv or av:
            lines.append("")
        text = (n.get("text_in_image") or "").strip()
        if text:
            excerpt = text[:README_TEXT_LIMIT]
            if len(text) > README_TEXT_LIMIT:
                excerpt += "…"
            lines.append("圖中文字摘錄:")
            lines.append("")
            lines.append("```")
            lines.append(excerpt)
            lines.append("```")
            lines.append("")
    out = session_dir / "images_readme.md"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="圖片理解 orchestrator(§ S4.5.11)")
    ap.add_argument("--session", required=True)
    ap.add_argument("--model", default=None, help="預設 config/models.json agy.vision_describe(id 以 `agy models` 為準)")
    ap.add_argument("--limit", type=int, default=0, help="只處理前 N 張(smoke/測試用)")
    ap.add_argument("--max-consecutive-fails", type=int, default=3,
                    help="連續失敗達此數即中止整批(原則 9,別在死路裡空轉;預設 3)")
    ap.add_argument("--shard", default=None, metavar="K/N",
                    help="平行工人:只處理第 K 份(0-based,依序號 idx %% N == K),寫 image_notes.shardKofN.json,"
                         "不收尾;全部工人跑完後用 --merge-shards 合併(2026-11-22,Hydrogen 多工人)")
    ap.add_argument("--merge-shards", action="store_true",
                    help="把 image_notes.shard*.json 併回 image_notes.json 並做完成收尾")
    ap.add_argument("--list-pending", action="store_true",
                    help="列出尚未 described 的圖(後備方案:交給 Claude subagent 描述用),不打任何引擎")
    ap.add_argument("--import-dir", default=None,
                    help="後備方案:匯入 <dir>/<圖檔 stem>.json(同 PROMPT_TEMPLATE schema,由 Claude subagent "
                         "直接 Read 圖產出);逐張驗必填欄位,palette/deck_page 仍由本工具確定性計算")
    ap.add_argument("--engine-tag", default="claude-fallback",
                    help="--import-dir 匯入條目的 engine 標籤(例:claude-fallback/haiku)")
    ap.add_argument("--readme-only", action="store_true",
                    help="不打 antigravity,只從既有 image_notes.json 重產 images_readme.md")
    a = ap.parse_args()

    sdir = Path(a.session).resolve()

    if a.readme_only:
        notes_path = sdir / "image_notes.json"
        if not notes_path.exists():
            print(f"[images] {notes_path} 不存在,無法產 readme", file=sys.stderr)
            return 1
        notes = json.loads(notes_path.read_text(encoding="utf-8"))
        out = write_images_readme(sdir, notes)
        print(f"[images] 描述伴讀已重產 → {out}({len(notes)} 節)")
        return 0

    if not (a.list_pending or a.import_dir):
        # lazy:--readme-only / 後備匯入不需 config 與 agy
        a.model = resolve_model(a.model or _model("agy.vision_describe"))

    # Session convention: ordinary photos live in images/, while slide decks
    # rendered for cleaned.md live in slides/. Keep the explicit subdirectory
    # in JSON/Markdown refs so callers can distinguish the two sources.
    images_dir = sdir / "images"
    slides_dir = sdir / "slides"
    if images_dir.is_dir():
        scan_dir, rel_prefix = images_dir, "images"
    elif slides_dir.is_dir():
        scan_dir, rel_prefix = slides_dir, "slides"
    else:
        scan_dir, rel_prefix = sdir, ""
    images = sorted(p for p in scan_dir.iterdir()
                    if p.is_file() and p.suffix in IMG_EXTS and p.name != "cover.jpg")
    if not images:
        print(f"[images] {scan_dir} 無圖片,跳過")
        return 0
    if a.limit:
        images = images[: a.limit]

    notes_path = sdir / "image_notes.json"
    notes: list[dict] = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else []
    by_file = {n["file"]: n for n in notes}
    shard_files = sorted(sdir.glob("image_notes.shard*.json"))
    if a.merge_shards:
        for sf in shard_files:
            for n in json.loads(sf.read_text(encoding="utf-8")):
                if n.get("status") == "described" or n["file"] not in by_file:
                    by_file[n["file"]] = n
        notes = [by_file[k] for k in sorted(by_file)]
        notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
        for sf in shard_files:
            sf.unlink()
        print(f"[images] 合併 {len(shard_files)} 份 shard → {notes_path}")
    if a.shard:
        k, n_sh = (int(x) for x in a.shard.split("/"))
        images = [im for i, im in enumerate(images) if i % n_sh == k]
        notes_path = sdir / f"image_notes.shard{k}of{n_sh}.json"
        if notes_path.exists():  # 本 shard 之前的進度(續跑)
            for n in json.loads(notes_path.read_text(encoding="utf-8")):
                by_file[n["file"]] = n
        by_file = {f: n for f, n in by_file.items()
                   if any(f.endswith("/" + im.name) or f == im.name for im in images)}

    if a.list_pending or a.import_dir:
        # ── 後備方案(2026-11-22,§ S4.5.11「配額用盡後備」)──
        # Antigravity 帳號配額(429 Individual quota)用盡時,不改預設引擎;改由 Claude subagent
        # 直接 Read 圖、照 PROMPT_TEMPLATE 寫 <stem>.json,再由這裡確定性驗收匯入。
        pending = [im for im in images
                   if (by_file.get(f"{rel_prefix}/{im.name}" if rel_prefix else im.name) or {}).get("status")
                   not in ("described", "anchored", "inserted", "duplicate")]
        if a.list_pending:
            for im in pending:
                print(im)
            print(f"[images] 待描述 {len(pending)} 張", file=sys.stderr)
            return 0
        src = Path(a.import_dir)
        ok = bad = 0
        for im in pending:
            rel = f"{rel_prefix}/{im.name}" if rel_prefix else im.name
            jf = src / f"{im.stem}.json"
            if not jf.exists():
                continue
            d = extract_json(jf.read_text(encoding="utf-8"))
            missing = validate(d) if d else ["(非 JSON)"]
            if missing:
                print(f"  ✗ {rel} 缺欄位 {missing}", file=sys.stderr); bad += 1
                continue
            deck_page = extract_deck_page(d["text_in_image"], rel)
            by_file[rel] = {"file": rel, "palette_hex": extract_palette(im),
                            "text_in_image": d["text_in_image"], "layout": d["layout"],
                            "speaker_view": d["speaker_view"], "audience_view": d["audience_view"],
                            "content_signal": d.get("content_signal") or [], "caption": d["caption"],
                            "deck_page": deck_page, "needs_review": deck_page is None,
                            "anchor": (by_file.get(rel) or {}).get("anchor"),
                            "engine": a.engine_tag, "status": "described"}
            ok += 1
        notes = [by_file[k] for k in sorted(by_file)]
        notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
        left = len(pending) - ok
        print(f"[images] 後備匯入 {ok} 張(驗收失敗 {bad})| 仍待描述 {left} 張")
        if left == 0:
            print(f"[images] 描述伴讀 → {write_images_readme(sdir, notes)}")
            marker = sdir / ".images_pending.json"
            if marker.exists():
                marker.unlink()
        return 1 if bad else 0

    done = errs = 0
    consecutive_fails = 0
    for i, img in enumerate([] if a.merge_shards else images, 1):
        rel = f"{rel_prefix}/{img.name}" if rel_prefix else img.name
        existing = by_file.get(rel)
        if existing and existing.get("status") in ("described", "anchored", "inserted"):
            print(f"[{i}/{len(images)}] {rel} 已 described,跳過")
            continue
        print(f"[{i}/{len(images)}] {rel} …")
        t0 = time.time()
        palette = extract_palette(img)  # 確定性,先算
        send = normalized_copy(img, sdir)  # EXIF 轉正(顛倒側拍照防呆)
        try:
            d, engine_tag = describe_one(send, sdir, a.model)
        except RuntimeError as e:
            print(f"  ✗ {e}", file=sys.stderr)
            by_file[rel] = {**(existing or {}), "file": rel, "palette_hex": palette,
                            "status": "error", "error": str(e)[:300]}
            errs += 1
            consecutive_fails += 1
            if consecutive_fails >= a.max_consecutive_fails:
                notes = [by_file[k] for k in sorted(by_file)]
                notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[images] ✗ 連續 {consecutive_fails} 張失敗,中止整批"
                      f"(疑似引擎層級問題,不是單張圖的偶發錯誤 — 檢查 antigravity 登入狀態"
                      f"再重跑,本工具可續跑)。", file=sys.stderr)
                return 2
        else:
            consecutive_fails = 0
            deck_page = extract_deck_page(d["text_in_image"], rel)  # 內印頁碼 → 檔名序號 fallback
            by_file[rel] = {"file": rel, "palette_hex": palette,
                            "text_in_image": d["text_in_image"], "layout": d["layout"],
                            "speaker_view": d["speaker_view"], "audience_view": d["audience_view"],
                            "content_signal": d.get("content_signal") or [],
                            "caption": d["caption"], "deck_page": deck_page,
                            "needs_review": deck_page is None,  # 無頁碼(場地照等)天生模糊 → 人工複核
                            "anchor": (existing or {}).get("anchor"),
                            "engine": engine_tag, "status": "described"}
            if existing and existing.get("source") == "video_frame":
                # 影片抽幀(extract_frames.py):保留時間欄位;deck_page 用幀序(時間序)而非
                # 圖中文字頁碼,依時間插圖(anchors_by_time.py)與 dedupe 連拍判斷才一致
                for k in ("t_sec", "grab_sec", "scene_score", "source", "deck_page"):
                    if k in existing:
                        by_file[rel][k] = existing[k]
                by_file[rel]["needs_review"] = False
            done += 1
            print(f"  ✓ {time.time()-t0:.0f}s | caption: {d['caption']}")
        # 逐張落盤(可續跑)
        notes = [by_file[k] for k in sorted(by_file)]
        notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")

    total_described = sum(1 for n in by_file.values() if n.get("status") in ("described", "anchored", "inserted"))
    print(f"[images] 本輪 {done} 張完成 / {errs} 張失敗 | 累計 described {total_described}/{len(images)}")

    if total_described == len(images) and not a.limit and not a.shard:
        readme = write_images_readme(sdir, notes)  # 描述伴讀(§ S4.5.11)
        print(f"[images] 描述伴讀 → {readme}")
        marker = sdir / ".images_pending.json"
        if marker.exists():
            marker.unlink()
            print("[images] 全數完成 → 已刪 .images_pending.json")
        meta_path = sdir / "metadata.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta.setdefault("qaqc", {})["images"] = {
                "status": "done", "count": len(images), "actor": "describe_images.py",
                "engine": "antigravity", "model": a.model}
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
