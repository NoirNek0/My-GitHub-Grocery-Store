"""
播放列表组件 - 支持拖拽、重命名、删除、学习模式热键绑定
"""
import os
import keyboard
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QListWidget, QListWidgetItem,
    QMenu, QInputDialog, QAbstractItemView
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QColor


class PlaylistWidget(QWidget):
    play_requested = pyqtSignal(int)
    playlist_changed = pyqtSignal(list)
    # 学习模式：(index, hotkey)
    hotkey_learned = pyqtSignal(int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._playlist: list = []
        self._learn_mode = False
        self._learn_index = -1
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.list_widget = QListWidget()
        self.list_widget.setAcceptDrops(True)
        self.list_widget.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.list_widget.itemDoubleClicked.connect(
            lambda item: self.play_requested.emit(self.list_widget.row(item))
        )
        self.list_widget.model().rowsMoved.connect(self._on_rows_moved)
        layout.addWidget(self.list_widget)
        self.setAcceptDrops(True)

    # ------------------------------------------------------------------ #
    #  拖拽
    # ------------------------------------------------------------------ #
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        added = False
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a")):
                name = os.path.splitext(os.path.basename(path))[0]
                self._add_item({"name": name, "path": path, "hotkey": None})
                added = True
        if added:
            self.playlist_changed.emit(self._playlist)

    # ------------------------------------------------------------------ #
    #  公共接口
    # ------------------------------------------------------------------ #
    def load_playlist(self, playlist: list):
        self._playlist = playlist
        self.list_widget.clear()
        for item in playlist:
            self._append_list_item(item)

    def get_playlist(self) -> list:
        return self._playlist

    def set_current(self, index: int):
        # 清除所有高亮
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setBackground(QColor("transparent"))
        if 0 <= index < self.list_widget.count():
            self.list_widget.setCurrentRow(index)
            self.list_widget.item(index).setBackground(QColor("#2d4a2d"))

    def update_hotkey_label(self, index: int, hotkey: str | None):
        if 0 <= index < len(self._playlist):
            self._playlist[index]["hotkey"] = hotkey
            item = self.list_widget.item(index)
            if item:
                item.setText(self._format_label(self._playlist[index]))

    def add_item_external(self, data: dict):
        self._add_item(data)
        self.playlist_changed.emit(self._playlist)

    # ------------------------------------------------------------------ #
    #  学习模式热键绑定
    # ------------------------------------------------------------------ #
    def start_learn_mode(self, index: int):
        """进入学习模式：下一个按键自动绑定到 index"""
        self._learn_mode = True
        self._learn_index = index
        item = self.list_widget.item(index)
        if item:
            item.setBackground(QColor("#4a3a00"))
            item.setText(f"[等待按键...] {self._playlist[index]['name']}")
        keyboard.hook(self._on_learn_key)

    def _on_learn_key(self, event):
        if not self._learn_mode:
            return
        if event.event_type != keyboard.KEY_DOWN:
            return
        # 忽略单独的修饰键
        if event.name in ("shift", "ctrl", "alt", "windows", "caps lock"):
            return

        hotkey = event.name
        # 加上修饰键
        mods = []
        if keyboard.is_pressed("ctrl"):
            mods.append("ctrl")
        if keyboard.is_pressed("alt"):
            mods.append("alt")
        if keyboard.is_pressed("shift"):
            mods.append("shift")
        if mods:
            hotkey = "+".join(mods + [event.name])

        keyboard.unhook(self._on_learn_key)
        self._learn_mode = False

        idx = self._learn_index
        if 0 <= idx < len(self._playlist):
            self._playlist[idx]["hotkey"] = hotkey
            item = self.list_widget.item(idx)
            if item:
                item.setBackground(QColor("transparent"))
                item.setText(self._format_label(self._playlist[idx]))
            self.hotkey_learned.emit(idx, hotkey)
            self.playlist_changed.emit(self._playlist)

    def cancel_learn_mode(self):
        if self._learn_mode:
            keyboard.unhook(self._on_learn_key)
            self._learn_mode = False
            idx = self._learn_index
            if 0 <= idx < len(self._playlist):
                item = self.list_widget.item(idx)
                if item:
                    item.setBackground(QColor("transparent"))
                    item.setText(self._format_label(self._playlist[idx]))

    # ------------------------------------------------------------------ #
    #  内部
    # ------------------------------------------------------------------ #
    def _add_item(self, data: dict):
        for existing in self._playlist:
            if existing["path"] == data["path"]:
                return
        self._playlist.append(data)
        self._append_list_item(data)

    def _append_list_item(self, data: dict):
        item = QListWidgetItem(self._format_label(data))
        item.setData(Qt.ItemDataRole.UserRole, data["path"])
        self.list_widget.addItem(item)

    def _format_label(self, data: dict) -> str:
        hk = f"  [{data['hotkey']}]" if data.get("hotkey") else ""
        return f"{data['name']}{hk}"

    def _on_rows_moved(self, *_):
        new_playlist = []
        for i in range(self.list_widget.count()):
            path = self.list_widget.item(i).data(Qt.ItemDataRole.UserRole)
            for p in self._playlist:
                if p["path"] == path:
                    new_playlist.append(p)
                    break
        self._playlist = new_playlist
        self.playlist_changed.emit(self._playlist)

    def _show_context_menu(self, pos):
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        row = self.list_widget.row(item)
        menu = QMenu(self)
        act_play = menu.addAction("▶ 播放")
        act_learn = menu.addAction("🎹 学习模式绑定热键")
        act_clear_hk = menu.addAction("清除热键")
        act_rename = menu.addAction("重命名")
        menu.addSeparator()
        act_delete = menu.addAction("删除")

        action = menu.exec(self.list_widget.mapToGlobal(pos))
        if action == act_play:
            self.play_requested.emit(row)
        elif action == act_learn:
            self.start_learn_mode(row)
        elif action == act_clear_hk:
            self.update_hotkey_label(row, None)
            self.playlist_changed.emit(self._playlist)
        elif action == act_rename:
            old = self._playlist[row]["name"]
            new, ok = QInputDialog.getText(self, "重命名", "新名称:", text=old)
            if ok and new.strip():
                self._playlist[row]["name"] = new.strip()
                self.list_widget.item(row).setText(self._format_label(self._playlist[row]))
                self.playlist_changed.emit(self._playlist)
        elif action == act_delete:
            self._playlist.pop(row)
            self.list_widget.takeItem(row)
            self.playlist_changed.emit(self._playlist)
