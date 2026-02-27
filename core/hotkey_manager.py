"""
全局热键管理
"""
import keyboard
from PyQt6.QtCore import QObject, pyqtSignal


class HotkeyManager(QObject):
    hotkey_conflict = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        self._registered: dict = {}

    def register(self, hotkey: str, callback, description: str = "") -> bool:
        if not hotkey:
            return False
        self.unregister(hotkey)
        try:
            keyboard.add_hotkey(hotkey, callback, suppress=False)
            self._registered[hotkey] = description
            return True
        except Exception as e:
            self.hotkey_conflict.emit(hotkey, str(e))
            return False

    def unregister(self, hotkey: str):
        if hotkey in self._registered:
            try:
                keyboard.remove_hotkey(hotkey)
            except Exception:
                pass
            del self._registered[hotkey]

    def unregister_all(self):
        for hk in list(self._registered.keys()):
            self.unregister(hk)

    def cleanup(self):
        self.unregister_all()
