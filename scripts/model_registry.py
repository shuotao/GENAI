"""模型配置讀取器 — SSoT 在 config/models.json(CLAUDE.md § 模型配置)。

用法:
    from model_registry import model
    model("agy.translate_en_zhtw")  # -> "gemini-4-hydrogen-medium"
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "models.json"


@lru_cache(maxsize=1)
def _load() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def model(key: str):
    """以點路徑取值,例如 "agy.vision_describe"、"gemini_api.text_chain"。
    一律在「真的要用模型時」才呼叫(lazy),壞 config 不得拖垮 --help / 中文場等無關路徑。"""
    node = _load()
    for part in key.split("."):
        node = node[part]
    return node


def thinking_level(model_id: str) -> str:
    """格式化任務(校稿/翻譯)用最低思考:thinking token 與輸出共用 maxOutputTokens,
    Gemini 4 預設 high 會吃掉長逐字稿的輸出額度 → 截斷違反零省略。
    Gemini 4 最低 low;flash-lite 支援 minimal。"""
    return "minimal" if "flash-lite" in model_id else "low"
