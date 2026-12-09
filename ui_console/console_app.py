import webbrowser
from core.catalog_repository import CatalogRepository

class ConsoleKinoSlop:
    def __init__(self):
        self.repo = CatalogRepository()
        self.reset_filters()

    def reset_filters(self):
        self.search_query = ""
        self.category_id = None
        self.category_name = "Все категории"
        self.genre = None
        self.year_from = None
        self.min_rating = None
        self.studio = None
        self.country = None
        self.sort_by = "rating_desc"

    def print_header(self):
        print("\n" + "=" * 75)
        print(" 🎬 КИНОСЛОП (Консольная версия) | Локальный каталог медиаконтента")
        print("=" * 75)
        print(f" Категория: [{self.category_name}] | Поиск: '{self.search_query or 'нет'}'")
        print(f" Фильтры -> Жанр: {self.genre or 'все'} | Год от: {self.year_from or 'любой'} | "
              f"Оценка от: {self.min_rating or 'любая'} | Сортировка: {self.sort_by}")
        print("-" * 75)

    def show_items(self, items, limit=15):
        print(f" Найдено записей: {len(items)} (показаны первые {min(len(items), limit)}):")
        if not items:
            print("   Ничего не найдено. Попробуйте сбросить фильтры.")
            return

        for item in items[:limit]:
            print(
                f" [ID: {item['item_id']:>3}] {item['title']} ({item['release_year']}) | "
                f"★ {item['rating']} | {item['category_name']} | Жанры: {item['genres']}"
            )

    def show_details(self, item_id):
        item = self.repo.get_item_by_id(item_id)
        if not item:
            print("❌ Карточка с таким ID не найдена.")
            return

        print("\n" + "*" * 75)
        print(f" 🎞  {item['title'].upper()}")
        print("*" * 75)
        print(f" Тип / Категория : {item['category_name']} ({item['season_info']})")
        print(f" Количество серий: {item['episodes_count']}")
        print(f" Год выпуска     : {item['release_year']}")
        print(f" Оценка          : ★ {item['rating']} / 10")
        print(f" Жанры           : {item['genres']}")
        print(f" Студия/Издатель : {item['studio']}")
        print(f" Страна выпуска  : {item['country']}")
        print(f" Актеры / Озвучка: {item['actors']}")
        print(f" Файл постера    : {item['poster_path']}")
        print("-" * 75)
        print(f" Описание (без спойлеров):\n {item['description']}")
        print("-" * 75)
        print(f" Ссылка на просмотр: {item['watch_url']}")
        print("*" * 75)

        choice = input(" Открыть ссылку в браузере? (д/н): ").strip().lower()
        if choice in ("д", "y", "yes", "да"):
            webbrowser.open(item["watch_url"])
            print(" 🌐 Ссылка открыта в браузере!")

    def select_category(self):
        categories = self.repo.get_categories()
        print("\n Выберите категорию:")
        print(" 0. Все категории")
        for cat in categories:
            print(f" {cat['category_id']}. {cat['name']}")

        val = input(" Номер категории: ").strip()
        if val == "0":
            self.category_id = None
            self.category_name = "Все категории"
        elif val.isdigit():
            cat_id = int(val)
            matched = next((c for c in categories if c["category_id"] == cat_id), None)
            if matched:
                self.category_id = matched["category_id"]
                self.category_name = matched["name"]

    def configure_filters(self):
        print("\n --- Точечная настройка фильтров (оставьте пустым, чтобы не менять) ---")
        available_genres = self.repo.get_unique_genres()
        print(f" Доступные жанры: {', '.join(available_genres)}")

        g = input(" Введите жанр: ").strip()
        if g:
            self.genre = g

        y = input(" Год выпуска (от, например 2015): ").strip()
        if y.isdigit():
            self.year_from = int(y)

        r = input(" Минимальная оценка (например 8.0): ").strip().replace(",", ".")
        try:
            if r:
                self.min_rating = float(r)
        except ValueError:
            print(" ⚠ Некорректный формат оценки.")

        st = input(" Студия / Издатель: ").strip()
        if st:
            self.studio = st

        cn = input(" Страна выпуска: ").strip()
        if cn:
            self.country = cn

        print("\n Сортировка: 1 - Оценка (убыв.), 2 - Оценка (возр.), 3 - Год (новые), 4 - Год (старые), 5 - Название")
        s = input(" Выбор сортировки: ").strip()
        s_map = {"1": "rating_desc", "2": "rating_asc", "3": "year_desc", "4": "year_asc", "5": "title_asc"}
        if s in s_map:
            self.sort_by = s_map[s]

    def run(self):
        while True:
            self.print_header()
            items = self.repo.search_items(
                search_query=self.search_query,
                category_id=self.category_id,
                genre=self.genre,
                year_from=self.year_from,
                min_rating=self.min_rating,
                studio=self.studio,
                country=self.country,
                sort_by=self.sort_by
            )
            self.show_items(items)

            print("\n Действия:")
            print(" 1. Поиск по названию")
            print(" 2. Выбрать категорию (Фильмы / Сериалы / Аниме / Мультфильмы / Мультсериалы)")
            print(" 3. Фильтры и сортировка (Жанр, Год, Оценка, Студия, Страна)")
            print(" 4. Открыть карточку по ID (полное описание + ссылка)")
            print(" 5. Сбросить все фильтры (Главный экран)")
            print(" 0. Выход")

            cmd = input("\n Выберите действие: ").strip()
            if cmd == "1":
                self.search_query = input(" Введите название для поиска: ").strip()
            elif cmd == "2":
                self.select_category()
            elif cmd == "3":
                self.configure_filters()
            elif cmd == "4":
                item_id = input(" Введите ID карточки: ").strip()
                if item_id.isdigit():
                    self.show_details(int(item_id))
            elif cmd == "5":
                self.reset_filters()
                print(" 🔄 Фильтры сброшены.")
            elif cmd == "0":
                print(" До свидания!")
                break
            else:
                print(" ⚠ Неизвестная команда.")
