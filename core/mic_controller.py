"""
麦克风控制（pycaw）
"""
from PyQt6.QtCore import QObject, pyqtSignal

try:
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from comtypes import CLSCTX_ALL
    PYCAW_OK = True
except ImportError:
    PYCAW_OK = False


class MicController(QObject):
    mic_muted = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self._muted = False
        self._original_volume = None
        self._interface = None
        if PYCAW_OK:
            try:
                mic = AudioUtilities.GetMicrophone()
                if mic:
                    ep = mic.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                    self._interface = ep.QueryInterface(IAudioEndpointVolume)
            except Exception:
                pass

    def toggle_mute(self):
        if self._muted:
            if self._interface and self._original_volume is not None:
                try:
                    self._interface.SetMasterVolumeLevelScalar(self._original_volume, None)
                except Exception:
                    pass
            self._muted = False
            self.mic_muted.emit(False)
        else:
            if self._interface:
                try:
                    self._original_volume = self._interface.GetMasterVolumeLevelScalar()
                    self._interface.SetMasterVolumeLevelScalar(0.0, None)
                except Exception:
                    pass
            self._muted = True
            self.mic_muted.emit(True)

    def is_muted(self) -> bool:
        return self._muted
