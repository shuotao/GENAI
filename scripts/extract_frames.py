#!/usr/bin/env python3
"""extract_frames.py — 影片場景變化抽幀(確定性,零 LLM;原則 6)。

錄影(Teams/Zoom 螢幕分享、軟體 demo)有時間軸,插圖應「依時間」而非文字相似度。
本工具只負責把「畫面明顯改變」的時間點抽成 PNG,並寫入 image_notes.json,
後續 describe_images.py / dedupe_images.py 照常可用,插入位置由
para_times.py + anchors_by_time.py 依時間決定。

流程:
1. **單趟場景偵測**:`fps=N,scale=W:-2,select='gt(scene,T)',metadata=print`
   (先降 fps + 降解析度再算 scene,長片也只 decode 一次、比對成本低)。
   解析 stderr 的 `pts_time` + `lavfi.scene_score`。
2. **挑選**:依 scene_score 由高到低貪婪收,任兩張間距 ≥ --min-gap 秒,
   上限 --max-frames 張(保高分、守間距),最後依時間排序。
3. **抓幀**:每個 t 取 t + --settle 秒(避開轉場中間態),`ffmpeg -ss <t> -i … -frames:v 1`,
   長邊縮到 --max-edge,存 `sessions/<slug>/images/frame_HHhMMmSSs.png`。
4. **落盤**:
   - `frames.json`:[{file, t_sec, scene_score}]
   - `image_notes.json` 合併:新幀寫入 status=pending(describe_images.py 會接手描述)、
     `t_sec` / `scene_score` / `deck_page`(=幀序,供 dedupe 的連拍間距判斷)/
     `source="video_frame"` / caption 預設「畫面 HH:MM:SS」(描述後被覆寫)。
     既有非幀條目原樣保留;既有幀條目只更新時間欄位、不動描述。
     重跑時,不再被選中且仍 pending 的舊幀 → 條目與 PNG 一併移除。

不動任何 SRT / cleaned.md(原則 1)。

用法:
    python scripts/extract_frames.py --video <mp4> --session sessions/<slug> \
        [--scene 0.15] [--min-gap 8] [--settle 1.5] [--max-edge 1568] [--max-frames 120] \
        [--scan-fps 2] [--scan-width 480] [--dry-run]
"""
from __future__ import annotations
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PTS_RE = re.compile(r"pts_time:([0-9.]+)")
SCORE_RE = re.compile(r"lavfi\.scene_score=([0-9.]+)")


def probe(video: Path) -> tuple[float, int, int]:
    """回 (duration_sec, width, height)。"""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:format=duration", "-of", "json", str(video)],
        capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    st = d["streams"][0]
    return float(d["format"]["duration"]), int(st["width"]), int(st["height"])


def scene_candidates(video: Path, threshold: float, scan_fps: float, scan_width: int
                     ) -> list[tuple[float, float]]:
    """單趟 ffmpeg 場景偵測 → [(t_sec, scene_score)]。"""
    vf = (f"fps={scan_fps},scale={scan_width}:-2,"
          f"select='gt(scene\\,{threshold})',metadata=print")
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-threads", "0", "-i", str(video),
           "-an", "-sn", "-dn", "-vf", vf, "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg 場景偵測失敗:{proc.stderr[-800:]}")
    out: list[tuple[float, float]] = []
    pending_t: float | None = None
    for ln in proc.stderr.splitlines():
        m = PTS_RE.search(ln)
        if m:
            pending_t = float(m.group(1))
            continue
        m = SCORE_RE.search(ln)
        if m and pending_t is not None:
            out.append((pending_t, float(m.group(1))))
            pending_t = None
    return out


def pick(cands: list[tuple[float, float]], min_gap: float, max_frames: int
         ) -> list[tuple[float, float]]:
    """高分優先貪婪:守最小間距 + 張數上限;回時間排序。"""
    kept: list[tuple[float, float]] = []
    for t, s in sorted(cands, key=lambda x: (-x[1], x[0])):
        if len(kept) >= max_frames:
            break
        if all(abs(t - kt) >= min_gap for kt, _ in kept):
            kept.append((t, s))
    return sorted(kept)


def fmt_name(t: float) -> str:
    s = int(t)
    return f"frame_{s // 3600:02d}h{s % 3600 // 60:02d}m{s % 60:02d}s.png"


def fmt_hms(t: float) -> str:
    s = int(t)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def grab(video: Path, t: float, out: Path, scale: str) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}",
           "-i", str(video), "-frames:v", "1"]
    if scale:
        cmd += ["-vf", scale]
    cmd.append(str(out))
    subprocess.run(cmd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="影片場景變化抽幀(確定性)")
    ap.add_argument("--video", required=True)
    ap.add_argument("--session", required=True)
    ap.add_argument("--scene", type=float, default=0.15,
                    help="scene 門檻(0-1,越高越少;螢幕分享換投影片實測約 0.15-0.25,0.3 會漏大半)")
    ap.add_argument("--min-gap", type=float, default=8.0, help="兩幀最小間距(秒)")
    ap.add_argument("--settle", type=float, default=1.5, help="變化後延遲取幀(秒),避開轉場")
    ap.add_argument("--max-edge", type=int, default=1568, help="輸出長邊上限(px)")
    ap.add_argument("--max-frames", type=int, default=120, help="最多幾張(保高分)")
    ap.add_argument("--scan-fps", type=float, default=2.0, help="場景偵測前降採樣 fps")
    ap.add_argument("--scan-width", type=int, default=480, help="場景偵測前降解析度寬")
    ap.add_argument("--dry-run", action="store_true", help="只列候選與挑選結果,不抓幀不寫檔")
    a = ap.parse_args()

    video = Path(a.video).resolve()
    sdir = Path(a.session).resolve()
    if not video.exists():
        print(f"[frames] 找不到影片 {video}", file=sys.stderr)
        return 2
    dur, w, h = probe(video)
    print(f"[frames] {video.name}:{dur/60:.1f} 分鐘 {w}x{h}")

    t0 = time.time()
    cands = scene_candidates(video, a.scene, a.scan_fps, a.scan_width)
    t_scan = time.time() - t0
    kept = pick(cands, a.min_gap, a.max_frames)
    print(f"[frames] 場景偵測 {t_scan:.0f}s:候選 {len(cands)} 個(scene>{a.scene})"
          f" → 守間距 {a.min_gap}s / 上限 {a.max_frames} → 保留 {len(kept)} 張")
    if a.dry_run:
        for th in (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5):
            if th >= a.scene:
                print(f"  候選 scene>{th}: {sum(1 for _t, s in cands if s > th)}")
        for t, s in kept:
            print(f"  {fmt_hms(t)}  score={s:.3f}")
        return 0

    long_edge = max(w, h)
    scale = ""
    if long_edge > a.max_edge:
        scale = f"scale={a.max_edge}:-2" if w >= h else f"scale=-2:{a.max_edge}"

    img_dir = sdir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    t1 = time.time()
    for i, (t, s) in enumerate(kept, 1):
        grab_t = min(t + a.settle, max(dur - 0.1, 0))
        name = fmt_name(t)
        grab(video, grab_t, img_dir / name, scale)
        frames.append({"file": f"images/{name}", "t_sec": round(t, 3),
                       "grab_sec": round(grab_t, 3), "scene_score": round(s, 4)})
        if i % 20 == 0 or i == len(kept):
            print(f"[frames] 抓幀 {i}/{len(kept)}")
    t_grab = time.time() - t1
    (sdir / "frames.json").write_text(json.dumps(frames, ensure_ascii=False, indent=1),
                                      encoding="utf-8")

    # ── 合併進 image_notes.json(不破壞既有欄位)──
    notes_path = sdir / "image_notes.json"
    notes: list[dict] = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else []
    by_file = {n["file"]: n for n in notes}
    new_files = {f["file"] for f in frames}
    removed = kept_stale = 0
    for f, n in list(by_file.items()):
        if n.get("source") == "video_frame" and f not in new_files:
            if n.get("status") in (None, "pending"):
                del by_file[f]
                p = sdir / f
                if p.exists():
                    p.unlink()
                removed += 1
            else:
                kept_stale += 1
    for seq, fr in enumerate(frames, 1):
        n = by_file.get(fr["file"])
        time_fields = {"t_sec": fr["t_sec"], "grab_sec": fr["grab_sec"],
                       "scene_score": fr["scene_score"], "deck_page": seq,
                       "needs_review": False, "source": "video_frame"}
        if n:
            n.update(time_fields)
        else:
            by_file[fr["file"]] = {"file": fr["file"], **time_fields,
                                   "caption": f"畫面 {fmt_hms(fr['t_sec'])}",
                                   "status": "pending"}
    notes = [by_file[k] for k in sorted(by_file)]
    notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[frames] 抓幀 {t_grab:.0f}s → {img_dir}({len(frames)} 張)")
    print(f"[frames] frames.json + image_notes.json 已寫入"
          f"(移除舊 pending 幀 {removed};保留已描述舊幀 {kept_stale})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
