import sys
import os
import webbrowser
from PyQt6.QtCore import (
    Qt, pyqtSignal, QPropertyAnimation, QEasingCurve,
    QTimer, QRunnable, QThreadPool, QObject
)
from PyQt6.QtGui import QPixmap, QImageReader, QImage
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QScrollArea, QStackedWidget,
    QGridLayout, QFrame, QButtonGroup, QComboBox, QSlider,
    QSpinBox, QDoubleSpinBox, QFormLayout, QMenu
)

from core.catalog_repository import CatalogRepository

# --- Настройки темы ---
DARK_BG = "#121212"
SURFACE = "#1e1e1e"
SURFACE_LIGHT = "#2d2d2d"
ACCENT = "#00E676"
TEXT = "#E0E0E0"
TEXT_MUTED = "#A0A0A0"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIXMAP_CACHE = {}
LOADING_KEYS = set()


class ImageWorkerSignals(QObject):
    finished = pyqtSignal(tuple, QImage)


class ImageLoaderTask(QRunnable):
    """Фоновая задача для декодирования картинки без блокировки интерфейса."""
    def __init__(self, rel_path, w, h, key):
        super().__init__()
        self.rel_path = rel_path
        self.w = w
        self.h = h
        self.key = key
        self.signals = ImageWorkerSignals()

    def run(self):
        full_path = self.rel_path if os.path.isabs(self.rel_path) else os.path.join(BASE_DIR, self.rel_path)
        if not os.path.exists(full_path):
            self.signals.finished.emit(self.key, QImage())
            return

        reader = QImageReader(full_path)
        reader.setAutoTransform(True)
        orig_size = reader.size()
        if orig_size.isValid():
            reader.setScaledSize(orig_size.scaled(self.w, self.h, Qt.AspectRatioMode.KeepAspectRatioByExpanding))

        img = reader.read()
        self.signals.finished.emit(self.key, img)


STYLESHEET = f"""
QMainWindow {{ background-color: {DARK_BG}; }}
QWidget {{ color: {TEXT}; font-family: 'Segoe UI', Arial, sans-serif; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{
    border: none; background: {DARK_BG}; width: 10px; margin: 0px;
}}
QScrollBar::handle:vertical {{
    background: {SURFACE_LIGHT}; min-height: 20px; border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{ background: #555; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {SURFACE_LIGHT};
    border: 1px solid #333;
    border-radius: 8px;
    padding: 8px;
    color: {TEXT};
    font-size: 14px;
}}
QComboBox::drop-down {{ border: none; }}
QComboBox QAbstractItemView {{
    background-color: {SURFACE};
    color: {TEXT};
    selection-background-color: {SURFACE_LIGHT};
    border: 1px solid #333;
}}

QSlider::groove:horizontal {{
    border: 1px solid #333;
    height: 6px;
    background: {SURFACE_LIGHT};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {ACCENT};
    width: 16px;
    margin: -5px 0;
    border-radius: 8px;
}}

QPushButton {{
    background-color: {SURFACE_LIGHT};
    border: none;
    border-radius: 8px;
    padding: 10px 15px;
    color: {TEXT};
    font-size: 14px;
}}
QPushButton:hover {{ background-color: #3a3a3a; }}
QPushButton:pressed {{ background-color: #222; }}

QMenu {{
    background-color: {SURFACE};
    border: 1px solid {SURFACE_LIGHT};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{
    padding: 8px 30px 8px 20px;
    border-radius: 4px;
}}
QMenu::item:selected {{ background-color: {SURFACE_LIGHT}; color: {ACCENT}; }}
"""


class BaseMediaCard(QFrame):
    clicked = pyqtSignal(int)

    def __init__(self, item, img_w, img_h):
        super().__init__()
        self.item_id = item["item_id"]
        self.poster_path = item.get("poster_path")
        self.img_w = img_w
        self.img_h = img_h
        self.image_loaded = False
        self.img_label = None

    def request_image(self, async_loader_callback):
        if self.image_loaded:
            return
        if not self.poster_path:
            self.image_loaded = True
            self.img_label.setText("Нет постера")
            return

        key = (self.poster_path, self.img_w, self.img_h)
        if key in PIXMAP_CACHE:
            self.image_loaded = True
            pix = PIXMAP_CACHE[key]
            if pix:
                self.img_label.setPixmap(pix)
            else:
                self.img_label.setText("Нет постера")
            return

        async_loader_callback(self.poster_path, self.img_w, self.img_h, self)

    def apply_pixmap(self, pixmap):
        self.image_loaded = True
        if pixmap:
            self.img_label.setPixmap(pixmap)
        else:
            self.img_label.setText("Нет постера")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.item_id)


class MovieCardWidget(BaseMediaCard):
    def __init__(self, item):
        super().__init__(item, 260, 320)
        self.setFixedSize(260, 420)
        self.setObjectName("movieCard")
        self.setStyleSheet(f"""
            QFrame#movieCard {{
                background-color: {SURFACE};
                border: 1px solid #282828;
                border-radius: 12px;
            }}
            QFrame#movieCard:hover {{
                background-color: {SURFACE_LIGHT};
                border: 1px solid {ACCENT};
            }}
        """)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.img_label = QLabel("Загрузка...")
        self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_label.setFixedSize(260, 320)
        self.img_label.setStyleSheet(
            f"border-top-left-radius: 12px; border-top-right-radius: 12px; background-color: #262626; color: {TEXT_MUTED};"
        )
        layout.addWidget(self.img_label)

        info_layout = QVBoxLayout()
        info_layout.setContentsMargins(15, 0, 15, 15)

        title_lbl = QLabel(item.get("title", "Без названия"))
        title_lbl.setStyleSheet("font-weight: bold; font-size: 16px; border: none; background: transparent;")
        title_lbl.setWordWrap(True)

        info_text = f"{item.get('genres', 'Жанр')} | ★ {item.get('rating', '-')} | {item.get('release_year', '-')}"
        info_lbl = QLabel(info_text)
        info_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; border: none; background: transparent;")
        info_lbl.setWordWrap(True)

        info_layout.addWidget(title_lbl)
        info_layout.addWidget(info_lbl)
        layout.addLayout(info_layout)


class MovieListItemWidget(BaseMediaCard):
    def __init__(self, item):
        super().__init__(item, 160, 220)
        self.setFixedHeight(220)
        self.setObjectName("listCard")
        self.setStyleSheet(f"""
            QFrame#listCard {{
                background-color: {SURFACE};
                border: 1px solid #282828;
                border-radius: 12px;
            }}
            QFrame#listCard:hover {{
                background-color: {SURFACE_LIGHT};
                border: 1px solid {ACCENT};
            }}
        """)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 20, 0)
        layout.setSpacing(20)

        self.img_label = QLabel("Загрузка...")
        self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_label.setFixedSize(160, 220)
        self.img_label.setStyleSheet(
            f"border-top-left-radius: 12px; border-bottom-left-radius: 12px; background-color: #262626; color: {TEXT_MUTED};"
        )
        layout.addWidget(self.img_label)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 15, 0, 15)

        title = QLabel(item.get("title", "Без названия"))
        title.setStyleSheet("font-size: 20px; font-weight: bold; border: none; background: transparent;")

        meta = QLabel(f"Жанр: {item.get('genres', '-')} | Год: {item.get('release_year', '-')} | ★ {item.get('rating', '-')}")
        meta.setStyleSheet(f"color: {ACCENT}; font-size: 14px; border: none; background: transparent;")

        desc_text = item.get("description", "")
        desc = QLabel(desc_text[:250] + "..." if len(desc_text) > 250 else desc_text)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 14px; line-height: 1.5; border: none; background: transparent;")

        text_layout.addWidget(title)
        text_layout.addWidget(meta)
        text_layout.addWidget(desc)
        text_layout.addStretch()
        layout.addLayout(text_layout, 1)


class KinoSlopWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("КиноСлоп")
        self.resize(1400, 900)
        self.setStyleSheet(STYLESHEET)

        self.repo = CatalogRepository()
        self.thread_pool = QThreadPool.globalInstance()
        self.thread_pool.setMaxThreadCount(4)
        self.pending_callbacks = {}

        self.current_category_id = None
        self.current_item_id = None
        self.filters_visible = False
        self.current_sort = "rating_desc"
        self.grid_widgets = []
        self.list_widgets = []
        self.last_cols = 0

        self.stream_timer = QTimer(self)
        self.stream_timer.setSingleShot(True)
        self.stream_timer.setInterval(30)
        self.stream_timer.timeout.connect(self.stream_visible_images)

        self.init_ui()

        self.anim = QPropertyAnimation(self.filter_panel, b"maximumWidth")
        self.anim.setDuration(220)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.finished.connect(self.on_filter_anim_finished)

        self.load_data()

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(20)
        left_layout = QVBoxLayout()
        top_bar = QHBoxLayout()
        top_bar.setSpacing(15)
        self.logo_btn = QPushButton("КИНОСЛОП")
        self.logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logo_btn.setStyleSheet(f"font-size: 32px; font-weight: 900; color: {ACCENT};
        background: transparent; border: none; padding: 0;")
        self.logo_btn.clicked.connect(self.go_home)
        top_bar.addWidget(self.logo_btn)