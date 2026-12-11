# Muse 現場場次交接 Spec(2026-12-11 WebConf Day1 檢討 → Day2 起適用)

> 對象：Muse(大頭)與任何在 study 專案**外部**先處理錄音、再交給本專案 Claude Code 的代理。
> 規範權威仍是 [`CLAUDE.md`](../CLAUDE.md);本檔只規定「交接前要做到哪、用哪支現成工具、交什麼」。
> **原則：study 已有的工具一律直接呼叫,不要重寫。** 工具清單唯一來源是 [`docs/tools.md`](./tools.md)。

---

## Part A — Day1 執行檢討(有數據的缺點)

| # | 缺點 | 證據(Day1 9 場) | 後果 | Day2 改法 |
|---|---|---|---|---|
| A1 | **轉錄用子代理「聽 10 分鐘 chunk」,不是 Groq Whisper** | `[聽不清]` 共 **1,705 處**;艦長 536、Justin 379。優化後只靠證據補回 32 處、合併 18 處,**仍剩 1,655 處** | 大段落無法閱讀,只能列「建議重聽」;優化端無法救 | 用 `scripts/session.py new`(Groq + 覆蓋率閘門,gotchas #8),見 B2 |
| A2 | **時間軸是 30 秒格點,不是真實 cue 時間** | transcript.srt 每 cue 固定 30 秒 | 插圖位置失準:優化端搬動了 **20+ 張**圖(Justin 5、Kid 5、Yin 5、Steven 3、艦長 4…) | Groq 的 SRT 有真 cue 時間,插圖改走 `para_times.py` → `anchors_by_time.py` |
| A3 | **自寫「45 秒內連拍一律丟」去重規則** | 丟掉 25 張,其中 **17 張是不同的關鍵投影片**,被優化端補回(艦長 6、Will 6、Justin 2、Bo/Gipi/Yin 各 1) | 關鍵頁(Coverity+Trivy、TOCTOU、DEVNOTE.md…)缺圖 | 去重交給 `dedupe_images.py`(看內容 dHash + 時間閘),不靠拍攝間隔 |
| A4 | **context 只列議程詞,沒讀投影片** | 錯誤專名全部是投影片上看得到的字:AuthScale→**AuthGate**、自動科技→**智導科技**、(缺)→**Cubo AI**、Death Node→**DevNote**、火與體→**合、停**、CI→**Coverity**、concept→**consent**、proposal→**performance** report | ASR 誤聽直接進稿,要人工逐張對照照片 | 轉錄前先看該場照片,把投影片上的專名寫進 context(≤ 896 bytes,見 B1) |
| A5 | **沒做圖片理解** | 108 張 alt 全是「<講者> 現場簡報」 | S6.11 圖文相關性無法檢查;alt 要人工改 | `describe_images.py`(agy,§ S4.5.11),或交付時附每張一行的投影片標題 |
| A6 | **重造輪子** | 自寫 `assemble.py` / `cleaned.py` / `photos.json` | 產物缺 metadata 戳記(`qaqc.phase_c/phase_d`),prepublish_gate 擋下;格式要人工對齊 | 全程用 `session.py` + 下表工具,產物自然符合 gate |
| A7 | **公司/頭銜來源不明** | context 寫「聯發科技」但講者台上沒說、投影片也沒有 | 出版前要人工刪 | hook/context 中的任職單位只能來自**台上原話或投影片**;其餘不寫 |
| A8 | **全景照片看不清投影片** | Kid Shih 11 張是全場遠景,投影片字幾乎不可讀 | 無法當專名證據 | 拍投影片請放大到投影幕佔畫面 ≥ 60%(人也入鏡無妨) |
| A9 | **沒交 book.json** | 要另抓議程建 | 多一輪工作 | 交付時一併給 `build/<slug>/book.json`(見 B6) |

> 本次優化成本參考:9 場優化子代理合計約 **122 萬 tokens**(每場 8–18 萬),其中大半花在「看照片補專名、搬圖、改 alt」—— 這些正是 A2–A5 該在上游做掉的。

---

## Part B — Day2 執行 Spec(一場一場循序,原則 9)

### B0. 開工前
1. 讀 `CLAUDE.md`(原則 1–9、核心鐵律)、`docs/tools.md`、本檔。
2. 確認 `.env` 有 `GROQ_API_KEY`(實際值,不是空行)、`ffmpeg`/`ffprobe` 在 PATH、`pip` 有 `Pillow`。
3. 照片放 `webconf/`(或 `webconf-day2/`),**不要改檔名**(EXIF 時間是插圖依據)。

### B1. 每場 context(轉錄前,一場一份)
- 內容 = 講者名(含暱稱/英文名)+ 講題 + **該場投影片上看得到的專名**(產品、框架、人名、書名)。
- **上限 896 UTF-8 bytes**(≈ 298 中文字;gotchas #1)。超過就刪通用詞,留專名。
- 吵雜場地若出現 prompt 回吐亂碼,改無 prompt 重轉(gotchas #7 / memory「Groq prompt-echo」)。

### B2. 轉錄 + Phase A(工具,零 LLM)
```bash
# 音檔先用「講者短名」做 symlink,slug 才會可讀:2026-12-12_webconf-<speaker>
ln -s "/path/20261212 090753.m4a" /tmp/webconf-<speaker>.m4a
python3 scripts/session.py new /tmp/webconf-<speaker>.m4a \
    --context sessions_ctx/<speaker>.txt --stop-at phase-a --engine none
```
- 產物:`sessions/2026-12-12_webconf-<speaker>/{transcript.srt, cleaned.srt, metadata.json, context.txt, source.m4a}`。
- `transcript.srt` **不可再改**(原則 1)。Groq 漏句由覆蓋率閘門自動補,不要手動拼。

### B3. Phase B–D(判斷;Muse 能做就做,做不了就留 marker 交接)
```bash
python3 scripts/session.py new /tmp/webconf-<speaker>.m4a --context … --stop-at phase-d --engine claude
# ↑ 只寫 .phase_b/.phase_c/.phase_d_pending.json,不打任何 API(原則 5)
```
- 依 marker 契約**循序**清:phase-b(§ R1–R2:零省略、60–120 字分段、`##` 標題)→ phase-c(先跑 `scripts/normalize_punctuation.py --in-place`)→ phase-d(§ R8 hook,開頭 `>` 引言註明講者/講題/錄音缺段)。
- `[聽不清]` 只能用證據補(照片 / context 專名 / 上下文唯一解),補的地方寫進 `sessions/<slug>/optimize_log.md`。
- 每清一個 marker 就驗:
```bash
python3 scripts/check_cleaned_vs_srt.py sessions/<slug> --show-deletions 6    # 必須 RESULT PASS
python3 scripts/para_len_check.py sessions/<slug>/cleaned.md
# Phase D 前先存快照,做完再驗「只插入不改寫」:
python3 scripts/phase_d_check.py --snapshot sessions/<slug>/cleaned.md --base sessions/<slug>/.pre_phase_d.md
python3 scripts/phase_d_check.py --base sessions/<slug>/.pre_phase_d.md sessions/<slug>/cleaned.md
```
- 做不完 → **保留 marker 原樣**交接,不要用自寫腳本「先湊一版」。

### B4. 照片 → 插圖(工具,判斷只在圖片理解)
文字定稿(phase-d 清完)**之後**才跑(para_times 依定稿行號對時間):
```bash
python3 scripts/photos_to_frames.py --session sessions/<slug> --photos webconf-day2/   # EXIF − 錄音開始 → images/ + frames.json
python3 scripts/describe_images.py  --session sessions/<slug>                          # agy;配額用盡走 § S4.5.11 後備
python3 scripts/dedupe_images.py    --session sessions/<slug> --report                 # 看報告再 --apply
python3 scripts/para_times.py       --session sessions/<slug>
python3 scripts/anchors_by_time.py  --session sessions/<slug> --max-per-section 3
python3 scripts/insert_images.py    --session sessions/<slug> --apply --anchors anchors_time.json
python3 scripts/insert_images.py    --session sessions/<slug> --verify
```
- `photos_to_frames.py` 會從 `source.*` 的語音備忘錄檔名(`YYYYMMDD HHMMSS`)解析錄音開始;解析不到就帶 `--start "2026-12-12 09:07:53"`。先 `--dry-run` 看收哪些照片。
- **不要**自訂連拍規則;要剔除的照片(與會者正臉、名牌、聊天畫面)在 book.json `redact.drop` 列。

### B5. 出版前自檢(全部工具,交接前跑完)
```bash
python3 scripts/prepublish_gate.py sessions/<slug>/cleaned.md       # 每場都要 ✓
python3 scripts/classify_session.py sessions/2026-12-12_webconf-*   # 預期全部 State C(一檔一講者)
```

### B6. 交付物(一次交齊,Claude Code 只做驗收與出版)
1. `sessions/2026-12-12_webconf-*/`:B2–B4 產物 + `optimize_log.md`(補字依據、搬圖、待裁示、建議重聽段落 [mm:ss])。
2. `build/webconf-2026-day2/book.json`:照 `build/webconf-2026-day1/book.json` 格式;`speakers[]` 的 `talk` 照 https://webconf.tw/agenda 原字;`full` 不寫未經台上/投影片證實的任職單位。
3. 一份交接摘要(取代 Day1 的 HANDOFF.md 表格):每場一行 —— 講者｜`check_cleaned_vs_srt` 比率｜[聽不清] 補回/剩｜`##` 數｜marker 是否清完｜待裁示。
4. **不要 deploy、不要改 `scripts/publish/`、不要 commit**(出版由碩濤/Claude Code 依原則 7–8 做)。

### B7. 驗收方式(Claude Code 端一行)
```bash
for d in sessions/2026-12-12_webconf-*; do python3 scripts/check_cleaned_vs_srt.py $d && python3 scripts/prepublish_gate.py $d/cleaned.md; done
python3 scripts/step45_converge.py --book build/webconf-2026-day2/book.json        # dry-run 收斂,不 deploy
```
全綠才進 Step 5;任何一場紅燈退回該場。
