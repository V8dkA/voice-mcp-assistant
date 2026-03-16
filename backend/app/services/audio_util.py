"""
音频工具：将上传的 WAV/WebM 等转为 16k 16bit 单声道 PCM（供讯飞 ASR）。
若未安装 pydub 或格式不支持，则原样返回（假定为原始 PCM）。
"""
import io
from typing import Optional


def to_pcm_16k_16bit_mono(audio_bytes: bytes) -> bytes:
    """
    尽量转为 16k 16bit 单声道 PCM。支持 WAV、WebM（需 pydub/ffmpeg）；否则原样返回。
    """
    if not audio_bytes:
        return audio_bytes
    try:
        from pydub import AudioSegment
    except ImportError:
        return audio_bytes
    buf = io.BytesIO(audio_bytes)
    fmt = None
    if audio_bytes[:4] == b"RIFF" and len(audio_bytes) > 12:
        fmt = "wav"
    elif audio_bytes[:4] == b"\x1a\x45\xdf\xa3":  # WebM EBML
        fmt = "webm"
    elif audio_bytes[:4] == b"\xff\xfb" or audio_bytes[:2] == b"ID":  # MP3
        fmt = "mp3"
    if fmt:
        try:
            seg = AudioSegment.from_file(buf, format=fmt)
            seg = seg.set_frame_rate(16000).set_channels(1).set_sample_width(2)
            return seg.raw_data
        except Exception as e:
            if fmt == "webm":
                raise RuntimeError(
                    "浏览器录制为 WebM 格式，转换需要 ffmpeg。请安装 ffmpeg（如 brew install ffmpeg）后重试。"
                ) from e
            raise RuntimeError(f"不支持的音频格式或转换失败: {fmt} - {e}") from e
    return audio_bytes
