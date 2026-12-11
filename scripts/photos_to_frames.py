#!/usr/bin/env python3
"""photos_to_frames.py — 手機現場照片 → session 的 images/ + frames.json(確定性,零 LLM;原則 6)。

現場錄音(語音備忘錄)+ 手機拍投影片的場合,照片沒有影片幀的 t_sec;本工具用
EXIF DateTimeOriginal − 錄音開始時間 算出 t_sec,產出與 extract_frames.py 同格式的
frames.json,下游直接接現成鏈:

    describe_images.py → dedupe_images.py → para_times.py → anchors_by_time.py
    → insert_images.py --apply / --verify

(取代 2026-12-11 WebConf Day1 臨時寫的「45 秒內連拍一律丟」規則 —— 那條規則把
 17 張關鍵投影片誤丟,去重要交給 dedupe_images.py 依內容判斷。)

用法:
    python3 scripts/photos_to_frames.py --session sessions/<slug> --photos <照片資料夾> \
        --start "2026-12-12 09:07:53" [--duration 2905] [--tz-offset 8] [--slack 60] [--dry-run]

- --start 省略時,嘗試從 session 的 source.* 檔名解析 iPhone 語音備忘錄格式
  `YYYYMMDD HHMMSS`;都沒有就報錯。
- --duration 省略時用 ffprobe 讀 source.*;讀不到就只取 start 之後 4 小時內的照片。
- 只收拍攝時間落在 [start − slack, start + duration + slack] 的照片;t_sec 夾在 [0, duration]。
- 照片以 EXIF 轉正後另存到 images/(原檔不動;存檔不帶 EXIF,避免下游二次旋轉 — gotchas #5)。
- 可重跑:frames.json 整份重寫,images/ 已存在同名檔則覆寫。
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

EXIF_DTO = 36867  # DateTimeOriginal
EXIF_IFD = 0x8769
IMG_EXT = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


def taken_at(p: Path) -> dt.datetime | None:
    try:
        im = Image.open(p)
        ex = im.getexif()
        v = ex.get_ifd(EXIF_IFD).get(EXIF_DTO) or ex.get(306)
        return dt.datetime.strptime(v, "%Y:%m:%d %H:%M:%S") if v else None
    except Exception:
        return None


def source_file(sdir: Path) -> Path | None:
    for p in sorted(sdir.glob("source.*")):
        return p.resolve()
    return None


def parse_start(sdir: Path) -> dt.datetime | None:
    src = source_file(sdir)
    if not src:
        return None
    m = re.search(r"(\d{8})[ _-]?(\d{6})", src.name)
    return dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S") if m else None


def probe_duration(sdir: Path) -> float | None:
    src = source_file(sdir)
    if not src:
        return None
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(src)],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return float(out)
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", required=True)
    ap.add_argument("--photos", required=True)
    ap.add_argument("--start", help='錄音開始(本地時間) "YYYY-MM-DD HH:MM:SS"')
    ap.add_argument("--duration", type=float)
    ap.add_argument("--slack", type=float, default=60, help="時間窗前後寬限秒數")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    sdir, pdir = Path(a.session), Path(a.photos)
    start = dt.datetime.strptime(a.start, "%Y-%m-%d %H:%M:%S") if a.start else parse_start(sdir)
    if not start:
        print("✗ 無法決定錄音開始時間:請帶 --start", file=sys.stderr)
        return 2
    dur = a.duration or probe_duration(sdir) or 4 * 3600
    lo, hi = -a.slack, dur + a.slack

    picked, no_exif = [], []
    for p in sorted(pdir.iterdir()):
        if p.suffix.lower() not in IMG_EXT:
            continue
        t = taken_at(p)
        if t is None:
            no_exif.append(p.name)
            continue
        off = (t - start).total_seconds()
        if lo <= off <= hi:
            picked.append((p, min(max(off, 0.0), dur), t))

    print(f"[photos] start={start} duration={dur:.0f}s → 收 {len(picked)} 張"
          + (f";無 EXIF {len(no_exif)} 張(未收): {no_exif[:5]}" if no_exif else ""))
    for p, off, t in picked:
        print(f"  {p.name}  {t:%H:%M:%S}  t={off:7.1f}s")
    if a.dry_run:
        return 0

    img_dir = sdir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for p, off, _ in picked:
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        name = p.stem + ".jpg"
        im.save(img_dir / name, quality=92)
        frames.append({"file": f"images/{name}", "t_sec": round(off, 3), "scene_score": 1.0,
                       "source": str(p.name)})
    (sdir / "frames.json").write_text(json.dumps(frames, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[photos] → {img_dir}/ + frames.json({len(frames)} 筆)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
