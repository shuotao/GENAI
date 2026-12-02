#!/usr/bin/env python3
"""anchors_by_time.py — 依「時間」產插圖 anchors(確定性,零 LLM;原則 6)。

錄影抽幀(extract_frames.py)的每張圖都有 t_sec;para_times.py 給出 cleaned.md 每個
內容行的 [start, end]。本工具把圖放在「t 所落入的那一行」**之前**:
  after_line = 該行 index − 1(最小 0,與 insert_images.py 的「在第 N 行之後插入」語意一致)。
t 落在兩行之間的空隙 → 取下一個開始於 t 之後的行;t 超過最後一行 → 接在最後一行之後。

輸出格式與 propose_anchors.py 相同,`insert_images.py --apply` 原樣接受:
  [{"file", "after_line", "confidence", "engine": "py-timealign", "t_sec", ...}]

規則:
- 跳過:status ∈ {duplicate, not-content} → after_line=-1(列入報告);
  status=error 不輸出(insert_images 會把 error 條目視為錯誤);無 t_sec 的非幀圖不處理(警告)。
- `--max-per-section N`(預設 3):以 `##`(h1/h2)切節,節內超量時保留 scene_score 高者,
  其餘 -1。
- 同一插入點上限 `--max-per-anchor`(預設 2,對齊 insert_images 的分佈塌陷硬門):
  超量者先嘗試改放「該行之後」(after_line+1,時間仍在該行內),仍滿才 -1。
- confidence = para_times 該行 confidence;< --review-below 標 needs_llm_review。

用法:
    python scripts/anchors_by_time.py --session sessions/<slug> \
        [--para-times para_times.json] [--frames frames.json] [--out anchors_time.json] \
        [--max-per-section 3] [--max-per-anchor 2] [--review-below 0.3]
"""
from __future__ import annotations
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKIP_STATUS = {"duplicate", "not-content"}


def locate(t: float, lines: list[dict]) -> int:
    """回 t 所屬的正文行 index(有時間的 para 行;空隙取下一行;超出取最後一行)。"""
    paras = [x for x in lines if x["type"] == "para" and not x.get("inherited")]
    for x in paras:
        if x["start"] <= t < x["end"]:
            return x["index"]
    for x in paras:
        if x["start"] >= t:
            return x["index"]
    return paras[-1]["index"] if paras else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="依時間產插圖 anchors(§ S4.5.11 時間版)")
    ap.add_argument("--session", required=True)
    ap.add_argument("--para-times", default="para_times.json")
    ap.add_argument("--frames", default="frames.json", help="image_notes 缺 t_sec 時的備援來源")
    ap.add_argument("--out", default=None, help="預設 session 內 anchors_time.json")
    ap.add_argument("--max-per-section", type=int, default=3)
    ap.add_argument("--max-per-anchor", type=int, default=2)
    ap.add_argument("--review-below", type=float, default=0.3)
    a = ap.parse_args()

    sdir = Path(a.session).resolve()
    pt = json.loads((sdir / a.para_times).read_text(encoding="utf-8"))
    lines = pt["lines"]
    notes = json.loads((sdir / "image_notes.json").read_text(encoding="utf-8"))
    fpath = sdir / a.frames
    frame_t = {}
    if fpath.exists():
        for f in json.loads(fpath.read_text(encoding="utf-8")):
            frame_t[f["file"]] = f
    last = len(lines) - 1

    # 節:每個 h1/h2 開新節;line index → section id
    sec_of, sec = [], 0
    for x in lines:
        if x["type"] in ("h1", "h2"):
            sec += 1
        sec_of.append(sec)

    anchors, cands, no_time = [], [], []
    for n in notes:
        st = n.get("status")
        if st == "error":
            continue
        t = n.get("t_sec")
        if t is None and n["file"] in frame_t:
            t = frame_t[n["file"]]["t_sec"]
        if t is None:
            no_time.append(n["file"])
            continue
        score = n.get("scene_score", frame_t.get(n["file"], {}).get("scene_score", 0.0))
        if st in SKIP_STATUS:
            anchors.append({"file": n["file"], "after_line": -1, "confidence": 0.0,
                            "engine": "py-timealign", "t_sec": t, "skip_reason": st})
            continue
        li = locate(t, lines)
        cands.append({"file": n["file"], "t_sec": t, "scene_score": score, "line": li,
                      "after_line": max(0, li - 1) if li < last or t < lines[last]["end"] else last,
                      "confidence": lines[li]["confidence"]})

    # 節內上限:保 scene_score 高者
    by_sec = defaultdict(list)
    for c in cands:
        by_sec[sec_of[c["line"]]].append(c)
    for _s, cs in by_sec.items():
        for c in sorted(cs, key=lambda c: -c["scene_score"])[a.max_per_section:]:
            c["after_line"], c["skip_reason"] = -1, "max-per-section"

    # 單一插入點上限(依時間序處理,溢出改放該行之後)
    used: Counter = Counter()
    for c in sorted(cands, key=lambda c: c["t_sec"]):
        al = c["after_line"]
        if al == -1:
            continue
        if used[al] < a.max_per_anchor:
            used[al] += 1
        elif c["line"] != al and c["line"] <= last and used[c["line"]] < a.max_per_anchor:
            c["after_line"] = c["line"]
            used[c["line"]] += 1
        else:
            c["after_line"], c["skip_reason"] = -1, "max-per-anchor"

    for c in sorted(cands, key=lambda c: c["t_sec"]):
        rec = {"file": c["file"], "after_line": c["after_line"],
               "confidence": round(c["confidence"], 3), "engine": "py-timealign",
               "t_sec": c["t_sec"], "scene_score": c["scene_score"]}
        if "skip_reason" in c:
            rec["skip_reason"] = c["skip_reason"]
        elif c["confidence"] < a.review_below:
            rec["needs_llm_review"] = True
        anchors.append(rec)

    out = Path(a.out) if a.out else sdir / "anchors_time.json"
    out.write_text(json.dumps(anchors, ensure_ascii=False, indent=1), encoding="utf-8")
    placed = [x for x in anchors if x["after_line"] != -1]
    reasons = Counter(x.get("skip_reason") for x in anchors if x["after_line"] == -1)
    dist = Counter(x["after_line"] for x in placed)
    print(f"[anchors_time] {len(anchors)} 張:插入 {len(placed)} / 不插 {len(anchors)-len(placed)}"
          f" {dict(reasons)} | 需複核 {sum(1 for x in anchors if x.get('needs_llm_review'))}")
    print(f"[anchors_time] 分佈:{len(placed)} 張落在 {len(dist)} 個插入點;"
          f"最擠 {max(dist.values()) if dist else 0} 張")
    if no_time:
        print(f"[anchors_time] ⚠ 無 t_sec 的圖未處理(insert_images 需另給 anchor):{no_time}")
    print(f"[anchors_time] → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
