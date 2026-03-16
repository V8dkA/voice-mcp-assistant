"""
DeepSeek Chat Completions：意图识别 + 根据 MCP 结果生成回答。
规范见 docs/DeepSeek-模型调用-后端开发规范.md
"""
import json
from typing import Any, Optional

from openai import OpenAI

from app.config import DeepSeekConfig

INTENT_SYSTEM = """你是一个意图识别助手。根据用户的一句话，判断其意图类型及所需参数，输出 JSON。
意图类型包括：weather（查天气）、poi_search（搜地点/关键词）、around_search（周边搜）、geo（地理编码）、regeo（逆地理编码）、
driving（驾车路线）、walking（步行路线）、transit（公交）、bicycling（骑行）、distance（距离测量）、other（其他/闲聊）。
若为地图相关意图，请从用户语句中提取参数（如城市、关键词、起终点等）。
输出格式示例：{"intent": "weather", "city": "北京"} 或 {"intent": "poi_search", "keywords": "咖啡", "city": "杭州"} 或 {"intent": "other"}。"""

REPLY_SYSTEM = """你是出行助手。根据下面提供的接口返回数据，用简短、口语化的一两句话回答用户，适合语音播报。不要复述原始 JSON，只给结论。"""


def _client(cfg: DeepSeekConfig) -> OpenAI:
    return OpenAI(api_key=cfg.api_key, base_url=cfg.base_url.rstrip("/"))


def recognize_intent(cfg: DeepSeekConfig, user_text: str) -> dict[str, Any]:
    """
    意图识别：根据用户文本返回 JSON，如 {"intent": "weather", "city": "北京"}。
    """
    client = _client(cfg)
    resp = client.chat.completions.create(
        model=cfg.model,
        messages=[
            {"role": "system", "content": INTENT_SYSTEM},
            {"role": "user", "content": user_text},
        ],
        max_tokens=cfg.max_tokens,
        temperature=cfg.temperature,
        response_format={"type": "json_object"},
    )
    content = (resp.choices[0].message.content or "").strip()
    if not content:
        return {"intent": "other"}
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {"intent": "other", "raw": content}


def generate_reply(cfg: DeepSeekConfig, user_text: str, mcp_result: str) -> str:
    """
    根据用户原话与 MCP 返回结果，生成口语化回答文本。
    """
    client = _client(cfg)
    user_content = f"用户问：{user_text}\n\n接口返回数据：\n{mcp_result}"
    resp = client.chat.completions.create(
        model=cfg.model,
        messages=[
            {"role": "system", "content": REPLY_SYSTEM},
            {"role": "user", "content": user_content},
        ],
        max_tokens=cfg.max_tokens,
        temperature=0.6,
    )
    return (resp.choices[0].message.content or "").strip()
