#!/usr/bin/env python3
"""Step 4.5 出版前圖片去識別(確定性;build_book_master build 之後、出版之前跑)。

線上課程錄影截圖(Teams 等)常帶與會者名單/頭像/會議聊天 —— 私人個資不該上公開頁。
本工具只動 build/<slug>/ 的出版產物(publish.md + _imgsrc/),**不碰 sessions/**。

設定寫在 build/<slug>/book.json 的 "redact"(每次重建可重跑,冪等):
  "redact": {
    "from_size": [1568, 882],        # 只裁「仍是原尺寸」的圖 → 重跑不會二次裁切
    "crop": [0, 55, 1368, 792],      # (left, top, right, bottom):留 Revit 視窗,去右側與會者欄/工作列/講者名牌
    "drop": ["s1-frame_….png", …]    # 整張是會議畫面(名單/聊天)→ 從 publish.md 移除該圖行並刪檔
  }

用法:python3 scripts/redact_book_images.py --book build/<slug>/book.json
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description="出版前圖片去識別(裁切/剔除)")
    ap.add_argument("--book", required=True)
    a = ap.parse_args()
    book = json.loads(Path(a.book).read_text(encoding="utf-8"))
    cfg = book.get("redact") or {}
    wd = ROOT / "build" / book["slug"]
    md_p, img_dir = wd / "publish.md", wd / "_imgsrc"
    md = md_p.read_text(encoding="utf-8")

    drop = set(cfg.get("drop", []))
    lines, removed = [], 0
    for ln in md.splitlines():
        m = re.fullmatch(r"\s*!\[[^\]]*\]\(([^)]+)\)\s*", ln)
        if m and Path(m.group(1)).name in drop:
            removed += 1
            continue
        lines.append(ln)
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"
    missing = drop - {Path(x).name for x in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md)}
    if missing:
        print(f"[redact] ⚠ drop 清單中有 publish.md 未引用的圖:{sorted(missing)}", file=sys.stderr)
    md_p.write_text(out, encoding="utf-8")
    for name in drop:
        (img_dir / name).unlink(missing_ok=True)

    crop, size = cfg.get("crop"), tuple(cfg.get("from_size", ()))
    cropped = 0
    if crop:
        refs = {Path(x).name for x in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", out)}
        for f in sorted(img_dir.iterdir()):
            if f.name not in refs or f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                continue
            with Image.open(f) as im:
                if size and im.size != size:
                    continue
                im.crop(tuple(crop)).save(f)
            cropped += 1
    print(f"[redact] 剔除 {removed} 張圖行(drop={len(drop)});裁切 {cropped} 張 → {img_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
