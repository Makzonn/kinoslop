import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "database", "media_catalog.db")

class CatalogRepository:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        # Регистрируем Python-функцию для корректного поиска кириллицы в любом регистре
        conn.create_function("PY_LOWER", 1, lambda s: s.lower() if s else "")
        return conn

    def get_categories(self):
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT category_id, name FROM Categories ORDER BY category_id;")
            return [dict(row) for row in cursor.fetchall()]

    def get_unique_genres(self):
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT genres FROM MediaItems WHERE genres IS NOT NULL;")
            genres_set = set()
            for row in cursor.fetchall():
                for g in row["genres"].split(","):
                    cleaned = g.strip()
                    if cleaned:
                        genres_set.add(cleaned)
            return sorted(genres_set)

    def search_items(
        self,
        search_query="",
        category_id=None,
        genre=None,
        year_from=None,
        min_rating=None,
        studio=None,
        country=None,
        sort_by="rating_desc"
    ):
        sql = """
            SELECT m.*, c.name AS category_name
            FROM MediaItems m
            JOIN Categories c ON m.category_id = c.category_id
            WHERE 1=1
        """
        params = []

        if search_query:
            sql += " AND PY_LOWER(m.title) LIKE ?"
            params.append(f"%{search_query.strip().lower()}%")

        if category_id is not None:
            sql += " AND m.category_id = ?"
            params.append(category_id)

        if genre:
            sql += " AND PY_LOWER(m.genres) LIKE ?"
            params.append(f"%{genre.strip().lower()}%")

        if year_from:
            sql += " AND m.release_year >= ?"
            params.append(int(year_from))

        if min_rating:
            sql += " AND m.rating >= ?"
            params.append(float(min_rating))

        if studio:
            sql += " AND PY_LOWER(m.studio) LIKE ?"
            params.append(f"%{studio.strip().lower()}%")

        if country:
            sql += " AND PY_LOWER(m.country) LIKE ?"
            params.append(f"%{country.strip().lower()}%")

        sort_mapping = {
            "rating_desc": "m.rating DESC",
            "rating_asc": "m.rating ASC",
            "year_desc": "m.release_year DESC",
            "year_asc": "m.release_year ASC",
            "title_asc": "m.title ASC"
        }
        order_clause = sort_mapping.get(sort_by, "m.rating DESC")
        sql += f" ORDER BY {order_clause};"

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_item_by_id(self, item_id):
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT m.*, c.name AS category_name
                FROM MediaItems m
                JOIN Categories c ON m.category_id = c.category_id
                WHERE m.item_id = ?;
            """, (item_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
