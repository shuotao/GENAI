# The Physics of Insight

**兩件事共存的專案**:
1. **好學生筆記工具** — 音訊/影片 → 逐字稿 → 合併校稿 → 專有名詞補充 → 立場置入的好學生筆記。CLI pipeline + Web Studio 雙軌。**本 README 下半部是工具的執行用法。**
2. **Physics of Insight 視覺網頁** — 結合 Jack Butcher (Visualize Value) 設計風格與松尾研 LLM 課程學習心得的互動網頁,本專案的「前身作」,保留在 `/web/index.html` 主站。

> 為什麼兩件事在同一個 repo?網頁部分是專案緣起(見 [`docs/origin-story.md`](./docs/origin-story.md) Zeabur 創辦人分享),
> 啟發了這套好學生筆記工具的誕生 — 也就是現在的主戰場。

> ⚠️ **本 README 是「非規範」的上手說明;一切規範以 [`CLAUDE.md`](./CLAUDE.md) 為準。**
> pipeline 階段或核心原則變動時,必須同步更新本檔(見 CLAUDE.md § Project Structure Decisions 的文件同步守則)。

---

## 🚀 快速上手(好學生筆記工具)

### 1. 環境需求
- **Python ≥ 3.10**(scripts 用了 PEP 604 `str | None` 語法)
- **ffmpeg**:`brew install ffmpeg` / `apt install ffmpeg`
- **Python packages**:`pip install requests opencc-python-reimplemented Pillow playwright`(後台工具另需 `google-cloud-firestore`;Windows 用 `--user`)
- **測試**:`PYTHONIOENCODING=utf-8 python -m pytest scripts/tests -q`(單一測試加 `-k <name>`;完整指令見 CLAUDE.md § 開發指令與測試)
- **API Keys**:
  - Groq(轉錄):[console.groq.com/keys](https://console.groq.com/keys)(免費)
  - Gemini(校稿 + 筆記):[aistudio.google.com/apikey](https://aistudio.google.com/apikey)(免費)

### 2. 設定 API Key

CLI 使用者:
```bash
# 在專案根建立 .env
echo "GROQ_API_KEY=你的Groq_key" > .env
echo "GEMINI_API_KEY=你的Gemini_key" >> .env
```

Web Studio 使用者:直接在瀏覽器 UI 輸入框貼上(只存在你的瀏覽器,不會上傳)。

### 3. 跑一個音檔

```bash
# 最常用:產出去時間軸、合併通順的 cleaned.md(大宗使用者終點)
python3 scripts/session.py new <audio_file> --context "背景關鍵字,人名,專名"

# 範例:處理一支育兒諮詢錄音
python3 scripts/session.py new "諮詢錄音.m4a" \
    --context "RIE 教養, 語嫣, 糖果家好好睡, 安全依附關係" \
    --domain parenting
```

產物全部落在 `sessions/<YYYY-MM-DD_slug>/`。

---

## 🎯 Scenario-based 使用(依你想要的產物選指令)

每一步都是合法終點 — **不要預設每次都跑到底**:

| 你想要什麼 | `--stop-at` | 產物 | 適用情境 |
|------------|-------------|------|---------|
| 帶時間軸的 SRT | `transcribe` | `transcript.srt` | 做字幕、影片編輯索引 |
| 時間軸保留但錯字修正過 | `phase-a` | `cleaned.srt` | 專業字幕稿 |
| **去時間軸、合併、通順的對話稿** | `phase-b` ⭐(預設) | `cleaned.md` | **大宗使用者的終點** |
| 標點正規化(全形 + 預告語冒號) | `phase-c` | (精修 cleaned.md) | cleaned.md **出版前強制門**(§ R7) |
| 通順 / hook(內容指涉型承接) | `phase-d` | (精修 cleaned.md) | cleaned.md **出版前強制門**(§ R8) |
| 圖片理解(產圖片內容矩陣) | `images` | `image_notes.json` + `images_readme.md` | 帶 `--images <dir>` 時;agy 逐張讀圖產 JSON |
| 自動插圖(錨點放置) | `image-insert` | (cleaned.md 內嵌 `![]()`) | 帶 `--images <dir>` 時(§ S4.5.11) |
| 加專有名詞百科補充 | `enhance` | `enhanced.md` | 主題陌生的讀者 |
| 以某立場(身份/角色)置入的好學生筆記 | `notes` | `notes_<立場>.md` | 學習者自用 |
| 出版成可分享網頁 | (獨立指令 `publish_goodedunote.sh`,非 `--stop-at`) | `<slug>.html` + 線上網址 | 把筆記做成網頁分享(Step 5) |

> **Phase C / Phase D(原 Step 2.2/2.5)= cleaned.md 出版前的強制門**(CLAUDE.md 原則 9):
> 產出 cleaned.md 後,標點正規化(`scripts/normalize_punctuation.py`,§ R7)與通順/hook(§ R8)必須完成,
> `scripts/prepublish_gate.py`(由 `publish_goodedunote.sh` 開頭呼叫)會擋下未過 Phase C/D 的出版。

### 營運後台(`goodedunote.web.app/admin/`)

出版之外的另一個面:**看文章點擊統計、管電子報通訊錄**。Google 登入 + Firestore
`admins/` 白名單保護,設計沿用主站視覺。權威規範見 **CLAUDE.md 原則 10**;
名冊來源 `~/Desktop/GWS/data/` **全程唯讀**。

```bash
python3 scripts/seed_admin.py                      # 管理員白名單 + 封鎖理由(冪等)
python3 scripts/import_roster.py --dry-run         # 先看要匯入什麼
python3 scripts/import_roster.py --reconcile       # 與 GWS 權威 stats 對帳
python3 scripts/import_roster.py                   # 實際寫入(可 --rollback <batch>)
python3 scripts/sync_ga_stats.py --discover        # 取得 GA4 property ID
python3 scripts/sync_ga_stats.py --days 30         # 拉統計進 Firestore
```

> 與 Phase A/B 同樣操作同一份 cleaned.md;Step 3+ 才換產物。

> **多場次書要先做 Step 4.5 場次狀態收斂**(CLAUDE.md 原則 8 / § S4.5.13):錄音若是「拆檔(每檔一場)」或
> 「一檔多講者」,先跑 `classify_session.py` 判狀態(分類後停等確認)→ `build_book_master.py` 收斂成同一
> canonical master → `step45_converge.py` dry-run 驗 `session==toc==##`,兩型態才會出版成一致的書。

> **Step 5(出版)是獨立的一層**:把任一 md 產物轉成分頁式 HTML,deploy 到 Firebase 的 **`goodedunote`** 專案
> (`https://goodedunote.web.app/<slug>/`,每篇一個子路徑)。
> 工具:`scripts/lang/en/md_to_html.py`(md→HTML)+ `scripts/publish_goodedunote.sh`(同步圖 + `deploy --only hosting`)。
> **它與 GENAI 的 `/web` 站(GitHub Pages)是不同層級,出版筆記時不會、也不該動到 `/web`**(見 CLAUDE.md 原則 7)。

### 典型指令

```bash
# 只要 SRT 字幕
python3 scripts/session.py new audio.m4a --stop-at transcribe

# 要 cleaned.md(不需要好學生筆記)— 最常見
python3 scripts/session.py new audio.m4a --context "專名詞"

# 全套:跑到 Step 4 好學生筆記,以「建築師」立場置入
python3 scripts/session.py new audio.m4a \
    --context "專名詞" --domain parenting \
    --stop-at notes --identity 建築師

# 想自動偵測文中的專業術語做補充
python3 scripts/session.py new audio.m4a --stop-at enhance --enhance

# 英文音檔:不用加參數,語言自動偵測(--lang auto)→ 原文轉錄 → 清理 →
# Phase B 由 agy headless(預設 gemini-4-hydrogen-medium,見 config/models.json)翻成 zh-TW cleaned.md(規則見 CLAUDE.md Gotcha #6)
python3 scripts/session.py new meeting.mp4 --context "講者名, 公司名"

# 也可以在 Claude Code 裡直接用 slash command
/good-student-notes audio.m4a 建築師 --context "..." --domain parenting
```

**Step 5 出版(轉 HTML + 部署到 goodedunote):**

```bash
# 把一篇筆記的 cleaned.md(+ 含 toc.json 的 workdir)轉「多頁」HTML 並上線
# 多頁 = index(封面 hero + 章節卡片)+ 每場一頁,每頁各自 OG 社群預覽圖(該場第一張圖,無圖用封面)
# 圖片自動壓縮 + EXIF 轉正後才上傳(省 Firebase 流量)
scripts/publish_goodedunote.sh <cleaned.md> <workdir> <slug> [圖片來源目錄] [--cover IMG.jpg] [--tagline "…"]
# → https://goodedunote.web.app/<slug>/(只動 goodedunote 的 hosting,不碰 /web)

# 多場/多堂「書」:以 build/<slug>/book.json 為入口(多堂課程 = 一書每堂一頁,可逐堂追加)
python scripts/build_book_master.py build --book build/<slug>/book.json
python scripts/redact_book_images.py --book build/<slug>/book.json   # 螢幕錄影必跑:裁掉與會者姓名/頭像/聊天
scripts/publish_goodedunote.sh build/<slug>/publish.md build/<slug> <slug> build/<slug>/_imgsrc --back-anchor … --back-label …
python scripts/publish_qaqc.py
```

> ⚠️ **deploy 前必讀**:`scripts/publish/goodedunote/public/`(除 `admin/`)被 gitignore,本機可能不完整;
> hosting deploy 會**整站取代** → 先從線上 release 重建 public/ 並比對檔案數再 deploy(CLAUDE.md 原則 8「部署目錄現況」)。
> 螢幕錄影的截圖隱私處理見 CLAUDE.md 原則 8「螢幕錄影隱私」。

**影片錄影 → 圖文 cleaned.md**(線上課程/操作錄影;插圖依時間,不靠文字相似度,詳見 CLAUDE.md 原則 6):
`extract_frames.py` → `describe_images.py` → `dedupe_images.py`(90 秒時間閘)→ `para_times.py` → `anchors_by_time.py` → `insert_images.py --apply/--verify`

---

## 🔁 全流程總覽:自動迴圈與人的角色(2026-07-11 起)

一場演講從音檔到上線,現在長這樣(粗體 = 有自動守門):

```
Step 1  Groq 轉錄            → transcript.srt(不可變)
Step 2  Phase A 清理(工具) → Phase B 校稿(agent,§R2:60~120字/段)
        → Phase C 全形標點(工具) → Phase D hook(agent) → cleaned.md
Step 4.5 圖片:describe 必跑 → images_readme.md(描述伴讀)
        → 【人放圖 或 AI 放圖(supervisor)】→ **三門驗證:分佈/順序/去重**
Step 5  build → **prepublish_gate(全形/塌陷/逆位)** → deploy(人按「發」)
Step 6  **publish_qaqc audit(306 項)**
```

### 迴圈什麼時候自動發生

每一個粗體守門(gate / insert / audit)執行時都會:
1. 寫一筆結構化 log → `sessions/<slug>/pipeline_log.jsonl` + `build/pipeline_runs.jsonl`
2. **任何 check fail → 自動進 `build/improvement_queue.jsonl` 開單**
3. 下次 agent 接手時消化 queue:修復 → 重驗 → 關單(`python3 scripts/pipeline_logger.py --list-open` 隨時看)

也就是說:**你不需要主動檢查品質**——只要有任何一關失敗,單就開著,不修完不會消失;audit 綠 + queue 空 = 品質已被機器背書。

### 人類的角色(收斂後)

| 你做的 | 系統做的 |
|---|---|
| 提供音檔 + **context(務必含每位講者人名/產品專名**,ASR 對專名最不可靠) | 轉錄/清理/校稿/標點/hook,全程零省略 |
| (可選)自己排圖前先讀 `images_readme.md`,看見簡報中你沒注意到的細節 | describe 必跑(Gemini 4 Hydrogen);AI 放圖時 supervisor 反塌陷 + Hydrogen 逐張三立場校位 |
| (可選)手改 cleaned.md:改專名、拆段、刪口語——**你的終稿是權威**,刻意連放/重複圖會被標 human_grouped 放行 | 手改的 diff 會回流成規則(本輪已把你的段落風格 60~120 字寫進 §R2,Peggy 場驗證自動達標 71%) |
| 按「發」(deploy 永遠人工扳機) | gate 擋壞件、audit 事後驗、fail 自動開單 |
| **認真閱讀與學習內容本身** | 資料正確性由迴圈把關 |

### Web Studio 受影響嗎?

不受影響、反而同步受益:`web/studio.js` 用 `rulesSection()` 動態抓 `prompts/qaqc_core_rules.md` 的 §R2/§R7/§R8——**CLI 這輪改的分段規則,Web 下次 reload 自動生效**(SSoT 設計紅利,無需改 Web 程式)。

---

## 🌐 何時用 Web Studio(`web/studio.html`)

Web 與 CLI 做同一件事,但 Web 有獨家優勢:

- **每一步後隨時可匯出 Session ZIP**(解壓縮後結構與 CLI session 目錄同構,可直接塞進 `sessions/`)
- **即時貼 context** — 對話中臨時補充背景資料,不用重跑整個 pipeline
- **步驟 Preview/Edit**,每一步的 md 可直接在瀏覽器裡手動微調後再進下一步
- **圖像版好學生筆記**:兩階段流程已實作(`/note` 生 A4 白底底稿 → `/好學生筆記` 逐頁疊視角手寫註解;見 `prompts/image_notes_skill.md` / `image_notes_design.md`)。**只能在 Web(自帶 key)/ Antigravity / Gemini CLI 驅動**,CLI 走 OAuth login token 無影像通道(原則 5 + Auth 雙軌表)

開啟方式:
```bash
# 本機 HTTP server(需要 HTTP 才能 fetch dict/ 共用詞典)
python3 -m http.server 8080
# 瀏覽器開 http://localhost:8080/web/studio.html
```

GitHub Pages 部署版:`https://shuotao.github.io/GENAI/web/studio.html`

---

## 🔄 CLI ↔ Web 對齊機制

兩條路徑共用:
- **同一份錯字詞典**(`dict/typo_dict*.json`,Web 用 dict-loader.js fetch)
- **同一份 Phase B 規則**(`prompts/qaqc_core_rules.md` SSoT)
- **同構的 session 產物結構**(Web ZIP 解壓 = CLI 目錄)

使用者累積的錯字校正推進 `dict/typo_dict.<domain>.json` 後 **`git push`**,
下次 Web 使用者頁面 reload 會自動拿到最新字典(`dict-loader.js` 用版本戳 cache busting)。

---

## 🗺️ 文件地圖(2026-10-12 重構後)

權威規範在 [`CLAUDE.md`](./CLAUDE.md);它只留原則與索引,細節在 `docs/`:
[`tools.md`](./docs/tools.md)(**63 支工具的唯一清單**,有閘門)、
[`architecture.md`](./docs/architecture.md)、
[`gotchas.md`](./docs/gotchas.md)(實戰踩坑紀錄)、
[`model-routing.md`](./docs/model-routing.md)(多模型/跨 CLI 分工)、
[`admin-backend.md`](./docs/admin-backend.md)(營運後台)。
規則 SSoT 在 [`prompts/qaqc_core_rules.md`](./prompts/qaqc_core_rules.md)(§ R)與
[`prompts/publish_qaqc.md`](./prompts/publish_qaqc.md)(§ S)。

> 改了 `scripts/` 或 `--stop-at`?**提交前跑 `python3 scripts/tests/test_docs_sync.py`**
> —— 工具清單與停點集合跟程式不同步就會紅燈。

---

## 📂 專案架構與目錄說明

本專案採用靜態網頁架構，結構清晰，便於本機閱覽與部署。

### 1. `/web` - 核心網頁內容
這是專案的最主要目錄，包含了所有的呈現邏輯：
- **`index.html`**: 主頁面。採用單頁式捲動設計，包含 13 個核心章節，展示學習哲學與方法論。
- **`style.css`**: 定義了全域的視覺風格，包含黑白極簡風、毛玻璃效果、以及抽屜式互動動畫。
- **`script.js`**: 處理滾動偵測（Intersection Observer）、導覽列狀態切換以及側邊抽屜（Drawer）的動態加載。
- **`tech-01.html` 到 `tech-10.html`**: 詳細技術頁面。當點擊主頁上的「⦿」按鈕時，這些頁面會以 **3/4 寬度抽屜** 的形式從右側推出來。
- **`easter-egg.html`**: 隱藏彩蛋頁面。展示了實際的開發工作流程與「好學生筆記」的生成範例。

### 2. `/assets` - 視覺資產
存放所有圖片與圖示：
- `physics_of_insight/`: 核心觀念的視覺化圖表。
- 包含頭像照片與專用的 UI 圖示（如 `jack_diamond_icon.png`）。

### 3. `/SRT` - 原始工具 & 規格
- **`qaqc_srt.py`**: Phase A 清理 + `--structured` 結構保留型校稿
- **`transcribe.py`**: 獨立互動式轉錄工具
- **`context.example.txt`**: Context 格式範例(不會自動載入)
- **`SRT_QA_QC_檢查清單.md`**: QAQC 檢查清單(歷史文件,現況以 CLAUDE.md 為準)

> 「圖像視角好學生筆記」的完整設計已從本目錄移至 **`prompts/image_notes_design.md`**(P3 設計 SSoT;僅 Web+Antigravity 可驅動)。

### 4. `/scripts` - 共用腳本層(2026-04 新增)
- **`session.py`**: Pipeline 統籌器,一行命令跑完 Groq 轉錄 → Phase A → Phase B → Phase C → Phase D →(選)Step 3 補名詞 →(選)Step 4 筆記;偵測 host engine 決定打 API 或寫 marker 交對話 agent(原則 5)
- **`qaqc_phase_b.py`**: Gemini-powered 校稿(merged / polish〔Phase C 冒號+Phase D hook〕/ enhance / notes / structured 模式)
- **`normalize_punctuation.py`**: Phase C 全形化確定性工具(§ R7.1;中文句一律全形,保護小數/網址/網域/檔名/碼/markdown 連結)
- **`prepublish_gate.py`**: 出版前強制門(原則 9)— 檢查 Phase C/D 完成戳記 + 無殘留 marker + 全形 lint + **連結語法殘留**(§ S6.14:`[文字](網址)` 在本管線會渲染成字面文字,一律改用空格包夾的裸網址)
- **`s2t_normalize.py`**: 簡體漂移正規化(OpenCC `s2tw`,確定性;原則 6)— `GROQ_NO_PROMPT=1` 重轉(Common Gotchas #7)會同時拿掉 Whisper 的繁中語言先驗，輸出片段性漂移成簡體；本工具只換字形不換詞彙(刻意不用 `s2twp`)，並保護「台/只/了/面」等台灣正體本來就正確的同形字，對正體檔為 no-op、可安全重跑
- **`para_len_check.py`**: Phase B 段落長度量測(§ R2.1 目標 60~120 CJK 字)— 只量測不切段(切在哪是語意判斷);判準刻意不對稱,超長才 fail、過短僅提醒(§ R2.1 明寫「寧短勿長」)
- **`phase_d_check.py`**: Phase D「只插入、不改寫」的機械證明(§ R8.2)— 先 `--snapshot` 存 base,事後驗段落數 1:1 + **原文字元須為新文字的子序列**(任何刪改都會被抓出位置)+ CJK 成長率上限
- **`describe_images.py`**: 圖片理解(Antigravity headless)— **預設 model 取自 `config/models.json`,啟動時 `resolve_model()` 對 `agy models` 解析**:Antigravity 會下架舊 model(2026-09-01「Gemini 3.5 Flash (Medium)」整批失效、三張連續失敗直接熔斷),清單裡沒有就依 `agy.vision_describe_fallback` 偏好序自動退而求其次,一次改名不該擋掉整批
- **`insert_images.py`**: 自動插圖(§ S4.5.11)— `content_lines(skip_quote=True)` 讓**錨點行空間排除補述層**(`>` 行與 `<!-- ▍補述層開始/結束 -->` 區塊),圖只插在講者段落後、相關性計分不吃補述框的 repo metadata;**零省略驗證不開此旗標**,補述框本身照樣被納入「原內容行 1:1 不變」(§ S4.5.15)
- **`classify_session.py`** + **`build_book_master.py`** + **`step45_converge.py`**: Step 4.5 場次狀態分類與收斂 — 把「拆檔錄音(State A)」與「一檔多講者(State B)」都收斂成同一 canonical master,確保出版一致;`build_book_master` 另負責**把 `s{k}-` 前綴圖檔實體化到 `build/<slug>/_imgsrc/`**(它發明前綴,就得讓檔案存在,否則 State A 含圖書出版後線上圖全 404)、並**保留 blockquote**交給 md_to_html 渲染;`step45_converge.py` 做 dry-run 驗 `session==toc==##`(規則見 CLAUDE.md 原則 8 / prompts/publish_qaqc.md § S4.5.13;取代寫死的 `build_genai2026_day1/day2.py`)
- **`publish_goodedunote.sh`** + **`publish_qaqc.py`**: Step 5 出版(md→HTML→壓圖→deploy;`DRY_RUN=1` 可停在部署前;拆分依講者數:單一講者一場用 `--single` 單篇連續、多講者用 `--multipage`,見 CLAUDE.md 原則 8)與 Step 6 出版後 audit(S6.1–S6.6 + **S6.14 連結語法殘留**)
- **`dialogue_check.py`**: 多講者座談對談歸屬與順序檢核(純 stdlib、確定性)— D1 講者標籤覆蓋、D2 對照 `reference_notes.md` 的 LIS 順序率/anchor 覆蓋、D3 跨講者混併警告;`prepublish_gate.py` § S4.5.14 出版前擋、`publish_qaqc.py` § S6.13 出版後 audit(規則見 prompts/publish_qaqc.md § S4.5.14 / § S6.13)
- **`gnote_db.py`** / **`seed_admin.py`** / **`import_roster.py`** / **`sync_ga_stats.py`** / **`inject_ga.py`**: goodedunote 營運後台(`goodedunote.web.app/admin/`)的本機工具鏈 — 共用 Firestore 連線層、管理員白名單種子、GWS 名冊匯入(唯讀 GWS,`--dry-run`/`--reconcile`/`--rollback`)、GA4 統計同步、既有 HTML 補埋點。規範見 CLAUDE.md 原則 10
- **`describe_images.py`** + **`dedupe_images.py`** + **`propose_anchors.py`** + **`insert_images.py`** + **`pipeline_autopilot.sh`**: 圖片理解(Antigravity headless;模型見 `config/models.json` `agy.vision_describe`;必跑,產 `images_readme.md` 描述伴讀供手排圖者參考)→ `anchor_review.py review`(同模型逐張校位)→ 自動插圖 → 閉環入口(`session.py --images <dir>`,見 prompts/publish_qaqc.md § S4.5.11)
- **`extract_frames.py`** + **`para_times.py`** + **`anchors_by_time.py`**: **影片截圖插圖**(2026-12-02)— ffmpeg 場景偵測截圖(含 `t_sec`)→ cleaned.md 每行對回 SRT 時間 → 依時間決定插入點(取代文字相似度猜位置),產物直接餵 `insert_images.py --apply`;`dedupe_images.py` 對影片幀加 90 秒時間閘
- **`placement_check.py`** + **`placement_supervisor.py`** + **`finalize_placement.py`**: 插圖分佈/順序監管(反塌陷、不逆位、去重間距;§ S4.5.11)
- **`pipeline_logger.py`**: Step1~6 結構化 log(`pipeline_log.jsonl` / `build/pipeline_runs.jsonl`)+ check fail 自動進 `build/improvement_queue.jsonl` 的 return-and-improvement 迴圈
- **`compress_images.py`**: 出版前圖片壓縮 + EXIF 轉正
- **`image_notes_session.py`** + **`md_to_a4_png.py`**: 好學生筆記**圖像版**兩階段工具(`/note` 生 A4 底稿 → `/好學生筆記` 逐頁生圖;僅 Web/Antigravity/Gemini CLI 可驅動)
- **`lang/`**: 多語系轉錄/清理腳本(目前有 `it/` 義大利文、`en/` 英文、`ja/` 日文)
- **`model_registry.py`** + **`/config/models.json`**: 模型配置 SSoT(agy / Gemini API / Codex / Claude 子代理);改模型只改 json。依據與 eval 見 `docs/model_evals.md`、規範見 CLAUDE.md § 模型配置與子代理
- **`evals/model_eval.py`**: agy 模型 × effort 實測(英文場翻譯任務;確定性指標 + 輸出供盲評)

### 5. `/dict` - 共用詞典(2026-04 新增)
CLI 與 Web 使用同一份字典:
- **`typo_dict.json`** + **`typo_dict.<domain>.json`**: 錯字修正(可疊加領域詞典)
- **`hallucination_prefixes.json`**: Whisper 幻覺前綴
- **`load.py`**: Python 載入器

### 6. `/sessions` - Session 容器(2026-04 新增)
每個音檔處理產生一個 `sessions/<YYYY-MM-DD_slug>/` 目錄,裡面有:
- `source.<ext>` (symlink)、`context.txt`、`transcript.srt`
- `cleaned.srt`、`cleaned.md`、`notes_<identity>.md`(選)
- `corrections.json`、`metadata.json`

### 7. `/docs` - 專案敘事
- **[`docs/origin-story.md`](./docs/origin-story.md)** — 專案緣起。Zeabur 創辦人關於 Claude Code 的深度實踐分享好學生筆記,本工具(好學生筆記工作室 + CLI Skill)的設計藍本。

### 8. 根目錄文件
- **`CLAUDE.md`**: 所有 AI 工具(Claude Code、Gemini CLI、Web Studio)的唯一規範文件
- **`GEMINI.md`**: Gemini CLI 入口(10 bytes 純指路檔 → `CLAUDE.md`)
- **`AGENTS.md`**: OpenAI Codex / 其他 AGENTS.md 相容工具入口(10 bytes 純指路檔 → `CLAUDE.md`)
- **`index.html`**: 專案入口點,自動引導至 `web/index.html`
- **`README.md`**: 本專案說明文件

---

## 📑 頁面重點與設計想法(Physics of Insight 網頁部分)

### 主頁面 (Main Stream)
*   **想法**: 致敬設計 Jack Butcher 的 "The Physics of Value"，用極簡的幾何圖形與強烈的對比（黑/白/灰）來降低認知摩擦。
*   **重點**: 強調「壓縮 vs. 還原」、「孤島 vs. 連結」等核心對立概念，呈現學習 LLM 不只是技術累積，更是思維模型的改變。

### 技術抽屜 (Technical Drawers)
*   **想法**: 使用 **Iframe 抽屜互動**，讓讀者在不離開主視覺脈絡的情況下，能深入閱讀技術細節。
*   **重點**: 每個細節頁面（tech-xx）都包含具體的技術手段（HOW）與對應的 Prompt 技術（Technique），讓內容不僅是哲學，更是可執行的 SOP。

### 隱藏彩蛋 (The Hidden Gem)
*   **想法**: 在結語處放入一個微小的鑽石圖示。
*   **重點**: 揭露這個網頁背後是如何利用 Gemini CLI 工具自動化處理 SRT、翻譯、與架構生成的過程，達成「人機共舞」的實踐。

---

## 💻 本機閱覽指南(Physics of Insight 網頁部分)

以下內容僅適用於 `/web/index.html` 主站(Physics of Insight 視覺設計網頁),不是好學生筆記工具。

Physics of Insight 網頁支持離線閱覽,不需要 server。直接進入 `web/` 雙擊 `index.html` 即可(`file://` 協議)。
**但** Web Studio(`web/studio.html`)需要 HTTP server 才能 fetch `/dict/` 共用詞典,否則會 fallback 到硬寫的 3 組通用字典。

### 字型與瀏覽器
- 建議 Chrome / Edge / Safari 最新版(毛玻璃效果)
- 字型優先 Google Fonts「Noto Sans TC」,無網路時 fallback 到系統黑體

---

## 🔧 Troubleshooting

| 症狀 | 原因與解法 |
|------|-----------|
| `scripts/session.py` 跑到一半出 400 error 且 context 很長 | Groq Whisper prompt 上限 896 **以 UTF-8 bytes 計**(中文約 298 字;錯誤訊息寫 "characters" 是誤導,見 docs/gotchas.md #1)。腳本已自動按 bytes 裁切;且主轉錄預設不送 prompt(#8) |
| Web Studio 的 domain 下拉選單空白 | 用 `file://` 開啟時 fetch 被擋。改用 `python3 -m http.server 8080` |
| CLI 跑出 `ffmpeg: command not found` | 裝 ffmpeg:`brew install ffmpeg` 或 `apt install ffmpeg` |
| Windows 跑腳本/測試出 `UnicodeEncodeError: 'cp950'` | 主控台 cp950 印不出 ✓/emoji → 前面加 `PYTHONIOENCODING=utf-8` |
| pytest 一開始就 `SystemExit: 需要 opencc` | `pip install --user opencc-python-reimplemented` |
| 影片截圖去重把不同畫面併掉 | 軟體操作錄影版型固定;`dedupe_images.py` 對有 `t_sec` 的幀有 90 秒時間閘,確認截圖來自 `extract_frames.py`(frames.json 帶 t_sec) |
| Python syntax error on `str \| None` | 需要 Python ≥ 3.10。檢查 `python3 --version` |
| 產出的 `cleaned.md` 字數遠低於原文 | Phase B 違反 95%-105% 量化檢查。檢查 metadata.json 的 `ratio_chinese`,若 < 0.95 建議重跑 |
| agy 報模型不存在 / 英文場翻譯、圖片理解一開始就失敗 | agy 模型 id 會隨版本下架(2026-12 起全面 Gemini 4)。跑 `agy models` 看實機清單,改 `config/models.json` 一處即可,**不要**在腳本寫死模型 |
| Web Studio 選 `gemini-4-neon` 回 403/429 | Neon / Carbon 只開放付費層;免費 key 請用 `gemini-4-hydrogen`(預設)或 `gemini-3.5-flash-lite` |
| 好學生筆記圖像版生不出圖 | 影像生成只能在 Web(自帶 key)/ Antigravity / Gemini CLI 驅動;Claude Code / 純 CLI 走 OAuth login token,無影像通道(原則 5)。流程見 `prompts/image_notes_skill.md` |

更多實戰踩坑見 [`docs/gotchas.md`](./docs/gotchas.md);規範以 [`CLAUDE.md`](./CLAUDE.md) 為準。

### 🤖 模型與子代理(2026-12-02)

- 所有模型設定集中在 **`config/models.json`**(依據:`docs/model_evals.md` 的 10 組實測 + 盲評);規範見 CLAUDE.md § 模型配置與子代理。
- Claude Code 子代理在 `.claude/agents/`:`marker-worker`(清 marker)、`publish-auditor`(出版稽核)、`cross-reviewer`(agy Gemini 4 Neon 外部 code review)。
- Codex CLI 專案設定在 `.codex/config.toml`;外部 review 用 `codex -p review`。
- 換模型後重跑 eval:`python3 scripts/evals/model_eval.py sessions/<slug>/cleaned.raw.md --out <dir>`。

---

**"The Physics of Insight - 讓我們用放大來放大你學習的機會和潛力。"**
