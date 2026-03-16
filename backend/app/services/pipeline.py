"""
语音管道：ASR → 意图识别 → 高德 MCP（按需）→ 生成回答 → TTS。
方案 A：意图识别为单独一步，后端根据意图调用对应高德 MCP 工具，再将结果交给 DeepSeek 生成回答。
"""
import base64
import json
from typing import Any

from app.config import AppConfig  # noqa: F401 - used in type hint
from app.services import amap_mcp
from app.services import asr
from app.services import deepseek
from app.services import tts


# 意图类型到高德 MCP 工具名及参数构造
def _intent_to_tool_and_args(intent: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    i = intent.get("intent") or "other"
    if i == "weather":
        city = intent.get("city") or "北京"
        return "maps_weather", {"city": city}
    if i == "poi_search":
        kw = intent.get("keywords") or intent.get("keyword") or ""
        if not kw:
            return None, None
        args = {"keywords": kw}
        if intent.get("city"):
            args["city"] = intent["city"]
        return "maps_text_search", args
    if i == "around_search":
        kw = intent.get("keywords") or intent.get("keyword") or ""
        loc = intent.get("location")
        if not kw or not loc:
            return None, None
        args = {"keywords": kw, "location": loc}
        if intent.get("radius"):
            args["radius"] = intent["radius"]
        return "maps_around_search", args
    if i == "geo":
        addr = intent.get("address")
        if not addr:
            return None, None
        args = {"address": addr}
        if intent.get("city"):
            args["city"] = intent["city"]
        return "maps_geo", args
    if i == "regeo":
        loc = intent.get("location")
        if not loc:
            return None, None
        return "maps_regeocode", {"location": loc}
    if i == "driving":
        o, d = intent.get("origin"), intent.get("destination")
        if not o or not d:
            return None, None
        return "maps_direction_driving", {"origin": o, "destination": d}
    if i == "walking":
        o, d = intent.get("origin"), intent.get("destination")
        if not o or not d:
            return None, None
        return "maps_direction_walking", {"origin": o, "destination": d}
    if i == "transit":
        o, d = intent.get("origin"), intent.get("destination")
        if not o or not d:
            return None, None
        args = {"origin": o, "destination": d}
        if intent.get("city"):
            args["city"] = intent["city"]
        if intent.get("cityd"):
            args["cityd"] = intent["cityd"]
        return "maps_direction_transit_integrated", args
    if i == "bicycling":
        o, d = intent.get("origin"), intent.get("destination")
        if not o or not d:
            return None, None
        return "maps_bicycling", {"origin": o, "destination": d}
    if i == "distance":
        o, d = intent.get("origin"), intent.get("destination")
        if not o or not d:
            return None, None
        return "maps_distance", {"origin": o, "destination": d}
    if i == "search_detail" and intent.get("id"):
        return "maps_search_detail", {"id": intent["id"]}
    return None, None


async def run_pipeline_async(cfg: AppConfig, audio_bytes: bytes) -> dict[str, Any]:
    """
    执行完整管道，返回 { "text", "reply_text", "audio_base64", "intent"（可选） }。
    """
    # 1. ASR
    text = await asr.run_asr_async(cfg.xfyun_asr, audio_bytes)
    if not text or not text.strip():
        reply_text = "没有识别到有效内容，请再说一次。"
        audio_out = await tts.run_tts_async(cfg.xfyun_tts, reply_text)
        return {
            "text": "",
            "reply_text": reply_text,
            "audio_base64": base64.b64encode(audio_out).decode("utf-8"),
            "intent": {"intent": "other"},
            "steps": [
                {"step": 1, "name": "ASR 语音识别", "input": f"音频 PCM {len(audio_bytes)} 字节", "output": "(空)"},
                {"step": 2, "name": "意图识别", "input": "-", "output": "-"},
                {"step": 3, "name": "高德 MCP", "input": "-", "output": "-"},
                {"step": 4, "name": "生成回复", "input": "-", "output": reply_text},
                {"step": 5, "name": "TTS 合成", "input": reply_text, "output": "音频"},
            ],
        }

    # 2. 意图识别
    intent = deepseek.recognize_intent(cfg.deepseek, text)
    tool_name, tool_args = _intent_to_tool_and_args(intent)

    # 3. 高德 MCP（若需要）
    mcp_result = ""
    mcp_input = "未调用"
    if tool_name and tool_args:
        mcp_input = f"{tool_name}({json.dumps(tool_args, ensure_ascii=False)})"
        try:
            mcp_result = await amap_mcp.call_tool_async(cfg.amap_mcp, tool_name, tool_args)
        except Exception as e:
            mcp_result = json.dumps({"error": str(e)})
    mcp_display = mcp_result[:800] + "…" if len(mcp_result) > 800 else mcp_result

    # 4. 生成回答
    mcp_for_reply = mcp_result if mcp_result else "（用户未请求地图相关能力，请简短友好回复。）"
    reply_text = deepseek.generate_reply(cfg.deepseek, text, mcp_for_reply)
    if not reply_text:
        reply_text = "抱歉，暂时无法生成回复。"

    # 5. TTS
    audio_out = await tts.run_tts_async(cfg.xfyun_tts, reply_text)

    return {
        "text": text,
        "reply_text": reply_text,
        "audio_base64": base64.b64encode(audio_out).decode("utf-8"),
        "intent": intent,
        "steps": [
            {"step": 1, "name": "ASR 语音识别", "input": f"音频 PCM {len(audio_bytes)} 字节", "output": text or "(空)"},
            {"step": 2, "name": "意图识别", "input": text, "output": json.dumps(intent, ensure_ascii=False)},
            {"step": 3, "name": "高德 MCP", "input": mcp_input, "output": mcp_display or "(无)"},
            {"step": 4, "name": "生成回复", "input": f"用户话 + MCP 结果（{len(mcp_for_reply)} 字）", "output": reply_text},
            {"step": 5, "name": "TTS 合成", "input": reply_text, "output": "音频"},
        ],
    }
