import os
import json
import time
import sqlite3
import urllib.request
import urllib.parse
import mimetypes
from pathlib import Path
from urllib.error import HTTPError, URLError
from ddgs import DDGS


# Если скрипт лежит в подпапке проекта (например, database/ или scripts/), оставь parents[1].
# Если скрипт лежит в корне проекта, замени parents[1] на parents[0].
BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "database" / "media_catalog.db"
POSTERS_DIR = BASE_DIR / "assets" / "posters"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

CATEGORY_KEYWORDS = {
    1: "фильм",
    2: "сериал",
    3: "аниме",
    4: "мультфильм",
    5: "мультсериал",
}

MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def find_poster_in_web(title, category_id, release_year=None):
    """Ищет постер в интернете через поисковик по названию, типу и году."""
    keyword = CATEGORY_KEYWORDS.get(category_id, "")
    year_str = str(release_year) if release_year else ""
    query = f"{title} {keyword} {year_str} постер".strip()

    try:
        with DDGS() as ddgs:
            results = list(ddgs.images(
                query=query,
                region="ru-ru",
                safesearch="moderate",
                max_results=5,
            ))

        urls = []
        for item in results:
            img_url = item.get("image")
            if img_url and img_url.startswith("http"):
                urls.append(img_url)
        return urls
    except Exception as error:
        print(f"   Ошибка веб-поиска для «{query}»: {error}")
        return []


def download_image(url, item_id):
    """Скачивает изображение по ссылке и сохраняет в assets/posters/."""
    request = urllib.request.Request(url, headers=HEADERS)

    with urllib.request.urlopen(request, timeout=15) as response:
        content_type = response.headers.get("Content-Type", "")
        content_type = content_type.split(";", 1)[0].strip().lower()

        if not content_type.startswith("image/"):
            raise ValueError(f"Не изображение: {content_type}")

        extension = MIME_EXTENSIONS.get(content_type)
        if not extension:
            extension = Path(urllib.parse.urlparse(url).path).suffix.lower()
        if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
            extension = mimetypes.guess_extension(content_type) or ".jpg"

        filename = f"poster_{item_id}{extension}"
        full_path = POSTERS_DIR / filename
        relative_path = Path("assets") / "posters" / filename

        data = response.read()
        if len(data) < 5000:
            raise ValueError("Файл слишком маленький (битая картинка или заглушка)")

    temp_path = full_path.with_suffix(full_path.suffix + ".tmp")
    try:
        with open(temp_path, "wb") as file:
            file.write(data)
        os.replace(temp_path, full_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    return full_path, relative_path.as_posix()


def download_all_real_posters(force_redownload=False):
    if not DB_PATH.is_file():
        print(f"Ошибка: база данных не найдена: {DB_PATH}")
        return

    POSTERS_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    downloaded = 0
    not_found = 0

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT item_id, category_id, title, release_year, poster_path FROM MediaItems"
        )
        rows = cursor.fetchall()
        print(f"Найдено записей в каталоге: {len(rows)}")

        for item_id, category_id, title, release_year, current_path in rows:
            if not title:
                continue

            if not force_redownload and current_path:
                existing_path = (BASE_DIR / current_path).resolve()
                if existing_path.is_file():
                    continue

            print(f"\nГуглю постер: {title} ({release_year or ''})")
            candidate_urls = find_poster_in_web(title, category_id, release_year)

            saved = False
            for url in candidate_urls:
                try:
                    full_path, relative_path = download_image(url, item_id)
                    cursor.execute(
                        "UPDATE MediaItems SET poster_path = ? WHERE item_id = ?",
                        (relative_path, item_id),
                    )
                    conn.commit()
                    downloaded += 1
                    saved = True
                    print(f"[+] Скачан: {full_path.name}")
                    break
                except Exception:
                    # Если первый сайт заблокировал скачивание, пробуем следующую ссылку из поиска
                    continue

            if not saved:
                not_found += 1
                print(f"[-] Не удалось скачать постер для: {title}")

            # Небольшая пауза, чтобы поисковик не забанил за слишком частые запросы
            time.sleep(1.2)

    except sqlite3.Error as error:
        print(f"Ошибка SQLite: {error}")
    finally:
        conn.close()

    print("\n========== РЕЗУЛЬТАТ ==========")
    print(f"Скачано постеров: {downloaded}")
    print(f"Не найдено: {not_found}")


if __name__ == "__main__":
    download_all_real_posters(force_redownload=False)
