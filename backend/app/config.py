"""
Load settings from config.yaml (or env). Fail fast if config.yaml missing or keys empty.
"""
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field


class XfyunAsrConfig(BaseModel):
    """讯飞语音听写：app_id + api_key + api_secret（控制台-语音听写 服务）。"""
    app_id: str = ""
    api_key: str = ""
    api_secret: str = ""
    language: str = "zh_cn"
    domain: str = "iat"
    accent: str = "mandarin"


class XfyunTtsConfig(BaseModel):
    app_id: str = ""
    api_key: str = ""
    api_secret: str = ""
    vcn: str = "xiaoyan"
    speed: int = 50
    volume: int = 50
    aue: str = "raw"
    tte: str = "UTF8"


class DeepSeekConfig(BaseModel):
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    max_tokens: int = 2048
    temperature: float = 0.3


class AmapMcpConfig(BaseModel):
    key: str = ""


class AppConfig(BaseModel):
    xfyun_asr: XfyunAsrConfig = Field(default_factory=XfyunAsrConfig)
    xfyun_tts: XfyunTtsConfig = Field(default_factory=XfyunTtsConfig)
    deepseek: DeepSeekConfig = Field(default_factory=DeepSeekConfig)
    amap_mcp: AmapMcpConfig = Field(default_factory=AmapMcpConfig)


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(config_path: Optional[Path] = None) -> AppConfig:
    if config_path is None:
        # backend/config.yaml when running from project2 or backend
        base = Path(__file__).resolve().parent.parent
        config_path = base / "config.yaml"
    raw = _load_yaml(config_path)
    if not raw:
        raise RuntimeError(
            "未找到配置文件或 config.yaml 为空。请将 config.yaml.example 复制为 config.yaml 并填写相应 API 密钥。"
        )
    # 兼容旧 ASR 配置字段名：access_key_id / access_key_secret → api_key / api_secret（语音听写）
    asr_raw = raw.get("xfyun_asr") or {}
    if asr_raw.get("access_key_id") and not asr_raw.get("api_key"):
        asr_raw["api_key"] = asr_raw["access_key_id"]
    if asr_raw.get("access_key_secret") and not asr_raw.get("api_secret"):
        asr_raw["api_secret"] = asr_raw["access_key_secret"]
    raw["xfyun_asr"] = asr_raw

    config = AppConfig(**raw)
    # Validate required secrets (allow empty for health check but warn)
    missing = []
    if not config.xfyun_asr.app_id or not config.xfyun_asr.api_key or not config.xfyun_asr.api_secret:
        missing.append("讯飞 ASR 语音听写 (app_id, api_key, api_secret)")
    if not config.xfyun_tts.app_id or not config.xfyun_tts.api_key or not config.xfyun_tts.api_secret:
        missing.append("讯飞 TTS (app_id, api_key, api_secret)")
    if not config.deepseek.api_key:
        missing.append("DeepSeek (api_key)")
    if not config.amap_mcp.key:
        missing.append("高德 MCP (key)")
    if missing:
        raise ValueError(
            "以下配置项未填写，请复制 config.yaml.example 为 config.yaml 并填写：\n  - " + "\n  - ".join(missing)
        )
    return config


_CONFIG = None


def get_config() -> AppConfig:
    """懒加载配置，避免循环导入；供 api/routes 等使用。"""
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = load_config()
    return _CONFIG
