# 模型 × effort 實測紀錄(2026-12-02)

> 設定值 SSoT 在 `config/models.json`;本檔是它的依據。重跑:`python3 scripts/evals/model_eval.py <cleaned.raw.md> --out <dir>`。

## 任務與方法

- **任務**:英文場 Phase B(`agy_zhtw.py`)— 英文 Whisper 逐字稿 → zh-TW 忠實翻譯 + 校稿。
- **樣本**:`sessions/2026-11-16_Zoom_jeV72obDQJ/cleaned.raw.md` 前 15 段(≥20 詞),含 context 專名表。
- **確定性指標**(腳本):E3 標籤 1:1、漏譯塊(CJK/詞 < 0.9)、CJK/詞比、半形標點殘留、延遲。
- **品質判斷**:Claude Fable 5.2 當 advisor,**盲評**10 份輸出(忠實/零省略、幻覺、通順/台灣用語、分段,1–5 分),評完才解盲。
- 延遲在 3–4 路並行下量測,只看相對排序。

## 結果

| 模型(agy id) | 延遲 s | 1:1 | 漏譯塊 | CJK/詞 | 忠實 | 無幻覺 | 通順 | 分段 | 盲評名次 |
|---|---|---|---|---|---|---|---|---|---|
| gemini-4-hydrogen-low | 29 | ✅ | 0 | 1.27 | 3.5 | 3.5 | 3.5 | 4 | 8 |
| **gemini-4-hydrogen-medium** | 49 | ✅ | 0 | 1.38 | **4.5** | **4** | 4.5 | 4.5 | **1** |
| gemini-4-hydrogen-high | 94 | ✅ | 0 | 1.46 | 5 | 3.5 | 4.5 | 4 | 3 |
| gemini-4-neon-low | 41 | ✅ | 0 | 1.34 | 4 | 3 | 4 | 4 | 7 |
| gemini-4-neon-medium | 53 | ✅ | 0 | 1.42 | 4 | 3.5 | 4.5 | 4.5 | 5 |
| gemini-4-neon-high | 100 | ✅ | 0 | 1.43 | 4.5 | 4 | 4.5 | 2.5 | 6 |
| gemini-4-carbon-medium | 270 | ✅ | 0 | 1.55 | 4.5 | 4 | 4 | 4 | 4 |
| claude-sonnet-5-5-low | 28 | ✅ | 0 | 1.24 | 2.5 | 3 | 4 | 2 | 9 |
| claude-sonnet-5-5-medium | 30 | ✅ | 0 | 1.27 | 2.5 | 2.5 | 4 | 2 | 10 |
| claude-opus-5-5-medium | 37 | ✅ | 0 | 1.25 | 4.5 | 4 | 4.5 | 4.5 | 2 |

## 結論(→ config/models.json)

1. **翻譯主力 `gemini-4-hydrogen-medium`**;第 3 次重試改用 **`gemini-4-neon-medium`**(`agy.translate_fallback`)。high 慢一倍且出現縮寫擴寫幻覺;low 會壓縮應答句;Carbon 慢 5 倍沒有更好。
2. **確定性守門抓不到的錯**:Sonnet 兩檔都通過 1:1 與比例守門,卻刪掉聽不清的人名、改成「(無法辨識)」編者註。→ marker-worker(中文判斷編輯)改用 **Opus / medium**。
3. 十份輸出反覆出現的錯 → 已寫進翻譯 prompt 第 7 條禁令:替數字補「%」、擴寫縮寫(SMP)、默改專名(HPAC→HVAC)、刪人名或加編者註。
4. **舊 prompt bug**:全形標點範例被正規化成半形,Claude 系照抄(每 15 段約 110 個半形)。改成 Unicode escape 後重測:Sonnet 降為 0 個。
5. 未實測、維持現值:`vision_describe`(建議另做 5 張圖小測)、`code_review` neon-high / escalate carbon-high、Codex sol/astra。
