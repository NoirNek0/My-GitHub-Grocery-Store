"""
内置 ffmpeg 路径解析
打包后从 _MEIPASS 取，开发时从 bin/ 取
"""
import os
import sys


def get_ffmpeg_path() -> str:
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "bin", "ffmpeg.exe")
