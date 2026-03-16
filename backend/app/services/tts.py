"""
讯飞星火 TTS（在线语音合成 v2）WebSocket 客户端。
规范见 docs/讯飞星火-ASR-TTS-后端开发规范.md
"""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from email.utils import formatdate
from urllib.parse import urlencode

import websockets

from app.config import XfyunTtsConfig

TTS_WS_HOST = "tts-api.xfyun.cn"
TTS_WS_PATH = "/v2/tts"
TTS_WS_URL = f"wss://{TTS_WS_HOST}{TTS_WS_PATH}"
MAX_TEXT_BYTES = 8000  # Base64 前单次最大字节数


def _build_tts_url(cfg: XfyunTtsConfig) -> str:
    """鉴权：date 为 GMT RFC1123，authorization 为 Base64(api_key=..., signature=...)，signature 为 Base64(hmac_sha256(signature_origin, api_secret))。"""
    date_str = formatdate(timeval=None, localtime=False, usegmt=True)  # e.g. Thu, 01 Aug 2019 01:53:21 GMT
    signature_origin = f"host: {TTS_WS_HOST}\ndate: {date_str}\nGET {TTS_WS_PATH} HTTP/1.1"
    signature_sha = hmac.new(
        cfg.api_secret.encode("utf-8"),
        signature_origin.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    signature = base64.b64encode(signature_sha).decode("utf-8")
    authorization_origin = (
        f'api_key="{cfg.api_key}", algorithm="hmac-sha256", '
        f'headers="host date request-line", signature="{signature}"'
    )
    authorization = base64.b64encode(authorization_origin.encode("utf-8")).decode("utf-8")
    params = {
        "host": TTS_WS_HOST,
        "date": date_str,
        "authorization": authorization,
    }
    query = urlencode(params, safe="")
    return f"{TTS_WS_URL}?{query}"


def _split_text(text: str, max_bytes: int = MAX_TEXT_BYTES) -> list[str]:
    """按字节切分文本，尽量在句末切。"""
    text_bytes = text.encode("utf-8")
    if len(text_bytes) <= max_bytes:
        return [text]
    parts = []
    start = 0
    while start < len(text_bytes):
        end = min(start + max_bytes, len(text_bytes))
        chunk = text_bytes[start:end].decode("utf-8", errors="ignore")
        # 尽量在句号、问号、感叹号后切
        for sep in ("。", "！", "？", "；", "\n", "，", " "):
            if sep in chunk and len(chunk) > 10:
                idx = chunk.rfind(sep)
                if idx > 0:
                    chunk = chunk[: idx + 1]
                    end = start + (chunk.encode("utf-8").__len__())
                    break
        parts.append(text_bytes[start:end].decode("utf-8", errors="ignore"))
        start = end
    return parts


async def run_tts_async(cfg: XfyunTtsConfig, text: str) -> bytes:
    """
    异步 TTS：将文本合成为音频，返回 PCM 或 mp3 二进制（与 aue 一致）。
    超长文本自动分段，拼接音频后返回。
    """
    parts = _split_text(text)
    all_audio = []
    url = _build_tts_url(cfg)

    for part in parts:
        if not part.strip():
            continue
        text_b64 = base64.b64encode(part.encode("utf-8")).decode("utf-8")
        payload = {
            "common": {"app_id": cfg.app_id},
            "business": {
                "aue": cfg.aue,
                "vcn": cfg.vcn,
                "speed": cfg.speed,
                "volume": cfg.volume,
                "pitch": 50,
                "tte": cfg.tte,
            },
            "data": {"status": 2, "text": text_b64},
        }
        body = json.dumps(payload, ensure_ascii=False)

        async with websockets.connect(url) as ws:
            await ws.send(body)
            # 可选：发送结束标识（无 text）
            # await ws.send(json.dumps({"data": {"status": 2}}))
            async for raw in ws:
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                code = msg.get("code", 0)
                if code != 0:
                    raise RuntimeError(msg.get("message", f"TTS error code {code}"))
                data = msg.get("data")
                if not data:
                    continue
                audio_b64 = data.get("audio")
                if audio_b64:
                    all_audio.append(base64.b64decode(audio_b64))
                if data.get("status") == 2:
                    break

    return b"".join(all_audio)


def run_tts_sync(cfg: XfyunTtsConfig, text: str) -> bytes:
    """同步 TTS，内部用 asyncio.run 运行异步版本。"""
    import asyncio
    return asyncio.run(run_tts_async(cfg, text))
