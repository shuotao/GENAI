# 實戰踩過的坑(docs/gotchas.md)

> 自 `CLAUDE.md` 移出(2026-10-12 重構)。CLAUDE.md 是專案憲法,
> 只留原則與索引;本檔是它指向的參考資料。

---

## Common Gotchas(實戰踩過的坑)

這幾個是本專案實際開發時踩過的坑,寫下來避免重蹈:

1. **Groq Whisper prompt 有 896 上限 —— 現在以 UTF-8 bytes 計(2026-11-08 再更正)**
   - **2026-11-08 實測**(同一把 key、3 秒音檔):`'a'*900` → 報 900;`'中'*300` → 報 **900**;`'中'*900` → 報 2700;一段 473 字元的中英混合 prompt → 報 **989** = 它的 UTF-8 byte 數。中文約 **298 字**即滿。
   - **歷史**:2026-04 首次寫「896 bytes」;2026-05 實測訊息為「931 characters」而改成按**字元**裁;到 2026-11 Groq 口徑已變回 bytes(訊息仍寫 "characters"),按字元裁的 473 字 prompt 直接 400、整場轉錄中止。
   - **2026-12-02 再確認**(REVIT Day1):一段 **363 字元 / 901 bytes** 的 prompt 被 400 拒收,訊息照樣寫 "characters" → **以 bytes 為準,別信訊息字面**。
   - **解法(已內建)**:**永遠按 UTF-8 bytes 裁**,在字元邊界截斷 —— bytes ≥ 字元,所以不論 Groq 用哪種口徑都不會 400。CLI `groq_transcribe.py:truncate_prompt(max_bytes=896)`、Web `studio.js:truncateUtf8/buildGroqPrompt` 同口徑,由 `scripts/tests/test_groq_coverage.py` 守門(含 JS 對照)。人工檢查用 `wc -c`,不是 `wc -m`。

2. **macOS APFS 是 case-insensitive filesystem**
   - `Gemini.md` 與 `GEMINI.md` 視為同一 inode
   - 要改檔名大小寫時:`mv Gemini.md _tmp.md && mv _tmp.md GEMINI.md` 兩步走,避免誤操作
   - 2026-04-24 把 Gemini.md 重整為 GEMINI.md 時踩到

3. **`dict-loader.js` 需要 HTTP 協議才能 fetch `/dict/*.json`**
   - `file://` 下瀏覽器安全政策擋 fetch,會 fallback 到 studio.js 硬寫的 3 組通用字典
   - 用 `cd web && python3 -m http.server 8080` 才能看到完整 22 組 parenting 詞典
   - GitHub Pages 部署下路徑會是 `/GENAI/dict/`,`dict-loader.js` 用 `../dict/` 相對路徑正確解析

4. **Gemini LLM 讀 SRT 會動時間軸** — 這是架構原則 2 的起源
   - 產「保留時間軸的校稿 SRT」務必走 `--structured`:Python 拆結構、LLM 只看 text 陣列、Python 重組
   - 不要讓 LLM 直接讀 SRT 產 SRT,必失敗

5. **圖片進視覺 LLM 前,由送圖工具先做 EXIF 轉正**
   - 視覺模型讀原始像素、不套 EXIF orientation;手機側拍照(常見 orientation=3/6)不轉正會導致 layout 描述鏡像錯誤
   - 已內建:`describe_images.py` 以 `ImageOps.exif_transpose` 轉正至 `.img_norm/` 暫存(原檔不動);出版壓圖 `compress_images.py` 同樣轉正
   - 手動轉正一律用 PIL `exif_transpose` + 存檔不寫 EXIF;`sips -r` 會留 orientation tag 造成下游二次旋轉

6. **轉錄語言:預設自動偵測,翻譯是之後的獨立步驟** —— 不要在轉錄階段強制語言/順手翻
   - **症狀**:對英文音檔強制 `language=zh` + 中文 prompt,Whisper 會逐段在「照實聽到的英文」與「被逼輸出中文」之間打架,產出**中英沙拉**:有時純中文(硬翻/誤譯,如紅綠燈 green→「藍色」)、有時純英文、有時**英文後面贈送一段中文自我翻譯**塞進同一個 cue。這是 Whisper 語言錯配下的 *translation/repeat hallucination*,**不是翻譯功能**(Whisper 的真翻譯任務只能翻成英文,翻不出中文)。
   - **鐵律**:Step 1 轉錄**只忠實轉出原文**。預設 `language` 不指定 → Whisper 自動偵測;prompt 中性、不宣稱語言(宣稱會把偵測帶偏)。Web `studio.html` 有「音檔語言」下拉(自動/中文/English),CLI 中文走 `groq_transcribe.py`、英文走 `groq_transcribe_en.py`。
   - **翻譯是另一道工**:EN→zh-TW 走結構保留流程 `scripts/lang/en/srt_zhtw.py`(原則 2),由 agent 親翻、1:1 對齊,**絕不**讓 Groq 在轉錄時順手翻(否則同時破壞「忠實原文/零省略」與「時間軸保護」)。
   - **例外:Web Step 2 的 `cleaned.md` 可選「翻譯成繁體中文」**。因為 `cleaned.md` 本就**刻意丟棄時間軸**(Step 2 產物定位),翻譯合併進 Phase B(Gemini 一次「忠實翻譯+校稿」)**不違反原則 2**(沒有時間軸要保護);零省略改用 **1:1 段落對齊**驗證(E3),不用跨語言失效的字數比。**要保留時間軸的翻譯**仍須走 `srt_zhtw.py` 結構保留路徑,不可用此捷徑。
   - **歷史假設更正**:本專案早期假設「音檔永遠是繁體中文」(`language` 寫死 zh),處理非中文音檔即壞。此假設已移除,改為自動偵測 + 可手動覆寫。
   - **CLI 英文場閉環(2026-10-22 引入,human-out-of-loop)**:上一條的「已移除」當時只在 Web 生效,CLI 主線 `groq_transcribe.py` 仍寫死 `language=zh`(2026-10-22 一場英文 Teams 面試被逼成中英沙拉 + 「林鄭月娥/本集完」幻覺才發現)。現已修正並串成閉環,`session.py new <audio>` **不需任何參數**:
     1. `groq_transcribe.py` 預設 `auto`:第 1 段不帶 `language` 讓 Whisper 偵測(主轉錄是否送 prompt 依 `GROQ_PROMPT_MODE`,預設不送,見 #8;送也只送 context、不宣稱語言);偵測為中文才以 `language=zh` 重轉第 1 段,其後各段沿用(中文主線品質不退化)。快取依語言分檔,續跑兩版都能重用。`session.py --lang {auto,zh,en}` 可覆寫。
     2. 英文 → Phase A 走 `scripts/lang/srt_clean_md.py --lang en` → `cleaned.raw.md`(原文、去時間軸)。
     3. Phase B = `scripts/lang/en/agy_zhtw.py`:**agy headless(`agy -p`,OAuth 通道)+ `config/models.json` `agy.translate_en_zhtw`** 忠實翻譯 + 校稿成 zh-TW `cleaned.md`(即上一條「cleaned.md 翻譯例外」的 CLI 實作)。確定性外殼守門:`[Pnnn]` 區塊 1:1(E3)、每塊「CJK 字 / 英文詞 ≥ 0.9」防漏譯,不過即整批重譯(最多 3 次)後 exit 2;區塊內可依 § R2.1 再分段、段間可插 `##` 標題。失敗才寫 `.phase_b_pending.json` 交對話 agent。
     4. 之後 Phase C/D 照常(原則 9)。中文場 Phase A 後的 `s2t_normalize.py` 只跑在中文路徑。

7. **吵雜場地的 context prompt 會被 Whisper 吐回成幻覺 —— 轉完先量化,中招就整場無 prompt 重轉**
   - **症狀**:靜音/掌聲/換場等非語音段,Whisper 照著我們給的 prompt 生成,產出「內容包含 X、Y、Z…」(中文)或「Key terms …」(英文)的整條亂碼 cue。它**不只是加噪,是蓋掉真實話語**。
   - **量化**:轉完立刻 `grep -c '內容包含\|字幕由' <srt>`(英文用 `Key terms`)。>0 就整場重來 —— 2026-08-08 COSCUP 11 場中 6 場中招,最高一場 20.8% 的 cue 是純幻覺。
   - **⚠️ 前綴 grep 會漏抓(2026-08-29 MCP8 補充)**:echo **不一定帶「內容包含」前綴**,常見是把 context 的**尾巴逐字吐回**(實例:context 結尾「…Schedule、Python、API、搜尋、篩選、組合材料」原封出現在 cue 裡)。前綴 grep 回 0 不代表乾淨。**補一道 context 詞命中率掃描**:把 `context.txt` 切成詞、對 `cleaned.md` 逐行數命中,**單行命中 ≥4 個 context 詞**即高度可疑,逐條人工判讀。MCP8 四場前綴 grep 只抓到 1 場,補掃後發現**四場全中招**;無 prompt 重轉後 CJK 回升 +17~38%(被幻覺蓋掉的真實內容回來了)。
   - **解方(已內建)**:`GROQ_NO_PROMPT=1`(完全不送 prompt,連 base 句也不送)+ `GROQ_CHUNK_SECONDS=300`(短切段抑制迴圈),`groq_transcribe.py` 與 `groq_transcribe_en.py` 皆支援。實測 echo 歸零、**CJK 字數反增 10–18%**(被蓋掉的內容回來了)。
   - **重轉要整場重建**:`session.py` 拒絕既有目錄,且 `cleaned.md` 與 marker 的字數區間要一致重生 → 先把舊 SRT 複製出去當 Phase B 專名交叉參考,再 `rm -rf` 該 session 重跑。
   - **代價與補償**:無 prompt 會失去專名先驗(如 Open Data→「Open Beta」),改由 Phase B 依 `context.txt` + 官方議程校正(核心鐵律 F1)。**字數門要記得放行**:ASR base 被幻覺灌水時 95–105% 的分母無效,真門是 `build_book_master` 的 self_assert(≥99.5%)與 `publish_qaqc` 字數漂移(<10%)。
   - **副作用:簡體漂移(2026-08-29 引入)**。拿掉 prompt 等於同時拿掉 Whisper 的「繁體中文」語言先驗,輸出會片段性漂移成簡體(MCP8 場 03:11,272 CJK 中 1,059 字為簡體)。這是**確定性字元對映,不該勞動 LLM 逐字改**(原則 6)→ 重轉後、進 Phase B 前跑 `python3 scripts/s2t_normalize.py sessions/<slug>/cleaned.md sessions/<slug>/cleaned.srt --in-place`(OpenCC `s2tw`,只換字形不換詞彙;`transcript.srt` 不可變,工具會自行拒絕)。

8. **帶 prompt 的 Whisper 會「靜默漏句」—— 不是幻覺,是整段語音不見(2026-11-08)**
   - **症狀**:安靜的會議廳、講者清楚,SRT 卻出現一段段 **20 秒級空白**,沒有任何錯誤或亂碼,字數只是「偏少」。與 #7 相反:#7 是 prompt 被吐回來**灌水**,這裡是 prompt 讓 Whisper **跳過**語音。比 #7 更難發現,因為內容讀起來是通順的。
   - **實證**(2026 AI FORUM 許鈞湞場,16.5 分鐘,同一音檔四種設定):有 prompt 600s → 2,279 中文字、9 段空白共 192s;有 prompt 300s → **1,459 字**、17 段共 383s;無 prompt 600s → 3,515 字;無 prompt 300s → 3,545 字(兩者都只剩開場 16s 靜音)。**原因是 prompt,不是切段長度**;付費方案與額度無關。漏掉的是實質內容(例:「1MW 造價大概五億新台幣、兩年後 5.5 到 6 億」整段不在)。
   - **再驗證**:只送一句 base prompt(「這是一段…繁體中文錄音。」、不帶 context)仍是 2,657 字、4 段 ~20s 空白 → **任何 prompt 都會觸發**。
   - **解方(已內建,2026-11-08 起為預設)**:`groq_transcribe.py` **主轉錄不送 prompt**(`GROQ_PROMPT_MODE=plain`)。每段量覆蓋率(相鄰句 ≤6s 視為連續;段內空白 ≥12s、空白總長 >10%、時長未知、無文字、時間戳不合法、單句 ≥30s 且 <0.5 字/秒 → 可疑),可疑段**帶 prompt 再轉一次當診斷對照**:對照版多出來的時間區間寫進 `transcribe_report.json` 的 `review_ranges`(附原文),**不自動換版** —— 靜音處的 prompt 版內容可能正是 #7 的 prompt-echo 幻覺,交 Phase B agent 對照音訊判斷(Phase B marker 會帶指引)。`session.py` 在 Phase A 後自動跑 `s2t_normalize.py` 處理簡體漂移,並把摘要併入 `metadata.json.transcription`。
   - **簡體漂移的自動修正有不變式**:`s2t_normalize.py` 只改「本身不是任何正體字」的字(由 OpenCC 套件字典導出的 3,804 字 `SIMPLIFIED_ONLY`),且只在含這類字的行內動;兩可字(据/干/后/里…,本身也是正體字)**永不自動改**,交 Phase B(§ R2.1)。早期版本整檔套 s2tw 會把正體「干預」改成「幹預」;用鄰字推斷兩可字會把「头发干」改成「頭髮幹」—— 兩者都被審查擋下。代價:「数据」只會修成「數据」,剩下的「据」由 Phase B 補。
   - **時間戳**:輸出前以整數毫秒修補(不合法/倒退/超出段長/<1ms),文字一律保留,每筆修補的原值與寫出值記在報告 `timestamp_adjustments`(句尾超出段長 ≤1s 屬 Whisper 常態,只記不報)。
   - **設計取捨**(terra 六輪審查 → sol 規格 → Fable 顧問,2026-11-08;第六輪 PASS):不做「兩版區間合併」(句界不對齊會產生半句重複,補進來的又常是幻覺);不擴大到 <6s 的漏句(與換氣停頓不可分)。閘門**只能找疑點,不能證明零省略**。
   - **其他模式**:`GROQ_PROMPT_MODE=prompted`(舊行為,主轉錄帶 prompt;以區間差集「多覆蓋 ≥5s 且少覆蓋 ≤1s」才換成無 prompt 版)、`off`(= 舊 `GROQ_NO_PROMPT=1`,只轉一次);`GROQ_COVERAGE_FALLBACK=0` 關閉對照轉錄(可疑段標 `second_read_disabled`)。快取綁音訊 hash + 請求設定 + 閘門版本,對照轉錄失敗時保留快取,重跑只補那一次呼叫。Web `studio.js:transcribeWithCoverage` 同門檻同語義,`transcribe_report.json` 進 Session ZIP。守門:`scripts/tests/test_groq_coverage.py`(含 node 對照)。
   - **人工自查**:SRT 相鄰 cue 間隔 >6s 的段數、以及「中文字/分鐘」(正常演講約 200 字/分以上;這場有 prompt 只有 138)。

9. **Windows:`python3` 是 WindowsApps 空殼(exit 9009)**
   - `session.py` 以 `subprocess.run(["python3", …])` 呼叫子腳本,在 Windows 上會撞到 Microsoft Store 的 `python3.exe` 空殼 → exit 9009,轉錄第一步就掛。
   - 解法:`session.py` 子程序一律用 `sys.executable`(常數 `PY`)。新增腳本呼叫子腳本時照此辦理,不要寫死 `"python3"`。agy 二進位同理用 `shutil.which("agy") or shutil.which("antigravity")` 找。
   - 本機 Python:`D:\green-tools\python`(embed 版、**資料夾不帶版號**,升級直接覆蓋同路徑;`import site` 已開,套件裝在使用者層 `pip install --user`),放在**使用者層** PATH 最前面,並附 `python3.exe` 複本。

10. **Teams/Stream 錄影已有文字記錄 → `--transcript` 匯入,跳過 Groq(2026-12-07)**
   - Stream 播放頁「文字記錄 → 下載 → 下載為 .vtt」可直接取得帶時間軸的逐字稿;`session.py new <mp4> --transcript <x.vtt>`
     以 `vtt_to_srt()` 確定性轉成 `transcript.srt`(去 `<v 講者>` 標籤、`.`→`,`),metadata 記 `transcription.engine=imported`。
   - **自動字幕錯字比 Groq 多、可能整份是簡體**(REVIT MEP Day2-下 一份 5,901 字簡體)→ Phase A 的 `s2t_normalize` 照跑;
     Phase B 要把同課程既有 session 的 `corrections.json` 當術語表交給 agent,加重專名校正。
   - Teams VTT 的 cue 時間可能**不單調**(同句被切成重疊 cue);`transcript.srt` 原樣保留(原則 1),下游 `para_times` 以 cleaned.srt 對時。
   - Chrome 若設「下載前詢問儲存位置」,檔案會停在 `Downloads/*.tmp` 等對話框;位元數與 SharePoint `Length` 相符即已完整,可直接複製改名使用。
   - 疑點交叉:只把 `corrections.json` 的待確認處剪 ±12 秒送 Groq(**不送 prompt**;短片段帶 context prompt 幾乎必吐回 prompt 幻覺),不要整場重轉。

11. **書本追加場次(sources 變動)的兩個去識別化陷阱(2026-12-07,revit-mep-course 由 2 場擴為 4 場)**
   - **圖檔前綴會位移**:`build_book_master` 依 `sources` 序加 `s1-`/`s2-`…,在前面插一場 = 舊 `s1-` 變 `s2-`。`redact.drop` 必須同步改前綴,
     且 `build/<slug>/_imgsrc/` 與 `public/<slug>/` 的**舊圖不會自動清** → 先 `rm -rf _imgsrc` 再 build,部署前清 `public/<slug>/*.png`,否則舊前綴圖(可能是錯場次)會被一起部署。
   - **`step45_converge.py` 會重跑 build_book_master 但不跑 redact** → dry-run 後 `publish.md`/`_imgsrc` 回到**未去識別**狀態(drop 的名單/聊天圖回來、未裁切)。
     **dry-run 之後、部署之前一定要再跑一次 `redact_book_images.py`**,並確認 `_imgsrc` 檔數 == `publish.md` 圖片引用數、尺寸皆為 crop 後尺寸。
   - 同次也發現線上 release 曾被別台機器更新(cs329z/admin/data.js),本地 public/ 已落後 742 檔 —— 原則 8「deploy 前從線上 release 重建 public/」不是形式,這次若直接 deploy 會把別人的更新倒退。

12. **講師自己的螢幕錄影也有個資:Autodesk 起始頁與標題列(2026-12-08,p3d-course)**
   - 沒有 Teams 側欄不代表乾淨:Plant 3D/AutoCAD 起始頁的 Welcome/「連接」面板印出**登入 email**,標題列印出 **Autodesk 帳號名**;Outlook 收件匣、瀏覽器首頁也會被場景偵測抓進來。
   - 找法:`image_notes.json` 的 OCR(`text_in_image`)grep `@`/`Welcome`/帳號名,只看**已插入**的圖;標題列要另外裁上緣拼成一張人工看(OCR 會漏)。
   - 處理:`book.json` `redact.mask`(`files` + `box` + `color`,冪等;座標以該圖原尺寸)局部塗色塊,離題整張用 `drop`。同 Gotcha #11:converge 之後要再跑一次 redact。
   - `firebase` 的 file hash 是 gzip 後 sha256,本機用 Python zlib 算不出同值(gzip 標頭差異)→ 比對 public/ 與線上 release 改用「路徑集合相同 + 抽樣下載逐位元比對」。Windows checkout 的 `admin/*` 是 CRLF,與線上 LF 不同但內容一致,deploy 後會顯示為 changed。

---
