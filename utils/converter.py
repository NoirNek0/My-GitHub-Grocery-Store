"""
MP4 → MP3 转换（使用内置 ffmpeg）
"""
import os
import subprocess
import sys
from PyQt6.QtCore import QThread, pyqtSignal
from utils.ffmpeg_path import get_ffmpeg_path

_SUBPROCESS_FLAGS = 0
if sys.platform == "win32":
    _SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW


class ConvertWorker(QThread):
    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(int, int)
    error = pyqtSignal(str)

    def __init__(self, files: list, output_dir: str, bitrate: str, overwrite: bool = False):
        super().__init__()
        self.files = files
        self.output_dir = output_dir
        self.bitrate = bitrate
        self.overwrite = overwrite
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        success, fail = 0, 0
        total = len(self.files)
        ffmpeg = get_ffmpeg_path()
        for i, src in enumerate(self.files):
            if self._cancelled:
                break
            filename = os.path.splitext(os.path.basename(src))[0] + ".mp3"
            dst = os.path.join(self.output_dir, filename)
            if os.path.exists(dst) and not self.overwrite:
                fail += 1
                self.progress.emit(i + 1, total, f"跳过（已存在）: {filename}")
                continue
            self.progress.emit(i + 1, total, f"转换中: {filename}")
            try:
                result = subprocess.run(
                    [ffmpeg, "-y", "-i", src, "-vn",
                     "-acodec", "libmp3lame", "-ab", f"{self.bitrate}k",
                     "-ar", "44100", dst],
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    timeout=300, creationflags=_SUBPROCESS_FLAGS
                )
                if result.returncode == 0:
                    success += 1
                else:
                    fail += 1
            except Exception as e:
                self.error.emit(str(e))
                fail += 1
        self.finished.emit(success, fail)
