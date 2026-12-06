# 出版 QAQC 規範 (Step 4.5 + Step 6 SSoT)

本檔為**出版前**(Step 4.5)與**出版後**(Step 6)的核心鐵律來源。
- `scripts/publish_qaqc.py` 自動審查腳本 → 從這裡實作規則
- `CLAUDE.md` § Step 4.5 / Step 6 → 從這裡引用條文
- 出版用工具(`scripts/publish_goodedunote.sh`、`scripts/lang/en/md_to_html.py`)
  → 必須與本規範對齊

⚠️ 本檔是「規則條款庫」,不是執行 prompt。Step 4.5 是**人或 agent 在出版前
跑的合規檢查**,Step 6 是**部署後對 deploy 樹的審查**。兩者都應該 100% 機
械化可驗證(checkbox 化)。

> **Single Source of Truth**:出版相關規範只在本檔寫一次。其他工具/文件
> 用引用方式參照(`prompts/publish_qaqc.md § S4.5.x`)。

---

## S4.5 出版前 QAQC(cleaned.md + toc.json → HTML 之前)

### S4.5.0 拆分模式決策(先決定,再出版)

**出版的拆分單元是「講者(人)」,不是主題標題。** 出版前先判斷這場的講者數:

| 情境 | 模式 | 工具 | 產物 |
|---|---|---|---|
| **多位講者**(研討會/多場議程,每場不同人) | 多頁 | `md_to_html.py --multipage` | `index.html`(章節卡)+ 每位講者一頁 `session-N.html` |
| **單一講者的一場分享**(整場只有他一個人) | **單篇連續** | `md_to_html.py --single`(`publish_goodedunote.sh` 於 EXTRA 帶 `--single`) | **只有 `index.html`**,整場一頁到底 |

**鐵律:單一講者 = 一篇連續文章,根本不拆 session。** `##`/`###` 是**文章內的段落
標題**(渲染成 `<h2>`/`<h3>`),不是分頁邊界;讀者從書架點進去就是一頁滾到底,
**不會有「下一個」導覽、不會有章節卡**。把單人一場切成多頁(或每個小標各一頁)是
結構性錯誤 → 由 § S6.8 擋。

判斷依據可看 `data.js` 該書的 `single: true`(單篇)或缺省(多頁)。**單篇模式
不需要 toc.json**(沒有章節卡)。

### S4.5.1 檔案結構

出版單元(workdir)必須包含:
- `cleaned.md` — 出版主稿(Step 2 cleaned.md / Step 3 enhanced.md / Step 4
  notes_<identity>.md 任一終點皆可)
- `toc.json` — 章節索引(見 § S4.5.5)
- (選)cover image — 若用 `--cover`,檔案必須與 cleaned.md 同目錄或在
  IMGSRC 指定處

### S4.5.2 Markdown 支援度(以 `md_to_html.py` 為準)

| 語法 | 支援 | 渲染為 | 備註 |
|---|---|---|---|
| `# Title` | ✅ | 頁面 `<title>` + hero `<h1>` | 只取第一個 H1 |
| `*subtitle*`(緊接 H1 後單行)| ✅ | hero italic 副標 | 必須單行兩端各一個 `*`,只取第一個 |
| `## 章節標題` | ✅ | session 區塊起點 | 每個對應 toc.json 一筆 |
| `### 子標題` | ✅ | 章節內 H3 | |
| `**bold**` | ✅(2026-05-24 加入) | `<strong>` | 段內任意位置 |
| `![alt](file)` | ✅ | 圖片 | 整行單張 → 大圖;同行多張 → 並排 row |
| `![alt](<file with space>)` | ⚠️ | **不渲染** | regex 會把 `<>` 吃進 src;**出版前必須剝除** |
| 段落(空行分隔) | ✅ | `<p>` | |
| body `*italic*` | ❌ | 字面顯示 `*`,不轉斜體 | |
| `[text](url)` | ❌ | 字面顯示 | |
| `> blockquote` | ✅(2026-08-31 加入) | 連續 `>` 行 → 一個 `<blockquote>`,內部逐行 `<p>` | 補述層用(§ S4.5.15);dropcap 不套用 |
| 表格 `\|` | ✅(2026-08-31 加入) | `<div class="kc-tablewrap"><table>` | 需表頭 + `\|---\|` 分隔列;橫向可捲;**可巢狀在 blockquote 內**(2026-09-01,補述框裡的表格原本會裸露成 `\|`) |
| 列表 `- ` | ✅(2026-08-31 加入) | 連續 `- ` 行 → 一個 `<ul>` | **可巢狀在 blockquote 內**(2026-09-01) |
| `---` | ✅(2026-08-31 加入) | `<hr class="kc-hr">` | |
| `<!-- 註解 -->` | ✅(2026-08-31 加入) | **不輸出** | 補述層區塊標記 |
| 有序列表 `1.` | ❌ | 字面顯示(仍算 `<p>`) | |
| 行內 `` `code` `` | ✅(2026-08-31 加入) | `<code>` | 先於 link/bold/URL 處理,避免路徑被誤連 |
| `[文字](網址)` | ✅(2026-09-01 加入) | `<a target=_blank rel=noopener>` | **必須抽成哨符再處理** —— 只把它排在裸網址 autolink 之前**不夠**:產生的 `<a href="https://…">` 裡那段網址,autolink 還是會再吃一次,變成 `<a href="<a href=…">`、屬性文字整片露在畫面上。由 § S6.14.c 事後把關 |
| 區塊 ` ``` ` | ✅(2026-09-01 加入) | `<pre><code>` | 內容只 `esc()`、**不套 inline_md**(指令裡的 `*`/`[` 不得被當 markdown);首行語言標記丟棄;**可巢狀在 blockquote 內**(補述框放可複製指令) |

### S4.5.3 圖片規則

- **檔案存在性**:每個 `![alt](filename)` 引用的 filename 必須真實存在
  於 IMGSRC 目錄(`publish_goodedunote.sh` 第 4 個 argument,預設為
  cleaned.md 同目錄)
- **檔名可含中文/空白/括號**,但 markdown **不可用 `<filename>`形式
  包覆** — `md_to_html.py` 的 IMG_INLINE regex 是 `\(([^)]+)\)`,會把
  `<>` 一併吃進 src 屬性,導致 HTML 出來是 `src="<檔名>"` 而非 `src="檔名"`
- 合法寫法:`![alt](截圖 2026-05-24 下午1.49.23.png)`
- 不合法寫法:`![alt](<截圖 2026-05-24 下午1.49.23.png>)`
- 出版前若 cleaned.md 來自第三方/編輯器自動加上 `<>`,**合併腳本必須剝除**
- 副檔名:JPG / PNG 皆可。`compress_images.py` 會統一輸出 JPEG 內容但保留
  原副檔名(瀏覽器由 magic bytes 判讀,不會出問題)
- EXIF:手機側拍照不需手動轉正,`compress_images.py` 會依 EXIF 轉正

### S4.5.4 字數承襲

- 本步驟**不重新驗證**字數;字數合規由 Step 2 Phase B 的
  `prompts/qaqc_core_rules.md § R2.3`(95-105%)在出版前已通過

### S4.5.5 toc.json 結構

```json
[
  { "time": "10:00", "talk": "01 講者A — 主題A", "speakers": "講者A · 副標" },
  { "time": "10:30", "talk": "02 講者B — 主題B", "speakers": "講者B · 副標" }
]
```

- 陣列長度 == cleaned.md 內 `## ` 標題的數量,且順序必須一致
- 每筆三個欄位(`time` / `talk` / `speakers`)皆必填;`time` 可為空字串
  但 key 必須存在

### S4.5.6 Slug 命名規則

- ASCII 小寫,連字符分隔(`-`)
- 例:`mcp5-may-2026`、`koshi-cafe`、`bim-revit-mcp-2026-05-23`
- 一旦發布,**slug 不可變更**(URL 永久連結)

### S4.5.7 Slug → 書架對映(必填且必須一致)

| 書架(`SHELVES[].id` in data.js) | shelf id | `--back-anchor` | `--back-label` |
|---|---|---|---|
| 公開活動 | `public` | `shelf-public` | `公開活動書架` |
| 研討會 | `seminar` | `shelf-seminar` | `研討會書架` |
| 讀書會 | `reading` | `shelf-reading` | `讀書會書架` |

每個新出版的 slug 必須:
1. 在 `scripts/publish/goodedunote/public/data.js` 的對應 SHELVES.books 陣列
   **尾端 push**(append)一筆 entry(必填欄位見 § S6.3)。**尾端 = 書架最右**:
   `app.jsx` 以陣列順序 left→right 渲染書脊,新書往右長。**不得插在陣列前面**
   (會跑到最左、破壞「舊左新右」的時間軸)→ 由 § S6.9 擋。
2. 出版時帶上對應的 `--back-anchor` + `--back-label` flag
3. 兩者**書架歸屬必須一致**(資料 vs 連結匹配)

### S4.5.8 出版前最小檢查清單

執行 `publish_goodedunote.sh` 之前的人/agent 須確認:

- [ ] cleaned.md 的 H1 與 *subtitle* 各一行,內容正確
- [ ] `## ` 標題數 == toc.json 長度
- [ ] 所有 `![](...)` 引用的圖檔在 IMGSRC 存在
- [ ] cleaned.md 內**沒有** `<filename>` 形式的圖檔引用
- [ ] 沒有不支援的 markdown 語法(`####`、code block、`![](<檔名>)` 的 `<>` 包覆)
- [ ] **每個 session 檔恰一個 `#`**(講題行)—— `#` 數是 classify 判 State A/B 的訊號,
      補述層/附錄的標題一律從 `##` 起(多出來的 `#` 會讓 classify 直接拒絕)
- [ ] 已決定 slug,且 slug 在 data.js SHELVES 已建好對應 entry 或預備加入
- [ ] 已決定要傳哪一組 `--back-anchor` + `--back-label`(對照 § S4.5.7)
- [ ] `--cover`(若有)圖檔在 IMGSRC 存在

### S4.5.9 文件家族同步清單(新增一本書 = 同時動多個檔)

**核心思維**:書架描述不該寫「現況快照」,該寫「**這道書架的恆久定位**」。
任何隨書本上線就過期的詞(`預告階段` / `各上線一本` / `即將推出` / `首本` /
`目前僅有`),都該在 Step 4.5 被根除,而不是靠 Step 6 grep 攔截。

每新增一本書(或修書本中繼資料),**publish 前**必須逐項 review:

| 檔案 / 區塊 | 動作 | 何時改 |
|---|---|---|
| `public/data.js` SHELVES[i].books | **必加** entry(slug, title, subtitle, date, venue, duration, words, url, height, width, spineShade, quotes 3-4 筆) | 每次 |
| `public/data.js` SHELVES[i].books 內的 placeholder | 視情況移除 / 改為下一本預告(平移占位)| 每次 |
| `public/data.js` SHELVES[i].description | review,確認新書沒有改變書架的整體定位 | 每次 |
| `public/app.jsx` Shelves SectionHead `title` + `sub` | **應為 count-agnostic** — 若發現寫了「N 本」/「目前」/「即將」必修 | 每次 |
| `public/app.jsx` Hero / Footer / Manifesto | review 是否仍與書架現況不衝突(通常無關) | 每次 |
| `prompts/publish_qaqc.md` § S4.5.7 對映表 | 若新增的是新類型書架(目前已有三類:public/seminar/reading),擴對映表 | 罕見 |
| `CLAUDE.md` § Step 5 / 原則 8 範例指令 | 若示例指令引用的書本變動 | 罕見 |

**書架描述的 timeless test**:寫完讀一遍,問自己「**第 N 本上線後這句話還對嗎?**」
若否,改成 count-agnostic 用法。範例:

| ❌ 會過時 | ✅ Timeless |
|---|---|
| 「目前公開活動、研討會各上線一本逐字稿;讀書會在預告階段」 | 「三道書架都已開張,書脊會隨每場新筆記橫向長出去」 |
| 「首本即將上線」 | 「定期累積中」 |
| 「2026.05 加入第一本」 | (改成只在 book.date 寫具體日期,書架描述不寫日期)|

**S6.7 的 grep audit 是『最後安全網』,不是首道防線**。Audit 抓到紅旗詞代表
S4.5.9 沒做好,應該回頭改文字而不是放任 grep 每次 fail。

### S4.5.11 圖片理解 × 自動插圖(2026-07-05 引入)

啟用:`session.py --images <dir>`;marker 鏈 `phase-d → images → image-insert`。
工具:`describe_images.py`(描述)、`insert_images.py`(插入)、`img_context_score.py`(相關性)。

**四角色鏈對映(2026-07-19 規劃,尚未實跑;現行 live 仍為下方「propose_anchors + Haiku 尾巴」)**:
把本節既有分工映到四個執行者,**插入/去重/驗證永遠留在確定性工具**(CLAUDE.md 原則 6,LLM 絕不放 bytes):

| 角色 | 執行者 | 驅動的確定性工具 |
|---|---|---|
| 讀簡報 | Antigravity headless | `describe_images.py`(單引擎+熔斷;節流時 Opus-fallback) |
| 找插入位(只補低信心 tail) | **Codex** | 覆寫 `propose_anchors.py` 標 `needs_llm_review=true` 的 tail(其餘 DP 決定) |
| 驅動插入 | **Haiku** | 呼叫 `insert_images.py --apply`(機械驅動) |
| 驗證 | **Opus** | `insert_images.py --verify` + `placement_check.py` 三門 |

與現行 live 差異:現行位置 tail 由 **Haiku** 複核;四角色版把位置 tail 改 **Codex**、Haiku 降為 `--apply`
驅動、加 **Opus** 語意驗證。State A 多場書須**每 session 各自跑完此鏈把圖攤放,才進 § S4.5.13 合併**。

**放置品質調校迴圈與已知天花板(2026-07-20 實測,BIM 第1場 23 張):** 有使用者手排 ground-truth 時,用
`scripts/compare_placement.py --gt <gt> --pred <anchors> --tol N` 量化相符率(tol=±N content-line),
跑「Haiku 放置 → 比 GT → Sonnet 診斷 → 調 prompt/規則 → loop」。實測各法對 GT(tol±1 / ±2):
純字面 `propose_anchors` 30%/35%、Haiku 自由放置 3 輪 48→57→**61%/78%**、Sonnet 直放 57%/70%、
`scripts/place_by_section.py`(Fable 建議的**章節綁定** Viterbi + first-occurrence + step-cap,把 `##` 小標
當硬邊界)+ Haiku 只做粗分節 39%/61%。**天花板 ~78%(tol±2),達不到 90%**。
根因(Fable/Sonnet 共識):**放置是「敘事位置(何時翻到該片)」,不是「主題分類」** —— 少數投影片在講 A
主題時被順帶秀出(如 CAD 串 Revit 段先預覽「封裝 MCP」的圖),其 caption 主題對到的是**後面**的段落,
任何主題/關鍵字比對都會系統性放太晚(單向偏差,deck16~19 恆錯)。**結論:自動放置只能到「同區±2 段」,
最後幾張敘事錯位的圖需人工定奪;有手排 GT 時直接採用手排。** 章節綁定 + step-cap 能把誤差封頂在小節寬度、
消除大跳,是目前自動化的最佳確定性骨架(`place_by_section.py`),但無 offline embedding 前無法根治敘事錯位。

**描述伴讀與人機分流(2026-07-11 引入)**
- **工作流**:`describe(必跑)→ images_readme.md(伴讀)→ [人放圖 | AI 放圖(supervisor)] → 三門驗證(分佈/順序/去重)照跑`。
  describe 無論後續誰放圖都**必跑**:它產的 `images_readme.md`(每張圖一節:檔名 + 圖 + caption +
  講者/聽眾雙視角 + 圖中文字摘錄)是**描述伴讀**,讓自己手排圖的使用者先看見簡報當下沒注意到的細節。
  `describe_images.py` 主流程全描述完會自動產;`--readme-only` 可不打引擎、只從既有 image_notes 重產。
- **人放圖規律(實證,供「AI 放圖」演算法對齊)**:
  - (a)**錨在解說該圖的段落尾,不錨小標下**:人把圖放在講者解說完那張圖的段落**末尾**,而非章節小標正下方
    (`placement_diff` 實證段尾 vs 小標下 19:1 / 41:1)。AI 放圖的錨點偏好應對齊「解說段尾」。
  - (b)**密集 deck 人會刻意連放同錨**:圖數/內容行 > 0.5 的密集 deck,人會把同一段的多張投影片刻意連放在
    同一錨點,與「單錨 max-2」硬門衝突 → 由 `human_grouped` 機制承接(整組 approved 才放行連放,§ S4.5.11 手排覆寫)。
  - (c)**deck-flow 均勻分佈的可用邊界**:疏場(圖密度 ≤ 0.35)依 deck 序均勻分佈,mean|Δ| ≈ 1.6 行、可用;
    密場會崩(mean|Δ| 4.86)→ 密場**優先文字訊號(content_signal)或轉人工**,不硬套 deck-flow。

**引擎**
- 描述:Antigravity CLI headless — `antigravity --model gemini-4-hydrogen-medium
  --add-dir <session> -p …`(OAuth login;`agy` 等效;**`-p` 必須放最後**,否則會把 `--model` 吞成提示詞)。
  **2026-11-22 起全面改用 Gemini 4 Hydrogen**,取代先前因 flash 太慢而採的三向分工
  (Sonnet OCR / Haiku 聽眾 / Codex terra 講者)分批任務 —— 單引擎產完整三立場,~20 s/張。送圖前 `exif_transpose`
  到 `.img_norm/` 暫存(原檔不動)。
- **model 用 slug id、且啟動時自動解析(2026-09-01 引入)**:Antigravity 會**下架舊 model**
  ——「Gemini 3.5 Flash (Medium)」在 2026-09-01 整批失效(`invalid model selection`),
  三張連續失敗直接觸發熔斷、整批停擺。`describe_images.resolve_model()` 因此在啟動時跑一次
  `antigravity models`:指定的 model 不在清單就依 `MODEL_PREFERENCE`
  (`gemini-4-hydrogen-medium` → `hydrogen-high` → `hydrogen-low` → `3.8-flash-medium` → …)自動退而求其次,清單抓不到才原樣放行。
  **一次改名不該擋掉整批描述**;現行可用清單以 `antigravity models` 為準,不要在文件裡寫死顯示名稱。
- 失敗處理:同引擎重試 2 次(退避 5s);連續 3 張失敗即中止整批
  (`--max-consecutive-fails`)。連續失敗先以最小指令
  (`antigravity -p "reply with OK only" --model <清單裡的 id>`)單測:
  **`invalid model selection` = 改名/下架**(照上一條處理);空回應/節流(如日配額用盡,
  連非 Gemini model 都空)→ 冷卻等待或**改用 Opus 對話 agent 直接 Read 圖產同 schema 描述**
  (engine=opus-fallback),補完少數卡住的圖。
- 插圖位置判斷:**Gemini 4 Hydrogen**(`anchor_review.py review`,見「逐張三立場校位」);套用與驗證:`insert_images.py`(確定性)。
- **配額用盡後備(2026-11-22 引入;只在觸及限制時啟用,預設引擎不變)**:Antigravity 有**帳號層級**
  `Individual quota reached`(429 `RESOURCE_EXHAUSTED`,所有模型一起停,約 4–5 小時重置)。判準:
  `agy --model <id> -p "reply with OK only"` 回 429 且訊息含 `Resets in …`。觸發後:
  1. **描述 → Claude Haiku subagent**:`describe_images.py --session <dir> --list-pending` 列出未描述圖,
     subagent 逐張 **Read 圖**、照 `PROMPT_TEMPLATE` 寫 `<dir>/_desc_fallback/<stem>.json`;
     `describe_images.py --import-dir <dir>/_desc_fallback --engine-tag claude-fallback/haiku` 逐張驗必填欄位後匯入
     (palette/deck_page 仍由工具計算)。統籌者抽查 OCR 與三立場品質。
  2. **逐張三立場校位 → Claude Sonnet subagent**:packet 切塊交 subagent,每張親自開圖、寫 reviews JSON
     (同 `anchor_review.py` reviews schema,含 evidence 逐字);`anchor_review.py merge --repair-order` 照舊 R1–R5 機械驗收。
  3. **翻譯缺口 → Claude Sonnet subagent**:同 `zh_parts/part_NNNNN-MMMMM.json` 格式補缺 index,`zh_parts_check.py` 驗收。
  4. engine 標籤如實記錄(`claude-fallback/haiku`、reviews 標 sonnet),metadata 記「後備啟用原因」。配額恢復後新工作回到 Hydrogen。
  - **預防**:平行 agy 工人 ≤ 8;大批量前先估總呼叫數(2026-11-22 實測:239 描述 + 205 校位 + ~90 批翻譯後,16 工人 15 分鐘燒完)。

**描述 prompt 五要求 + 一禁令**
1. `text_in_image`:逐字保留原語言(英/中/日,含頁碼)
2. `layout`:構圖區塊 [{region, content}]
3. `speaker_view` / `audience_view`:雙視角敘述
4. `content_signal`:3-5 個可在逐字稿檢索到的錨點詞(專名/數字)
5. `caption`:12-20 字、含具體實體(地點/產品/主題)
禁:拍攝 meta(顛倒/角度/反光)。

**描述三立場規則(2026-10-15 引入;引擎 = Antigravity headless `agy -p`,model `gemini-4-hydrogen-medium`,2026-11-22 起)**
圖面描述的三個核心欄位各有明確規則,prompt 原文在 `describe_images.py` 的 `PROMPT_TEMPLATE`:
1. **OCR 當頁文字**(`text_in_image`):是 OCR 不是摘要 —— 抄錄當頁**所有**可見文字(標題、內文、
   項目符號、圖表標籤與數值、程式碼、UI 截圖的按鈕/欄位、頁尾頁碼);原語言原樣、不翻譯不改寫不濃縮;
   依閱讀順序(上→下、左→右),區塊間以「 | 」分隔;看不清寫 `[不可辨識]`,無文字寫「(無文字)」。
2. **講者立場**(`speaker_view`):繁體中文、講者第一人稱「我」,2-3 句 —— 我放這頁要證明的論點(不是
   複述頁面)、這頁在整場的角色(開場/章節頁/架構圖/示範/案例/總結/資源)、希望聽眾帶走的一點(須點名
   頁面上的具體實體)。
3. **聽眾立場**(`audience_view`):繁體中文、第一次看到這頁的台下聽眾,2-3 句 —— 視線第一眼落點、
   看懂這頁需注意的細節(圖例、箭頭、數字、截圖關鍵欄位)、可能的疑問或值得記下的一點。
- **Why**:原版各只要 1-2 句、未指定語言 → 英文 deck 被寫成英文視角句,與中文逐字稿的 CJK bigram 比對
  幾乎無交集,放置只能靠少數專名。三立場寫成中文、點名實體後,才能拿來**逐張對照正文校位**(下節)。
- **已知缺口**:agy 描述時看不到逐字稿,`content_signal` 常填投影片上的英文詞(AS1569 實測 21/50 張
  零命中)。在補上逐字稿輸入前,錨點品質由「逐張三立場校位」把關,不靠 content_signal。

**schema 補充欄位(工具確定性產生)**
`palette_hex`(PIL median-cut top-5)、`deck_page`(投影片內印 `N/M` 頁碼;影片截圖無內印時 fallback 檔名序號 `-NNNN`)、
`needs_review`(deck_page 為 null 時 true)、`anchor{para_index, confidence, engine}`、
`status`(described → inserted;error 不得插入)。

**anchors 產生(2026-07-06 起:確定性工具為主,LLM 只覆核尾巴)**
- **執行者 = Claude Haiku subagent**(本 stage 的規範執行者;不使用更大的模型)。
- 步驟(全部直接呼叫,免語意判斷):
  1. `python3 scripts/propose_anchors.py --session <dir>` — 純 py 文字比對
     (詞彙 containment 分數 + deck_page 單調 DP,零 LLM),輸出
     `anchors_proposed.json`;信心足的直接採用,低信心/無頁碼自動標
     `needs_llm_review`。
  2. Haiku 只複核 `needs_llm_review=true` 的條目(對照描述與候選段落,
     修 after_line 或給 -1),其餘不看。
  3. `insert_images.py --apply --anchors <json>` → `--verify`。
- 實測(0704CC 20 張 ground truth):py 直接採用的 12 張 100% 可接受;
  整體 90%,含 Haiku 複核尾巴後 ≥ 95%(等同全 LLM 判斷,LLM 用量 -60%)。

**逐張三立場校位(2026-10-15 引入,強制;取代「只覆核尾巴」作為定案前的最後一步)**
- **病灶**:supervisor / propose_anchors 只把相關性 warning/fail 的少數圖交 Haiku,其餘「分數過得去」的圖
  沒有人拿圖的內容去對照正文確認位置(AS1569:50 張只看了 2 張)。分數高 ≠ 放對段落;使用者裁定此做法草率。
- **流程**(`scripts/anchor_review.py`,確定性外殼 + agent 判斷):
  1. `anchor_review.py packet --session <dir> --anchors <supervisor 產出>` → 每張圖一份對照包:
     OCR、講者立場、聽眾立場 + 目前錨點 ±6 行的**完整**正文。
  2. **每一張**都交覆核(**2026-11-22 起 = Gemini 4 Hydrogen**:`anchor_review.py review --session <dir>
     --packet <packet.json>`,agy headless 逐張開圖、逐張落盤可續跑;單張 R2/R3 不過當場帶錯誤回饋重問,
     三次不過即列缺、連續 3 張熔斷。取代先前「Sonnet subagent 分組平行」—— 那種分批曾兩組未開圖就交差):
     親自看圖、讀三立場、逐行讀候選段,
     定 `keep / move / drop` 與 `after_line`,並從選定行**逐字摘錄 evidence**(≥6 字)+ 一句 reason。
     放置原則同「人放圖規律」:錨在講者解說該圖的段尾、不錨小標下;章節頁放在引入該章的第一段後。
  2'. 覆核者若回報「正確位置不在候選視窗」(監管提案漂移,常見於無頁碼的標題頁/收尾頁),用
     `anchor_review.py override --session <dir> --anchors <supervised> --reviews <reviews> page-NN.png=<行>[:理由]`
     改提案、重產該圖視窗並寫統籌者裁決;不得硬塞到錯的段落,也不要因視窗不對就 drop。
  3. `anchor_review.py merge` 機械驗收 R1 完備(每張恰一筆)/ R2 視窗內且非標題行 / **R3 evidence 逐字出現在該行**
     (證明讀過該段,不是憑分數)/ R4 不逆位 / R5 單錨 ≤2;任一不過 exit 1、不產 anchors,退回覆核者重做。
  4. `insert_images.py --apply --anchors anchors_reviewed.json` → `--verify` → `placement_check.py`。
- anchors 的 `engine = tri-view-reviewed`(列入 `publish_qaqc.REVIEWED_ENGINES`)。

**anchors 完備性**:每張 described 圖必須出現在 anchors;`after_line=-1` = 此圖
不插入(重複張/封面/無合理位置),apply 跳過並列入報告。

**插圖鐵律(`insert_images.py --apply`)**
原內容行 1:1 不變、CJK 字數不變、每張圖恰插一次、圖檔存在;任一不過 →
rollback + exit 1。deck_page 單調小違序(Haiku 複核後相鄰互換)→ 確定性
clamp 往後對齊;needs_review 清單回報使用者複核。

**相關性計分(gate 與 § S6.11 共用)**
描述全文 vs 插入點 ±1 行,CJK bigram + ASCII 詞 containment。門檻(0704CC
20 張 ground truth 校準):fail < 0.02 硬擋、0.02–0.09 warning 交 agent 複核、
≥ 0.09 healthy。

**驗收標準**
自動 anchors vs 人工 ground truth 同段命中率 ≥ 80%(EXACT + ±1 + 同章節)。
基準:2026-07-05 實測 95%;導入 deck_page/tie-break 後 EXACT 11 → 14(R4,
EXIF 轉正 + content_signal 描述),Opus 覆核成立。

**反塌陷 + 分佈監管(2026-07-09 引入,day2 第8場實戰)**
- **病灶**:舊 `solve_monotonic` 只求總分最大、對「多張圖疊同一段落」零成本 → 整段 demo
  截圖一口氣倒在一個 anchor(實測 12 張擠一行);相關性 gate 逐張看局部分數,每張單看
  都過 → audit 全綠、塌陷放行。「逐張相關性」對「塌陷」這個失效模式**天生是盲的**。
- **反塌陷(軟)**:`propose_anchors.py` / `placement_supervisor.py` 的 DP 加 `stack_penalty`
  ——同一行第 2 張起每張扣分,疊 t 張成本 (t-1)·penalty,逼連續投影片攤到連續段落。
  supervisor 會自動把 penalty 從 0.08 升到收斂(無塌陷)為止。
- **分佈硬檢核(硬,§ 與 S6.11.b 同口徑)**:單一 anchor 疊 **> 2 張即 fail**。
  `scripts/placement_check.py` 為 SSoT,`prepublish_gate.py`(3b,**無條件**、不依賴 session)、
  `insert_images.py --apply`(backstop,擋 clamp 重新製造的塌陷)、`publish_qaqc.py`(S6.11.b,
  驗已部署 HTML)三處共用。判定對 kc-row 一行多張、cover/http 夾圖、一字墊行皆不被繞過。
- **必在「出版產物」上驗,不只 master**:`build_*` 會刪 `---`/休息小標等分隔行,master 分佈
  合格的收尾圖在 publish.md 可能黏成一段 → gate 3b/S6.11.b 對 publish.md 驗才抓得到。
- **順序不得逆位(2026-07-09,§ 與 S6.11.c 同口徑)**:投影片有固有先後(deck_page /
  檔名序號)。反塌陷/複核/手動編輯**不得把後面的投影片排到前面**,否則與講者原始放映順序
  錯位。`placement_check.order_inversions` 為 SSoT,`prepublish_gate`(3c,無條件)與
  `publish_qaqc`(S6.11.c,驗已部署 HTML)共用。單調 DP 本應保證,但這條把「不得逆位」變成
  可稽核硬門(手動改動時才不會默默破壞)。**注意**與「講者回頭放同一張」(§ S4.5.12 遠距保留)
  相容:回頭的那張其檔名序號仍在其原始位置,依序插入即不構成逆位。
- **監管 loop(執行者流程)**:supervisor 收斂分佈 → 逐張算相關性分級 → warning/fail 交
  Haiku 語意複核(在單調 allowed_range 內定案)→ 收不掉則吐 `spec_gap` 反寫本節,而非硬吞。

**密集/概念型 deck 收尾 + 多場批次(2026-07-09,day2 五場 234 張實戰)**
- **檔名序號放寬**:`_SEQ_RE` 認「副檔名前的數字 ≥2 位」(`01.png` / `happy-01.png` / `-0232.png`
  皆可),不強制 dash。使用者手動命名(`NN.png`)也能得 deck_page → 排序/逆位檢核才有效。
  拿到已描述圖後**先用檔名序號重設 deck_page**(舊 code 描述的無序號),再 dedupe(否則間距閘失效)。
- **`finalize_placement.py`(deck-flow)**:supervisor 反塌陷 DP 在密集/弱錨點 deck 仍留 3-stack、
  且把弱圖判 -1。對「必須全保留、圖序=放映序」的 deck,改用**依 deck 序均勻分佈**(structurally
  單調+max-2+無-1);engine=`deck-flow`。audit S6.11 對 deck-flow 低分**降警告不擋**(序位才是
  ground truth,相關性對概念圖屬建議性)。
- **build-strip 不可當插入點**:`**講者：**`/`**講題：**`/`---`/休息小標會被 `build_*` 刪 → finalize
  排除這些行當 anchor(否則圖落其後、build 刪行後黏成塌陷)。
- **分章檢核**:聚合多場書各場獨立編號 → gate 的分佈/順序**以 `^## ` 切章分別跑**,不得跨章比對
  (否則第 N 場末圖 vs 第 N+1 場首圖誤判逆位)。
- **S6.11.c 只在有 deck_page 時跑**:舊照片書(無 image_notes、檔名是時間戳/`IMG_NNNN`,尾碼非
  talk 序)跳過順序檢核,避免時間戳誤報。
- **多場同名檔碰撞**:各場若用 bare `NN.png`,部署到同一目錄會互相覆蓋 → 每場**加唯一前綴**
  (實體檔名 + image_notes `file` + master 引用三者一致)。Happy/Peggy 等已唯一命名不用加。

**使用者手動校稿/排版覆寫(2026-07-09,Happy 場實戰)**
- 使用者交回自己校稿+排好圖序的 `cleaned.md` = 該章權威版:保留 `## 第N場` 標題,其餘 body
  全部取代;若使用者半形標點 → 先 `normalize_punctuation --in-place`(Phase C)再 build。
- **人工確認覆寫**:`image_notes[*].human_grouped=true` 的圖 →(a)分佈檢核:整組全 approved
  才放行連放(`overstacked(..., approved=)`);(b)相關性:視為軟性(手排章的相關性屬建議性)。
  gate 從所有 session image_notes 收集 approved;S6.11.b/S6.11 同口徑。手排整章即全標。
- **踩雷**:使用者貼圖常出現**多行破圖**(`![` 換行 `](x.png)`)→ markdown 渲染不出、圖消失;
  去重/合併前先掃「單獨 `![` 開頭無 `](` 閉合」的行,補回單行 `![caption](x.png)`。

### S4.5.12 重複圖片去重(2026-07-06 引入)

影片截圖抓拍會把同一張投影片拍進多幀。**describe 之後、anchors 之前**跑
`scripts/dedupe_images.py --session <dir> --report`,確認後 `--apply`。
**執行者 = Claude Haiku subagent**;工具為純 py 確定性比對(dHash + 詞彙
Jaccard),直接呼叫、免語意判斷;Haiku 只讀「人工複核」清單做確認。

**判定 = 三訊號 AND 閘**(缺一不可,2026-07-09 補第 3 條):
1. 影像指紋:dHash 64-bit Hamming ≤ 6(確定性)
2. 描述一致:image_notes 描述詞彙 Jaccard ≥ 0.5
3. **deck_page 間距 ≤ `--max-dup-gap`(預設 4)**:只有「連續截到同一張投影片的相鄰幀」
   才算重複自動移除。

只有影像近似、描述不同 = **同版型不同內容**(章節卡模板等)→ 列「人工複核」
報告、保留兩張。實證:2026-06-26_1 的「892 天前/603 天前」兩張章節卡 dHash
近似但描述相似僅 0.28,單訊號會誤刪。

**遠距同張 ≠ 重複(2026-07-09,day2 第8場實戰)**:講者可能**中間隔了好幾張又回頭
放同一張**(例:開場總覽 + 結尾總結),兩者 dHash + 描述都像、但 deck_page 相距很遠
(實例 p232↔p268 相隔 36 頁)。這**不是連拍重複**,兩張各自對應不同段落的講述,**都要留**。
故第 3 閘:間距 > max_gap → 不移除、列複核。缺這條會把「回頭放的同一張」誤刪、漏掉那段圖說。

**--apply 行為**:每組保留 deck_page 最早一張;其餘自 cleaned.md 移除該圖行
(正文零省略驗證,備份 `.pre-dedupe.bak`)、image_notes 標
`status=duplicate` + `duplicate_of`。**republish 後必須清除部署目錄的孤兒圖檔**
(由 § S6.12 擋)。

### S4.5.10 授權 footer(2026-05-25 引入)

每張出版 HTML(index 與 session-*)的 footer **自動帶授權行**,內容由
`md_to_html.py` baked-in:

> 程式碼 MIT · 站台文案與筆記 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · 講者話語著作權歸各場講者個人

對應根目錄三個檔:`LICENSE`(MIT)、`LICENSE-CONTENT`(CC BY 4.0 + 講者
特別說明)、`NOTICE`(雙軌總覽)。

**新增任何引用第三方素材前**(他人簡報截圖、外站圖片、其他 CC 授權內容),
出版者必須:
1. 先查 `NOTICE` 確認該素材屬哪一層
2. 若屬第三方素材且非自己擁有,**必須在引用處單獨標明來源與授權**
3. 不可逕自合併到本站 CC-BY 範圍內(會混淆授權邊界)

### S4.5.13 場次狀態分類與收斂(2026-07-19 引入)

**問題**:goodedunote 多場次書的錄音來源有兩種型態,產生的 `cleaned.md` heading 形狀不同,
若各走各的出版會不一致。三種狀態(判別只看 heading 行首 + 檔案系統形狀,確定性、不打 LLM):

| State | cleaned.md heading 特徵 | 檔案系統訊號 | 正規化動作 / 模式 |
|---|---|---|---|
| **A 拆檔錄音** | 每檔恰 1 個 `#`(講題)+ 多個 `##` | N 個同日期+數字尾目錄、source 指向分段檔 | `concat-demote` / `--multipage` |
| **B 一檔多講者** | 單檔多個 `#`(講者)+ **首個 `#` 前有 `##` run**(主持人開場) | 1 目錄、整檔 source | `split-promote` / `--multipage` |
| **C 單一講者/podcast** | 恰 1 個 `#` + 多個 `##` | 1 目錄 | `passthrough` / `--single`(`single:true`) |

判別由 `scripts/classify_session.py`(決策表純函式,`n_h1==0` 或多目錄群組某檔 `n_h1!=1` →
**非零退出報診斷,絕不臆測**)。**原則 9 確認關卡**:分類器只輸出判定,人工確認 state 與場數後
才往下建 master。

**核心正確性事實(收斂不變式的由來)**:`md_to_html.py` 的 `parse()` 對**每一個** `# ` 行都
重設頁標題並丟棄該行(reassign,非「只取第一個」)、只有 `## ` 成章、首個 `##` 前的正文當
front-matter 丟。因此 State B 原檔直接 `--multipage` 會**吞掉講者 `#`、依 62 個 `##` 爆成 62 頁、
主持人開場整段消失**。**改 `parse()` 前務必理解此語義,勿「簡化」掉 line 118 的 reassign。**

**收斂不變式**:A 與 B 都先被 `scripts/build_book_master.py` 正規化成**同一個 canonical master**
—— 檔頂**恰一個 `#`**(書名)+ 可選 `*副標*` + 一串 `## 第 N 場 · <類別>｜<講者短名>`
(**其他地方零 `#`**)、子標一律 `###`、無 `#### `/`>`/list/table/`---`,且
`count(^## ) == len(toc.json) == 場數`。兩態走**同一個 `emit_canonical`** 寫 bytes → 骨架
位元等價,Step 5 與 § S6 一視同仁。`build_book_master.py` 以每書 `build/<slug>/book.json`
(slug/title/subtitle/shelf/speakers[])取代寫死的 `build_genai2026_day1/day2.py`;State A 的
講者可從各 session `context.txt`「講者:」自動帶,State B 需人工補講者名。**主持人開場 = 第 0 場
(`## 第 0 場 · 開場｜主持人`)**,顯式成一場,否則被 `parse():123` 當 front-matter 靜默丟(零省略違反)。
`build_book_master.py` self-assert(唯一一處,不複製進 gate):章==toc==場、恰一個頂層 `#`、
零不支援語法、`CJK(publish.md) >= Σ來源*0.995`。跨 deck `NN.png` 撞名由 `sK-NN.png` 前綴解(A;B 單 deck 免)。

**收斂 loop(dry-run,不 deploy)**:`scripts/step45_converge.py --book build/<slug>/book.json` 串
`classify → build_book_master → prepublish_gate → md_to_html(丟棄式 outdir)→ pre-deploy 結構檢查`,
**遇非零即停**。結構檢查(deploy 前保證 A≡B):multipage → `session-*.html 數 == len(toc) == count(^## )`;
single → 0 個 session + `index.html` 有 `<article>`。back-anchor/back-label 由 book.json 的 shelf 依
§ S4.5.7 表**推導、非手打**。**注意**:§ S6 的 `publish_qaqc.py` 是逐 `data.js` 書的**出版後**稽核,
dry-run 階段書尚未進 data.js,故不在收斂 loop 內呼叫;真正 deploy 後再跑(見 § S6.10)。

**A vs B 已知任務差異**(2026-07-19 測試發現):State A 各 session 的 cleaned.md 若帶連續堆疊
圖片,concat 後會被 `prepublish_gate` 的分佈塌陷檢查(§ S4.5.11)正確擋下 → **State A 每 session
必須先跑影像四角色鏈把圖攤放,才能合併**;State B 通常單一無圖直接綠。

---

### S4.5.14 座談對談歸屬與順序檢核(2026-07-23 引入)

**問題**:2026-07-22 兩場座談的 cleaned.md 出版時丟失逐 turn 講者歸屬、把 ASR 時序打散成主題段、且無視使用者的分講者參考筆記 — 無任何 gate 攔截。

**判定「座談」的確定性訊號**:`sessions/<slug>/reference_notes.md` 存在(人工放置 = 人工宣告,原則 9),或呼叫 `dialogue_check.py` 時顯式給 `--speakers`。無訊號的 session(單講者/舊書)一律 skip,零誤擋。

**工具**:`python3 scripts/dialogue_check.py --session sessions/<slug> --book build/<書slug>/book.json`(純 stdlib、確定性、不打 LLM)。三檢:
- **D1 歸屬覆蓋(硬)— 換人才標名**:每個發言輪次(turn)的第一段開頭 `名字：` ∈ roster ∪ {觀眾, 現場提問, 主持人, 全場, Discord};同一講者連續的後續段落**不重複標名**,沿用上一位講者;每個標題後的第一段必標(讀者可能從該章進入)。未歸屬段 == 0、未知標籤 == 0、**重複標名(與上一段同講者、非章首)== 0**、每位 roster 講者 ≥ 1 turn、相異講者 ≥ 2。續段以預告語+冒號開頭(如「舉例來說：」,§ R7.2)不是標名,沿用上一位講者。重複標名用 `dialogue_check.py --dedupe-labels` 機械移除(只刪前綴)。(2026-12-06:使用者指出兩人對談每段都掛名字很冗,改為換人才標。)
- **D2 順序 + 筆記覆蓋(硬)**:對 reference_notes.md 逐條抽罕見 anchor(ASCII 詞 / df ≤ 2 的 CJK 3–6-gram)定位到 cleaned.md 段落;覆蓋率 ≥ 0.70、落點序列 LIS 順序率 ≥ 0.85、有效 anchor ≥ 10。比 turn 序列與模糊話題錨點、不比 verbatim,故容忍 Phase B/C/D 的正當精修,但抓得到主題化重排與整塊漏記。
- **D3 跨講者混併(警告)**:note 講者 ≠ 落點段歸屬講者的比例 > 0.10 → warn 列清單交人工複核(引述他人會天然假陽性,不硬擋)。

產物 `sessions/<slug>/dialogue_report.json`(含 `converged` bool);exit 0=skip/收斂、1=未收斂、2=格式錯。結果進 pipeline_logger(stage `S4.5-dialogue`)+ improvement queue。

**gate**:`prepublish_gate.py` 對「找得到 reference_notes.md 的 source session」要求 report 存在、比 cleaned.md 新、且 converged;master-centric 出版(build/<slug>/publish.md)經 book.json.sources 展開逐 session 驗,並對 publish.md 的 panel 章節加驗 D1 標籤覆蓋(章↔source 依 § S4.5.13 的 sources 序 == toc 序)。任一不過 → 中止出版。

### S4.5.15 補述層與延伸 markdown 語法(2026-08-31 引入)

**背景**:場次逐字稿之外,講者/整理者可能另做一層**補述層** —— 逐字稿一字不改,
在講到某項技術的句子後插入引用框,標注它對應到哪張看板卡/domain/skill/檔案,
另附完整清單附錄。先例:`bim-mcp-8` 場 01(林家維)。

**已支援語法(2026-08-31 起,`md_to_html.render_blocks` 原生渲染)**:

| 語法 | 渲染 | 備註 |
|---|---|---|
| 連續 `>` 行 | 一個 `<blockquote>`,內部每行一個 `<p>` | 補述框;dropcap 不套用 |
| `\|…\|` + `\|---\|` | `<div class="kc-tablewrap"><table>` | 橫向可捲,不撐破版面 |
| 連續 `- ` 行 | 一個 `<ul>` | |
| `---` | `<hr class="kc-hr">` | |
| `<!-- … -->` | **不輸出** | 補述層區塊標記 |

`build_book_master` 的「不支援語法」硬檢核只剩 `####` 與 `![](<>)` 包覆。

**錨點行空間排除補述層**(§ S4.5.11 配套):`insert_images.content_lines(skip_quote=True)`
會略過 `>` 行與 `<!-- ▍補述層開始/結束 -->` 之間的整段 —— 圖只會插在**講者段落**之後,
不會插進補述框中間;相關性計分也不會拿框裡的 repo/commit metadata 去比對逐字稿。
開著這個旗標時,索引空間與同 session 的純逐字稿**逐行同構**(實證:bim-mcp-8 場 01,
補述版 78 行 == cleaned.transcript.md 78 行)。**零省略驗證一律不開此旗標**,
確保補述框本身也被納入「原內容行 1:1 不變」。

**跨行 `**粗體**`(2026-09-01 引入)**:`inline_md` 是逐**行**套用,`**` 開在一行、收在下一行
就配不起來,星號會原封上線(§ S6.6 事後才抓到、但那時已經 deploy)。兩層處理:
- **blockquote 內**:`render_blocks` 把連續非空 `>` 行併成同一個 `<p>`(以 `<br>` 保留斷行,
  空 `>` 才分段)—— 這本來就是 markdown 的 blockquote 語意。
- **非 blockquote**:本管線的段落模型是**一段落 = 一行**(`para_len_check` / `phase_d_check`
  都以此為準,且 `md_to_html.parse()` 會丟掉空行、無從判斷段界),軟斷行必須在來源併掉。
  `prepublish_gate` 的 (3c) 對「非 `>` 行且 `**` 數為奇數」直接擋下。

**blockquote 內的巢狀區塊(2026-09-01)**:補述框裡合理會放表格、清單與可複製的指令。
`render_blocks` 的 blockquote 收集器因此要能在框內認出 ` ``` ` 圍欄、`|` 表格、`- ` 清單
(表格/清單由 `_render_table` / `_render_list` 兩個 helper 與框外共用同一套邏輯,
差別只在「先剝掉 `>`」的 `get()`)。**沒處理的話不會報錯,只會裸露成 `|` 與 ` ``` `**——
2026-09-01 實例:1288 筆效期表與「做完之後下一步」表都整片跑掉才被使用者發現。

**拆散的圖片語法(§ 出版前閘門 (3d),2026-09-01)**:手動搬動圖片時很容易把
`![alt](file.png)` 拆成 `(file.png)` 與 `[alt]` 兩行(`!` 也掉了)。**圖不會出現、
且所有既有檢核都抓不到**:圖片行計數少一張、`insert_images --verify` 只驗 md 內的引用、
§ S6.12 孤兒圖只看部署夾。凡「整行只有 `(檔名.png)`」即視為破掉的圖片語法直接擋。
(實例:bim-mcp-8 場 01 的 page-35 因此靜默消失一輪。)

**字數口徑**:`md_to_html.payload_nws()` 剝掉結構標記(`>`/`- `/`\|`/`---`/註解)後才數,
`para_chars` 與 `md_chars` 共用同一把尺 —— 否則含補述層/表格的書會出現**假性保留率下降**(E1)。

---

## S6 出版後 QAQC(deployed HTML)

對 `scripts/publish/goodedunote/public/<slug>/` 的本地副本做檢查
(這份就是 Firebase deploy 的 source of truth)。所有條款應可在
`scripts/publish_qaqc.py` 自動實作。

### S6.1 檔案結構

- `public/<slug>/index.html` **必存**
- **單篇連續模式(`single: true`)**:**只有 `index.html`**,正文在單一
  `<article>` 內(`##`→`<h2>`、`###`→`<h3>`);**無** `session-*.html`、
  **無**章節卡、**無**「下一個」。這是單一講者一場分享的正解(見 § S4.5.0)。
- 多頁模式:有 `session-1.html` ... `session-N.html`,N == toc.json 長度,
  編號連續無跳號
- 單頁 SPA 模式:只有 `index.html`,內含 N 個 `id="session-1"` ~ `session-N"`
  的 `<section>`
- 圖片檔(若有):與 cleaned.md 引用名稱一致存在於 `public/<slug>/`

#### S6.1.b 無孤兒 session 檔(2026-05-30 引入)

`public/<slug>/` 內每個 `session-*.html` 都**必須**被 `index.html` 的某個 `href`
引用。若有檔案存在於目錄但 index 沒指向 → ✗ orphan,代表上次 republish 章節
變少但舊檔案沒被清掉(例如 23 章節 → 2 章節時 session-3.html ~ session-16.html 殘留)。

**Why:** `publish_goodedunote.sh` 的 `rm -f session-*.html` 只清 *本地* 目錄,
但若有人手動編輯後跳過清檔直接 deploy,孤兒檔案會留在 Firebase Hosting 上,
雖然點不到但會在 Firebase 計費與 sitemap 內變雜訊。

#### S6.1.c 無斷裂 session 引用(2026-05-30 引入)

`index.html` 內出現的每個 `href="session-N.html"` 都**必須**對應一個實際存在於
`public/<slug>/` 內的檔案。若 href 指向不存在的檔案 → ✗ dangling reference,
讀者點下去會 404。

**Why:** 防止 toc.json / session-*.html / index.html 三者命名不同步(例如改了
toc.json 但忘記重跑 md_to_html.py,或 md_to_html.py 寫的檔名 pattern 改了)。

### S6.2 Back link(統一書架回連)

- 每個 HTML 在 `<body>` 開頭區塊內(視覺上 viewport 頂端)
  必須包含一個 `<a href="../#shelf-XXX">← 回到XX書架</a>`
- href 的 `shelf-XXX` 必須匹配 data.js 中該 slug 所屬 shelf 的 id
  (`shelf-public` / `shelf-seminar` / `shelf-reading`)
- 連結文字必須符合「← 回到XX書架」格式,中間「XX」必須匹配
  § S4.5.7 對映表的 label

### S6.3 data.js entry 完整性

`public/data.js` 中該 slug 對應的 book object **必須**含以下欄位且非空:

| 欄位 | 型別 | 範例 | 驗證 |
|---|---|---|---|
| `id` | string | `"bim-revit-mcp-2026-05-23"` | 等於 slug |
| `title` | string | `"MCP 五月小聚 · VOL.05"` | 非空 |
| `subtitle` | string | `"分享老師暴增的一個月份"` | 非空 |
| `date` | string | `"2026.05.23"` | 點分式 YYYY.MM.DD |
| `venue` | string | `"小樹屋 + Zoom · hybrid"` | 非空 |
| `duration` | string | `"01h35"` | 非空(可寫 `"—"` 表未知)|
| `words` | number | `18433` | > 0(中文字總計);**且漂移 < 10%**(見 § S6.3.b)|
| `url` | string | `"./bim-revit-mcp-2026-05-23/"` | 形如 `./<slug>/` |
| `height` | number | `340` | 200-400(書脊視覺高度,px)|
| `width` | number | `62` | 40-80(書脊視覺寬度,px)|
| `spineShade` | number | `0` 或 `1` | 配色變體;**0/1 都合法**,不檢查 > 0 |
| `quotes` | string[] | 3-4 筆字面引言 | 長度 3-4 |

#### S6.3.b data.js words 漂移檢查(2026-05-30 引入)

`data.js` 的 `words` 必須在 **deployed `session-*.html` 內所有 `<p>` + `<h3>`
的中文字總和的 ±10% 之內**。漂移 > 10% → ✗,代表有人改了 cleaned.md 但沒更新
data.js(或反過來)。

**閾值選擇:**
- **< 5%** → ✓ healthy
- **5%–10%** → ⚠ warning(可能因刪標題行造成的小漂移,例如 23 H3 → 3 H3 會掉 1-2%)
- **> 10%** → ✗ failure(明顯不同步,要查清楚是哪邊舊了)

**Why:** 我曾在 23 H3 → 3 H3 收斂後忘記同步 data.js 的 words,審查時沒察覺
metadata 跟實際內容已經漂移 2.1%。雖然小,但若改變內容更多(例如 Part II
從整頁變 placeholder),漂移會 > 50%,書脊高度視覺也會變不準。

### S6.4 OG / Twitter meta

**核心(MUST,缺失 = audit fail)**:
- `<meta property="og:title" content="...">`
- `<meta property="og:url" content="...">`
- `<meta name="twitter:card" content="summary_large_image">`

**圖像(SHOULD,建議但不強制)**:
- `<meta property="og:image" content="...">`(該頁第一張圖,無圖則用 cover)
- `<meta name="twitter:image" content="...">`

無圖頁面允許省略 og:image / twitter:image(audit 只印警告不視失敗),
但建議出版時用 `--cover <site-logo>` 提供 fallback 預覽圖,改善社群分享體驗。

### S6.5 圖片預算

- 單一 slug 目錄下所有圖片總和應 **< 10MB**(已壓縮過)
- 單張圖片 > 1MB 時應審視(壓縮失效或圖太大)

### S6.7 Site copy freshness(最後安全網,不是首道防線)

⚠️ **這條規則是 backstop,不是 prevention**。真正的 prevention 是 § S4.5.9
(出版前文件家族同步清單)。S6.7 只是 grep-based safety net,抓到 ✗ 代表
S4.5.9 沒做好,應該回頭把那行文字改成 count-agnostic,而不是把紅旗詞加進
白名單去敷衍 audit。

**動機**:書架區的描述散在三個地方 — `app.jsx` 內的 `SectionHead`(title +
sub)、`data.js` 內三道 shelf 各自的 `description`、書本 hover 卡片內的
quotes。改一邊忘了另一邊,容易導致「一本書已上線、副標還寫『預告階段』」
這類不同步。

**規則**:`app.jsx`、`index.html`、`data.js` 內**禁止出現**以下硬寫狀態/
數量詞,因為它們會隨書本上線而失效:

| 紅旗詞 | 原因 |
|---|---|
| `預告階段` | 書架描述如果硬寫「預告階段」,書本一上線就矛盾 |
| `尚未上線` | 同上(`spine-card` 內的 placeholder fallback 文字除外) |
| `各上線一本` / `各上線 N 本` | 書架本數會增加 |
| `還沒上線` / `即將推出` | 同 placeholder 例外 |
| `首本` / `第一本` | 第二本上線後失效 |

**例外**:`app.jsx` 的 `SpineCard` 內 placeholder books 顯示「逐字稿尚未上線,
先佔個位置」是合法用法(只有未上線的書本看到),audit 會跳過。

**自動偵測**:`scripts/publish_qaqc.py` 會 grep 上述紅旗詞,若出現在非
placeholder 路徑即 ✗ 並要求人工確認。

### S6.6 視覺一致性

- **Dropcap**:`<p class="dropcap">` 不應緊接 `<strong>` 開頭(若有,代表
  該段以 `**bold**` 開頭,規則由 `md_to_html.py` 自動偵測並跳過 dropcap)
- **Spine card**(根頁面 hover 卡片):
  - `.spine-card` 必須有 `max-width: min(320px, 84vw)`(行動裝置 safe area)
  - `.shelf-scroller` 必須有足夠的左右 padding(desktop ≥ 160px / mobile ≥ 48px)
    讓第一本書 hover 不破出畫面
- **Scroll snap**:`.shelf` 必須有 `scroll-snap-align: start` + `scroll-margin-top`
  搭配 fixed nav 高度
- **Hash anchor 跨頁**:根頁面的 React App 必須在 mount 後重新檢查
  `location.hash` 並 scrollIntoView(因為 React-Babel render 比瀏覽器預設
  anchor scroll 慢,沒這層補償會落在 hero)

### S6.8 拆分合理性(2026-07-05 引入)

**拆分單元 = 講者(人),不是主題標題。** 對照 § S4.5.0:

- book 標 `single: true`(單一講者一場分享)→ slug 目錄**必須沒有** `session-*.html`
  (0 個),且 `index.html` 內含 `<article` 連續正文。若單篇書卻出現 `session-*.html`
  → ✗(代表被錯誤拆頁,例:把「開場→志工介紹」這種連續段落切成不同 session、
  中間冒出「下一個」)。
- 未標 `single` 的書維持多頁檢查(§ S6.1 的 N == toc 長度)。

**Why:** 2026-07-05 出 `code-with-claude-tokyo-sharing`(單一講者 Justin)時,
先被切成 16 碎頁、再 3 章,連續敘事被硬切、內容跳接錯亂。根因是沒有「依講者
拆分」的規範與守門 → 補此條 + `md_to_html.py --single` 單篇模式。

### S6.9 書架排序(2026-07-05 引入)

- 每道 shelf 的 `books` 內,**非 placeholder** 的 `book.date`(`YYYY.MM.DD`)必須
  **非遞減**(舊的在左、新的在右)。新書一律 append 到陣列尾端(§ S4.5.7)。
- date 是定寬點分式 → 字串比較即日期比較。任何一本排在更新日期之後卻更早 → ✗。

**Why:** 新書應「往右一次增加過去」。曾把新書 entry 插在 `books` 最前面,書脊
就跑到最左、破壞時間軸。此條把「append 往右」機械化。

### S6.11 圖文相關性(2026-07-05 引入)

部署頁每個 `<figure>` 圖片(cover 除外)必須:
- 在對應 session 的 `image_notes.json` 有條目(status=inserted);
- 描述↔前後 prose 區塊的相關性分數(§ S4.5.11 同一把尺)≥ fail 門檻。

**影片 figure(`kc-video`,`![…|poster=…](x.mp4)`)不在本節範圍** —— 它不是投影片管線的圖,
image_notes 不會有條目(2026-10-17,au2026 第 13 場內嵌整場影片時被誤報「無描述條目」後排除)。

舊書(無 image_notes.json)→ **跳過不 fail**(標註提示)。抓到 fail 代表出版後
md 被手改、或 anchor 判斷漂移 → 修 anchor / 補描述後重出。
**執行者(Haiku)已複核**(anchor.engine=haiku-reviewed/human)卻低分者 → 降**警告**
不擋(2026-09-01:`prepublish_gate` (4b) 已對齊同一把尺 —— 先前出版前閘門比本節嚴,會把手排結果整批擋掉):多為離題番外投影(產品官網等,與逐字稿零詞彙重疊),放置正確但天生低分。

**⚠️ spec_gap(2026-09-02 發現,尚未修):State A 含圖書的 S6.11 / S6.11.c 會靜默跳過。**
§ S4.5.13 的跨場前綴(`build_book_master._normalize_body` 把 `page-01.png` 改成
`sK-page-01.png`)只作用在 master 與部署檔,**`image_notes.json` 仍存裸檔名** →
本節的 session 選取條件兩條都不成立:

1. `slug in sess.parent.name` —— slug 是 `bim-mcp-8`、session 目錄是
   `2026-08-29_mcp8-01-lin-chia-wei`,**False**(書 slug 與 session 命名本來就不同構)。
2. `_notes_match_slug()` 拿 notes 的裸檔名去交集部署檔名 —— `page-01.png` vs
   `s1-page-01.png`,**交集 0**,遠低於 `max(1, len(files)//2)` 門檻。

→ `notes_files` 為空 → S6.11 報「無 image_notes.json(舊書/無圖流程),跳過」;
`notes` 連帶為空 → `dp_of` 為空 → S6.11.c 也報「無 deck_page,跳過」。
**audit 顯示全綠,但這兩項其實沒驗到。** 實測:bim-mcp-8(場 01 35 張 + 場 02 27 張)
兩場皆匹配失敗。

修的時候要一併處理第二層,只補選取條件會換來錯誤配對:
- **合併鍵碰撞**:`notes[n["file"]] = n` 的註解寫「跨 session 合併(檔名唯一)」,
  但各場都用裸 `page-NN.png` → bim-mcp-8 場 01 與場 02 有 **27 個同名鍵互相覆蓋**。
- **`endswith` 一對多**:S6.11.c 以 `deployed.endswith(notes_key)` 配對,
  `page-01.png` 同時命中 `s1-page-01.png` 與 `s2-page-01.png`。

建議方向:選取與配對都改用「book.json 的 `sources` 順序 → `sK-` 前綴」這條既有的
權威對映(與 `build_book_master` 同一份推導),而不是猜檔名交集;notes 合併鍵改成
加前綴後的部署檔名。**在修好之前,含圖 State A 書的順序/相關性實際把關者是
`prepublish_gate` (3b/3c)** —— 它對 `publish.md` 無條件跑、且用 `_SEQ_RE` 從
`s2-page-07.png` 取得序號 7、用 `_deck_family` 分場比對,不受本 gap 影響。

### S6.12 圖片去重與孤兒(2026-07-06 引入)

- **無孤兒圖**:slug 目錄內每個圖檔(cover.jpg 除外)必須被至少一頁 HTML 的
  `src` 引用。孤兒 = 去重/改版後未清的殘檔 → ✗(浪費流量、S6.5 預算失真)。
- **無完全重複圖**:圖檔 md5 兩兩唯一;重複 → ✗。
- **S6.5 逐頁**:圖片載入成本以「單一 session/index 頁引用的圖總量」計(各頁
  lazy-load 獨立),最大單頁 < 10MB;多場書整本總量大不算違規。
- **近似圖(dHash ≤ 6)只列警告**:同版型模板會誤判,交人工複核(§ S4.5.12
  的雙訊號 AND 閘已在出版前把真重複擋掉,audit 端不重複硬擋)。

### S6.13 座談歸屬與順序 audit(2026-07-23 引入)

僅對「`build/<slug>/book.json` 存在且任一 source session 有 reference_notes.md」的書執行(`single:true` 直接 skip;舊書零影響)。兩段合一顆結果:
- 每個 panel source 的 `dialogue_report.json` 存在、`applicable` 且 `converged`。
- 已部署 HTML(panel source 對應的 session-N.html):正文 `<p>` 可歸屬比例 ≥ 0.95(以 `名字：` 開頭,或為同一講者的續段;標題重置、`kc-meta` 副標不計;排除 footer/導覽模板 <p>),且重複標名 == 0,確認標籤活著到線上、未被出版鏈剝除。
失敗 → 依 § S4.5.14 重跑 dialogue_check 修 cleaned.md 後重出版。

### S6.14 連結語法(2026-08-09 引入;2026-09-01 由「硬擋」改為「已支援」)

`[文字](網址)` 與 ` ``` ` 圍欄碼自 2026-09-01 起由 `md_to_html` 原生渲染
(§ S4.5.2),不再是會靜默壞掉的語法 → `prepublish_gate` 的硬擋已解除。
S6 事後 audit 的語意同步改成「**不得渲染成字面**」:
- **S6.14**:HTML 正文若還看得到字面 `[..](` → 那個連結是壞的(非 http(s)、網址含空白、
  或跨行斷開),照樣 fail。
- **S6.14.b**:正文(扣掉真正的 `<pre>` 區塊)若還看得到字面 ` ``` ` → 圍欄沒成對,整段會爛掉。
- **S6.14.c**(2026-09-01 引入):文字節點裡出現 `target="_blank"` / `rel="noopener` / `<a href=`
  → `<a>` 被二次 linkify 拆爛了。這是**唯一 deploy 前所有既有檢核都抓不到**的破法
  (`[..](` 已消失、`**`/``` 都正常),只能從渲染後的可見文字反查。

### S6.10 後置檢查清單

- [ ] § S6.1 檔案數量正確(單篇:只有 index.html)
- [ ] § S6.8 單篇書無 session-*.html;多頁書 N == toc
- [ ] § S6.9 書架 date 非遞減(新書在最右)
- [ ] § S6.12 無孤兒圖、無 md5 重複圖
- [ ] § S6.1.b 無孤兒 session-*.html
- [ ] § S6.1.c index.html 引用的 session-N.html 全部存在
- [ ] § S6.2 所有 HTML 含正確 back link
- [ ] § S6.3 data.js entry 完整且 shelf 對映一致
- [ ] § S6.3.b data.js words 漂移 < 10%
- [ ] § S6.4 每個 HTML 有完整 OG/Twitter meta
- [ ] § S6.5 圖片總量在預算內
- [ ] § S6.6 視覺一致性(spine-card、scroll snap、hash anchor)無回歸
- [ ] § S6.13 座談書:dialogue_report converged、線上 HTML 講者標籤覆蓋 ≥ 0.95
- [ ] § S6.14 正文無 `[文字](網址)` 字面殘留(連結一律寫成空格包夾的裸網址)

---

## 違規/失敗時的標準操作

- **S4.5 失敗**(出版前):中斷出版流程,修 cleaned.md / toc.json 後重試
- **S6 失敗**(出版後):
  - 若是 back-link 漏帶 → 重跑出版工具帶上正確 `--back-anchor` + `--back-label`
  - 若是 data.js 不一致 → 修 data.js + 重 deploy(`firebase deploy --only hosting`)
  - 若是視覺一致性回歸 → 檢視 root style.css / app.jsx 是否被改動

## 變更紀錄

- 2026-05-24:首版上線。建立 Step 4.5 / Step 6 框架,對應修 race condition、
  統一書架回連、`publish_qaqc.py` audit。
- 2026-05-30:補 § S6.1.b 孤兒檢測、§ S6.1.c 斷裂引用、§ S6.3.b words 漂移檢測
  三條規則。動機:republish 章節數變動時舊 session 檔可能殘留 / metadata 跟
  cleaned.md 失同步,既有 audit 抓不到。
- 2026-07-05:補 § S4.5.0 拆分模式決策(拆分單元＝講者,單講者用 `--single`
  單篇)、§ S6.8 拆分合理性、§ S6.9 書架排序(新書往右 append)。`md_to_html.py`
  加 `--single` 單篇連續模式、`publish_qaqc.py` 加 S6.8/S6.9 + 單篇 prose 計數。
  動機:單一講者一場分享被錯誤拆成多頁(連續敘事被切、內容跳接);新書 entry
  插在陣列最前面跑到書架最左。兩者都沒規範/守門 → 一次補齊 spec + 工具 + audit。
- 2026-07-05(二):補 § S4.5.11 圖片理解×自動插圖(Antigravity headless 描述、
  Haiku anchors、零省略插圖、相關性計分)與 § S6.11 圖文相關性 audit。新工具:
  describe_images.py / insert_images.py / img_context_score.py / pipeline_autopilot.sh;
  session.py 加 `--images` 與 images/image-insert stages;prepublish_gate 加圖片檢查。
  動機:閉環管線(音檔+圖 → 出版前全自動,deploy 人工)。
- 2026-07-05(三):QC 驗證(0704CC 20 張 ground truth,95% 可接受,Opus 覆核
  成立)結論固化入 § S4.5.11:deck_page 單調鍵、needs_review、tie-break、
  EXIF 轉正、禁拍攝 meta、門檻重校準(fail<0.02/healthy≥0.09)。
- 2026-07-05(四):移除 gemini CLI fallback(個人免費方案遭下架,IneligibleTier
  為帳號級封鎖)改熔斷;§ S4.5.11 全文改指令式,刪 .b/.c 敘事段(歷程留 git)。
- 2026-07-06(二):anchors 產生改「propose_anchors.py 確定性比對為主 +
  Haiku 只複核 needs_llm_review 尾巴」;圖片 stage(去重/插圖)規範執行者
  定為 Claude Haiku。實測 0704CC:py 直採 12 張全對、整體 90%。
- 2026-07-06(四):deck_page 加檔名序號 fallback(影片截圖無內印頁碼時,補
  時序約束,避免 Haiku 無序約束把圖放亂 + clamp 堆疊);antigravity 節流時
  Opus-fallback 補描述。動機:day1 第 7 場實戰。
- 2026-07-06(三):S6.5 改逐頁圖片載入(多場書整本大但每頁不大);S6.11 對
  執行者已複核的低分離題圖降警告;insert_images deck_page 單調小違序改確定性
  clamp;S6.11 多場書合併所有相關 session 的 image_notes。
- 2026-07-06:新增 § S4.5.12 重複圖去重(dedupe_images.py,dHash+描述雙訊號
  AND 閘)與 § S6.12 audit(孤兒圖/md5 重複圖=fail、dHash 近似=警告)。
  動機:genai2026-day1 影片截圖 51 張含 8 組相鄰幀重複;另 892/603 章節卡
  證明單靠影像指紋會誤刪同版型不同內容。
- 2026-07-19:新增 § S4.5.13 場次狀態分類與收斂。新工具:`classify_session.py`
  (確定性 A/B/C 分類,分類後停等人工確認)、`build_book_master.py`(取代寫死的
  `build_genai2026_day1/day2.py`,A concat-demote / B split-promote 都經同一
  `emit_canonical` → 骨架位元等價)、`step45_converge.py`(dry-run 收斂 loop,
  deploy 前硬檢 `session==toc==##`)。`publish_goodedunote.sh` 加 `DRY_RUN=1`。
  § S4.5.11 補四角色鏈對映(Codex 審位置 tail / Haiku 驅動 apply / Opus 驗;規劃未實跑)。
  動機:一檔多講者(BIM_MCP_7,State B)無工具處理、直接 `--multipage` 會吞講者 `#`、
  爆成小節頁、丟主持人開場;與拆檔(State A)出版不一致。收斂到同一 canonical master
  即一致。dry-run 測試:B 端到端綠;A 結構收斂已證,實跑前須先攤放各 session 圖片。
- 2026-07-23:新增 § S4.5.14 座談對談歸屬與順序檢核(D1 歸屬/D2 時序+筆記覆蓋/D3 混併警告)與 § S6.13 audit。新工具:`dialogue_check.py`(確定性,LIS 順序率、罕見 n-gram anchor)。起因:2026-07-22 兩場座談出版丟講者歸屬、時序被主題化重排。同步:qaqc_core_rules § R2.1 多講者專則、§ R8.2 座談順序不動。
- 2026-08-09:新增 § S6.14 連結語法殘留(雙側守門:prepublish_gate 出版前擋、publish_qaqc 出版後 audit)。起因:COSCUP Day 2 要把簡報網址補進內文時查出 `md_to_html.inline_md()` 不支援 `[文字](網址)`,會渲染成字面文字,且前後皆無檢查。同步:本檔 § S6.14 條款與 § S6.10 清單、`scripts/prepublish_gate.py`、`scripts/publish_qaqc.py`。既有 6 本 master 與 10 本已出版書實測零命中,零誤擋。
- 2026-09-02:§ S6.11 記入 **spec_gap(尚未修)** —— State A 含圖書的 S6.11 圖文相關性與 S6.11.c 順序檢核會**靜默跳過**:§ S4.5.13 的 `sK-` 跨場前綴只作用在 master/部署檔,`image_notes.json` 仍存裸檔名,導致 `slug in sess.parent.name` 與 `_notes_match_slug()` 兩條選取條件皆為 False(實測 bim-mcp-8 兩場交集皆 0)。修時須一併處理「notes 合併鍵碰撞」(各場裸 `page-NN.png`,bim-mcp-8 場 01/02 有 27 個同名鍵互蓋)與「`endswith` 一對多」。在修好前,含圖 State A 書的實際把關者是 `prepublish_gate` (3b/3c)(對 publish.md 無條件跑、`_SEQ_RE` + `_deck_family` 不受前綴影響)。起因:mcp8-02 貼 27 張簡報出版後 audit 全綠,核對才發現那兩項沒真的驗到。
- 2026-09-02:`md_to_html` 修補述框內的 **HTML 註解與 `---`** —— 框內 `> <!-- ▍補述插入點:… -->` 原本被 `esc()` 跳脫成可見文字,把內部 TODO 漏到公開頁面;框內 `---` 渲染成字面 `<p>---</p>`。兩者頂層皆已正確處理,只有巢狀在 blockquote 內漏掉(新增 `HTML_COMMENT_Q`,頂層那條刻意維持嚴格以免框首註解把 blockquote 切成兩個)。同類問題:`normalize_punctuation._HTML_COMMENT_RE` 不接受前導 `>`,會把 `<!--` 轉成 `<！--` 使註解失效 —— 這也是 `prepublish_gate` 對該檔報「2 處半形標點未轉」卻無法安全自動修的原因,一併修正。`payload_nws` 的計數尺刻意不動(改了會掀開表格分隔列/圍欄標記的既有量測不對稱,保留率跳到 100.68%)。
- 2026-11-22:§ S4.5.11 新增「配額用盡後備」(Haiku 描述 / Sonnet 校位與補翻;`describe_images.py --list-pending / --import-dir`)。只在 Antigravity 429 時啟用,預設仍是 Hydrogen。
- 2026-11-22:§ S4.5.11 圖片 stage **全面改用 Gemini 4 Hydrogen**(`agy models` 新上架 `gemini-4-hydrogen-{low,medium,high,xhigh}`)。描述:`describe_images.py` 預設 `gemini-4-hydrogen-medium`,取代 2026-11 的三向分工(Sonnet OCR / Haiku 聽眾 / Codex terra 講者)分批任務。逐張三立場校位:新增 `anchor_review.py review`(agy headless 逐張開圖、單張 R2/R3 當場退件重問、逐張落盤可續跑、連續 3 張熔斷),取代 Sonnet 分組 subagent(那種分批曾兩組未開圖交差);`merge` R1–R5 機械驗收不變。實測 CS329Z lec1 對照:描述 ~20 s/張、覆核 ~12 s/張,與先前 Sonnet 覆核一致(±1 行)。另記 agy 旗標地雷:`-p` 必須放最後。
