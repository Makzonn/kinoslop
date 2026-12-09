import re

path = "ui_gui/gui_app.py"
with open(path, "r", encoding="utf-8") as f:
    code = f.read()

# 1. Добавляем QImageReader и QTimer в импорты
code = code.replace(
    "from PyQt6.QtCore import Qt, pyqtSignal, QPropertyAnimation, QEasingCurve",
    "from PyQt6.QtCore import Qt, pyqtSignal, QPropertyAnimation, QEasingCurve, QTimer"
)
code = code.replace(
    "from PyQt6.QtGui import QPixmap, QColor",
    "from PyQt6.QtGui import QPixmap, QColor, QImageReader"
)

# 2. Добавляем глобальный кэш и быстрое декодирование картинок через QImageReader
cache_block = '''
PIXMAP_CACHE = {}
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_cached_pixmap(rel_path, w, h):
    if not rel_path:
        return None
    key = (rel_path, w, h)
    if key in PIXMAP_CACHE:
        return PIXMAP_CACHE[key]
    full_path = rel_path if os.path.isabs(rel_path) else os.path.join(BASE_DIR, rel_path)
    if not os.path.exists(full_path):
        return None
    reader = QImageReader(full_path)
    reader.setAutoTransform(True)
    orig_size = reader.size()
    if orig_size.isValid():
        reader.setScaledSize(orig_size.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding))
    img = reader.read()
    if img.isNull():
        return None
    pixmap = QPixmap.fromImage(img)
    PIXMAP_CACHE[key] = pixmap
    return pixmap
'''

code = code.replace("from core.catalog_repository import CatalogRepository", "from core.catalog_repository import CatalogRepository\n" + cache_block)

# 3. Убираем тяжёлые CPU-тени с карточек и заменяем загрузку картинок на кэшированную
code = re.sub(r"shadow = QGraphicsDropShadowEffect\(self\).*?self\.setGraphicsEffect\(shadow\)", "", code, flags=re.DOTALL)

old_load_img = '''    def load_image(self, path, w, h):
        if path and os.path.exists(path):
            pixmap = QPixmap(path)
            self.img_label.setPixmap(pixmap.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
        else:
            self.img_label.setText("Нет постера")
            self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)'''

new_load_img = '''    def load_image(self, path, w, h):
        pixmap = get_cached_pixmap(path, w, h)
        if pixmap:
            self.img_label.setPixmap(pixmap)
        else:
            self.img_label.setText("Нет постера")
            self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)'''

code = code.replace(old_load_img, new_load_img)
code = code.replace('self.img_label.setText("Нет фото")', 'self.img_label.setText("Нет постера")')

# 4. Отключаем тормозящий пересчёт сетки 60 раз в секунду во время анимации
code = code.replace("self.anim.valueChanged.connect(self.update_grid_layout)", "self.anim.finished.connect(self.update_grid_layout)")

with open(path, "w", encoding="utf-8") as f:
    f.write(code)

print("Готово! Файл ui_gui/gui_app.py успешно оптимизирован.")
