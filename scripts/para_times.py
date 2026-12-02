#!/usr/bin/env python3
"""para_times.py — cleaned.md 每個內容行 ↔ SRT 時間區間(確定性單調對齊,零 LLM;原則 6)。

給「依時間插圖」(anchors_by_time.py)用:替 cleaned.md 的每個內容行估出
[start_sec, end_sec]。行索引與 `insert_images.py --plan` **完全一致**
(直接 import 其 content_lines)。

為什麼不能逐 cue 對:cleaned.md 是 Phase B 精修稿(補標點、去贅字、cue 合併、分段),
與 SRT 文字只「大致相同」。做法:
1. 兩邊各自正規化成字元流(只留 CJK 字 + 小寫英數;標點/空白全丟),
   SRT 字元帶時間(cue 內線性內插)。
2. **錨點**:取 n-gram(預設 4)在兩邊各「只出現一次」的配對 (md_pos, srt_pos),
   以最長遞增子序列(LIS)取出單調一致的子集;再對相鄰錨點之間的空隙遞迴做
   「區段內唯一」n-gram 補錨(處理全域重複的常用詞)。
3. **映射**:md 字元位置 → 錨點間線性內插 → SRT 字元位置 → 時間。
   錨點兩端都遞增 → 時間保證非遞減。若兩錨點間 SRT 遠長於 md(md 丟掉了一段,
   如休息時間幻覺),不線性拉伸,改兩側各以斜率 1 貼近錨點,讓空洞落在行與行之間。
4. 每行 confidence = 該行字元被錨點覆蓋的比例;標題行 / 無正文字元的行取下一個
   內容行的 start(confidence 同下一行)。

語言防呆:cleaned.md 為中文但 SRT 幾乎無 CJK(英文原音翻譯場)時,
自動改用同目錄的 `*.zh-TW.srt`(若存在)並提示。

**唯讀 SRT**(原則 1);只寫 `para_times.json`。

用法:
    python scripts/para_times.py --session sessions/<slug> [--md cleaned.md] [--srt cleaned.srt]
        [--ngram 4] [--low-conf 0.15] [--out para_times.json]
"""
from __future__ import annotations
import argparse
import bisect
import json
import re
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from insert_images import content_lines, line_type  # noqa: E402

CJK_RE = re.compile(r"[一-鿿㐀-䶿]")
KEEP_RE = re.compile(r"[一-鿿㐀-䶿a-z0-9]")
GAP_RATIO, GAP_SLACK = 3.0, 40  # 錨點間 SRT 字數 > 3×md 字數 + 40 → 視為 md 丟棄段
TC_RE = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


def tc(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000


def parse_srt(path: Path) -> list[tuple[float, float, str]]:
    cues = []
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").replace("\r\n", "\n"))
    for b in blocks:
        ls = b.strip().split("\n")
        for k, ln in enumerate(ls):
            m = TC_RE.search(ln)
            if m:
                g = m.groups()
                cues.append((tc(*g[:4]), tc(*g[4:]), " ".join(ls[k + 1:])))
                break
    return cues


def norm(text: str) -> str:
    return "".join(KEEP_RE.findall(text.lower()))


def cjk_ratio(text: str) -> float:
    n = norm(text)
    return len(CJK_RE.findall(n)) / max(1, len(n))


def srt_stream(cues) -> tuple[str, list[float], list[float]]:
    """回 (字元流, 每字起始時間, 每字結束時間)。cue 內線性內插。"""
    chars, t_start, t_end = [], [], []
    for s, e, txt in cues:
        n = norm(txt)
        if not n:
            continue
        step = (e - s) / len(n)
        for i, c in enumerate(n):
            chars.append(c)
            t_start.append(s + i * step)
            t_end.append(s + (i + 1) * step)
    return "".join(chars), t_start, t_end


def lis_pairs(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """pairs 已依 md_pos 排序;取 srt_pos 嚴格遞增的最長子序列。"""
    tails: list[int] = []      # tails[k] = 長度 k+1 子序列的最小結尾 srt_pos
    tails_idx: list[int] = []
    prev = [-1] * len(pairs)
    for i, (_p, q) in enumerate(pairs):
        k = bisect.bisect_left(tails, q)
        if k == len(tails):
            tails.append(q)
            tails_idx.append(i)
        else:
            tails[k] = q
            tails_idx[k] = i
        prev[i] = tails_idx[k - 1] if k > 0 else -1
    out = []
    i = tails_idx[-1] if tails_idx else -1
    while i != -1:
        out.append(pairs[i])
        i = prev[i]
    return out[::-1]


def unique_pairs(a: str, a0: int, a1: int, b: str, b0: int, b1: int, n: int
                 ) -> list[tuple[int, int]]:
    """a[a0:a1] 與 b[b0:b1] 區段內各只出現一次的 n-gram 配對,依 a 位置排序。"""
    ca: Counter = Counter(a[i:i + n] for i in range(a0, a1 - n + 1))
    cb: Counter = Counter(b[j:j + n] for j in range(b0, b1 - n + 1))
    pos_b = {b[j:j + n]: j for j in range(b0, b1 - n + 1) if cb[b[j:j + n]] == 1}
    out = []
    for i in range(a0, a1 - n + 1):
        g = a[i:i + n]
        if ca[g] == 1 and g in pos_b:
            out.append((i, pos_b[g]))
    return out


def align(md: str, srt: str, n: int, max_rounds: int = 3) -> list[tuple[int, int]]:
    anchors = lis_pairs(unique_pairs(md, 0, len(md), srt, 0, len(srt), n))
    for _ in range(max_rounds):
        added = []
        bounds = [(-n, -n)] + anchors + [(len(md), len(srt))]
        for (p0, q0), (p1, q1) in zip(bounds, bounds[1:]):
            a0, a1, b0, b1 = p0 + n, p1, q0 + n, q1
            if a1 - a0 >= n + 2 and b1 - b0 >= n:
                local = lis_pairs(unique_pairs(md, a0, a1, srt, b0, b1, n))
                added.extend(local)
        if not added:
            break
        anchors = lis_pairs(sorted(set(anchors) | set(added)))
    return anchors


def make_mapper(anchors: list[tuple[int, int]], srt_len: int):
    ps = [p for p, _ in anchors]

    def f(x: float) -> float:
        if not anchors:
            return min(max(x, 0), srt_len - 1)
        k = bisect.bisect_right(ps, x)
        if k == 0:
            p0, q0 = anchors[0]
            q = q0 - (p0 - x)
        elif k == len(anchors):
            p0, q0 = anchors[-1]
            q = q0 + (x - p0)
        else:
            (p0, q0), (p1, q1) = anchors[k - 1], anchors[k]
            dp, dq = max(1, p1 - p0), q1 - q0
            if dq > GAP_RATIO * dp + GAP_SLACK:
                # SRT 有一大段在 md 被丟掉(休息時間幻覺 / Phase A 剔除):不線性拉伸,
                # 前半貼左錨、後半貼右錨(斜率 1),空洞落在兩行之間而非灌進某一行
                q = q0 + (x - p0) if (x - p0) <= dp / 2 else q1 - (p1 - x)
            else:
                q = q0 + (x - p0) * dq / dp
        return min(max(q, 0), srt_len - 1)
    return f


def pick_srt(sdir: Path, md_text: str, srt_name: str) -> Path:
    srt = sdir / srt_name
    if cjk_ratio(md_text) > 0.3 and srt.exists():
        r = cjk_ratio(srt.read_text(encoding="utf-8-sig"))
        if r < 0.1:
            alts = sorted(sdir.glob("*.zh-TW.srt"))
            if alts:
                print(f"[para_times] ⚠ {srt.name} CJK 比例 {r:.2f}(英文原音?)與中文 md 不同語,"
                      f"改用 {alts[0].name} 對齊")
                return alts[0]
            print(f"[para_times] ⚠ {srt.name} 與 md 語言不同且無 *.zh-TW.srt,對齊品質會很差")
    return srt


def main() -> int:
    ap = argparse.ArgumentParser(description="cleaned.md 內容行 ↔ SRT 時間(單調對齊)")
    ap.add_argument("--session", required=True)
    ap.add_argument("--md", default="cleaned.md")
    ap.add_argument("--srt", default="cleaned.srt")
    ap.add_argument("--ngram", type=int, default=4)
    ap.add_argument("--low-conf", type=float, default=0.15, help="低於此覆蓋率視為低信心")
    ap.add_argument("--out", default=None, help="預設 session 內 para_times.json")
    a = ap.parse_args()

    sdir = Path(a.session).resolve()
    md_text = (sdir / a.md).read_text(encoding="utf-8")
    srt_path = pick_srt(sdir, md_text, a.srt)
    cues = parse_srt(srt_path)
    srt, ts, te = srt_stream(cues)
    if not srt:
        print(f"[para_times] ✗ {srt_path.name} 無可用文字", file=sys.stderr)
        return 2

    lines = [ln for _i, ln in content_lines(md_text)]
    # md 字元流:只取正文行(非標題),記每行的 [起, 迄) 位置
    md_chars, spans = [], []
    for ln in lines:
        if line_type(ln) == "para":
            nrm = norm(ln)
            spans.append((len(md_chars), len(md_chars) + len(nrm)))
            md_chars.extend(nrm)
        else:
            spans.append(None)
    md = "".join(md_chars)
    anchors = align(md, srt, a.ngram)
    covered = bytearray(len(md))
    for p, _q in anchors:
        covered[p:p + a.ngram] = b"\x01" * len(covered[p:p + a.ngram])
    fmap = make_mapper(anchors, len(srt))

    anchor_ps = [p for p, _q in anchors]
    clamp = lambda q: int(min(max(q, 0), len(srt) - 1))  # noqa: E731
    out_lines: list[dict] = [None] * len(lines)  # type: ignore[list-item]
    prev_start = 0.0
    for i, ln in enumerate(lines):
        sp = spans[i]
        if sp and sp[1] > sp[0]:
            # 行內有錨點 → 起迄以「本行第一/最後錨點」斜率 1 外推(不被鄰行或丟棄段拉走);
            # 行內無錨點 → 用全域內插映射
            k0 = bisect.bisect_left(anchor_ps, sp[0])
            k1 = bisect.bisect_left(anchor_ps, sp[1]) - 1
            if k0 <= k1:
                (pf, qf), (pl, ql) = anchors[k0], anchors[k1]
                q0, q1 = clamp(qf - (pf - sp[0])), clamp(ql + (sp[1] - 1 - pl))
            else:
                q0, q1 = clamp(fmap(sp[0])), clamp(fmap(sp[1] - 1))
            conf = sum(covered[sp[0]:sp[1]]) / (sp[1] - sp[0])
            start = max(ts[q0], prev_start)  # 守單調
            prev_start = start
            out_lines[i] = {"index": i, "type": line_type(ln),
                            "start": round(start, 2), "end": round(max(te[q1], start), 2),
                            "confidence": round(conf, 3), "chars": sp[1] - sp[0]}
    # 標題 / 無字元行:取下一個有時間的行之 start(最後一行則取前一行 end)
    nxt = None
    for i in range(len(lines) - 1, -1, -1):
        if out_lines[i] is None:
            t = nxt["start"] if nxt else (te[-1] if te else 0.0)
            out_lines[i] = {"index": i, "type": line_type(lines[i]), "start": t, "end": t,
                            "confidence": nxt["confidence"] if nxt else 0.0, "chars": 0,
                            "inherited": True}
        else:
            nxt = out_lines[i]

    # 單調性自檢
    starts = [x["start"] for x in out_lines]
    monotonic = all(b >= a_ for a_, b in zip(starts, starts[1:]))
    paras = [x for x in out_lines if not x.get("inherited")]
    low = [x for x in paras if x["confidence"] < a.low_conf]
    stats = {
        "srt": srt_path.name, "md": a.md, "ngram": a.ngram,
        "content_lines": len(lines), "para_lines": len(paras),
        "anchors": len(anchors),
        "md_char_coverage": round(sum(covered) / max(1, len(md)), 3),
        "srt_span_covered": round(((anchors[-1][1] - anchors[0][1]) / len(srt)) if anchors else 0, 3),
        "low_conf_lines": len(low),
        "low_conf_pct": round(len(low) / max(1, len(paras)), 3),
        "mean_conf": round(sum(x["confidence"] for x in paras) / max(1, len(paras)), 3),
        "monotonic": monotonic,
        "md_end_sec": out_lines[-1]["end"] if out_lines else 0,
        "srt_end_sec": round(cues[-1][1], 2) if cues else 0,
    }
    out_path = Path(a.out) if a.out else sdir / "para_times.json"
    out_path.write_text(json.dumps({"stats": stats, "lines": out_lines}, ensure_ascii=False,
                                   indent=1), encoding="utf-8")
    print(f"[para_times] {srt_path.name} ↔ {a.md}:{len(paras)} 正文行 / 錨點 {len(anchors)}"
          f" | 字元覆蓋 {stats['md_char_coverage']:.1%} | 平均信心 {stats['mean_conf']:.2f}"
          f" | 低信心(<{a.low_conf}) {len(low)} 行 ({stats['low_conf_pct']:.1%})"
          f" | 單調 {'✓' if monotonic else '✗'}")
    print(f"[para_times] → {out_path}")
    return 0 if monotonic else 1


if __name__ == "__main__":
    sys.exit(main())
