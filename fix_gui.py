path = "ui_gui/gui_app.py"
with open(path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Находим самый первый запуск main() и отрезаем всё лишнее после него
marker = 'if __name__ == "__main__":\n    main()'
if marker in text:
    text = text.split(marker)[0] + marker + "\n"

# 2. Добавляем метод schedule_stream прямо перед stream_visible_images, если его нет
if "def schedule_stream(self):" not in text and "def stream_visible_images(self):" in text:
    patch = """    def schedule_stream(self):
        if not self.stream_timer.isActive():
            self.stream_timer.start()

    def stream_visible_images(self):"""
    text = text.replace("    def stream_visible_images(self):", patch, 1)

with open(path, "w", encoding="utf-8") as f:
    f.write(text)

print("Файл ui_gui/gui_app.py успешно восстановлен!")
