"""
API routes: /api/voice (pipeline), /api/asr, /api/tts.
"""
import base64
import logging
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile

logger = logging.getLogger(__name__)
from pydantic import BaseModel

from app.config import get_config
from app.services import audio_util
from app.services import asr
from app.services import pipeline
from app.services import tts

router = APIRouter()


class TtsBody(BaseModel):
    text: str


@router.post("/voice")
async def voice_pipeline(audio: UploadFile = File(..., alias="audio")):
    """
    语音管道：上传音频 → ASR → 意图识别 → 高德 MCP → 生成回答 → TTS → 返回文本与音频 Base64。
    """
    cfg = get_config()
    try:
        raw = await audio.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取音频失败: {e}") from e
    try:
        pcm = audio_util.to_pcm_16k_16bit_mono(raw)
    except Exception as e:
        logger.exception("音频转 PCM 失败")
        raise HTTPException(status_code=400, detail=f"音频格式不支持或转换失败: {e}") from e
    try:
        result = await pipeline.run_pipeline_async(cfg, pcm)
    except Exception as e:
        logger.exception("voice_pipeline 失败")
        raise HTTPException(status_code=500, detail=str(e)) from e
    return result


@router.post("/asr")
async def asr_only(audio: UploadFile = File(..., alias="audio")):
    """调试：仅 ASR，返回识别文本。"""
    cfg = get_config()
    try:
        raw = await audio.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取音频失败: {e}") from e
    pcm = audio_util.to_pcm_16k_16bit_mono(raw)
    try:
        text = await asr.run_asr_async(cfg.xfyun_asr, pcm)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return {"text": text}


@router.post("/tts")
async def tts_only(body: TtsBody):
    """调试：仅 TTS，传入 JSON { "text": "..." }，返回 Base64 音频。"""
    cfg = get_config()
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="text 不能为空")
    try:
        audio_bytes = await tts.run_tts_async(cfg.xfyun_tts, body.text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return {"audio_base64": base64.b64encode(audio_bytes).decode("utf-8")}
