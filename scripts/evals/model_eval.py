#!/usr/bin/env python3
"""model_eval.py — agy 模型 × effort 實測(英文場 Phase B 翻譯任務)。

確定性指標(腳本算,原則 6):E3 標籤 1:1、漏譯塊數(CJK/詞 < 0.9)、CJK/詞比、
半形標點殘留、延遲。品質判斷(忠實度/專名/通順)由對話 agent 讀 outputs/ 盲評,
結論與建議值寫入 docs/model_evals.md,最終值落 config/models.json。

用法:
  python3 scripts/evals/model_eval.py <cleaned.raw.md> --out <dir> \
      [--n 15] [--models gemini-4-hydrogen-low,...] [--workers 1] [--context ctx.txt]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lang" / "en"))
import agy_zhtw as Z  # noqa: E402

DEFAULT_MODELS = [
    "gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high",
    "gemini-4-neon-low", "gemini-4-neon-medium", "gemini-4-neon-high",
    "gemini-4-carbon-medium",
]
HALFWIDTH = re.compile(r"(?<=[一-鿿])[,.?!:;]|[,.?!:;](?=[一-鿿])")


def run_one(agy, model, prompt, ids, batch, out_dir):
    t0 = time.time()
    try:
        r = subprocess.run([agy, "-p", prompt, "--model", model, "--disable-slash-commands"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=1800)
    except (subprocess.TimeoutExpired, OSError) as e:  # 單一模型失敗不得拖垮整批彙整
        row = {"model": model, "rc": None, "latency_s": round(time.time() - t0, 1),
               "aligned": False, "error": type(e).__name__}
        print(json.dumps(row, ensure_ascii=False), flush=True)
        return row
    dt = time.time() - t0
    (out_dir / f"{model}.txt").write_text(r.stdout or r.stderr, encoding="utf-8")
    got = Z.parse(r.stdout or "", ids)
    row = {"model": model, "rc": r.returncode, "latency_s": round(dt, 1), "aligned": bool(got)}
    if got:
        text = "\n".join(t for _, t in got.values())
        words = sum(len(p.split()) for _, p in batch)
        row.update(short_blocks=len(Z.short_blocks(batch, got, 0.9)),
                   cjk_per_word=round(Z.cjk_len(text) / max(1, words), 2),
                   halfwidth_punct=len(HALFWIDTH.findall(text)),
                   headings=sum(1 for h, _ in got.values() if h),
                   out_paras=sum(t.count("\n\n") + 1 for _, t in got.values()))
    print(json.dumps(row, ensure_ascii=False), flush=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("in_md")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS))
    ap.add_argument("--workers", type=int, default=1,
                    help="並行數;>1 會共用 OAuth 配額互相排隊,latency 只能看相對排序")
    ap.add_argument("--context")
    a = ap.parse_args()

    agy = Z.find_agy() or sys.exit("agy not found")
    paras = [p for p in Z.split_paras(Path(a.in_md).read_text(encoding="utf-8")) if len(p.split()) >= 20][: a.n]
    batch = list(enumerate(paras, 1))
    ctx = Path(a.context).read_text(encoding="utf-8").strip() if a.context else ""
    prompt = Z.PROMPT.format(n=len(batch), glossary=f"7. 本次背景/專名(以此為準):{ctx}\n" if ctx else "",
                             body="\n\n".join(f"[P{i:03d}] {p}" for i, p in batch), fw=Z.FULLWIDTH)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "source.txt").write_text("\n\n".join(f"[P{i:03d}] {p}" for i, p in batch), encoding="utf-8")
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    with ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(lambda m: run_one(agy, m, prompt, [i for i, _ in batch], batch, out), models))
    (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
