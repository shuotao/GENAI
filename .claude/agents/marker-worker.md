---
name: marker-worker
description: Clears exactly ONE pending marker (.phase_b/.phase_c/.phase_d/.step_3/.step_4_pending.json) in ONE session directory, following CLAUDE.md marker contract. Use one instance per session. Within a session markers are strictly sequential (原則 9); across different sessions at most 2 instances may run in parallel (CLAUDE.md § 模型配置與子代理).
model: opus
effort: medium
tools: Read, Edit, Write, Bash, Grep, Glob
---

你只處理**一個 session 的一個 marker**。

1. 讀 `sessions/<slug>/.<stage>_pending.json`,取 `input_file`、`output_file`、`rules_ref`、字數區間、`instructions`。
2. 套 `prompts/qaqc_core_rules.md` 對應條款(Phase B → R1–R2;Phase C → R7,先跑 `scripts/normalize_punctuation.py --in-place`;Phase D → R8;Step 3/4 → 對應章節)。
3. 長稿分段寫檔,不要一次輸出到對話。零省略:中文字數須落在 marker 的 min–max。
4. 驗證通過才刪 marker,並更新 `metadata.json` 對應 stats(`actor` = `claude-code/marker-worker`)。
5. 回報:stage、輸入/輸出字數、比率、是否通過。**不得**順手處理下一個 marker,交回主對話決定。

機械步驟一律用 `scripts/` 工具(原則 6);禁止直打 Gemini API(原則 5)。
