import sys
import os
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QFileDialog, QProgressBar,
    QScrollArea, QFrame, QButtonGroup, QMessageBox, QComboBox
)
from PyQt6.QtCore import Qt, QSize, QSettings
from PyQt6.QtGui import QFont, QIcon, QClipboard

from downloader import (
    COOKIE_BROWSERS, FetchFormatsThread, DownloadThread, installed_cookie_browsers,
)


STYLE = """
QMainWindow, QWidget#central {
    background: #f0f4f8;
}
QLineEdit#url_input {
    border: 2px solid #cbd5e1;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 14px;
    background: white;
}
QPushButton#btn_paste {
    background: #64748b;
    color: white;
    border-radius: 8px;
    padding: 10px 18px;
    font-size: 14px;
    font-weight: bold;
}
QPushButton#btn_paste:hover { background: #475569; }
QPushButton#btn_fetch {
    background: #e53e3e;
    color: white;
    border-radius: 8px;
    padding: 10px 24px;
    font-size: 14px;
    font-weight: bold;
}
QPushButton#btn_fetch:hover { background: #c53030; }
QPushButton#btn_folder {
    background: #3b82f6;
    color: white;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
}
QPushButton#btn_folder:hover { background: #2563eb; }
QPushButton#btn_download {
    background: #16a34a;
    color: white;
    border-radius: 8px;
    padding: 10px 32px;
    font-size: 15px;
    font-weight: bold;
}
QPushButton#btn_download:hover { background: #15803d; }
QPushButton#btn_download:disabled { background: #9ca3af; }
QLabel#title {
    font-size: 28px;
    font-weight: bold;
    color: #1e293b;
}
QLabel#subtitle {
    font-size: 13px;
    color: #64748b;
}
QFrame#formats_card {
    background: white;
    border-radius: 12px;
    border: 1px solid #e2e8f0;
}
QPushButton.format_btn {
    border-radius: 8px;
    padding: 14px 10px;
    font-size: 13px;
    text-align: left;
    border: 2px solid transparent;
}
QPushButton.format_btn:checked {
    border: 2px solid #3b82f6;
    background: #eff6ff;
}
QProgressBar {
    border-radius: 6px;
    background: #e2e8f0;
    height: 12px;
    text-align: center;
}
QProgressBar::chunk {
    border-radius: 6px;
    background: #3b82f6;
}
QComboBox#cookie_combo {
    border: 2px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    background: white;
    font-size: 13px;
}
QComboBox#cookie_combo:hover { border-color: #94a3b8; }
QComboBox#proxy_combo {
    border: 2px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    background: white;
    font-size: 13px;
}
QComboBox#proxy_combo:hover { border-color: #94a3b8; }
QComboBox#proxy_combo QLineEdit {
    border: none;
    background: transparent;
    padding: 0;
}
"""

QUALITY_COLORS = {
    "HD": ("#fed7aa", "#ea580c"),
    "SD": ("#bfdbfe", "#2563eb"),
    "Audio": ("#d1fae5", "#059669"),
}

# Готовые варианты для выпадающего списка «Прокси» (адрес, подпись).
# Поле редактируемое: можно выбрать вариант из списка или ввести свой адрес.
PROXY_PRESETS = [
    ("", "Без прокси (напрямую)"),
    ("http://127.0.0.1:8080", "HTTP · 127.0.0.1:8080"),
    ("http://127.0.0.1:3128", "HTTP · 127.0.0.1:3128 (Squid)"),
    ("https://127.0.0.1:8443", "HTTPS · 127.0.0.1:8443"),
    ("socks5://127.0.0.1:1080", "SOCKS5 · 127.0.0.1:1080"),
    ("socks5h://127.0.0.1:1080", "SOCKS5h · 127.0.0.1:1080"),
    ("socks5h://127.0.0.1:9050", "SOCKS5h · 127.0.0.1:9050 (Tor)"),
    ("http://127.0.0.1:7890", "HTTP · 127.0.0.1:7890 (Clash)"),
    ("socks5h://127.0.0.1:7891", "SOCKS5h · 127.0.0.1:7891 (Clash)"),
    ("http://127.0.0.1:10809", "HTTP · 127.0.0.1:10809 (v2rayN)"),
    ("socks5h://127.0.0.1:10808", "SOCKS5h · 127.0.0.1:10808 (v2rayN)"),
]

# В Docker-контейнере 127.0.0.1 — это сам контейнер, а прокси, запущенный
# на компьютере пользователя, доступен по адресу host.docker.internal.
# Эти пункты добавляются в список, когда приложение запущено в Docker.
PROXY_PRESETS_DOCKER = [
    ("http://host.docker.internal:8080", "Docker: HTTP компьютера · 8080"),
    ("http://host.docker.internal:7890", "Docker: HTTP компьютера · 7890 (Clash)"),
    ("http://host.docker.internal:10809", "Docker: HTTP компьютера · 10809 (v2rayN)"),
    ("socks5h://host.docker.internal:1080", "Docker: SOCKS5h компьютера · 1080"),
    ("socks5h://host.docker.internal:7891", "Docker: SOCKS5h компьютера · 7891 (Clash)"),
    ("socks5h://host.docker.internal:10808", "Docker: SOCKS5h компьютера · 10808 (v2rayN)"),
]


class FormatButton(QPushButton):
    def __init__(self, fmt):
        super().__init__()
        self.fmt = fmt
        self.setCheckable(True)
        self.setProperty("class", "format_btn")
        self._build(fmt)

    def _build(self, fmt):
        q_bg, q_fg = QUALITY_COLORS.get(fmt["quality"], ("#e2e8f0", "#374151"))
        if fmt["is_audio"]:
            self.setText(f"  🎵  MP3\n  Audio")
        else:
            self.setText(f"  {fmt['resolution']}\n  {fmt['ext'].upper()}")
        self.setStyleSheet(f"""
            QPushButton {{
                background: #f8fafc;
                border-radius: 8px;
                padding: 12px 10px;
                font-size: 13px;
                text-align: left;
                border: 2px solid #e2e8f0;
                color: #1e293b;
            }}
            QPushButton:checked {{
                border: 2px solid #3b82f6;
                background: #eff6ff;
            }}
            QPushButton:hover {{ background: #f1f5f9; }}
        """)
        self.setMinimumSize(QSize(140, 70))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Downloader")
        self.setMinimumWidth(700)
        self.setStyleSheet(STYLE)
        self.settings = QSettings("VideoDownloader", "VideoDownloader")
        # В Docker папка сохранения задаётся переменной DOWNLOAD_DIR (/downloads).
        self.save_path = os.environ.get("DOWNLOAD_DIR", "").strip() or os.path.expanduser("~/Downloads")
        self.formats = []
        self.fetch_thread = None
        self.dl_thread = None
        self.cookie_choice = ("auto", None)
        self._prev_cookie_index = 0
        self.active_cookie_source = None
        self._build_ui()

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(40, 30, 40, 30)
        root.setSpacing(20)

        # Title
        title = QLabel("Video Downloader")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub = QLabel("YouTube • RuTube • VK Video  |  MP4 / MP3")
        sub.setObjectName("subtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)
        root.addWidget(sub)

        # URL row
        url_row = QHBoxLayout()
        self.btn_paste = QPushButton("📋 Вставить")
        self.btn_paste.setObjectName("btn_paste")
        self.btn_paste.clicked.connect(self._paste)
        self.url_input = QLineEdit()
        self.url_input.setObjectName("url_input")
        self.url_input.setPlaceholderText("https://www.youtube.com/watch?v=...")
        self.url_input.returnPressed.connect(self._fetch_formats)
        self.btn_fetch = QPushButton("Получить форматы")
        self.btn_fetch.setObjectName("btn_fetch")
        self.btn_fetch.clicked.connect(self._fetch_formats)
        url_row.addWidget(self.btn_paste)
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.btn_fetch)
        root.addLayout(url_row)

        # Cookies row (always visible, so it can be changed after a fetch error)
        cookie_row = QHBoxLayout()
        cookie_row.addWidget(QLabel("Cookies:"))
        self.cookie_combo = QComboBox()
        self.cookie_combo.setObjectName("cookie_combo")
        self.cookie_combo.setToolTip(
            "Нужны, если YouTube требует войти или подтвердить, что вы не бот.\n"
            "«Авто» — сначала без cookies, при блокировке пробует cookies из браузеров."
        )
        self.cookie_combo.addItem("Авто (при блокировке — из браузера)", ("auto", None))
        self.cookie_combo.addItem("Не использовать", ("none", None))
        installed = set(installed_cookie_browsers())
        for key, label in COOKIE_BROWSERS:
            if key in installed:
                self.cookie_combo.addItem(f"Браузер: {label}", ("browser", key))
        # В Docker браузеры с cookies недоступны, поэтому можно заранее положить
        # cookies.txt в примонтированную папку cookies и выбрать готовый пункт.
        cookies_file = os.environ.get("COOKIES_FILE", "").strip()
        if cookies_file:
            self.cookie_combo.addItem("Файл cookies.txt (из папки cookies)", ("file", cookies_file))
        self.cookie_combo.addItem("Файл cookies.txt…", ("file", None))
        self.cookie_combo.currentIndexChanged.connect(self._on_cookie_changed)
        cookie_row.addWidget(self.cookie_combo, 1)
        root.addLayout(cookie_row)

        # Proxy row (optional; empty = direct connection).
        # Editable dropdown: choose a preset or type a custom address.
        proxy_row = QHBoxLayout()
        proxy_row.addWidget(QLabel("Прокси:"))
        self.proxy_combo = QComboBox()
        self.proxy_combo.setObjectName("proxy_combo")
        self.proxy_combo.setEditable(True)
        self.proxy_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.proxy_combo.lineEdit().setClearButtonEnabled(True)
        proxy_presets = list(PROXY_PRESETS)
        if os.environ.get("VIDEO_DOWNLOADER_DOCKER") == "1":
            proxy_presets += PROXY_PRESETS_DOCKER
        for value, label in proxy_presets:
            self.proxy_combo.addItem(label, value)
        self.proxy_combo.lineEdit().setPlaceholderText(
            "необязательно: выберите из списка или введите свой адрес"
        )
        self.proxy_combo.setToolTip(
            "Прокси для запросов к сайтам и загрузки видео.\n"
            "Выберите готовый локальный адрес из списка (он должен быть запущен\n"
            "на этом компьютере) или введите свой: http://host:port,\n"
            "http://user:pass@host:port, https://host:port, socks5://host:port, socks5h://host:port.\n"
            "«Без прокси (напрямую)» или пустое поле — подключение напрямую.\n"
            "Выбор запоминается и восстанавливается при следующем запуске."
        )
        self.proxy_combo.setCurrentText(str(self.settings.value("proxy", "") or ""))
        self.proxy_combo.activated.connect(self._on_proxy_selected)
        self.proxy_combo.lineEdit().editingFinished.connect(self._save_proxy)
        proxy_row.addWidget(self.proxy_combo, 1)
        root.addLayout(proxy_row)

        # Status label
        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("color: #64748b; font-size: 13px;")
        root.addWidget(self.lbl_status)

        # Formats card
        self.formats_card = QFrame()
        self.formats_card.setObjectName("formats_card")
        self.formats_card.hide()
        card_layout = QVBoxLayout(self.formats_card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(12)

        lbl_avail = QLabel("Доступные форматы")
        lbl_avail.setStyleSheet("font-size: 16px; font-weight: bold; color: #1e293b;")
        card_layout.addWidget(lbl_avail)

        self.formats_grid = QHBoxLayout()
        self.formats_grid.setSpacing(10)
        self.formats_grid_widget = QWidget()
        self.formats_grid_widget.setLayout(self.formats_grid)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.formats_grid_widget)
        scroll.setMaximumHeight(160)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        card_layout.addWidget(scroll)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        # Save path row
        path_row = QHBoxLayout()
        self.lbl_path = QLabel(self.save_path)
        self.lbl_path.setStyleSheet("color: #475569; font-size: 13px;")
        self.lbl_path.setWordWrap(True)
        btn_folder = QPushButton("📁 Папка сохранения")
        btn_folder.setObjectName("btn_folder")
        btn_folder.clicked.connect(self._choose_folder)
        path_row.addWidget(QLabel("Сохранить в:"))
        path_row.addWidget(self.lbl_path, 1)
        path_row.addWidget(btn_folder)
        card_layout.addLayout(path_row)

        # Download button
        self.btn_download = QPushButton("⬇  Скачать")
        self.btn_download.setObjectName("btn_download")
        self.btn_download.setEnabled(False)
        self.btn_download.clicked.connect(self._start_download)
        card_layout.addWidget(self.btn_download, alignment=Qt.AlignmentFlag.AlignCenter)

        # Progress
        self.progress_bar = QProgressBar()
        self.progress_bar.hide()
        self.lbl_speed = QLabel("")
        self.lbl_speed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_speed.setStyleSheet("color: #64748b; font-size: 12px;")
        card_layout.addWidget(self.progress_bar)
        card_layout.addWidget(self.lbl_speed)

        root.addWidget(self.formats_card)
        root.addStretch()

    def _paste(self):
        text = QApplication.clipboard().text()
        if text:
            self.url_input.setText(text.strip())

    @staticmethod
    def _normalize_proxy(text):
        text = (text or "").strip()
        if not text:
            return ""
        if "://" not in text:
            text = "http://" + text
        return text

    def _save_proxy(self):
        raw = self.proxy_combo.currentText()
        proxy = self._normalize_proxy(raw)
        if proxy != raw:
            self.proxy_combo.setCurrentText(proxy)
        self.settings.setValue("proxy", proxy)

    def _on_proxy_selected(self, index):
        value = self.proxy_combo.itemData(index)
        if value is None:
            value = self.proxy_combo.itemText(index)
        self.proxy_combo.setCurrentText(value)
        self._save_proxy()

    def _current_proxy(self):
        self._save_proxy()
        return self.proxy_combo.currentText() or None

    def _fetch_formats(self):
        if self.fetch_thread is not None and self.fetch_thread.isRunning():
            return
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Ошибка", "Введите URL видео")
            return
        proxy = self._current_proxy()
        self.lbl_status.setText("⏳ Получение информации о видео...")
        self.btn_fetch.setEnabled(False)
        self.formats_card.hide()
        self.active_cookie_source = None
        self.fetch_thread = FetchFormatsThread(url, self.cookie_choice, proxy)
        self.fetch_thread.formats_ready.connect(self._on_formats)
        self.fetch_thread.failed.connect(self._on_fetch_error)
        self.fetch_thread.start()

    def _on_formats(self, formats, cookie_source):
        self.formats = formats
        self.active_cookie_source = cookie_source
        status = f"✅ Найдено форматов: {len(formats)}"
        cookie_note = self._cookie_label(cookie_source)
        if cookie_note:
            status += f"  •  использованы {cookie_note}"
        self.lbl_status.setText(status)
        self.btn_fetch.setEnabled(True)
        self._populate_formats(formats)
        self.formats_card.show()

    @staticmethod
    def _cookie_label(source):
        if not source:
            return ""
        mode, value = source
        if mode == "browser":
            names = dict(COOKIE_BROWSERS)
            return f"cookies: {names.get(value, value)}"
        if mode == "file":
            return f"cookies: {os.path.basename(value)}"
        return ""

    def _on_cookie_changed(self, index):
        choice = self.cookie_combo.itemData(index)
        if not choice:
            return
        mode, value = choice
        if mode == "file" and not value:
            path, _ = QFileDialog.getOpenFileName(
                self, "Выберите файл cookies.txt", "",
                "Cookies (*.txt);;Все файлы (*)"
            )
            if not path:
                self.cookie_combo.blockSignals(True)
                self.cookie_combo.setCurrentIndex(self._prev_cookie_index)
                self.cookie_combo.blockSignals(False)
                return
            self.cookie_combo.setItemText(index, f"Файл: {os.path.basename(path)}")
            self.cookie_choice = ("file", path)
        else:
            self.cookie_choice = choice
        self._prev_cookie_index = index
        # Источник cookies, сработавший при получении форматов, больше не актуален.
        self.active_cookie_source = None

    def _populate_formats(self, formats):
        # Clear old buttons
        for btn in self.btn_group.buttons():
            self.btn_group.removeButton(btn)
        while self.formats_grid.count():
            item = self.formats_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for fmt in formats:
            btn = FormatButton(fmt)
            self.btn_group.addButton(btn)
            self.formats_grid.addWidget(btn)
            btn.clicked.connect(lambda checked, b=btn: self._on_format_selected(b))

        self.formats_grid.addStretch()
        self.btn_download.setEnabled(False)

    def _on_format_selected(self, btn):
        self.btn_download.setEnabled(True)

    def _choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Выберите папку", self.save_path)
        if path:
            self.save_path = path
            self.lbl_path.setText(path)

    def _start_download(self):
        if self.dl_thread is not None and self.dl_thread.isRunning():
            return
        selected = self.btn_group.checkedButton()
        if not selected:
            QMessageBox.warning(self, "Ошибка", "Выберите формат")
            return
        fmt = selected.fmt
        url = self.url_input.text().strip()
        proxy = self._current_proxy()
        self.btn_download.setEnabled(False)
        self.lbl_status.setText("⏳ Загрузка...")
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.lbl_speed.setText("")
        self.dl_thread = DownloadThread(
            url, fmt, self.save_path, self.cookie_choice, self.active_cookie_source, proxy
        )
        self.dl_thread.progress.connect(self._on_progress)
        self.dl_thread.download_finished.connect(self._on_done)
        self.dl_thread.failed.connect(self._on_download_error)
        self.dl_thread.start()

    def _on_progress(self, pct, info):
        self.progress_bar.setValue(pct)
        self.lbl_speed.setText(info)

    def _on_done(self):
        self.progress_bar.setValue(100)
        self.lbl_speed.setText("✅ Загрузка завершена!")
        self.lbl_status.setText("✅ Готово")
        self.btn_download.setEnabled(True)
        QMessageBox.information(self, "Готово", f"Файл сохранён в:\n{self.save_path}")

    def _on_fetch_error(self, msg):
        self.btn_fetch.setEnabled(True)
        self.btn_download.setEnabled(False)
        self.lbl_status.setText("❌ Не удалось получить форматы")
        QMessageBox.critical(self, "Ошибка", msg)

    def _on_download_error(self, msg):
        self.btn_download.setEnabled(True)
        self.lbl_status.setText("❌ Ошибка загрузки")
        self.lbl_speed.setText("❌ Не удалось скачать")
        QMessageBox.critical(self, "Ошибка", msg)

    def closeEvent(self, event):
        for thread in (self.fetch_thread, self.dl_thread):
            if thread is not None and thread.isRunning():
                thread.requestInterruption()
                thread.wait(2000)
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
