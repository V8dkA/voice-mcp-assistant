"""
讯飞语音听写 WebSocket 客户端（讯飞当前对外接口为 IAT v2，即原流式版）。
规范见 https://www.xfyun.cn/doc/asr/voicedictation/API.html
鉴权与 TTS 类似：host + date + authorization (HMAC-SHA256)。
数据格式：握手后发送 JSON 帧，首帧带 common/business/data，后续仅 data；音频为 base64。
"""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
from email.utils import formatdate
from typing import Optional
from urllib.parse import urlencode

import websockets

from app.config import XfyunAsrConfig

logger = logging.getLogger(__name__)

IAT_WS_HOST = "iat-api.xfyun.cn"
IAT_WS_PATH = "/v2/iat"

# 每帧 1280 字节，base64 后约 1707 字节 < 13000 限制；建议间隔 40ms
CHUNK_SIZE = 1280
CHUNK_INTERVAL_MS = 40

DATA_FORMAT = "audio/L16;rate=16000"
DATA_ENCODING = "raw"


def _build_iat_url(cfg: XfyunAsrConfig) -> str:
    """构造语音听写 IAT v2 鉴权 URL（与 TTS 同风格：host + date + authorization）。"""
    date_str = formatdate(timeval=None, localtime=False, usegmt=True)
    signature_origin = f"host: {IAT_WS_HOST}\ndate: {date_str}\nGET {IAT_WS_PATH} HTTP/1.1"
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
        "host": IAT_WS_HOST,
        "date": date_str,
        "authorization": authorization,
    }
    query = urlencode(params, safe="")
    return f"wss://{IAT_WS_HOST}{IAT_WS_PATH}?{query}"


def _extract_text_from_iat_result(msg: dict) -> Optional[str]:
    """
    从语音听写返回中提取文本。路径：data.result.ws[].cw[].w。
    cw 可为 dict 或 list（多候选）；兼容 result 缺省时从 data 直接取。
    """
    try:
        data = msg.get("data") or {}
        result = data.get("result") or data
        ws_list = result.get("ws") or []
        if not isinstance(ws_list, list):
            ws_list = [ws_list] if ws_list else []
        words = []
        for ws in ws_list:
            if not isinstance(ws, dict):
                continue
            cw_list = ws.get("cw") or []
            if isinstance(cw_list, dict):
                cw_list = [cw_list]
            for cw in cw_list:
                if isinstance(cw, dict) and cw.get("w"):
                    words.append(cw["w"])
                elif isinstance(cw, list) and cw:
                    first = cw[0] if isinstance(cw[0], dict) else None
                    if first and first.get("w"):
                        words.append(first["w"])
        return "".join(words) if words else None
    except Exception:
        return None


async def run_asr_async(cfg: XfyunAsrConfig, audio_bytes: bytes) -> str:
    """
    异步调用：将 PCM 音频（16k/16bit/单声道）发送给讯飞语音听写 IAT v2，返回识别文本。
    按 CHUNK_SIZE 分片，每帧以 JSON 发送（common/business/data 仅首帧，data.audio 为 base64）。
    """
    if not audio_bytes:
        return ""

    url = _build_iat_url(cfg)
    full_text_parts = []
    logger.info("ASR 语音听写: wss://%s%s, 发送音频 %d 字节", IAT_WS_HOST, IAT_WS_PATH, len(audio_bytes))

    async with websockets.connect(url) as ws:
        # 边发边收：发送与接收并行，避免服务端在发完前就关闭导致收不到结果
        full_text_parts: list[str] = []
        msg_count = [0]

        async def receive_loop():
            try:
                async for raw in ws:
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8")
                    try:
                        msg = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    msg_count[0] += 1
                    code = msg.get("code", -1)
                    if code != 0:
                        raise RuntimeError(f"讯飞语音听写错误 code={code}: {msg.get('message', msg)}")
                    text = _extract_text_from_iat_result(msg)
                    if text:
                        full_text_parts.append(text)
                        logger.info("ASR 语音听写 识别到: %r", text)
                    elif msg_count[0] <= 3:
                        data = msg.get("data") or {}
                        result = data.get("result") or {}
                        logger.info(
                            "ASR code=0 解析为空 #%d, data.keys=%s result.keys=%s",
                            msg_count[0], list(data.keys()), list(result.keys()),
                        )
            except websockets.exceptions.ConnectionClosed:
                pass

        async def send_loop():
            offset = 0
            frame_index = 0
            last_status = 0
            while offset < len(audio_bytes):
                chunk = audio_bytes[offset : offset + CHUNK_SIZE]
                offset += CHUNK_SIZE
                is_first = frame_index == 0
                is_last = offset >= len(audio_bytes)
                status = 0 if is_first and chunk else (2 if is_last else 1)
                if is_first:
                    body = {
                        "common": {"app_id": cfg.app_id},
                        "business": {
                            "language": cfg.language,
                            "domain": cfg.domain,
                            "accent": cfg.accent,
                            "vad_eos": 5000,
                        },
                        "data": {
                            "status": status,
                            "format": DATA_FORMAT,
                            "encoding": DATA_ENCODING,
                            "audio": base64.b64encode(chunk).decode("utf-8"),
                        },
                    }
                else:
                    body = {
                        "data": {
                            "status": status,
                            "format": DATA_FORMAT,
                            "encoding": DATA_ENCODING,
                            "audio": base64.b64encode(chunk).decode("utf-8"),
                        }
                    }
                last_status = status
                await ws.send(json.dumps(body))
                await asyncio.sleep(CHUNK_INTERVAL_MS / 1000.0)
                frame_index += 1
            if last_status != 2:
                await ws.send(json.dumps({"data": {"status": 2}}))
            # 不主动 close，等服务端发完结果后关闭，避免漏收

        await asyncio.gather(send_loop(), receive_loop())

    result = "".join(full_text_parts)
    n = msg_count[0]
    logger.info("ASR 语音听写 结束: 共 %d 条消息, 识别文本 %d 字: %r", n, len(result), result or "(空)")
    if n == 0:
        logger.warning("ASR 未收到任何服务端消息，请确认凭证为「语音听写」的 APIKey/APISecret")
    return result
