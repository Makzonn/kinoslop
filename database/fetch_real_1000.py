import sqlite3
import urllib.request
import urllib.parse
import json
import time
import os
import re

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "media_catalog.db")

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "KinoSlopApp/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def clean_html(raw_html):
    if not raw_html:
        return "Описание временно отсутствует."
    text = re.sub(r"<[^>]+>", "", raw_html).strip()
    return text if text else "Описание временно отсутствует."

def translate_genre(g):
    mapping = {
        "Action": "Боевик", "Adventure": "Приключения", "Animation": "Анимация",
        "Comedy": "Комедия", "Crime": "Криминал", "Documentary": "Документальный",
        "Drama": "Драма", "Family": "Семейный", "Fantasy": "Фэнтези",
        "History": "История", "Horror": "Ужасы", "Music": "Музыка",
        "Mystery": "Детектив", "Romance": "Мелодрама", "Science-Fiction": "Фантастика",
        "Sci-Fi": "Фантастика", "Sports": "Спорт", "Supernatural": "Мистика",
        "Thriller": "Триллер", "War": "Военный", "Western": "Вестерн"
    }
    return mapping.get(g, g)

def fetch_anime(target_count=250):
    items = []
    page = 1
    while len(items) < target_count:
        url = f"https://api.jikan.moe/v4/top/anime?page={page}&limit=25"
        try:
            data = fetch_json(url)
            for entry in data.get("data", []):
                if len(items) >= target_count:
                    break
                title = (entry.get("title_english") or entry.get("title") or "Без названия")[:150]
                raw_genres = [translate_genre(g["name"]) for g in entry.get("genres", [])]
                genres = ", ".join(dict.fromkeys(raw_genres)) or "Фэнтези, Приключения"
                synopsis = (entry.get("synopsis") or "Описание отсутствует.").replace("[Written by MAL Rewrite]", "").strip()
                watch_url = entry.get("url") or f"https://myanimelist.net/anime/{entry.get('mal_id')}"
                year = entry.get("year") or (entry.get("aired", {}).get("prop", {}).get("from", {}).get("year")) or 2020
                rating = entry.get("score") or 7.5
                studios_list = [s["name"] for s in entry.get("studios", [])]
                studio = ", ".join(studios_list) if studios_list else "Японская студия"
                episodes = entry.get("episodes") or 12
                anime_type = entry.get("type") or "TV"
                season_info = "Полнометражный фильм" if anime_type == "Movie" else f"Сезон 1 ({anime_type})"
                poster = entry.get("images", {}).get("jpg", {}).get("large_image_url") or "assets/posters/default_3.png"
                items.append((3, title, genres, synopsis, watch_url, int(year), float(rating), studio, "Япония", season_info, int(episodes), "Японский актёрский состав", poster))
            print(f"[Аниме] Загружено: {len(items)} / {target_count}")
            page += 1
            time.sleep(0.5)
        except Exception as e:
            print(f"Ошибка при загрузке аниме (стр. {page}): {e}")
            time.sleep(1.5)
    return items

def fetch_shows_and_cartoons(target_series=320, target_cartoons=250):
    series_items = []
    cartoon_items = []
    page = 0
    while len(series_items) < target_series or len(cartoon_items) < target_cartoons:
        url = f"https://api.tvmaze.com/shows?page={page}"
        try:
            data = fetch_json(url)
            if not data:
                break
            for show in data:
                show_type = show.get("type", "")
                title = (show.get("name") or "Без названия")[:150]
                raw_genres = [translate_genre(g) for g in show.get("genres", []) if g != "Animation"]
                genres = ", ".join(dict.fromkeys(raw_genres)) or "Драма"
                summary = clean_html(show.get("summary"))
                watch_url = show.get("url") or f"https://www.tvmaze.com/shows/{show.get('id')}"
                premiered = show.get("premiered") or "2015-01-01"
                year = int(premiered.split("-")[0])
                rating = show.get("rating", {}).get("average") or 7.4
                network = show.get("network") or show.get("webChannel") or {}
                studio = network.get("name") or "TV Network"
                country_info = network.get("country") or {}
                country = country_info.get("name") or "США"
                if country == "United States": country = "США"
                elif country == "United Kingdom": country = "Великобритания"
                elif country == "Japan": country = "Япония"
                poster = (show.get("image") or {}).get("original") or "assets/posters/default_2.png"
                if show_type == "Animation" and len(cartoon_items) < target_cartoons:
                    cat_id = 3 if country == "Япония" else 5
                    cartoon_items.append((cat_id, title, genres, summary, watch_url, year, float(rating), studio, country, "Сезоны 1+", 24, "Основной актёрский состав", poster))
                elif show_type == "Scripted" and len(series_items) < target_series:
                    series_items.append((2, title, genres, summary, watch_url, year, float(rating), studio, country, "Сезоны 1+", 20, "Основной актёрский состав", poster))
                if len(series_items) >= target_series and len(cartoon_items) >= target_cartoons:
                    break
            print(f"[Сериалы/Мультсериалы] Сериалы: {len(series_items)}/{target_series}, Мультсериалы: {len(cartoon_items)}/{target_cartoons}")
            page += 1
            time.sleep(0.2)
        except Exception as e:
            print(f"Ошибка TVMaze (стр. {page}): {e}")
            break
    return series_items, cartoon_items

def fetch_movies(target_movies=200):
    items = []
    queries = [
        ("marvel", 1, "США"), ("batman", 1, "США"), ("star wars", 1, "США"),
        ("harry potter", 1, "Великобритания"), ("matrix", 1, "США"), ("nolan", 1, "США"),
        ("tarantino", 1, "США"), ("spielberg", 1, "США"), ("scorsese", 1, "США"),
        ("pixar", 4, "США"), ("disney", 4, "США"), ("dreamworks", 4, "США"), ("illumination", 4, "США")
    ]
    seen = set()
    for term, default_cat, country in queries:
        if len(items) >= target_movies:
            break
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(term)}&media=movie&entity=movie&limit=25&country=ru"
        try:
            data = fetch_json(url)
            for m in data.get("results", []):
                if len(items) >= target_movies:
                    break
                title = (m.get("trackName") or "").strip()[:150]
                if not title or title in seen:
                    continue
                seen.add(title)
                raw_genre = m.get("primaryGenreName") or "Драма"
                genre_ru = translate_genre(raw_genre)
                cat_id = 4 if ("Мульт" in genre_ru or "Анимац" in genre_ru or default_cat == 4) else 1
                desc = (m.get("longDescription") or m.get("shortDescription") or f"Полнометражный фильм «{title}».").strip()
                watch_url = m.get("trackViewUrl") or "https://www.kinopoisk.ru/"
                release_date = m.get("releaseDate") or "2015-01-01"
                year = int(release_date.split("-")[0])
                director = m.get("artistName") or "Киностудия"
                poster = (m.get("artworkUrl100") or "").replace("100x100bb", "600x600bb") or f"assets/posters/default_{cat_id}.png"
                items.append((cat_id, title, genre_ru, desc, watch_url, year, 7.8, director, country, "Полнометражный фильм", 1, f"Режиссёр: {director}", poster))
            print(f"[Фильмы/Мультфильмы] Загружено: {len(items)} / {target_movies}")
            time.sleep(0.3)
        except Exception as e:
            print(f"Ошибка при загрузке фильмов ({term}): {e}")
    return items

def main():
    if not os.path.exists(DB_PATH):
        print(f"Ошибка: база данных не найдена по пути {DB_PATH}")
        return
    print("Загружаем 1000+ реальных произведений из открытых каталогов (Jikan/MAL, TVMaze, iTunes)...")
    anime_list = fetch_anime(250)
    series_list, cartoons_list = fetch_shows_and_cartoons(320, 250)
    movies_list = fetch_movies(200)
    all_records = anime_list + series_list + cartoons_list + movies_list
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    cursor.execute("DELETE FROM MediaItems;")
    cursor.execute("DELETE FROM sqlite_sequence WHERE name='MediaItems';")
    cursor.executemany('''
        INSERT INTO MediaItems (
            category_id, title, genres, description, watch_url, release_year,
            rating, studio, country, season_info, episodes_count, actors, poster_path
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    ''', all_records)
    conn.commit()
    cursor.execute("SELECT COUNT(*) FROM MediaItems;")
    total = cursor.fetchone()[0]
    conn.close()
    print(f"Готово! В базу media_catalog.db загружено {total} реальных произведений!")

if __name__ == "__main__":
    main()
