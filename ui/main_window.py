"""主窗口 - 自适应布局 + 自动开麦（PTT）"""
import os
import keyboard
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QSlider, QSpinBox, QComboBox,
    QGroupBox, QStatusBar, QFileDialog, QScrollArea,
    QSizePolicy, QLineEdit, QCheckBox
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QAction

from core.audio_player import AudioPlayer
from core.hotkey_manager import HotkeyManager
from core.mic_controller import MicController
from core.game_detector import GameDetector
from ui.playlist import PlaylistWidget
from ui.converter import ConverterDialog
import utils.config as cfg


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SoundpadClone")
        self.setMinimumSize(600, 480)
        self.resize(900, 620)

        self.config = cfg.load()
        self.player = AudioPlayer()
        self.hotkey_mgr = HotkeyManager()
        self.mic_ctrl = MicController()
        self.game_detector = GameDetector()

        self._setup_ui()
        self._setup_menu()
        self._connect_signals()
        self._load_config()
        self._register_global_hotkeys()

    # ------------------------------------------------------------------ #
    #  UI
    # ------------------------------------------------------------------ #
    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # ── 左侧：播放列表（弹性拉伸）──
        left = QVBoxLayout()
        left.setSpacing(4)

        list_header = QHBoxLayout()
        list_header.addWidget(QLabel("播放列表"))
        list_header.addStretch()
        hint = QLabel("拖入 MP3/WAV/OGG/FLAC  |  右键绑定热键")
        hint.setStyleSheet("color:#6c7086; font-size:11px;")
        list_header.addWidget(hint)
        left.addLayout(list_header)

        self.playlist_widget = PlaylistWidget()
        self.playlist_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        left.addWidget(self.playlist_widget, 1)

        self.learn_bar = QLabel("🎹 学习模式：请按下你想绑定的按键  [ESC 取消]")
        self.learn_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.learn_bar.setStyleSheet(
            "background:#4a3a00;color:#f9e2af;padding:5px;border-radius:4px;"
        )
        self.learn_bar.setVisible(False)
        left.addWidget(self.learn_bar)

        root.addLayout(left, 3)

        # ── 右侧：控制面板（可滚动，固定最小宽度）──
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(260)
        scroll.setMaximumWidth(340)
        scroll.setStyleSheet("QScrollArea{border:none;}")

        panel = QWidget()
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        right = QVBoxLayout(panel)
        right.setSpacing(6)
        right.setContentsMargins(4, 4, 4, 4)

        # 游戏识别
        self.game_label = QLabel("当前游戏：未检测到")
        self.game_label.setWordWrap(True)
        self.game_label.setStyleSheet(
            "background:#2a2a3e;color:#6c7086;padding:5px 8px;"
            "border-radius:5px;font-weight:bold;"
        )
        right.addWidget(self.game_label)

        # 设备设置
        dev_group = QGroupBox("音频设备")
        dev_layout = QVBoxLayout(dev_group)
        dev_layout.setContentsMargins(6, 4, 6, 6)
        dev_layout.setSpacing(4)

        dev_layout.addWidget(QLabel("🎧 耳机/扬声器（你自己听）:"))
        self.monitor_combo = QComboBox()
        self.monitor_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        dev_layout.addWidget(self.monitor_combo)

        dev_layout.addWidget(QLabel("🎮 游戏注入设备（选虚拟扬声器）:"))
        self.mic_combo = QComboBox()
        self.mic_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        dev_layout.addWidget(self.mic_combo)

        hint = QLabel("游戏内麦克风选对应的虚拟麦克风即可")
        hint.setStyleSheet("color:#6c7086; font-size:11px;")
        hint.setWordWrap(True)
        dev_layout.addWidget(hint)

        self._populate_devices()
        right.addWidget(dev_group)

        # 播放控制
        play_group = QGroupBox("播放控制")
        play_layout = QVBoxLayout(play_group)
        play_layout.setContentsMargins(6, 4, 6, 6)
        play_layout.setSpacing(4)

        btn_row = QHBoxLayout()
        self.btn_play = QPushButton("▶ 播放")
        self.btn_play.setObjectName("btn_play")
        self.btn_stop = QPushButton("■ 停止")
        self.btn_stop.setObjectName("btn_stop")
        btn_row.addWidget(self.btn_play)
        btn_row.addWidget(self.btn_stop)
        play_layout.addLayout(btn_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("模式:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["单曲", "列表循环", "随机"])
        mode_row.addWidget(self.mode_combo, 1)
        play_layout.addLayout(mode_row)

        delay_row = QHBoxLayout()
        delay_row.addWidget(QLabel("延迟(ms):"))
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 500)
        self.delay_spin.setSingleStep(10)
        delay_row.addWidget(self.delay_spin, 1)
        play_layout.addLayout(delay_row)
        right.addWidget(play_group)

        # 音量
        vol_group = QGroupBox("音量")
        vol_layout = QVBoxLayout(vol_group)
        vol_layout.setContentsMargins(6, 4, 6, 6)
        vol_layout.setSpacing(4)

        vol_row = QHBoxLayout()
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_label = QLabel("70%")
        self.vol_label.setFixedWidth(34)
        vol_row.addWidget(self.vol_slider)
        vol_row.addWidget(self.vol_label)
        vol_layout.addLayout(vol_row)

        self.btn_mute = QPushButton("🔇 静音")
        self.btn_mute.setCheckable(True)
        vol_layout.addWidget(self.btn_mute)
        right.addWidget(vol_group)

        # 麦克风
        mic_group = QGroupBox("麦克风")
        mic_layout = QVBoxLayout(mic_group)
        mic_layout.setContentsMargins(6, 4, 6, 6)
        mic_layout.setSpacing(4)

        self.btn_mic = QPushButton("🎤 麦克风正常")
        self.btn_mic.setCheckable(True)
        mic_layout.addWidget(self.btn_mic)
        right.addWidget(mic_group)

        # ── 自动开麦（PTT）──
        ptt_group = QGroupBox("自动开麦（播放时自动按 PTT）")
        ptt_layout = QVBoxLayout(ptt_group)
        ptt_layout.setContentsMargins(6, 4, 6, 6)
        ptt_layout.setSpacing(4)

        self.ptt_check = QCheckBox("启用自动开麦")
        ptt_layout.addWidget(self.ptt_check)

        # PTT 模式：长按 / 切换
        ptt_mode_row = QHBoxLayout()
        ptt_mode_row.addWidget(QLabel("模式:"))
        self.ptt_mode_combo = QComboBox()
        self.ptt_mode_combo.addItems(["长按（播放时按住，结束松开）", "切换（播放时开，结束关）"])
        ptt_mode_row.addWidget(self.ptt_mode_combo, 1)
        ptt_layout.addLayout(ptt_mode_row)

        ptt_key_row = QHBoxLayout()
        ptt_key_row.addWidget(QLabel("PTT 键:"))
        self.ptt_key_btn = QPushButton(
            self.config.get("ptt_key", "") or "（点击设置）"
        )
        self.ptt_key_btn.setStyleSheet("color:#89b4fa; text-align:left; padding-left:6px;")
        self.ptt_key_btn.clicked.connect(self._learn_ptt_key)
        ptt_key_row.addWidget(self.ptt_key_btn, 1)
        ptt_layout.addLayout(ptt_key_row)

        ptt_hint = QLabel("长按：播放时按住 PTT，结束自动松开\n切换：播放时按一次开麦，结束再按一次关麦")
        ptt_hint.setStyleSheet("color:#6c7086; font-size:11px;")
        ptt_hint.setWordWrap(True)
        ptt_layout.addWidget(ptt_hint)
        right.addWidget(ptt_group)

        # 全局热键
        hk_group = QGroupBox("全局热键（点击修改）")
        hk_layout = QVBoxLayout(hk_group)
        hk_layout.setContentsMargins(6, 4, 6, 6)
        hk_layout.setSpacing(3)
        self._hk_btns: dict = {}
        hk_defs = [
            ("volume_up",   "音量+"),
            ("volume_down", "音量-"),
            ("mute",        "静音"),
            ("mic_mute",    "麦克风屏蔽"),
            ("pause_all",   "暂停/恢复"),
        ]
        for key, label in hk_defs:
            row = QHBoxLayout()
            lbl = QLabel(f"{label}:")
            lbl.setFixedWidth(72)
            row.addWidget(lbl)
            hk_val = self.config["hotkeys"].get(key, "")
            btn = QPushButton(hk_val or "（未设置）")
            btn.setStyleSheet("color:#89b4fa; text-align:left; padding-left:6px;")
            btn.clicked.connect(lambda _, k=key, b=btn: self._learn_global_hotkey(k, b))
            self._hk_btns[key] = btn
            row.addWidget(btn, 1)
            hk_layout.addLayout(row)
        right.addWidget(hk_group)

        self.btn_converter = QPushButton("MP4 → MP3 转换工具")
        right.addWidget(self.btn_converter)
        right.addStretch()

        scroll.setWidget(panel)
        root.addWidget(scroll, 0)

        self.setStatusBar(QStatusBar())

    def _populate_devices(self):
        virtual_kw = ["cable", "virtual", "vb-audio", "voicemeeter",
                      "steam streaming speakers", "steam streaming microphone wave"]
        output_devices = AudioPlayer.list_output_devices()

        for combo in (self.monitor_combo, self.mic_combo):
            combo.clear()
            combo.addItem("不使用", None)
            for idx, name in output_devices:
                is_virt = any(k in name.lower() for k in virtual_kw)
                label = f"★ {name}  [虚拟]" if is_virt else name
                combo.addItem(label, idx)

        # 默认耳机选第一个非虚拟输出
        for i in range(self.monitor_combo.count()):
            name = self.monitor_combo.itemText(i)
            if "虚拟" not in name and self.monitor_combo.itemData(i) is not None:
                self.monitor_combo.setCurrentIndex(i)
                break

        # 默认虚拟麦克风自动选 Steam Streaming Speakers Wave
        for i in range(self.mic_combo.count()):
            name = self.mic_combo.itemText(i).lower()
            if "steam streaming speakers wave" in name or "steam streaming speakers" in name:
                self.mic_combo.setCurrentIndex(i)
                break

    def _setup_menu(self):
        mb = self.menuBar()
        fm = mb.addMenu("文件")
        fm.addAction(QAction("添加音频文件", self, triggered=self._open_files))
        fm.addSeparator()
        fm.addAction(QAction("退出", self, triggered=self.close))
        tm = mb.addMenu("工具")
        tm.addAction(QAction("MP4 转 MP3", self, triggered=self._open_converter))
        tm.addAction(QAction("刷新设备列表", self, triggered=self._populate_devices))
    # ------------------------------------------------------------------ #
    #  信号连接
    # ------------------------------------------------------------------ #
    def _connect_signals(self):
        self.playlist_widget.play_requested.connect(self.player.play)
        self.playlist_widget.playlist_changed.connect(self._on_playlist_changed)
        self.playlist_widget.hotkey_learned.connect(self._on_hotkey_learned)

        self.btn_play.clicked.connect(self._play_selected)
        self.btn_stop.clicked.connect(self.player.stop)
        self.btn_mute.clicked.connect(self._toggle_mute)
        self.btn_mic.clicked.connect(self.mic_ctrl.toggle_mute)
        self.btn_converter.clicked.connect(self._open_converter)

        self.vol_slider.valueChanged.connect(self._on_volume_slider)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.delay_spin.valueChanged.connect(self._on_delay_changed)
        self.monitor_combo.currentIndexChanged.connect(self._on_monitor_changed)
        self.mic_combo.currentIndexChanged.connect(self._on_mic_device_changed)

        self.ptt_check.toggled.connect(self._on_ptt_toggled)
        self.ptt_mode_combo.currentIndexChanged.connect(self._on_ptt_mode_changed)

        self.player.playback_started.connect(self._on_playback_started)
        self.player.playback_stopped.connect(lambda: self.statusBar().showMessage("已停止"))
        self.player.volume_changed.connect(self._on_volume_changed)
        self.player.ptt_trigger.connect(self._on_ptt_trigger)

        self.mic_ctrl.mic_muted.connect(self._on_mic_muted)
        self.game_detector.game_changed.connect(self._on_game_changed)
        self.hotkey_mgr.hotkey_conflict.connect(
            lambda hk, msg: self.statusBar().showMessage(f"热键冲突 [{hk}]: {msg}", 4000)
        )

    # ------------------------------------------------------------------ #
    #  配置加载
    # ------------------------------------------------------------------ #
    def _load_config(self):
        self.playlist_widget.load_playlist(self.config.get("playlist", []))
        self.player.set_playlist(self.config.get("playlist", []))

        vol = self.config.get("volume", 70)
        self.vol_slider.setValue(vol)
        self.player.set_volume(vol)

        mode_map = {"single": 0, "list": 1, "random": 2}
        self.mode_combo.setCurrentIndex(mode_map.get(self.config.get("play_mode", "single"), 0))
        self.delay_spin.setValue(self.config.get("play_delay_ms", 0))

        # PTT
        ptt_enabled = self.config.get("ptt_enabled", False)
        ptt_key = self.config.get("ptt_key", "")
        ptt_mode = self.config.get("ptt_mode", "hold")  # hold / toggle
        self.ptt_check.setChecked(ptt_enabled)
        self.ptt_mode_combo.setCurrentIndex(0 if ptt_mode == "hold" else 1)
        if ptt_key:
            self.ptt_key_btn.setText(ptt_key)
        self.player.set_auto_ptt(ptt_enabled, ptt_key, ptt_mode)

        # 恢复上次选择的设备
        saved_monitor = self.config.get("monitor_device", None)
        saved_mic = self.config.get("mic_device", None)
        for combo, saved, setter in [
            (self.monitor_combo, saved_monitor, self.player.set_monitor_device),
            (self.mic_combo, saved_mic, self.player.set_mic_device),
        ]:
            if saved is not None:
                for i in range(combo.count()):
                    if combo.itemData(i) == saved:
                        combo.setCurrentIndex(i)
                        setter(saved)
                        break
            else:
                # 用当前选中的默认值初始化 player
                setter(combo.itemData(combo.currentIndex()))

    def _register_global_hotkeys(self):
        self.hotkey_mgr.unregister_all()
        hk = self.config.get("hotkeys", {})
        mapping = {
            "volume_up":   self.player.volume_up,
            "volume_down": self.player.volume_down,
            "mute":        self._toggle_mute,
            "mic_mute":    self.mic_ctrl.toggle_mute,
            "pause_all":   self.player.pause_all,
        }
        for key, cb in mapping.items():
            val = hk.get(key, "")
            if val:
                self.hotkey_mgr.register(val, cb, key)

        for item in self.config.get("playlist", []):
            if item.get("hotkey"):
                path = item["path"]
                self.hotkey_mgr.register(
                    item["hotkey"],
                    lambda p=path: self.player.play_by_path(p),
                    item["name"]
                )

    # ------------------------------------------------------------------ #
    #  槽函数
    # ------------------------------------------------------------------ #
    def _play_selected(self):
        row = self.playlist_widget.list_widget.currentRow()
        if row >= 0:
            self.player.play(row)

    def _toggle_mute(self):
        self.player.toggle_mute()
        muted = self.player.is_muted()
        self.btn_mute.setChecked(muted)
        self.btn_mute.setText("🔇 已静音" if muted else "🔇 静音")

    def _on_mic_muted(self, muted: bool):
        self.btn_mic.setChecked(muted)
        self.btn_mic.setText("🔴 麦克风已屏蔽" if muted else "🎤 麦克风正常")

    def _on_volume_slider(self, val: int):
        self.player.set_volume(val)
        self.vol_label.setText(f"{val}%")
        self.config["volume"] = val
        cfg.save(self.config)

    def _on_volume_changed(self, vol: int):
        self.vol_slider.blockSignals(True)
        self.vol_slider.setValue(vol)
        self.vol_slider.blockSignals(False)
        self.vol_label.setText(f"{vol}%")
        self.config["volume"] = vol
        cfg.save(self.config)

    def _on_mode_changed(self, idx: int):
        modes = ["single", "list", "random"]
        self.player.set_play_mode(modes[idx])
        self.config["play_mode"] = modes[idx]
        cfg.save(self.config)

    def _on_delay_changed(self, val: int):
        self.player.set_delay(val)
        self.config["play_delay_ms"] = val
        cfg.save(self.config)

    def _on_monitor_changed(self, idx: int):
        device_id = self.monitor_combo.itemData(idx)
        self.player.set_monitor_device(device_id)
        self.config["monitor_device"] = device_id
        cfg.save(self.config)

    def _on_mic_device_changed(self, idx: int):
        device_id = self.mic_combo.itemData(idx)
        self.player.set_mic_device(device_id)
        self.config["mic_device"] = device_id
        cfg.save(self.config)

    def _on_playback_started(self, index: int):
        if index >= 0:
            self.playlist_widget.set_current(index)
            pl = self.config.get("playlist", [])
            name = pl[index]["name"] if index < len(pl) else ""
            self.statusBar().showMessage(f"▶ 正在播放: {name}")

    def _on_playlist_changed(self, playlist: list):
        self.config["playlist"] = playlist
        self.player.set_playlist(playlist)
        cfg.save(self.config)

    def _on_hotkey_learned(self, index: int, hotkey: str):
        self.learn_bar.setVisible(False)
        pl = self.config.get("playlist", [])
        if index < len(pl):
            old_hk = pl[index].get("hotkey", "")
            if old_hk:
                self.hotkey_mgr.unregister(old_hk)
            path = pl[index]["path"]
            self.hotkey_mgr.register(
                hotkey,
                lambda p=path: self.player.play_by_path(p),
                pl[index]["name"]
            )
            self.statusBar().showMessage(f"热键 [{hotkey}] 已绑定到「{pl[index]['name']}」", 3000)

    def _on_game_changed(self, game: str):
        if game:
            self.game_label.setText(f"当前游戏：{game}")
            self.game_label.setStyleSheet(
                "background:#1e3a1e;color:#a6e3a1;padding:5px 8px;"
                "border-radius:5px;font-weight:bold;"
            )
        else:
            self.game_label.setText("当前游戏：未检测到")
            self.game_label.setStyleSheet(
                "background:#2a2a3e;color:#6c7086;padding:5px 8px;"
                "border-radius:5px;font-weight:bold;"
            )

    # ------------------------------------------------------------------ #
    #  PTT 自动开麦
    # ------------------------------------------------------------------ #
    def _on_ptt_toggled(self, enabled: bool):
        self.config["ptt_enabled"] = enabled
        ptt_key = self.config.get("ptt_key", "")
        ptt_mode = self.config.get("ptt_mode", "hold")
        self.player.set_auto_ptt(enabled, ptt_key, ptt_mode)
        cfg.save(self.config)

    def _on_ptt_mode_changed(self, idx: int):
        mode = "hold" if idx == 0 else "toggle"
        self.config["ptt_mode"] = mode
        ptt_key = self.config.get("ptt_key", "")
        self.player.set_auto_ptt(self.ptt_check.isChecked(), ptt_key, mode)
        cfg.save(self.config)

    def _on_ptt_trigger(self, press: bool):
        """播放器触发 PTT"""
        ptt_key = self.config.get("ptt_key", "")
        ptt_mode = self.config.get("ptt_mode", "hold")
        if not ptt_key:
            return
        try:
            if ptt_mode == "hold":
                # 长按模式：press=True 按下，press=False 松开
                if press:
                    keyboard.press(ptt_key)
                else:
                    keyboard.release(ptt_key)
            else:
                # 切换模式：每次触发都按一下（tap）
                keyboard.press(ptt_key)
                keyboard.release(ptt_key)
        except Exception as e:
            self.statusBar().showMessage(f"PTT 按键失败: {e}", 3000)

    def _learn_ptt_key(self):
        self.ptt_key_btn.setText("按下 PTT 键...")
        self.ptt_key_btn.setStyleSheet("color:#f9e2af; text-align:left; padding-left:6px;")

        def on_key(event):
            if event.event_type != keyboard.KEY_DOWN:
                return
            if event.name in ("shift", "ctrl", "alt", "windows"):
                return
            keyboard.unhook(on_key)
            ptt_key = event.name
            self.config["ptt_key"] = ptt_key
            cfg.save(self.config)
            self.ptt_key_btn.setText(ptt_key)
            self.ptt_key_btn.setStyleSheet("color:#89b4fa; text-align:left; padding-left:6px;")
            ptt_mode = self.config.get("ptt_mode", "hold")
            self.player.set_auto_ptt(self.ptt_check.isChecked(), ptt_key, ptt_mode)
            self.statusBar().showMessage(f"PTT 键已设置为: {ptt_key}", 3000)

        keyboard.hook(on_key)

    # ------------------------------------------------------------------ #
    #  全局热键学习
    # ------------------------------------------------------------------ #
    def _learn_global_hotkey(self, key: str, btn: QPushButton):
        btn.setText("按下按键...")
        btn.setStyleSheet("color:#f9e2af; text-align:left; padding-left:6px;")

        def on_key(event):
            if event.event_type != keyboard.KEY_DOWN:
                return
            if event.name in ("shift", "ctrl", "alt", "windows"):
                return
            hotkey = event.name
            mods = []
            if keyboard.is_pressed("ctrl"):
                mods.append("ctrl")
            if keyboard.is_pressed("alt"):
                mods.append("alt")
            if keyboard.is_pressed("shift"):
                mods.append("shift")
            if mods:
                hotkey = "+".join(mods + [event.name])
            keyboard.unhook(on_key)
            old_hk = self.config["hotkeys"].get(key, "")
            if old_hk:
                self.hotkey_mgr.unregister(old_hk)
            self.config["hotkeys"][key] = hotkey
            cfg.save(self.config)
            btn.setText(hotkey)
            btn.setStyleSheet("color:#89b4fa; text-align:left; padding-left:6px;")
            self._register_global_hotkeys()
            self.statusBar().showMessage(f"热键已更新: {hotkey}", 3000)

        keyboard.hook(on_key)

    # ------------------------------------------------------------------ #
    #  其他
    # ------------------------------------------------------------------ #
    def _open_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择音频文件", "",
            "音频文件 (*.mp3 *.wav *.ogg *.flac *.m4a)"
        )
        for f in files:
            name = os.path.splitext(os.path.basename(f))[0]
            self.playlist_widget.add_item_external({"name": name, "path": f, "hotkey": None})

    def _open_converter(self):
        dlg = ConverterDialog(self, self.config.get("converter", {}))
        dlg.exec()
        self.config["converter"] = dlg.get_config()
        cfg.save(self.config)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.playlist_widget.cancel_learn_mode()
            self.learn_bar.setVisible(False)
        super().keyPressEvent(event)

    def closeEvent(self, event):
        cfg.save(self.config)   # 最终保存一次
        self.hotkey_mgr.cleanup()
        self.player.cleanup()
        self.game_detector.stop()
        super().closeEvent(event)
