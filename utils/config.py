"""
配置管理 - 存储在 %APPDATA%\SoundpadClone\ 确保跨版本持久化
"""
import json
import os

# 固定存在用户 AppData 目录，不随 exe 位置变化
_APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "SoundpadClone")
CONFIG_PATH = os.path.join(_APP_DIR, "config.json")

DEFAULT_CONFIG = {
    "volume": 70,
    "play_mode": "single",
    "play_delay_ms": 0,
    "monitor_device": None,
    "mic_device": None,
    "playlist": [],
    "ptt_enabled": False,
    "ptt_key": "",
    "ptt_mode": "hold",
    "hotkeys": {
        "volume_up":   "ctrl+up",
        "volume_down": "ctrl+down",
        "mute":        "ctrl+m",
        "mic_mute":    "ctrl+shift+m",
        "pause_all":   "ctrl+space"
    },
    "converter": {
        "bitrate": "192",
        "output_dir": ""
    }
}


def load() -> dict:
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in DEFAULT_CONFIG.items():
                if k not in data:
                    data[k] = v
            return data
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save(config: dict):
    os.makedirs(_APP_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
