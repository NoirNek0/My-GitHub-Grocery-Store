"""热键绑定对话框 - 按下任意键组合即可捕获"""
import keyboard
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
from PyQt6.QtCore import Qt, QTimer


class HotkeyDialog(QDialog):
    def __init__(self, parent=None, current_hotkey: str = ""):
        super().__init__(parent)
        self.setWindowTitle("绑定热键")
        self.setFixedSize(320, 160)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._hotkey = current_hotkey
        self._listening = False
        self._pressed_keys: set[str] = set()
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        self.hint_label = QLabel("点击「开始监听」后按下热键组合")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.hint_label)

        self.key_label = QLabel(self._hotkey or "（未设置）")
        self.key_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.key_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #4CAF50;")
        layout.addWidget(self.key_label)

        btn_row = QHBoxLayout()
        self.btn_listen = QPushButton("开始监听")
        self.btn_listen.clicked.connect(self._toggle_listen)
        btn_clear = QPushButton("清除")
        btn_clear.clicked.connect(self._clear)
        btn_ok = QPushButton("确定")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)

        btn_row.addWidget(self.btn_listen)
        btn_row.addWidget(btn_clear)
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

    def _toggle_listen(self):
        if self._listening:
            self._stop_listen()
        else:
            self._start_listen()

    def _start_listen(self):
        self._listening = True
        self._pressed_keys.clear()
        self.btn_listen.setText("停止监听")
        self.hint_label.setText("请按下热键组合...")
        keyboard.hook(self._on_key_event)

    def _stop_listen(self):
        self._listening = False
        keyboard.unhook(self._on_key_event)
        self.btn_listen.setText("开始监听")
        self.hint_label.setText("点击「开始监听」后按下热键组合")

    def _on_key_event(self, event):
        if event.event_type == keyboard.KEY_DOWN:
            self._pressed_keys.add(event.name)
            combo = "+".join(sorted(self._pressed_keys))
            self._hotkey = combo
            self.key_label.setText(combo)
        elif event.event_type == keyboard.KEY_UP:
            # 松开所有键后停止监听
            self._pressed_keys.discard(event.name)
            if not self._pressed_keys:
                QTimer.singleShot(200, self._stop_listen)

    def _clear(self):
        self._hotkey = ""
        self.key_label.setText("（未设置）")

    def get_hotkey(self) -> str:
        return self._hotkey

    def closeEvent(self, event):
        if self._listening:
            self._stop_listen()
        super().closeEvent(event)
