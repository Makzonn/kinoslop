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
        self.logo_btn.setStyleSheet(f"font-size: 32px; font-weight: 900; color: {ACCENT}; background: transparent; border: none; padding: 0;")
        self.logo_btn.clicked.connect(self.go_home)
        top_bar.addWidget(self.logo_btn)

        search_cat_layout = QVBoxLayout()
        search_cat_layout.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Поиск...")
        self.search_input.returnPressed.connect(self.load_data)
        search_cat_layout.addWidget(self.search_input)

        cat_btn_layout = QHBoxLayout()
        cat_btn_layout.setSpacing(10)
        self.category_group = QButtonGroup(self)
        self.category_group.setExclusive(True)

        repo_cats = self.repo.get_categories()
        desired_names = ["Фильмы", "Сериалы", "Аниме", "Мультфильмы", "Мультсериалы"]
        self.category_buttons = []

        for name in desired_names:
            cat_match = next((c for c in repo_cats if c["name"].lower() == name.lower()), None)
            cat_id = cat_match["category_id"] if cat_match else None

            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {SURFACE}; color: {TEXT};
                    border: 1px solid {SURFACE_LIGHT}; border-radius: 6px; padding: 8px 15px; font-weight: bold;
                }}
                QPushButton:hover {{ background-color: {SURFACE_LIGHT}; }}
                QPushButton:checked {{ background-color: {ACCENT}; color: #000; border: 1px solid {ACCENT}; }}
            """)
            btn.clicked.connect(lambda checked, cid=cat_id, b=btn: self.on_category_clicked(cid, b))
            self.category_group.addButton(btn)
            self.category_buttons.append(btn)
            cat_btn_layout.addWidget(btn)

        search_cat_layout.addLayout(cat_btn_layout)
        top_bar.addLayout(search_cat_layout, 1)

        icons_layout = QHBoxLayout()
        icons_layout.setSpacing(10)

        self.btn_sort = QPushButton("⇅ Сортировка")
        self.btn_sort.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_menu = QMenu(self)
        sort_options = [
            ("По рейтингу (убыв.)", "rating_desc"), ("По рейтингу (возр.)", "rating_asc"),
            ("По году (новые)", "year_desc"), ("По году (старые)", "year_asc"),
            ("По названию (А-Я)", "title_asc")
        ]
        for label, key in sort_options:
            action = self.sort_menu.addAction(label)
            action.triggered.connect(lambda checked, k=key: self.set_sort(k))
        self.btn_sort.setMenu(self.sort_menu)
        icons_layout.addWidget(self.btn_sort)

        self.btn_filter = QPushButton("≡ Фильтры")
        self.btn_filter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_filter.clicked.connect(self.toggle_filters)
        icons_layout.addWidget(self.btn_filter)

        top_bar.addLayout(icons_layout)
        left_layout.addLayout(top_bar)

        self.stacked_widget = QStackedWidget()

        # Экран 1: Сетка
        self.grid_scroll = QScrollArea()
        self.grid_scroll.setWidgetResizable(True)
        self.grid_scroll.verticalScrollBar().valueChanged.connect(self.schedule_stream)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.grid_layout.setSpacing(25)
        self.grid_scroll.setWidget(self.grid_container)
        self.stacked_widget.addWidget(self.grid_scroll)

        # Экран 2: Список
        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.verticalScrollBar().valueChanged.connect(self.schedule_stream)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.list_layout.setSpacing(15)
        self.list_scroll.setWidget(self.list_container)
        self.stacked_widget.addWidget(self.list_scroll)

        # Экран 3: Детали
        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_container = QWidget()
        self.detail_main_layout = QVBoxLayout(self.detail_container)
        self.detail_main_layout.setContentsMargins(0, 0, 0, 20)

        self.btn_back = QPushButton("← Назад")
        self.btn_back.setStyleSheet(f"font-size: 16px; background: transparent; border: none; color: {TEXT_MUTED}; text-align: left;")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self.go_back)
        self.detail_main_layout.addWidget(self.btn_back)

        self.detail_content_layout = QHBoxLayout()
        self.detail_content_layout.setSpacing(30)

        self.detail_left = QVBoxLayout()
        self.detail_img = QLabel()
        self.detail_img.setFixedSize(350, 520)
        self.detail_img.setStyleSheet("border-radius: 12px; background-color: #262626;")
        self.detail_left.addWidget(self.detail_img)

        self.btn_watch = QPushButton("▶ Смотреть")
        self.btn_watch.setStyleSheet(f"""
            QPushButton {{ background-color: {ACCENT}; color: #000; font-size: 18px; font-weight: bold; padding: 15px; border-radius: 8px; }}
            QPushButton:hover {{ background-color: #00c864; }}
        """)
        self.btn_watch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_watch.clicked.connect(self.open_browser)
        self.detail_left.addWidget(self.btn_watch)
        self.detail_left.addStretch()

        self.detail_right = QVBoxLayout()
        self.detail_title = QLabel()
        self.detail_title.setStyleSheet("font-size: 32px; font-weight: bold;")
        self.detail_title.setWordWrap(True)
        self.detail_right.addWidget(self.detail_title)

        self.detail_info_grid = QGridLayout()
        self.detail_info_grid.setVerticalSpacing(10)
        self.detail_info_grid.setHorizontalSpacing(20)
        self.detail_right.addLayout(self.detail_info_grid)

        self.detail_desc = QLabel()
        self.detail_desc.setWordWrap(True)
        self.detail_desc.setStyleSheet(f"font-size: 16px; line-height: 1.6; color: {TEXT}; margin-top: 15px;")
        self.detail_right.addWidget(self.detail_desc)
        self.detail_right.addStretch()

        self.detail_content_layout.addLayout(self.detail_left)
        self.detail_content_layout.addLayout(self.detail_right, 1)
        self.detail_main_layout.addLayout(self.detail_content_layout)
        self.detail_scroll.setWidget(self.detail_container)
        self.stacked_widget.addWidget(self.detail_scroll)

        left_layout.addWidget(self.stacked_widget)
        main_layout.addLayout(left_layout, 1)

        # Панель фильтров
        self.filter_panel = QFrame()
        self.filter_panel.setMaximumWidth(0)
        self.filter_panel.setVisible(False)
        self.filter_panel.setStyleSheet(f"background-color: {SURFACE}; border-radius: 12px;")

        filter_layout = QVBoxLayout(self.filter_panel)
        filter_layout.setContentsMargins(20, 30, 20, 30)
        filter_layout.setSpacing(15)

        filter_title = QLabel("Фильтры")
        filter_title.setStyleSheet("font-size: 24px; font-weight: bold; color: white;")
        filter_layout.addWidget(filter_title)

        form = QFormLayout()
        form.setVerticalSpacing(15)

        try:
            genres = self.repo.get_unique_genres()
        except Exception:
            genres = []

        lbl_style = f"font-size: 14px; color: {TEXT_MUTED};"

        self.filter_genre = QComboBox()
        self.filter_genre.addItem("Любой", None)
        for g in genres:
            self.filter_genre.addItem(g, g)
        form.addRow(QLabel("Жанр", styleSheet=lbl_style), self.filter_genre)

        year_container = QWidget()
        year_layout = QHBoxLayout(year_container)
        year_layout.setContentsMargins(0, 0, 0, 0)

        self.filter_year_slider = QSlider(Qt.Orientation.Horizontal)
        self.filter_year_slider.setRange(1900, 2026)
        self.filter_year_spin = QSpinBox()
        self.filter_year_spin.setRange(0, 2100)
        self.filter_year_spin.setSpecialValueText("Любой")
        self.filter_year_slider.valueChanged.connect(self.filter_year_spin.setValue)
        self.filter_year_spin.valueChanged.connect(self.filter_year_slider.setValue)
        self.filter_year_spin.setValue(0)

        year_layout.addWidget(self.filter_year_slider)
        year_layout.addWidget(self.filter_year_spin)
        form.addRow(QLabel("Год от", styleSheet=lbl_style), year_container)

        self.filter_rating = QDoubleSpinBox()
        self.filter_rating.setRange(0, 10)
        self.filter_rating.setSingleStep(0.5)
        self.filter_rating.setSpecialValueText("Любая")
        form.addRow(QLabel("Оценка от", styleSheet=lbl_style), self.filter_rating)

        self.filter_studio = QLineEdit()
        self.filter_studio.setPlaceholderText("Любая")
        form.addRow(QLabel("Студия", styleSheet=lbl_style), self.filter_studio)

        self.filter_country = QLineEdit()
        self.filter_country.setPlaceholderText("Любая")
        form.addRow(QLabel("Страна", styleSheet=lbl_style), self.filter_country)

        filter_layout.addLayout(form)
        filter_layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_apply = QPushButton("Применить")
        btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply.setStyleSheet(f"background-color: {ACCENT}; color: black; font-weight: bold; padding: 12px;")
        btn_apply.clicked.connect(self.load_data)

        btn_reset = QPushButton("Сбросить")
        btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset.setStyleSheet("padding: 12px;")
        btn_reset.clicked.connect(self.reset_filters)

        btn_layout.addWidget(btn_apply)
        btn_layout.addWidget(btn_reset)
        filter_layout.addLayout(btn_layout)

        main_layout.addWidget(self.filter_panel)

    def enqueue_image_load(self, rel_path, w, h, target_widget):
        key = (rel_path, w, h)
        self.pending_callbacks.setdefault(key, []).append(target_widget)

        if key in LOADING_KEYS:
            return

        LOADING_KEYS.add(key)
        task = ImageLoaderTask(rel_path, w, h, key)
        task.signals.finished.connect(self.on_image_loaded)
        self.thread_pool.start(task)

    def on_image_loaded(self, key, qimage):
        LOADING_KEYS.discard(key)
        pixmap = QPixmap.fromImage(qimage) if not qimage.isNull() else None
        PIXMAP_CACHE[key] = pixmap

        widgets = self.pending_callbacks.pop(key, [])
        for w in widgets:
            try:
                if w and w.isVisible():
                    w.apply_pixmap(pixmap)
            except RuntimeError:
                pass

    def schedule_stream(self):
        if not self.stream_timer.isActive():
            self.stream_timer.start()

    def stream_visible_images(self):
        """Запускает фоновую загрузку только для видимых карточек (+запас 400px)."""
        idx = self.stacked_widget.currentIndex()
        buffer_px = 400

        if idx == 0 and self.grid_widgets:
            scroll_y = self.grid_scroll.verticalScrollBar().value()
            view_h = self.grid_scroll.viewport().height()
            top_bound = scroll_y - buffer_px
            bottom_bound = scroll_y + view_h + buffer_px

            for card in self.grid_widgets:
                if not card.image_loaded:
                    y = card.y()
                    if bottom_bound >= y and (y + card.height()) >= top_bound:
                        card.request_image(self.enqueue_image_load)

        elif idx == 1 and self.list_widgets:
            scroll_y = self.list_scroll.verticalScrollBar().value()
            view_h = self.list_scroll.viewport().height()
            top_bound = scroll_y - buffer_px
            bottom_bound = scroll_y + view_h + buffer_px

            for item_widget in self.list_widgets:
                if not item_widget.image_loaded:
                    y = item_widget.y()
                    if bottom_bound >= y and (y + item_widget.height()) >= top_bound:
                        item_widget.request_image(self.enqueue_image_load)

    def reset_filters(self):
        self.search_input.clear()
        self.filter_genre.setCurrentIndex(0)
        self.filter_year_spin.setValue(0)
        self.filter_rating.setValue(0)
        self.filter_studio.clear()
        self.filter_country.clear()
        self.load_data()

    def set_sort(self, sort_key):
        self.current_sort = sort_key
        names = {
            "rating_desc": "Рейтинг ↓",
            "rating_asc": "Рейтинг ↑",
            "year_desc": "Год ↓",
            "year_asc": "Год ↑",
            "title_asc": "А-Я"
        }
        self.btn_sort.setText(f"⇅ {names[sort_key]}")
        self.load_data()

    def toggle_filters(self):
        self.filters_visible = not self.filters_visible
        self.btn_filter.setText("≡ Скрыть" if self.filters_visible else "≡ Фильтры")

        if self.filters_visible:
            self.filter_panel.setVisible(True)
            self.anim.setStartValue(self.filter_panel.maximumWidth())
            self.anim.setEndValue(320)
        else:
            self.anim.setStartValue(self.filter_panel.maximumWidth())
            self.anim.setEndValue(0)

        self.anim.start()

    def on_filter_anim_finished(self):
        if not self.filters_visible:
            self.filter_panel.setVisible(False)
        if self.stacked_widget.currentIndex() == 0:
            self.update_grid_layout(force=True)
        self.stream_visible_images()

    def go_home(self):
        self.current_category_id = None
        self.category_group.setExclusive(False)
        for btn in self.category_buttons:
            btn.setChecked(False)
        self.category_group.setExclusive(True)

        self.stacked_widget.setCurrentIndex(0)
        self.load_data()

    def on_category_clicked(self, cat_id, btn):
        self.current_category_id = cat_id if cat_id is not None else -1
        for b in self.category_buttons:
            if b != btn:
                b.setChecked(False)
        self.stacked_widget.setCurrentIndex(1)
        self.load_data()

    def go_back(self):
        if self.current_category_id is not None:
            self.stacked_widget.setCurrentIndex(1)
        else:
            self.stacked_widget.setCurrentIndex(0)
        QTimer.singleShot(20, self.stream_visible_images)

    def show_detail(self, item_id):
        item = self.repo.get_item_by_id(item_id)
        if not item:
            return

        self.current_item_id = item_id
        poster_path = item.get("poster_path")
        self.detail_img.clear()
        self.detail_img.setText("Загрузка...")
        self.detail_img.setAlignment(Qt.AlignmentFlag.AlignCenter)

        if poster_path:
            full_path = poster_path if os.path.isabs(poster_path) else os.path.join(BASE_DIR, poster_path)
            if os.path.exists(full_path):
                reader = QImageReader(full_path)
                reader.setAutoTransform(True)
                orig = reader.size()
                if orig.isValid():
                    reader.setScaledSize(orig.scaled(350, 520, Qt.AspectRatioMode.KeepAspectRatioByExpanding))
                img = reader.read()
                if not img.isNull():
                    self.detail_img.setPixmap(QPixmap.fromImage(img))
                else:
                    self.detail_img.setText("Постер отсутствует")
            else:
                self.detail_img.setText("Постер отсутствует")
        else:
            self.detail_img.setText("Постер отсутствует")

        self.detail_title.setText(item.get("title", "Без названия"))
        self.detail_desc.setText(item.get("description", "Описание отсутствует."))

        while self.detail_info_grid.count():
            child = self.detail_info_grid.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        details = [
            ("Тип", f"{item.get('category_name')} ({item.get('season_info') or '—'})"),
            ("Год выпуска", str(item.get("release_year"))),
            ("Рейтинг", f"★ {item.get('rating')} / 10"),
            ("Жанры", item.get("genres")),
            ("Студия", item.get("studio")),
            ("Страна", item.get("country")),
            ("Серии", str(item.get("episodes_count"))),
            ("Актеры", item.get("actors"))
        ]

        for row, (k, v) in enumerate(details):
            lbl_k = QLabel(f"{k}:")
            lbl_k.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 14px;")
            lbl_v = QLabel(v or "—")
            lbl_v.setStyleSheet(f"color: {TEXT}; font-size: 14px; font-weight: bold;")
            lbl_v.setWordWrap(True)
            self.detail_info_grid.addWidget(lbl_k, row, 0)
            self.detail_info_grid.addWidget(lbl_v, row, 1)

        self.stacked_widget.setCurrentIndex(2)

    def open_browser(self):
        if self.current_item_id:
            item = self.repo.get_item_by_id(self.current_item_id)
            if item and item.get("watch_url"):
                webbrowser.open(item["watch_url"])

    def clear_layouts(self):
        self.pending_callbacks.clear()
        while self.grid_layout.count():
            child = self.grid_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self.grid_widgets.clear()
        self.list_widgets.clear()
        self.last_cols = 0

    def load_data(self):
        self.clear_layouts()

        search = self.search_input.text().strip() or None
        genre = self.filter_genre.currentData()
        year = self.filter_year_spin.value() or None
        rating = self.filter_rating.value() or None
        studio = self.filter_studio.text().strip() or None
        country = self.filter_country.text().strip() or None

        try:
            items = self.repo.search_items(
                search_query=search,
                category_id=self.current_category_id if self.current_category_id != -1 else -999,
                genre=genre,
                year_from=year,
                min_rating=rating,
                studio=studio,
                country=country,
                sort_by=self.current_sort
            )
        except Exception as e:
            print(f"Ошибка БД: {e}")
            items = []

        if self.current_category_id is None:
            self.grid_container.setUpdatesEnabled(False)
            for item in items:
                card = MovieCardWidget(item)
                card.clicked.connect(self.show_detail)
                self.grid_widgets.append(card)
            self.update_grid_layout(force=True)
            self.grid_container.setUpdatesEnabled(True)
        else:
            self.list_container.setUpdatesEnabled(False)
            for item in items:
                list_item = MovieListItemWidget(item)
                list_item.clicked.connect(self.show_detail)
                self.list_widgets.append(list_item)
                self.list_layout.addWidget(list_item)
            self.list_container.setUpdatesEnabled(True)

        QTimer.singleShot(20, self.stream_visible_images)

    def update_grid_layout(self, force=False):
        if not self.grid_widgets:
            return

        available_width = self.grid_scroll.viewport().width() - 40
        cols = max(1, available_width // 285)

        if not force and cols == self.last_cols:
            return
        self.last_cols = cols

        self.grid_container.setUpdatesEnabled(False)
        while self.grid_layout.count():
            self.grid_layout.takeAt(0)

        row, col = 0, 0
        for w in self.grid_widgets:
            self.grid_layout.addWidget(w, row, col)
            col += 1
            if col >= cols:
                col = 0
                row += 1
        self.grid_container.setUpdatesEnabled(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "stacked_widget") and self.stacked_widget.currentIndex() == 0:
            self.update_grid_layout(force=False)
            self.schedule_stream()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = KinoSlopWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()