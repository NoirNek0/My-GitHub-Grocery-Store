"""
音频播放核心
- 双流输出：同时输出到耳机设备 + 虚拟麦克风设备
- 每个设备独立采样率，ffmpeg 分别解码，彻底解决速度问题
- 支持单曲/列表/随机，播放延迟，PTT 自动开麦
"""
import os
import random
import subprocess
import threading
import time
import sys
import numpy as np
import sounddevice as sd
from PyQt6.QtCore import QObject, pyqtSignal
from utils.ffmpeg_path import get_ffmpeg_path

_SUBPROCESS_FLAGS = 0
if sys.platform == "win32":
    _SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW

CHANNELS = 2
DTYPE = "float32"
BLOCK_SIZE = 2048


def _get_device_samplerate(device_index, kind="output") -> int:
    try:
        if device_index is None:
            info = sd.query_devices(kind=kind)
        else:
            info = sd.query_devices(device_index)
        return int(info["default_samplerate"])
    except Exception:
        return 48000


def _decode_pcm(path: str, sample_rate: int) -> np.ndarray | None:
    """用内置 ffmpeg 解码为 float32 PCM，指定采样率"""
    ffmpeg = get_ffmpeg_path()
    cmd = [
        ffmpeg, "-i", path,
        "-f", "f32le", "-acodec", "pcm_f32le",
        "-ar", str(sample_rate), "-ac", str(CHANNELS),
        "pipe:1"
    ]
    try:
        proc = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=120, creationflags=_SUBPROCESS_FLAGS
        )
        raw = proc.stdout
        if not raw:
            return None
        pcm = np.frombuffer(raw, dtype=np.float32).reshape(-1, CHANNELS)
        return pcm
    except Exception as e:
        print(f"解码失败: {e}")
        return None


class _SingleStream:
    """单个设备的播放流，独立管理位置和采样率"""

    def __init__(self, pcm: np.ndarray, device_index, volume_ref: list,
                 muted_ref: list, done_event: threading.Event):
        self._pcm = pcm
        self._pos = 0
        self._volume_ref = volume_ref   # [int] 共享引用
        self._muted_ref = muted_ref     # [bool] 共享引用
        self._done_event = done_event
        self._stream: sd.OutputStream | None = None
        self._lock = threading.Lock()

        sr = _get_device_samplerate(device_index)
        kwargs = dict(
            samplerate=sr, channels=CHANNELS, dtype=DTYPE,
            blocksize=BLOCK_SIZE,
            callback=self._callback,
            finished_callback=self._on_finished,
        )
        if device_index is not None:
            kwargs["device"] = device_index
        self._stream = sd.OutputStream(**kwargs)

    def start(self):
        if self._stream:
            self._stream.start()

    def stop(self):
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def _callback(self, outdata: np.ndarray, frames: int, time_info, status):
        with self._lock:
            vol = 0.0 if self._muted_ref[0] else self._volume_ref[0] / 100.0
            start = self._pos
            end = start + frames
            chunk = self._pcm[start:end]
            actual = len(chunk)
            outdata[:actual] = chunk * vol
            if actual < frames:
                outdata[actual:] = 0
            self._pos = end

    def _on_finished(self):
        self._done_event.set()


class AudioPlayer(QObject):
    playback_started = pyqtSignal(int)
    playback_stopped = pyqtSignal()
    playback_finished = pyqtSignal()
    volume_changed = pyqtSignal(int)
    ptt_trigger = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self._playlist: list = []
        self._current_index: int = -1
        self._volume: int = 70
        self._play_mode: str = "single"
        self._delay_ms: int = 0
        self._muted: bool = False

        # 共享引用，callback 直接读取最新值
        self._vol_ref = [70]
        self._muted_ref = [False]

        self._monitor_device: int | None = None   # 耳机设备
        self._mic_device: int | None = None        # 虚拟麦克风设备

        self._streams: list[_SingleStream] = []
        self._play_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        self._auto_ptt: bool = False
        self._ptt_key: str = ""
        self._ptt_mode: str = "hold"

    # ------------------------------------------------------------------ #
    #  设备管理
    # ------------------------------------------------------------------ #
    def set_monitor_device(self, device_index: int | None):
        """设置耳机/扬声器设备（你自己听的）"""
        self._monitor_device = device_index

    def set_mic_device(self, device_index: int | None):
        """设置虚拟麦克风设备（游戏捕获的）"""
        self._mic_device = device_index

    @staticmethod
    def list_output_devices() -> list:
        devices = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_output_channels"] > 0:
                devices.append((i, d["name"]))
        return devices

    def set_auto_ptt(self, enabled: bool, ptt_key: str = "", mode: str = "hold"):
        self._auto_ptt = enabled
        self._ptt_key = ptt_key
        self._ptt_mode = mode

    # ------------------------------------------------------------------ #
    #  播放列表
    # ------------------------------------------------------------------ #
    def set_playlist(self, playlist: list):
        self._playlist = playlist

    # ------------------------------------------------------------------ #
    #  播放控制
    # ------------------------------------------------------------------ #
    def play(self, index: int):
        if index < 0 or index >= len(self._playlist):
            return
        path = self._playlist[index]["path"]
        if not os.path.exists(path):
            return
        self._current_index = index
        self._start(path, index)

    def play_by_path(self, path: str):
        for i, item in enumerate(self._playlist):
            if item["path"] == path:
                self.play(i)
                return
        self._start(path, -1)

    def stop(self):
        self._stop_event.set()
        self._close_streams()
        if self._auto_ptt and self._ptt_key:
            self.ptt_trigger.emit(False)
        self.playback_stopped.emit()

    def pause_all(self):
        for s in self._streams:
            if s._stream:
                if s._stream.active:
                    s._stream.stop()
                else:
                    s._stream.start()

    def is_playing(self) -> bool:
        return any(
            s._stream and s._stream.active for s in self._streams
        )

    # ------------------------------------------------------------------ #
    #  音量
    # ------------------------------------------------------------------ #
    def set_volume(self, vol: int):
        self._volume = max(0, min(100, vol))
        self._vol_ref[0] = self._volume
        if not self._muted:
            self.volume_changed.emit(self._volume)

    def get_volume(self) -> int:
        return self._volume

    def volume_up(self, step: int = 5):
        self.set_volume(self._volume + step)

    def volume_down(self, step: int = 5):
        self.set_volume(self._volume - step)

    def toggle_mute(self):
        if self._muted:
            self._muted = False
            self._muted_ref[0] = False
            self.volume_changed.emit(self._volume)
        else:
            self._muted = True
            self._muted_ref[0] = True
            self.volume_changed.emit(0)

    def is_muted(self) -> bool:
        return self._muted

    # ------------------------------------------------------------------ #
    #  播放模式 / 延迟
    # ------------------------------------------------------------------ #
    def set_play_mode(self, mode: str):
        self._play_mode = mode

    def set_delay(self, ms: int):
        self._delay_ms = max(0, min(500, ms))

    # ------------------------------------------------------------------ #
    #  内部
    # ------------------------------------------------------------------ #
    def _start(self, path: str, index: int):
        # 停止旧的，等待线程真正结束
        self._stop_event.set()
        self._close_streams()
        if self._play_thread and self._play_thread.is_alive():
            self._play_thread.join(timeout=1.0)
        self._stop_event.clear()

        self._play_thread = threading.Thread(
            target=self._worker, args=(path, index), daemon=True
        )
        self._play_thread.start()

    def _worker(self, path: str, index: int):
        if self._delay_ms > 0:
            time.sleep(self._delay_ms / 1000.0)

        if self._stop_event.is_set():
            return

        # 确定要输出的设备列表（去重）
        devices = []
        if self._monitor_device is not None:
            devices.append(self._monitor_device)
        if self._mic_device is not None and self._mic_device != self._monitor_device:
            devices.append(self._mic_device)
        if not devices:
            devices = [None]  # 默认设备

        # 为每个设备解码对应采样率的 PCM
        pcm_map: dict = {}
        for dev in devices:
            sr = _get_device_samplerate(dev)
            if sr not in pcm_map:
                pcm = _decode_pcm(path, sr)
                if pcm is None:
                    return
                pcm_map[sr] = pcm

        if self._stop_event.is_set():
            return

        # 创建流，所有流共用同一个 done_event（任意一个结束即可）
        done_event = threading.Event()
        streams = []
        for dev in devices:
            sr = _get_device_samplerate(dev)
            pcm = pcm_map[sr]
            try:
                s = _SingleStream(pcm, dev, self._vol_ref, self._muted_ref, done_event)
                streams.append(s)
            except Exception as e:
                print(f"创建流失败 device={dev}: {e}")

        if not streams:
            return

        self._streams = streams

        self.playback_started.emit(index)
        if self._auto_ptt and self._ptt_key:
            self.ptt_trigger.emit(True)

        for s in streams:
            s.start()

        # 等待播放完成或被停止
        while not done_event.is_set() and not self._stop_event.is_set():
            time.sleep(0.05)

        self._close_streams()

        if not self._stop_event.is_set():
            self.playback_finished.emit()
            if self._auto_ptt and self._ptt_key:
                self.ptt_trigger.emit(False)
            self._schedule_next()

    def _close_streams(self):
        for s in self._streams:
            s.stop()
        self._streams = []

    def _schedule_next(self):
        if self._play_mode == "single":
            return
        elif self._play_mode == "list":
            if not self._playlist:
                return
            next_idx = (self._current_index + 1) % len(self._playlist)
            threading.Thread(target=lambda: self.play(next_idx), daemon=True).start()
        elif self._play_mode == "random":
            if len(self._playlist) > 1:
                candidates = [i for i in range(len(self._playlist)) if i != self._current_index]
                threading.Thread(
                    target=lambda: self.play(random.choice(candidates)), daemon=True
                ).start()

    def cleanup(self):
        self._stop_event.set()
        self._close_streams()
