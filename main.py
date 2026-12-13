import ctypes
import json
import platform
import sys
from pathlib import Path
from PySide6.QtCore import QAbstractNativeEventFilter, QPoint, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QPushButton,
    QSizeGrip,
    QSlider,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from ai_client import OllamaClient

SETTINGS_PATH = Path(__file__).resolve().parent / "settings.json"

THEMES = {
    "Океан": {"bg": (16, 22, 38), "border": (120, 190, 255), "btn": "rgba(65, 125, 235, 140)"},
    "Аметист": {"bg": (28, 18, 44), "border": (185, 130, 255), "btn": "rgba(135, 85, 235, 140)"},
    "Изумруд": {"bg": (14, 34, 34), "border": (95, 230, 185), "btn": "rgba(40, 165, 130, 140)"},
    "Графит": {"bg": (24, 24, 28), "border": (160, 165, 175), "btn": "rgba(95, 100, 115, 150)"},
}

HOTKEY_MAP = {
    "Ctrl+Alt+V": (0x0001 | 0x0002, 0x56),
    "Ctrl+Alt+C": (0x0001 | 0x0002, 0x43),
    "Ctrl+Shift+V": (0x0002 | 0x0004, 0x56),
    "Ctrl+Alt+X": (0x0001 | 0x0002, 0x58),
    "Ctrl+Alt+Z": (0x0001 | 0x0002, 0x5A),
    "Ctrl+Shift+X": (0x0002 | 0x0004, 0x58),
}


I18N = {
    "ru": {
        "theme": "Тема:",
        "opacity": "Прозр:",
        "contrast": "Контраст:",
        "lang": "Язык:",
        "win_hk": "Окно:",
        "mini_hk": "Мини:",
        "clip_ph": "Текст из буфера...",
        "custom_ph": "Свой запрос (Enter)...",
        "res_ph": "Ответ...",
        "explain": "Объяснить",
        "translate": "Перевести",
        "fix_code": "Код",
        "summarize": "Кратко",
        "key_ph": "API ключ выбранного провайдера...",
        "ghost_hint": "1:Объяснить  2:Перевод  3:Код  4:Кратко  |  Enter:Запрос  Esc:Скрыть",
    },
    "en": {
        "theme": "Theme:",
        "opacity": "Opacity:",
        "contrast": "Contrast:",
        "lang": "Lang:",
        "win_hk": "Main:",
        "mini_hk": "Mini:",
        "clip_ph": "Clipboard text...",
        "custom_ph": "Custom prompt (Enter)...",
        "res_ph": "Response...",
        "explain": "Explain",
        "translate": "Translate",
        "fix_code": "Fix Code",
        "summarize": "Summarize",
        "key_ph": "API key for selected provider...",
        "ghost_hint": "1:Explain  2:Translate  3:Code  4:Short  |  Enter:Ask  Esc:Hide",
    },
}


def load_settings() -> dict:
    defaults = {
        "theme": "Океан",
        "opacity": 78,
        "contrast": 92,
        "lang": "en",
        "hotkey_main": "Ctrl+Alt+V",
        "hotkey_ghost": "Ctrl+Alt+X",
        "keys": {"groq": "", "gemini": "", "openrouter": "", "openai": ""},
    }
    if SETTINGS_PATH.exists():
        try:
            defaults.update(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return defaults


def save_settings(data: dict) -> None:
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def grab_selection_windows():
    if platform.system().lower() == "windows":
        u32 = ctypes.windll.user32
        u32.keybd_event(0x11, 0, 0, 0)      # Ctrl down
        u32.keybd_event(0x43, 0, 0, 0)      # C down
        u32.keybd_event(0x43, 0, 2, 0)      # C up
        u32.keybd_event(0x11, 0, 2, 0)      # Ctrl up


class WinHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callbacks: dict[int, callable]):
        super().__init__()
        self.callbacks = callbacks

    def nativeEventFilter(self, eventType, message):
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            class MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p),
                    ("message", ctypes.c_uint),
                    ("wParam", ctypes.c_uint64),
                    ("lParam", ctypes.c_int64),
                    ("time", ctypes.c_uint),
                    ("pt_x", ctypes.c_long),
                    ("pt_y", ctypes.c_long),
                ]
            msg = ctypes.cast(int(message), ctypes.POINTER(MSG)).contents
            if msg.message == 0x0312 and msg.wParam in self.callbacks:
                self.callbacks[msg.wParam]()
                return True, 0
        return False, 0


class AIStreamWorker(QThread):
    chunk = Signal(str)
    failed = Signal(str)

    def __init__(self, client: OllamaClient, action: str, text: str, custom: str, model: str):
        super().__init__()
        self.client = client
        self.action = action
        self.text = text
        self.custom = custom
        self.model = model

    def run(self):
        try:
            for part in self.client.ask_stream(self.action, self.text, self.custom, self.model):
                self.chunk.emit(part)
        except Exception as exc:
            self.failed.emit(f"\n[Ошибка: {exc}]")


class GhostBar(QWidget):
    """Еле заметное мини-поле: Ctrl+Alt+X -> 1:Объяснить 2:Перевести 3:Код 4:Кратко Enter:Свой запрос."""

    def __init__(self, get_client, get_model, get_settings, on_open_hide_main=None):
        super().__init__()
        self.get_client = get_client
        self.get_model = get_model
        self.get_settings = get_settings
        self.on_open_hide_main = on_open_hide_main
        self._workers: list[AIStreamWorker] = []
        self._drag_pos: QPoint | None = None

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(280, 74)
        self.resize(360, 120)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)

        self.hint = QLabel("1:Объяснить  2:Перевод  3:Код  4:Кратко  |  Enter:Запрос  Esc:Скрыть")
        self.hint.setStyleSheet("color: rgba(220,235,255,140); font-size: 10px;")
        lay.addWidget(self.hint)

        self.edit = QTextEdit()
        self.edit.setPlaceholderText("Буфер обмена...")
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit)

        QShortcut(QKeySequence("Esc"), self, self.hide)
        scr = QApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 20, scr.bottom() - self.height() - 20)

    def eventFilter(self, obj, event):
        if obj is self.edit and event.type() == event.Type.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4) and mods == Qt.NoModifier:
                act = {Qt.Key_1: "explain", Qt.Key_2: "translate", Qt.Key_3: "fix_code", Qt.Key_4: "summarize"}[key]
                self._run(act)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter) and not (mods & Qt.ShiftModifier):
                self._run("custom")
                return True
        return super().eventFilter(obj, event)

    def toggle_open(self):
        if self.isVisible():
            self.hide()
            return
        grab_selection_windows()
        QTimer.singleShot(90, self._show_with_clip)

    def _show_with_clip(self):
        if self.on_open_hide_main:
            self.on_open_hide_main()
        self.setWindowOpacity(max(0.3, min(1.0, self.get_settings()["opacity"] / 100.0)))
        txt = (QApplication.clipboard().text() or "").strip()
        if txt:
            self.edit.setPlainText(txt)
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def _run(self, action: str):
        txt = self.edit.toPlainText().strip()
        if not txt:
            return
        self.edit.clear()
        w = AIStreamWorker(self.get_client(), action, txt, txt if action == "custom" else "", self.get_model())
        self._workers.append(w)
        w.chunk.connect(self._append)
        w.failed.connect(self._append)
        w.finished.connect(lambda x=w: self._workers.remove(x) if x in self._workers else None)
        w.start()

    def _append(self, part: str):
        c = self.edit.textCursor()
        c.movePosition(c.MoveOperation.End)
        c.insertText(part)
        self.edit.setTextCursor(c)

    def paintEvent(self, event):
        s = self.get_settings()
        th = THEMES.get(s["theme"], THEMES["Океан"])
        alpha = max(45, min(230, int(s["opacity"] * 2.0)))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(*th["bg"], alpha))
        p.setPen(QColor(*th["border"], 75))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 10, 10)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None


class ClipMindWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.client = OllamaClient(keys=self.settings.get("keys", {}))
        self.history: list[str] = []
        self._workers: list[AIStreamWorker] = []
        self._drag_pos: QPoint | None = None

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(380, 320)
        self.resize(450, 390)

        self.ghost = GhostBar(lambda: self.client, lambda: self.model_box.currentText(), lambda: self.settings, self.hide)

        self._build_ui()
        self._apply_theme()
        self._apply_lang()
        self._init_tray()
        self._init_clipboard()
        self._register_hotkeys()
        self._snap_bottom_right()

    def _snap_bottom_right(self):
        scr = QApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 18, scr.bottom() - self.height() - 18)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 8)
        root.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("⚡ ClipMind")
        title.setStyleSheet("font-weight: 700; font-size: 13px;")

        self.model_box = QComboBox()
        self.model_box.addItems(self.client.list_models())
        self.model_box.setMaximumWidth(140)

        btn_hist = QPushButton("🕘")
        btn_hist.setFixedSize(26, 24)
        btn_hist.clicked.connect(lambda: self.history_list.setVisible(not self.history_list.isVisible()))

        btn_cfg = QPushButton("⚙️")
        btn_cfg.setFixedSize(26, 24)
        btn_cfg.clicked.connect(lambda: self.cfg_panel.setVisible(not self.cfg_panel.isVisible()))

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(24, 24)
        btn_close.clicked.connect(self.hide)

        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.model_box)
        header.addWidget(btn_hist)
        header.addWidget(btn_cfg)
        header.addWidget(btn_close)
        root.addLayout(header)

        # Панель настроек (цвет, прозрачность, бинды, Groq)
        self.cfg_panel = QWidget()
        self.cfg_panel.setVisible(False)
        cfg_lay = QVBoxLayout(self.cfg_panel)
        cfg_lay.setContentsMargins(6, 6, 6, 6)
        cfg_lay.setSpacing(6)

        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self.theme_box = QComboBox()
        self.theme_box.addItems(list(THEMES.keys()))
        self.theme_box.setMinimumWidth(88)
        self.theme_box.setCurrentText(self.settings["theme"])
        self.theme_box.currentTextChanged.connect(self._on_theme_change)

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(int(self.settings["opacity"]))
        self.opacity_slider.valueChanged.connect(self._on_opacity_slide)
        self.opacity_slider.sliderReleased.connect(lambda: save_settings(self.settings))

        self.lang_box = QComboBox()
        self.lang_box.addItems(["ru", "en"])
        self.lang_box.setCurrentText(self.settings.get("lang", "ru"))
        self.lang_box.currentTextChanged.connect(self._on_lang_change)

        self.lbl_theme = QLabel("Тема:")
        self.lbl_opacity = QLabel("Прозр:")
        self.lbl_lang = QLabel("Язык:")
        row1.addWidget(self.lbl_theme)
        row1.addWidget(self.theme_box)
        row1.addWidget(self.lbl_opacity)
        row1.addWidget(self.opacity_slider)
        row1.addWidget(self.lbl_lang)
        row1.addWidget(self.lang_box)
        cfg_lay.addLayout(row1)

        row_contrast = QHBoxLayout()
        row_contrast.setSpacing(6)
        self.lbl_contrast = QLabel("Контраст:")
        self.contrast_slider = QSlider(Qt.Horizontal)
        self.contrast_slider.setRange(60, 100)
        self.contrast_slider.setValue(int(self.settings.get("contrast", 92)))
        self.contrast_slider.valueChanged.connect(self._on_contrast_slide)
        self.contrast_slider.sliderReleased.connect(lambda: save_settings(self.settings))
        row_contrast.addWidget(self.lbl_contrast)
        row_contrast.addWidget(self.contrast_slider)
        cfg_lay.addLayout(row_contrast)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self.hk_main_box = QComboBox()
        self.hk_main_box.addItems(list(HOTKEY_MAP.keys()))
        self.hk_main_box.setCurrentText(self.settings["hotkey_main"])
        self.hk_main_box.currentTextChanged.connect(self._on_hotkey_change)

        self.hk_ghost_box = QComboBox()
        self.hk_ghost_box.addItems(list(HOTKEY_MAP.keys()))
        self.hk_ghost_box.setCurrentText(self.settings["hotkey_ghost"])
        self.hk_ghost_box.currentTextChanged.connect(self._on_hotkey_change)
        self.lbl_win = QLabel("Окно:")
        self.lbl_mini = QLabel("Мини:")
        row2.addWidget(self.lbl_win)
        row2.addWidget(self.hk_main_box)
        row2.addWidget(self.lbl_mini)
        row2.addWidget(self.hk_ghost_box)
        cfg_lay.addLayout(row2)

        row_api = QHBoxLayout()
        row_api.setSpacing(6)
        self.api_prov_box = QComboBox()
        self.api_prov_box.addItems(["groq", "gemini", "openrouter", "openai"])
        self.api_prov_box.currentTextChanged.connect(self._on_api_prov_switch)
        self.api_key_input = QLineEdit(self.settings.get("keys", {}).get("groq", ""))
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.editingFinished.connect(self._on_api_key_save)
        row_api.addWidget(self.api_prov_box)
        row_api.addWidget(self.api_key_input)
        cfg_lay.addLayout(row_api)
        root.addWidget(self.cfg_panel)

        self.history_list = QListWidget()
        self.history_list.setMaximumHeight(75)
        self.history_list.setVisible(False)
        self.history_list.itemClicked.connect(self._on_history_click)
        root.addWidget(self.history_list)

        self.clip_edit = QTextEdit()
        self.clip_edit.setPlaceholderText("Текст из буфера...")
        self.clip_edit.setMaximumHeight(64)
        root.addWidget(self.clip_edit)

        btns = QHBoxLayout()
        btns.setSpacing(5)
        self.action_btns = {}
        for act in ("explain", "translate", "fix_code", "summarize"):
            b = QPushButton(act)
            b.clicked.connect(lambda _=False, a=act: self._run_ai(a))
            btns.addWidget(b)
            self.action_btns[act] = b
        root.addLayout(btns)

        self.custom_input = QLineEdit()
        self.custom_input.setPlaceholderText("Свой запрос (Enter)...")
        self.custom_input.returnPressed.connect(lambda: self._run_ai("custom"))
        root.addWidget(self.custom_input)

        self.result_edit = QTextEdit()
        self.result_edit.setReadOnly(True)
        self.result_edit.setPlaceholderText("Ответ...")
        root.addWidget(self.result_edit)

        bottom = QHBoxLayout()
        bottom.addStretch()
        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)
        bottom.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)
        root.addLayout(bottom)

        QShortcut(QKeySequence("Esc"), self, self.hide)

    def _on_opacity_slide(self, val: int):
        self.settings["opacity"] = val
        self._apply_theme()
        self.update()
        self.ghost.update()

    def _on_theme_change(self, theme_name: str):
        self.settings["theme"] = theme_name
        save_settings(self.settings)
        self._apply_theme()
        self.update()
        self.ghost.update()

    def _on_hotkey_change(self, *_):
        self.settings["hotkey_main"] = self.hk_main_box.currentText()
        self.settings["hotkey_ghost"] = self.hk_ghost_box.currentText()
        save_settings(self.settings)
        self._register_hotkeys()

    def _on_contrast_slide(self, val: int):
        self.settings["contrast"] = val
        self._apply_theme()

    def _on_lang_change(self, lang: str):
        self.settings["lang"] = lang
        save_settings(self.settings)
        self._apply_lang()

    def _apply_lang(self):
        t = I18N.get(self.settings.get("lang", "ru"), I18N["ru"])
        self.lbl_theme.setText(t["theme"])
        self.lbl_opacity.setText(t["opacity"])
        self.lbl_contrast.setText(t["contrast"])
        self.lbl_lang.setText(t["lang"])
        self.lbl_win.setText(t["win_hk"])
        self.lbl_mini.setText(t["mini_hk"])
        self.clip_edit.setPlaceholderText(t["clip_ph"])
        self.custom_input.setPlaceholderText(t["custom_ph"])
        self.result_edit.setPlaceholderText(t["res_ph"])
        self.api_key_input.setPlaceholderText(t["key_ph"])
        self.ghost.hint.setText(t["ghost_hint"])
        for act, btn in self.action_btns.items():
            btn.setText(t[act])

    def _on_api_prov_switch(self, prov: str):
        self.api_key_input.setText(self.settings.get("keys", {}).get(prov, ""))

    def _on_api_key_save(self):
        prov = self.api_prov_box.currentText()
        keys = self.settings.setdefault("keys", {})
        keys[prov] = self.api_key_input.text().strip()
        save_settings(self.settings)
        self.client.keys = keys
        cur = self.model_box.currentText()
        self.model_box.clear()
        self.model_box.addItems(self.client.list_models())
        if cur in [self.model_box.itemText(i) for i in range(self.model_box.count())]:
            self.model_box.setCurrentText(cur)

    def _apply_theme(self):
        th = THEMES.get(self.settings["theme"], THEMES["Океан"])
        b = th["border"]
        bg_a = max(35, min(220, int(self.settings["opacity"] * 2.1)))
        c_val = int(175 + (self.settings.get("contrast", 92) - 60) * (80 / 40))
        c_val = max(175, min(255, c_val))
        txt_col = f"rgb({c_val}, {min(255, c_val + 4)}, 255)"
        self.setStyleSheet(f"""
            QWidget {{ color: {txt_col}; font-family: 'Segoe UI'; font-size: 12px; }}
            QTextEdit, QLineEdit, QListWidget, QComboBox {{
                background: rgba(10, 14, 26, {bg_a});
                border: 1px solid rgba({b[0]}, {b[1]}, {b[2]}, 65);
                border-radius: 8px;
                padding: 4px 6px;
            }}
            QPushButton {{
                background: {th["btn"]};
                border: 1px solid rgba({b[0]}, {b[1]}, {b[2]}, 80);
                border-radius: 7px;
                padding: 4px 8px;
                font-weight: 600;
            }}
            QPushButton:hover {{ background: rgba({b[0]}, {b[1]}, {b[2]}, 190); }}
        """)
        self.ghost.edit.setStyleSheet(f"color: {txt_col}; background: rgba(10,14,26,{bg_a}); border-radius: 8px; padding: 4px;")

    def paintEvent(self, event):
        th = THEMES.get(self.settings["theme"], THEMES["Океан"])
        alpha = max(50, min(245, int(self.settings["opacity"] * 2.4)))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(*th["bg"], alpha))
        p.setPen(QColor(*th["border"], 95))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def _init_tray(self):
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(95, 175, 255))
        p.setPen(Qt.NoPen)
        p.drawEllipse(4, 4, 24, 24)
        p.end()

        self.tray = QSystemTrayIcon(QIcon(pix), self)
        menu = QMenu()
        act_open = QAction("Окно ClipMind", self)
        act_open.triggered.connect(self.open_with_clipboard)
        act_ghost = QAction("Мини-поле (Ghost)", self)
        act_ghost.triggered.connect(self.ghost.toggle_open)
        act_quit = QAction("Выход", self)
        act_quit.triggered.connect(QApplication.quit)
        menu.addAction(act_open)
        menu.addAction(act_ghost)
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _init_clipboard(self):
        self.cb = QApplication.clipboard()
        self.cb.dataChanged.connect(self._on_clipboard_change)
        self._on_clipboard_change()

    def _on_clipboard_change(self):
        text = (self.cb.text() or "").strip()
        if text and (not self.history or self.history[0] != text):
            self.history.insert(0, text)
            self.history = self.history[:20]
            self.history_list.clear()
            for item in self.history:
                self.history_list.addItem(item.replace("\n", " ")[:65])

    def _on_history_click(self, item):
        idx = self.history_list.row(item)
        if 0 <= idx < len(self.history):
            self.clip_edit.setPlainText(self.history[idx])

    def _register_hotkeys(self):
        if platform.system().lower() != "windows":
            return
        ctypes.windll.user32.UnregisterHotKey(None, 2)
        ctypes.windll.user32.UnregisterHotKey(None, 3)
        m1, k1 = HOTKEY_MAP.get(self.settings["hotkey_main"], (0x0003, 0x56))
        m2, k2 = HOTKEY_MAP.get(self.settings["hotkey_ghost"], (0x0003, 0x58))
        ctypes.windll.user32.RegisterHotKey(None, 2, m1, k1)
        ctypes.windll.user32.RegisterHotKey(None, 3, m2, k2)
        if not hasattr(self, "_hk"):
            self._hk = WinHotkeyFilter({2: self.open_with_clipboard, 3: self.ghost.toggle_open})
            QApplication.instance().installNativeEventFilter(self._hk)

    def open_with_clipboard(self):
        if self.isVisible():
            self.hide()
            return
        grab_selection_windows()
        QTimer.singleShot(90, self._show_main_with_clip)

    def _show_main_with_clip(self):
        self.ghost.hide()
        text = (self.cb.text() or "").strip()
        if text:
            self.clip_edit.setPlainText(text)
        self.show()
        self.raise_()
        self.activateWindow()

    def _run_ai(self, action: str):
        text = self.clip_edit.toPlainText().strip()
        if not text:
            self.result_edit.setPlainText("Буфер обмена пуст.")
            return
        self.result_edit.clear()
        model = self.model_box.currentText()
        worker = AIStreamWorker(self.client, action, text, self.custom_input.text(), model)
        self._workers.append(worker)
        worker.chunk.connect(self._append_chunk)
        worker.failed.connect(self._append_chunk)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)
        worker.start()

    def _append_chunk(self, part: str):
        c = self.result_edit.textCursor()
        c.movePosition(c.MoveOperation.End)
        c.insertText(part)
        self.result_edit.setTextCursor(c)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    win = ClipMindWindow()
    win.open_with_clipboard()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
