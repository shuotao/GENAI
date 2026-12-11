#!/usr/bin/env python3
"""check_cleaned_vs_srt.py — cleaned.md 對 transcript.srt 的零省略/格式驗收（確定性，原則 6）。

由 2026-12-11 WebConf Day1 優化引入：適用含 [聽不清] 標記的現場錄音逐字稿。

用法: python3 scripts/check_cleaned_vs_srt.py <session_dir> [--write-meta] [--show-deletions N]

口徑（E1 同口徑）:
  - 來源 = transcript.srt 文字（去序號/時間軸），去空白、去 [聽不清]。
  - 產物 = cleaned.md 正文：排除 `#` 標題行、`>` 引言行（開場 hook/編者註）、
    圖片行 `![..](..)`，去空白、去 [聽不清]。
  [聽不清] 不是語音內容，兩邊都排除；補回的字會計入產物。
檢查:
  R  字數比率 95–105%
  P  段落 CJK 字數 >120 的段落（寧短勿長，列出）
  H  CJK 語境半形標點
  I  原插入圖片都還在；新增圖片必須來自該場 photos 清單
  D  逐字對齊：列出長度 >= N 的刪除片段（漏句嫌疑）與替換片段
"""
import json, re, sys, difflib, os

UNC = "[聽不清]"
CJK = r"一-鿿"
IMG = re.compile(r"^!\[[^\]]*\]\(([^)]+)\)\s*$")


def srt_text(path):
    out = []
    for block in open(path, encoding="utf-8").read().strip().split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) >= 3:
            out.append(" ".join(lines[2:]))
    return "".join(out)


def norm(s):
    return re.sub(r"\s", "", s.replace(UNC, ""))


def body_lines(md):
    paras, imgs, heads = [], [], []
    for ln in md.split("\n"):
        s = ln.strip()
        if not s:
            continue
        m = IMG.match(s)
        if m:
            imgs.append(os.path.basename(m.group(1)))
        elif s.startswith("#"):
            heads.append(s)
        elif s.startswith(">"):
            continue
        else:
            paras.append(s)
    return paras, imgs, heads


def main():
    d = sys.argv[1]
    write_meta = "--write-meta" in sys.argv
    n_del = 6
    if "--show-deletions" in sys.argv:
        n_del = int(sys.argv[sys.argv.index("--show-deletions") + 1])
    meta = json.load(open(os.path.join(d, "metadata.json"), encoding="utf-8"))
    src_raw = srt_text(os.path.join(d, "transcript.srt"))
    md = open(os.path.join(d, "cleaned.md"), encoding="utf-8").read()
    paras, imgs, heads = body_lines(md)
    src = norm(src_raw)
    out = norm("".join(paras))
    ratio = len(out) / len(src)
    ok = True

    unc_src = src_raw.count(UNC)
    unc_out = md.count(UNC)
    h2 = [h for h in heads if h.startswith("## ")]
    print(f"[R] src_eff={len(src)} out_eff={len(out)} ratio={ratio:.4f} "
          f"{'OK' if 0.95 <= ratio <= 1.05 else 'FAIL'}")
    ok &= 0.95 <= ratio <= 1.05
    print(f"    [聽不清] src={unc_src} out={unc_out}  ##={len(h2)} paras={len(paras)}")

    long_p = [(i, len(re.findall(f"[{CJK}]", p))) for i, p in enumerate(paras)]
    long_p = [x for x in long_p if x[1] > 120]
    print(f"[P] paragraphs >120 CJK: {len(long_p)}" + (f" {long_p[:10]}" if long_p else ""))

    half = []
    for i, p in enumerate(paras + h2):
        for m in re.finditer(rf"(?<=[{CJK}])[,;:?!]|[,;:?!](?=[{CJK}])|(?<=[{CJK}])\.(?![0-9])", p):
            half.append((i, p[max(0, m.start() - 6):m.end() + 6]))
    print(f"[H] halfwidth punct in CJK context: {len(half)}" + (f" {half[:8]}" if half else ""))
    ok &= not half

    orig = set(meta.get("photos_inserted", []))
    allowed = set(meta.get("photos", []))
    missing = orig - set(imgs)
    foreign = set(imgs) - allowed
    dup = {x for x in imgs if imgs.count(x) > 1}
    print(f"[I] images={len(imgs)} missing={sorted(missing)} foreign={sorted(foreign)} dup={sorted(dup)} "
          f"added={sorted(set(imgs) - orig)}")
    ok &= not missing and not foreign and not dup

    sm = difflib.SequenceMatcher(None, src, out, autojunk=False)
    dels, reps = [], []
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "delete" and a1 - a0 >= n_del:
            dels.append(src[a0:a1])
        elif tag == "replace" and (a1 - a0) >= n_del:
            reps.append((src[a0:a1], out[b0:b1]))
    print(f"[D] similarity={sm.ratio():.4f} deletions>={n_del}: {len(dels)}  replaces(src>={n_del}): {len(reps)}")
    for x in dels:
        print(f"    DEL «{x}»")
    for a, b in reps:
        print(f"    REP «{a}» -> «{b}»")

    if write_meta:
        meta["optimize_v1"] = {
            "src_effective_chars_excl_unclear": len(src),
            "out_effective_chars_excl_unclear": len(out),
            "ratio_vs_effective": round(ratio, 4),
            "unclear_src": unc_src, "unclear_out": unc_out,
            "h2_count": len(h2), "paragraphs": len(paras),
            "paragraphs_over_120_cjk": len(long_p),
            "images": imgs,
            "images_added": sorted(set(imgs) - orig),
            "diff_similarity": round(sm.ratio(), 4),
            "actor": "claude-code",
            "date": "2026-12-11",
        }
        json.dump(meta, open(os.path.join(d, "metadata.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("metadata.json updated (optimize_v1)")
    print("RESULT", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
