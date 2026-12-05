#!/usr/bin/env python3
"""
md_to_html.py — cleaned.md → 分頁式 HTML 逐字稿(致敬波隆納 transcript.html 質感)。

兩種輸出:
  預設(單頁 SPA):一個 .html,首頁卡片以 #session-N hash 切換視圖。
  --multipage <outdir>:輸出 index.html(封面 hero + 章節卡片→session-N.html)
      與每場各一頁 session-N.html;**每頁有自己的 OG 預覽圖(該場第一張圖,無圖則用封面)**。
      → 解法:hash #fragment 無法做「各章節各自的社群預覽」,必須每場獨立網址 + 各自 og:image。

圖片(Markdown):整行 ![](img) → 大圖;多張同行 → 並排;佔位 alt 抑制;字數 QAQC 排除圖片語法。
封面 --cover <img>:放在首頁「選擇章節」標題上方,並作為網頁(及無圖章節)的預設 OG 預覽圖。

用法:
  單頁  : md_to_html.py <md> <workdir> <out.html> [--cover IMG] [--base-url URL] [--tagline ..] [--footer ..]
  多頁  : md_to_html.py <md> <workdir> <outdir> --multipage --base-url https://goodedunote.web.app/<slug>/ [--cover IMG] ...
"""
import sys, json, re, html, argparse
from pathlib import Path

IMG_INLINE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_PLACEHOLDER_ALT = ("", "alt text", "alt", "image", "photo", "圖", "圖片")
_VIDEO_EXTS = (".mp4", ".mov")


def _is_video(src):
    """src 是否為影片檔(依副檔名,忽略 querystring)。"""
    return src.strip().lower().rsplit("?", 1)[0].endswith(_VIDEO_EXTS)


def _video_figure(alt, src):
    """把 ![caption|poster=xxx.jpg|portrait|loop](file.mp4) 轉成點擊播放的 <video> figure。
    poster= 必填(缺封面的影片不得進發布);portrait 加直向壓高 class;
    loop = 無聲示範片段:自動播放 + 循環(瀏覽器只允許 muted 的 autoplay)。"""
    parts = [p.strip() for p in alt.split("|")]
    caption = parts[0] if parts else ""
    poster, portrait, loop = "", False, False
    for p in parts[1:]:
        if p.lower().startswith("poster="):
            poster = p.split("=", 1)[1].strip()
        elif p.lower() == "portrait":
            portrait = True
        elif p.lower() == "loop":
            loop = True
    if not poster:
        raise SystemExit(f"[md_to_html] 影片缺少 poster= metadata,拒絕發布:{src}")
    cls = "kc-video portrait" if portrait else "kc-video"
    cap = "" if caption.lower() in _PLACEHOLDER_ALT else f'\n        <figcaption>{esc(caption)}</figcaption>'
    attrs = "autoplay muted loop playsinline preload=\"auto\"" if loop else "controls preload=\"metadata\" playsinline"
    return (f'      <figure class="{cls}">\n'
            f'        <video {attrs} poster="{esc(poster)}">\n'
            f'          <source src="{esc(src)}" type="video/mp4">\n'
            f'          您的瀏覽器不支援 HTML5 影片。\n'
            f'        </video>{cap}\n'
            f'      </figure>')

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+TC:wght@400;600;700&family=Noto+Sans+TC:wght@400;500;700&display=swap');
body { background:#fdfbf7; color:#2d2a26; font-family:'Noto Serif TC',serif; line-height:1.9; }
.ui { font-family:'Noto Sans TC',sans-serif; }
.view { display:none; }
.view.active { display:block; animation:fade .25s ease; }
@keyframes fade { from{opacity:0; transform:translateY(6px);} to{opacity:1; transform:none;} }
.prose h2 { color:#b34a2f; margin-top:2.5rem; border-left:5px solid #e0a892; padding-left:1rem; font-weight:700; }
.prose h3 { color:#c2683f; margin-top:2.25rem; font-weight:600; }
.prose p { margin-bottom:1.4rem; text-align:justify; }
.kc-meta { color:#8a8178; font-size:.95rem; }
.dropcap::first-letter { float:left; font-size:3.4rem; line-height:1; padding-right:.5rem; font-weight:700; color:#b34a2f; }
.chip { background:#b34a2f; color:#fff; font-variant-numeric:tabular-nums; }
.card { transition:.18s; }
.card:hover { background:#f6efe6; transform:translateY(-1px); box-shadow:0 6px 18px -10px rgba(120,60,40,.4); }
.btn { font-family:'Noto Sans TC',sans-serif; border:1px solid #e0c4b6; color:#b34a2f; border-radius:9999px; transition:.18s; }
.btn:hover { background:#b34a2f; color:#fff; border-color:#b34a2f; }
.hero { margin:1.5rem 0 2rem; }
.hero img { display:block; width:100%; height:auto; border-radius:16px; box-shadow:0 12px 32px -16px rgba(80,40,25,.55); }
.prose blockquote { margin:1.6rem 0; padding:.9rem 1.1rem; background:#f7f1e8; border-left:4px solid #e0a892; border-radius:0 8px 8px 0; }
.prose blockquote p { margin:0 0 .5rem; text-align:left; font-size:.94rem; color:#4a423a; }
.prose blockquote p:last-child { margin-bottom:0; }
.prose ul { margin:1.2rem 0 1.4rem 1.4rem; list-style:disc; }
.prose ul li { margin-bottom:.5rem; }
.kc-tablewrap { overflow-x:auto; margin:1.6rem 0; }
.kc-tablewrap table { border-collapse:collapse; width:100%; font-size:.88rem; }
.kc-tablewrap th, .kc-tablewrap td { border:1px solid #e4d8ca; padding:.45rem .7rem; text-align:left; vertical-align:top; }
.kc-tablewrap th { background:#f3ebe0; font-weight:700; color:#8a3f28; }
.prose code { background:#efe7dc; padding:.1rem .35rem; border-radius:4px; font-size:.86em; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; color:#7a3a24; word-break:break-all; }
.prose a { color:#a8442a; text-decoration:underline; text-underline-offset:2px; }
.prose a:hover { color:#7a3a24; }
.prose pre { background:#2d2a26; color:#f1e8dc; padding:.9rem 1.1rem; border-radius:8px; overflow-x:auto; margin:1.5rem 0; font-size:.84rem; line-height:1.65; }
.prose pre code { background:none; color:inherit; padding:0; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; word-break:normal; white-space:pre; }
.kc-hr { border:0; border-top:1px solid #e4d8ca; margin:2.2rem 0; }
.kc-fig { margin:1.8rem 0; text-align:center; }
.kc-fig img { display:block; max-width:100%; height:auto; margin:0 auto; border-radius:12px; box-shadow:0 8px 24px -14px rgba(80,40,25,.5); }
.kc-fig figcaption { margin-top:.6rem; font-size:.85rem; color:#9c8e82; }
.kc-inline { display:inline-block; max-width:100%; height:auto; border-radius:8px; vertical-align:middle; margin:.2rem; }
.kc-row { display:flex; flex-wrap:wrap; gap:.6rem; margin:1.8rem 0; }
.kc-row img { flex:1 1 0; min-width:140px; max-width:100%; height:auto; border-radius:12px; box-shadow:0 8px 24px -14px rgba(80,40,25,.5); object-fit:cover; }
.kc-video { margin:1.8rem auto; text-align:center; }
.kc-video video { display:block; width:100%; max-width:100%; height:auto; margin:0 auto; background:#000; border-radius:12px; box-shadow:0 8px 24px -14px rgba(80,40,25,.5); }
.kc-video.portrait video { width:auto; max-width:100%; max-height:min(78vh,820px); object-fit:contain; }
.kc-video figcaption { margin-top:.6rem; font-size:.85rem; color:#9c8e82; }
html { scroll-behavior:smooth; }
</style>"""


def esc(s):
    return html.escape(s, quote=False)


def og_block(title, desc, image, url):
    m = [f'<meta property="og:type" content="article">',
         f'<meta property="og:title" content="{html.escape(title, quote=True)}">',
         f'<meta name="twitter:card" content="summary_large_image">']
    if desc:  m.append(f'<meta property="og:description" content="{html.escape(desc, quote=True)}">')
    if url:   m.append(f'<meta property="og:url" content="{html.escape(url, quote=True)}">')
    if image: m += [f'<meta property="og:image" content="{html.escape(image, quote=True)}">',
                    f'<meta name="twitter:image" content="{html.escape(image, quote=True)}">']
    return "\n".join(m)


# ── GA4 埋點 ────────────────────────────────────────────────────────────────
# goodedunote 專案的 GA4 measurement ID(與 workshop/board/firebase-config.js 同一組)。
# content_group 從 pathname 第一段取 slug,GA4 內建維度,不需另外註冊自訂維度。
# 這裡是全站唯一的 <head> 產出點;既有已產出的 HTML 由 scripts/inject_ga.py 補。
GA_ID = "G-LKR918VC0S"
GA_SNIPPET = """<!-- GA4 · goodedunote -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-LKR918VC0S"></script>
<script>
window.dataLayer = window.dataLayer || [];
function gtag(){dataLayer.push(arguments);}
gtag('js', new Date());
gtag('config', 'G-LKR918VC0S', {
  content_group: (location.pathname.split('/').filter(Boolean)[0] || 'home')
});
</script>"""


def head(title, og):
    return (f'<!DOCTYPE html>\n<html lang="zh-TW">\n<head>\n<meta charset="UTF-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
            f'<title>{esc(title)}</title>\n{og}\n{GA_SNIPPET}\n<script src="https://cdn.tailwindcss.com"></script>\n{CSS}\n</head>\n')


_URL_RE = re.compile(r'https?://[^\s<>"\'）)，。、；！？【】「」『』]+')


def _linkify(m):
    u = m.group(0)
    tail = ""
    while u and u[-1] in ".,;)":          # 尾隨標點/括號不算 URL 一部分
        tail = u[-1] + tail
        u = u[:-1]
    return f'<a href="{u}" target="_blank" rel="noopener noreferrer">{u}</a>{tail}'


_CODE_RE = re.compile(r"`([^`]+)`")
# [文字](網址) —— 排除圖片 ![..](..)(圖片走 render_blocks 那條路)
_MDLINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _mdlink(m):
    return (f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">'
            f'{m.group(1)}</a>')


def inline_md(text):
    """`code` → <code>;[文字](網址) → <a>;**bold** → <strong>;裸 http(s) URL → 可點超連結。
    esc() 之後再呼叫。**順序有意義**:行內碼最先(路徑不該被當連結)、markdown 連結次之
    (2026-09-01 加入),最後才是裸網址 autolink —— 反過來的話 `](url)` 裡的網址會先被
    linkify,產生巢狀 <a>。
    URL 自動連結:讓逐字稿裡貼的網址讀者能直接點(esc 後圖片 src 是 .png,不會被誤連)。
    用 [^*]+ 限制不跨越下一個 *,避免吃進巢狀。"""
    text = _CODE_RE.sub(r"<code>\1</code>", text)
    # markdown 連結先抽成哨符 —— 只調換順序**不夠**:mdlink 產生的
    # `<a href="https://…">` 裡那段網址,之後的裸網址 autolink 還是會再吃一次,
    # 變成 `<a href="<a href=…">`,屬性文字整片露在畫面上(2026-09-01 實例)。
    slots: list[str] = []

    def _stash(m):
        slots.append(_mdlink(m))
        return f"\x00{len(slots) - 1}\x00"

    text = _MDLINK_RE.sub(_stash, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = _URL_RE.sub(_linkify, text)
    return re.sub(r"\x00(\d+)\x00", lambda m: slots[int(m.group(1))], text)


HTML_COMMENT = re.compile(r"^\s*<!--.*-->\s*$")
# 補述層的插入點標記常寫在框內(`> <!-- … -->`)。頂層那條刻意不放寬 —— 放寬會讓
# 框首的註解在外層就被吃掉、把一個 blockquote 切成兩個;框內的由下面的 inner loop
# 自行處理(2026-09-02 實例:mcp8-02 補述層的 TODO 被 esc() 漏到公開頁面上)。
HTML_COMMENT_Q = re.compile(r"^(?:\s*>)*\s*<!--.*-->\s*$")
TABLE_SEP = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
FENCE = re.compile(r"^\s*```")


def _table_cells(s):
    return [c.strip() for c in s.strip().strip("|").split("|")]


def _render_table(seq, k, get):
    """從 seq[k] 起吃掉一張表(表頭 + `|---|` 分隔列 + 資料列)。
    `get(line)` 把原始行轉成「表格文字」(blockquote 內要先剝掉 `>`)。
    回傳 (html, 新的 k, 這張表的 payload 字數)。"""
    head = _table_cells(get(seq[k])); k += 2
    rows, chars = [], sum(payload_nws(c) for c in head)
    while k < len(seq) and get(seq[k]).lstrip().startswith("|"):
        r = _table_cells(get(seq[k]))
        rows.append(r); chars += sum(payload_nws(c) for c in r); k += 1
    th = "".join(f"<th>{inline_md(esc(c))}</th>" for c in head)
    tb = "".join("<tr>" + "".join(f"<td>{inline_md(esc(c))}</td>" for c in r) + "</tr>"
                 for r in rows)
    return (f'<div class="kc-tablewrap"><table><thead><tr>{th}</tr></thead>'
            f'<tbody>{tb}</tbody></table></div>', k, chars)


def _render_list(seq, k, get):
    """從 seq[k] 起吃掉連續 `- ` 行。回傳 (html, 新的 k, payload 字數)。"""
    items, chars = [], 0
    while k < len(seq) and get(seq[k]).lstrip().startswith("- "):
        body = get(seq[k]).lstrip()[2:].strip()
        items.append(f"<li>{inline_md(esc(body))}</li>")
        chars += payload_nws(body); k += 1
    return "<ul>" + "".join(items) + "</ul>", k, chars


def payload_nws(s):
    """行的「內容」非空白字元數 —— 剝掉結構標記(`>`、`- `、表格 `|`、`---`、HTML 註解)
    後再數。render_blocks 的 para_chars 與 main() 的 md_chars 共用同一把尺,
    否則含補述層/表格的書會出現假性保留率下降(E1 同口徑原則)。"""
    s = IMG_INLINE.sub("", s)
    if HTML_COMMENT.match(s) or s.strip() == "---" or TABLE_SEP.match(s) or FENCE.match(s):
        return 0
    s = re.sub(r"^(?:\s*>)+", "", s)
    s = re.sub(r"^\s*-\s", "", s)
    s = s.replace("|", "")
    return len(re.sub(r"\s", "", s))


def render_blocks(lines_iter, first_in_sec_start=True):
    """把段落/圖片/引用/表格/清單 lines 轉成 article 內 HTML;
    回傳 (blocks_html_list, para_chars, first_img_src)。"""
    blocks, para_chars, first_img, first_in = [], 0, None, first_in_sec_start
    seq = list(lines_iter)
    k = 0
    while k < len(seq):
        s = seq[k]
        # 圍欄碼 ```lang … ``` → <pre><code>。內容只 esc()、**不套 inline_md**
        # (指令裡的 * 與 [ 不得被當 markdown);首行語言標記丟棄。
        if FENCE.match(s):
            k += 1
            buf = []
            while k < len(seq) and not FENCE.match(seq[k]):
                buf.append(seq[k]); para_chars += payload_nws(seq[k]); k += 1
            k += 1                      # 跳過收尾 ```
            blocks.append('      <pre><code>' + esc("\n".join(buf)) + '</code></pre>')
            first_in = False
            continue
        # HTML 註解(補述層區塊標記)不輸出
        if HTML_COMMENT.match(s):
            k += 1; continue
        # 分隔線
        if s.strip() == "---":
            blocks.append('      <hr class="kc-hr">'); k += 1; continue
        # 引用區塊:連續 `>` 行收成一個 <blockquote>,內部每行一個 <p>
        if s.lstrip().startswith(">"):
            inner, run = [], []

            def _flush_run():
                """連續非空 `>` 行併成同一個 <p>(以 <br> 保留斷行)。
                markdown 的 blockquote 語意本來就是「空 `>` 才分段」;更關鍵的是
                **粗體跨行**(補述框常把一句話斷成兩行)只有在併行後才配得起來 ——
                逐行渲染會讓 `**` 原封留在畫面上(§ S6.6)。"""
                if not run:
                    return
                joined = inline_md(esc("\n".join(run))).replace("\n", "<br>")
                inner.append(f'<p>{joined}</p>')
                run.clear()

            while k < len(seq) and seq[k].lstrip().startswith(">"):
                body = seq[k].lstrip()[1:].strip()
                # 圍欄碼可巢狀在補述框內(框裡放可複製的指令)。剝掉 `>` 後若是 ```,
                # 就在 <blockquote> 內收成 <pre><code>,而不是逐行 <p>。
                if body.startswith("```"):
                    _flush_run()
                    k += 1
                    buf = []
                    while k < len(seq) and seq[k].lstrip().startswith(">"):
                        inner_body = seq[k].lstrip()[1:]
                        if inner_body.strip().startswith("```"):
                            k += 1
                            break
                        buf.append(inner_body[1:] if inner_body.startswith(" ") else inner_body)
                        para_chars += payload_nws(inner_body)
                        k += 1
                    inner.append('<pre><code>' + esc("\n".join(buf)) + '</code></pre>')
                    continue
                _q = lambda x: x.lstrip()[1:].lstrip()      # 剝掉 `>` 後的表格文字
                # 補述框內的表格:表頭 + `|---|` 分隔列
                if (body.startswith("|") and k + 1 < len(seq)
                        and seq[k + 1].lstrip().startswith(">")
                        and TABLE_SEP.match(_q(seq[k + 1]))):
                    _flush_run()
                    html_, k, chars = _render_table(seq, k, _q)
                    inner.append(html_); para_chars += chars
                    continue
                # 補述框內的清單
                if body.startswith("- "):
                    _flush_run()
                    html_, k, chars = _render_list(seq, k, _q)
                    inner.append(html_); para_chars += chars
                    continue
                # 框內 HTML 註解(補述插入點標記)丟棄 —— 不丟會被 esc() 跳脫成
                # `&lt;!-- … --&gt;` 的可見文字,把內部 TODO 漏到公開頁面上。
                if HTML_COMMENT_Q.match(body):
                    _flush_run(); k += 1; continue
                # 框內分隔線(頂層已支援,框內漏掉會渲染成字面 `---`)
                if body.strip() == "---":
                    _flush_run(); inner.append('<hr class="kc-hr">'); k += 1; continue
                if body:
                    run.append(body)
                    para_chars += payload_nws(body)
                else:                       # `>` 空行 = 段落分隔
                    _flush_run()
                k += 1
            _flush_run()
            blocks.append('      <blockquote>' + "".join(inner) + '</blockquote>')
            first_in = False
            continue
        # 表格:表頭 + 分隔列 + 資料列
        if s.lstrip().startswith("|") and k + 1 < len(seq) and TABLE_SEP.match(seq[k + 1]):
            html_, k, chars = _render_table(seq, k, lambda x: x)
            para_chars += chars
            blocks.append("      " + html_)
            first_in = False
            continue
        # 無序清單:連續 `- ` 行收成一個 <ul>
        if s.lstrip().startswith("- "):
            html_, k, chars = _render_list(seq, k, lambda x: x)
            para_chars += chars
            blocks.append("      " + html_)
            first_in = False
            continue
        k += 1
        if s.startswith("### "):
            blocks.append(f'      <h3>{inline_md(esc(s[4:].strip()))}</h3>'); continue
        if s.startswith("## "):  # 單篇連續模式:## 是文章內段落標題(h2),不是分頁邊界
            blocks.append(f'      <h2>{inline_md(esc(s[3:].strip()))}</h2>'); continue
        imgs = IMG_INLINE.findall(s)
        remainder = re.sub(r"[·、,，.\s]+", "", IMG_INLINE.sub("", s))
        if imgs and remainder == "":
            # 影片:單一 .mp4/.mov 媒體行 → 點擊播放 <video>(不設為 OG 首圖,OG 只用靜圖)
            if len(imgs) == 1 and _is_video(imgs[0][1]):
                blocks.append(_video_figure(imgs[0][0], imgs[0][1])); continue
            if first_img is None: first_img = imgs[0][1]
            if len(imgs) == 1:
                alt, src = imgs[0]
                cap = "" if alt.strip().lower() in _PLACEHOLDER_ALT else f'<figcaption>{esc(alt.strip())}</figcaption>'
                blocks.append(f'      <figure class="kc-fig"><img src="{src}" alt="{esc(alt)}" loading="lazy">{cap}</figure>')
            else:
                cells = "".join(f'<img src="{src}" alt="{esc(alt)}" loading="lazy">' for alt, src in imgs)
                blocks.append(f'      <div class="kc-row">{cells}</div>')
            continue
        # 整行單星號斜體(場次副標 `*Stanford … · 日期｜講者*`)→ <em>,不吃 dropcap、不消耗 first_in
        # (2026-12-05:先前渲染成字面 * 且被 dropcap 放大成「*S」;只處理整行,行內單 * 不動)
        m_meta = re.fullmatch(r"\*([^*\n]+)\*", s.strip())
        if m_meta:
            blocks.append(f'      <p class="kc-meta"><em>{inline_md(esc(m_meta.group(1).strip()))}</em></p>')
            para_chars += len(re.sub(r"\s", "", m_meta.group(1)))
            continue
        # 若段落以 **bold** 開頭(speaker label,例如 Q&A 的 **Q(主持人)**:...),
        # 跳過 dropcap — 否則 ::first-letter 會把 * 也吃進去,放大成怪相
        use_dropcap = first_in and not s.lstrip().startswith("**")
        cls = ' class="dropcap"' if use_dropcap else ""
        first_in = False
        txt = IMG_INLINE.sub(lambda m: f'<img class="kc-inline" src="{m.group(2)}" alt="{esc(m.group(1))}" loading="lazy">', esc(s))
        txt = inline_md(txt)
        blocks.append(f"      <p{cls}>{txt}</p>")
        para_chars += len(re.sub(r"\s", "", IMG_INLINE.sub("", s)))
    return blocks, para_chars, first_img


def parse(md_path):
    lines = Path(md_path).read_text(encoding="utf-8").splitlines()
    h1, subtitle, sessions, cur = "完整逐字稿", "", [], None
    preamble = []
    for ln in lines:
        s = ln.rstrip()
        if not s.strip(): continue
        if s.startswith("# ") and not s.startswith("## "): h1 = s[2:].strip(); continue
        if s.startswith("*") and s.endswith("*") and len(s) > 2 and not subtitle: subtitle = s.strip("*").strip(); continue
        if s.startswith("## "): cur = {"title": s[3:].strip(), "lines": []}; sessions.append(cur); continue
        # 第一個 ## 之前的正文(來源/方法前言)= front-matter,不另成章節,
        # 否則會多生一個空標題 session,讓章節數比 toc 多一頁、index 連結錯位。
        if cur is None: preamble.append(s); continue
        cur["lines"].append(s)
    if not sessions and preamble:  # 整份沒有任何 ## → 全文當單一章節(單頁 fallback,行為不變)
        sessions.append({"title": "", "lines": preamble})
    return h1, subtitle, sessions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("md"); ap.add_argument("workdir"); ap.add_argument("out")
    ap.add_argument("--tagline", default="完整逐字稿 · 零省略")
    ap.add_argument("--footer", default="完整逐字稿排版存檔 · 零省略,全程無摘要。")
    ap.add_argument("--cover", default="")
    ap.add_argument("--base-url", default="")
    ap.add_argument("--multipage", action="store_true")
    ap.add_argument("--single", action="store_true",
                    help="單篇連續模式:整場一頁到底(## → 文章內 h2 段落標題,無章節卡/無下一個)。"
                         "用於單一講者的一場分享(見 prompts/publish_qaqc.md § S4.5 拆分決策)。"
                         "out 視為目錄,只寫 index.html。")
    ap.add_argument("--back-anchor", default="shelves",
                    help="回到時要 scroll 到的 anchor(預設 shelves);讀書會書用 shelf-reading,公開活動用 shelf-public,研討會用 shelf-seminar")
    ap.add_argument("--back-label", default="書架",
                    help="回到按鈕的文字(會帶『← 回到』前綴);例如:讀書會書架、公開活動書架、研討會書架")
    a = ap.parse_args()

    h1, subtitle, sessions = parse(a.md)
    # toc.json 只有 multipage 需要(章節卡);單篇連續模式不需要 → 缺檔容忍
    _toc_path = Path(a.workdir, "toc.json")
    toc = json.loads(_toc_path.read_text(encoding="utf-8")) if _toc_path.is_file() else []
    n = len(sessions)
    base = a.base_url.rstrip("/") + "/" if a.base_url else ""
    cover_abs = (base + a.cover) if (a.cover and base) else (a.cover or "")

    # 預先算每場 blocks + 第一張圖
    built = []
    total_chars = 0
    for sess in sessions:
        blocks, pc, fimg = render_blocks(sess["lines"])
        total_chars += pc
        built.append({"blocks": blocks, "first_img": fimg})

    def hero_html():
        return (f'  <div class="hero"><img src="{a.cover}" alt="{esc(h1)}"></div>\n' if a.cover else "")

    def header_html():
        return (f'  <header class="mb-6 text-center">\n'
                f'    <h1 class="text-3xl md:text-4xl font-bold mb-3">{esc(h1)}</h1>\n'
                f'    <p class="text-stone-500 italic">{esc(subtitle)}</p>\n'
                f'    <div class="ui mt-5 flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs font-bold text-stone-400 tracking-widest uppercase">\n'
                f'      <span>{total_chars:,} 字逐字稿</span><span>•</span><span>{n} 個章節</span><span>•</span><span>{esc(a.tagline)}</span>\n'
                f'    </div>\n  </header>\n')

    def cards_html(href_fn):
        out = []
        for i, r in enumerate(toc):
            out.append(
                f'      <a href="{href_fn(i+1)}" class="card block rounded-xl border border-stone-200 bg-white/60 p-4 flex gap-4 items-start no-underline">'
                f'<span class="chip ui text-xs rounded px-2 py-1 mt-0.5 whitespace-nowrap">{esc(r.get("time",""))}</span>'
                f'<span class="flex-1"><span class="block font-bold text-stone-700 text-lg">{esc(r["talk"])}</span>'
                f'<span class="ui block text-sm text-stone-500 mt-0.5">{esc(r.get("speakers",""))}</span></span>'
                f'<span class="ui text-stone-300 text-2xl leading-none mt-1">›</span></a>')
        return "\n".join(out)

    def chapters_section(href_fn):
        return (f'{hero_html()}'
                f'    <h2 class="ui text-sm font-bold tracking-widest text-stone-400 uppercase mb-4">選擇章節 · Chapters</h2>\n'
                f'    <div class="space-y-3">\n{cards_html(href_fn)}\n    </div>\n')

    def session_meta(i):
        return toc[i] if i < len(toc) else {"time": "", "talk": sessions[i]["title"], "speakers": ""}

    def session_head_block(i):
        m = session_meta(i)
        return (f'      <div class="ui mb-6 pb-5 border-b border-stone-200">'
                f'<span class="chip text-xs rounded px-2 py-1">{esc(m.get("time",""))}</span>'
                f'<h2 class="text-2xl font-bold text-stone-800 mt-3" style="border:0;padding:0;margin-top:.75rem;">{esc(m["talk"])}</h2>'
                f'<p class="text-sm text-stone-500 mt-1">{esc(m.get("speakers",""))}</p></div>')

    # 統一授權聲明(雙軌:程式碼 MIT / 內容 CC BY 4.0 / 講者話語講者保留)
    # 細節見 NOTICE 與 LICENSE-CONTENT
    license_line = ('<p class="mt-3 text-xs" style="color:#a8a094;letter-spacing:0.04em;">'
                    '程式碼 MIT · 站台文案與筆記 '
                    '<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer" '
                    'style="border-bottom:1px solid currentColor;">CC BY 4.0</a>'
                    ' · 講者話語著作權歸各場講者個人'
                    '</p>')
    footer = (f'  <footer class="ui mt-20 pt-10 border-t border-stone-200 text-center text-stone-400 text-sm">'
              f'<p>{esc(a.footer)}</p>{license_line}</footer>\n')

    # 回到該書所屬書架那一段(不是 hero,也不是不分書架的整個圖書館)
    back_href = f"../#{a.back_anchor}" if a.back_anchor else "../"
    back_text = f"← 回到{a.back_label}"
    lib_btn = (f'      <a href="{back_href}" class="btn ui inline-flex items-center px-3 py-1 text-xs" '
               f'style="color:#9a8678;border-color:#d4c0b3;">{esc(back_text)}</a>\n')
    session_top_bar = ('      <div class="flex items-center gap-3 mb-8">\n'
                       f'{lib_btn}'
                       '        <a href="index.html" class="btn ui inline-flex items-center px-4 py-2 text-sm">← 回到選擇</a>\n'
                       '      </div>\n')

    if a.single:
        # ── 單篇連續(單一講者的一場分享:整場一頁,## → 文章內 h2,無章節卡/無下一個)──
        outdir = Path(a.out); outdir.mkdir(parents=True, exist_ok=True)
        body_lines = []
        for ln in Path(a.md).read_text(encoding="utf-8").splitlines():
            t = ln.rstrip()
            if not t.strip():
                continue
            if t.startswith("# ") and not t.startswith("## "):
                continue  # H1 已進 header
            if t.startswith("*") and t.endswith("*") and len(t) > 2 and t.strip("*").strip() == subtitle:
                continue  # 副標已進 header
            body_lines.append(t)
        blocks, total_chars, _ = render_blocks(body_lines)
        n = sum(1 for b in blocks if b.lstrip().startswith("<h2"))
        og = og_block(h1, subtitle, cover_abs, base or "")
        header = (f'  <header class="mb-6 text-center">\n'
                  f'    <h1 class="text-3xl md:text-4xl font-bold mb-3">{esc(h1)}</h1>\n'
                  f'    <p class="text-stone-500 italic">{esc(subtitle)}</p>\n'
                  f'    <div class="ui mt-5 flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs font-bold text-stone-400 tracking-widest uppercase">\n'
                  f'      <span>{total_chars:,} 字</span><span>•</span><span>{esc(a.tagline)}</span>\n'
                  f'    </div>\n  </header>\n')
        parts = [head(h1, og), '<body>\n<div class="max-w-3xl mx-auto px-6 py-12" id="top">\n',
                 f'      <div class="mb-6">{lib_btn}      </div>\n',
                 hero_html(), header,
                 '    <article class="prose prose-stone mx-auto">\n', "\n".join(blocks),
                 '\n    </article>\n', footer, '</div>\n</body>\n</html>\n']
        (outdir / "index.html").write_text("".join(parts), encoding="utf-8")
        out_desc = f"{outdir}/index.html"
    elif not a.multipage:
        # ── 單頁 SPA ──
        og = og_block(h1, subtitle, cover_abs, base or "")
        parts = [head(h1, og), '<body>\n<div class="max-w-3xl mx-auto px-6 py-12" id="top">\n']
        parts.append(f'  <section class="view" id="home">\n'
                     f'      <div class="mb-6">{lib_btn}      </div>\n'
                     f'{header_html()}{chapters_section(lambda i: f"#session-{i}")}'
                     f'    <p class="ui text-xs text-stone-400 mt-6 text-center">點任一章節進入完整逐字內容。</p>\n  </section>\n')
        for i, b in enumerate(built):
            nxt = (f'      <a href="#session-{i+2}" class="btn ui px-4 py-2 text-sm">下一個:{esc(session_meta(i+1)["talk"])} →</a>' if i+1 < n else "")
            parts.append(
                f'  <section class="view" id="session-{i+1}">\n'
                f'      <div class="flex items-center gap-3 mb-8">\n{lib_btn}'
                f'        <a href="#home" class="btn ui inline-flex items-center px-4 py-2 text-sm">← 回到選擇</a>\n      </div>\n'
                f'{session_head_block(i)}\n    <article class="prose prose-stone mx-auto">\n' + "\n".join(b["blocks"]) +
                f'\n    </article>\n    <div class="mt-12 pt-8 border-t border-stone-200 flex flex-wrap gap-3 justify-between items-center">\n'
                f'      <a href="#home" class="btn ui inline-flex items-center px-4 py-2 text-sm">← 回到選擇</a>\n{nxt}\n    </div>\n  </section>\n')
        parts.append(footer + '</div>\n<script>\nfunction sv(id){var v=document.querySelectorAll(".view");var t=document.getElementById(id)||document.getElementById("home");v.forEach(function(x){x.classList.remove("active")});t.classList.add("active");window.scrollTo(0,0);}\nfunction r(){sv((location.hash||"#home").slice(1));}\naddEventListener("hashchange",r);addEventListener("DOMContentLoaded",r);\n</script>\n</body>\n</html>\n')
        Path(a.out).write_text("".join(parts), encoding="utf-8")
        out_desc = a.out
    else:
        # ── 多頁:index + 每場一頁,各自 OG ──
        outdir = Path(a.out); outdir.mkdir(parents=True, exist_ok=True)
        # index.html
        og = og_block(h1, subtitle, cover_abs, base or "")
        idx = [head(h1, og), '<body>\n<div class="max-w-3xl mx-auto px-6 py-12">\n',
               f'      <div class="mb-6">{lib_btn}      </div>\n',
               header_html(),
               chapters_section(lambda i: f"session-{i}.html"),
               '    <p class="ui text-xs text-stone-400 mt-6 text-center">點任一章節進入完整逐字內容。</p>\n', footer, '</div>\n</body>\n</html>\n']
        (outdir / "index.html").write_text("".join(idx), encoding="utf-8")
        # 每場一頁
        for i, b in enumerate(built):
            m = session_meta(i)
            og_img = (base + b["first_img"]) if (b["first_img"] and base) else cover_abs
            og = og_block(f'{h1} — {m["talk"]}', m.get("speakers", "") or subtitle, og_img, (base + f"session-{i+1}.html") if base else "")
            nxt = (f'      <a href="session-{i+2}.html" class="btn ui px-4 py-2 text-sm">下一個:{esc(session_meta(i+1)["talk"])} →</a>' if i+1 < n else "")
            page = [head(f'{h1} — {m["talk"]}', og), '<body>\n<div class="max-w-3xl mx-auto px-6 py-12">\n',
                    session_top_bar,
                    session_head_block(i), '\n    <article class="prose prose-stone mx-auto">\n', "\n".join(b["blocks"]),
                    '\n    </article>\n    <div class="mt-12 pt-8 border-t border-stone-200 flex flex-wrap gap-3 justify-between items-center">\n'
                    '      <a href="index.html" class="btn ui inline-flex items-center px-4 py-2 text-sm">← 回到選擇</a>\n', nxt, '\n    </div>\n',
                    footer, '</div>\n</body>\n</html>\n']
            (outdir / f"session-{i+1}.html").write_text("".join(page), encoding="utf-8")
        out_desc = f"{outdir}/(index + session-1..{n}).html"

    # QAQC
    md_lines = Path(a.md).read_text(encoding="utf-8").splitlines()
    md_chars = sum(payload_nws(l) for l in md_lines
                   if l.strip() and not l.startswith("#")
                   and not (l.startswith("*") and l.rstrip().endswith("*")))
    mode = "單篇連續" if a.single else ("多頁" if a.multipage else "單頁SPA")
    retention = total_chars / max(1, md_chars)
    unit = "段落" if a.single else "章節"
    print(f"[html] 模式={mode} | {unit} {n} | 封面={a.cover or '無'} | 段落字數(去圖){total_chars} | md 正文 {md_chars} | 保留率 {retention:.4%}")
    print(f"[html] → {out_desc}")
    # 內容缺漏硬門(單篇模式):渲染後正文字數若明顯少於來源 → 中止,不讓缺內容的頁上線
    if a.single and retention < 0.995:
        print(f"[html] ✗ 保留率 {retention:.4%} < 99.5% — 正文可能缺漏(§ S6.8/內容完整),中止出版", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
