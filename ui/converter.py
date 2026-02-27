"""MP4 转 MP3 工具窗口"""
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QListWidget, QComboBox, QLineEdit, QProgressBar,
    QFileDialog, QMessageBox, QCheckBox
)
from PyQt6.QtCore import Qt
from utils.converter import ConvertWorker


class ConverterDialog(QDialog):
    def __init__(self, parent=None, last_config: dict = None):
        super().__init__(parent)
        self.setWindowTitle("MP4 转 MP3")
        self.setMinimumSize(520, 420)
        self._worker: ConvertWorker | None = None
        self._config = last_config or {"bitrate": "192", "output_dir": ""}
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # 文件列表
        layout.addWidget(QLabel("待转换文件（可拖拽 MP4 文件到此处）:"))
        self.file_list = QListWidget()
        self.file_list.setAcceptDrops(True)
        self.file_list.dragEnterEvent = self._drag_enter
        self.file_list.dropEvent = self._drop_files
        layout.addWidget(self.file_list)

        # 按钮行
        btn_row = QHBoxLayout()
        btn_add = QPushButton("添加文件")
        btn_add.clicked.connect(self._add_files)
        btn_clear = QPushButton("清空列表")
        btn_clear.clicked.connect(self.file_list.clear)
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_clear)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # 输出设置
        settings_row = QHBoxLayout()
        settings_row.addWidget(QLabel("比特率:"))
        self.bitrate_combo = QComboBox()
        self.bitrate_combo.addItems(["128", "192", "320"])
        self.bitrate_combo.setCurrentText(self._config.get("bitrate", "192"))
        settings_row.addWidget(self.bitrate_combo)
        settings_row.addSpacing(20)

        settings_row.addWidget(QLabel("输出目录:"))
        self.output_edit = QLineEdit(self._config.get("output_dir", ""))
        self.output_edit.setPlaceholderText("留空则与源文件同目录")
        settings_row.addWidget(self.output_edit, 1)
        btn_browse = QPushButton("浏览")
        btn_browse.clicked.connect(self._browse_output)
        settings_row.addWidget(btn_browse)
        layout.addLayout(settings_row)

        # 覆盖选项
        self.overwrite_check = QCheckBox("覆盖已存在的文件")
        layout.addWidget(self.overwrite_check)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        layout.addWidget(self.status_label)

        # 操作按钮
        action_row = QHBoxLayout()
        self.btn_convert = QPushButton("开始转换")
        self.btn_convert.clicked.connect(self._start_convert)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel_convert)
        action_row.addStretch()
        action_row.addWidget(self.btn_convert)
        action_row.addWidget(self.btn_cancel)
        layout.addLayout(action_row)

    # ------------------------------------------------------------------ #
    def _drag_enter(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def _drop_files(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".mp4"):
                self.file_list.addItem(path)

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择 MP4 文件", "", "MP4 文件 (*.mp4)"
        )
        for f in files:
            self.file_list.addItem(f)

    def _browse_output(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if d:
            self.output_edit.setText(d)

    def _start_convert(self):
        files = [self.file_list.item(i).text() for i in range(self.file_list.count())]
        if not files:
            QMessageBox.warning(self, "提示", "请先添加 MP4 文件")
            return

        output_dir = self.output_edit.text().strip()
        if not output_dir:
            # 使用第一个文件的目录
            output_dir = os.path.dirname(files[0])

        if not os.path.isdir(output_dir):
            QMessageBox.warning(self, "错误", f"输出目录不存在: {output_dir}")
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(files))
        self.progress_bar.setValue(0)
        self.btn_convert.setEnabled(False)
        self.btn_cancel.setEnabled(True)

        self._worker = ConvertWorker(
            files, output_dir,
            self.bitrate_combo.currentText(),
            self.overwrite_check.isChecked()
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(lambda msg: QMessageBox.critical(self, "错误", msg))
        self._worker.start()

        # 保存配置
        self._config["bitrate"] = self.bitrate_combo.currentText()
        self._config["output_dir"] = output_dir

    def _cancel_convert(self):
        if self._worker:
            self._worker.cancel()

    def _on_progress(self, current: int, total: int, msg: str):
        self.progress_bar.setValue(current)
        self.status_label.setText(msg)

    def _on_finished(self, success: int, fail: int):
        self.btn_convert.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.status_label.setText(f"完成：成功 {success} 个，失败/跳过 {fail} 个")
        QMessageBox.information(self, "转换完成", f"成功: {success} 个\n失败/跳过: {fail} 个")

    def get_config(self) -> dict:
        return self._config
