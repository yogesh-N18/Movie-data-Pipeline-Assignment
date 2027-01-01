import argparse
import json
import os
import re
import time
from pathlib import Path

import pandas as pd
import psycopg2
import psycopg2.extras
import requests
from dotenv import load_dotenv

OMDB_URL = "https://www.omdbapi.com/"


def split_title_and_year(raw_title):
    """MovieLens titles look like 'Toy Story (1995)'. Separate them cleanly."""
    match = re.search(r"\s*\((\d{4})\)\s*$", str(raw_title))
    if match:
        year = int(match.group(1))
        title = re.sub(r"\s*\(\d{4}\)\s*$", "", str(raw_title)).strip()
        return title, year
    return str(raw_title).strip(), None


def get_decade(year):
    """Feature engineering: turn 1995 into '1990s'."""
    if not year:
        return None
    return f"{(year // 10) * 10}s"


def clean_box_office(text):
    """Convert '$12,345,678' into 12345678, or None if missing."""
    if not text or text == "N/A":
        return None
    digits = re.sub(r"[^\d]", "", str(text))
    return int(digits) if digits else None


def load_cache(cache_path):
    if cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(cache_path, cache):
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)


def fetch_movie_from_omdb(title, year, api_key, cache, cache_path):
    """Look up movie details on OMDb, using a local JSON cache to save API quota."""
    key = f"{title.lower()}|{year or ''}"
    if key in cache:
        return cache[key]

    if not api_key:
        info = {
            "status": "skipped_no_key",
            "imdb_id": None,
            "director": None,
            "plot": None,
            "box_office_usd": None,
        }
        cache[key] = info
        return info

    params = {"apikey": api_key, "t": title, "type": "movie"}
    if year:
        params["y"] = str(year)

    try:
        resp = requests.get(OMDB_URL, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if data.get("Response") == "True":
            info = {
                "status": "found",
                "imdb_id": data.get("imdbID"),
                "director": None if data.get("Director") == "N/A" else data.get("Director"),
                "plot": None if data.get("Plot") == "N/A" else data.get("Plot"),
                "box_office_usd": clean_box_office(data.get("BoxOffice")),
            }
        else:
            info = {
                "status": "not_found",
                "imdb_id": None,
                "director": None,
                "plot": None,
                "box_office_usd": None,
            }
    except requests.RequestException:
        info = {
            "status": "api_error",
            "imdb_id": None,
            "director": None,
            "plot": None,
            "box_office_usd": None,
        }

    cache[key] = info
    save_cache(cache_path, cache)
    time.sleep(0.2)
    return info


def get_pg_connection():
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg2.connect(database_url)

    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "movies_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
    )


def run_pipeline(movies_csv, ratings_csv, schema_path, cache_path, limit=None):
    load_dotenv()
    api_key = os.getenv("OMDB_API_KEY")

    # 1. EXTRACT
    movies_df = pd.read_csv(movies_csv).dropna(subset=["movieId", "title"])
    ratings_df = pd.read_csv(ratings_csv).dropna(subset=["userId", "movieId", "rating"])

    if limit:
        movies_df = movies_df.head(limit)
        ratings_df = ratings_df[ratings_df["movieId"].isin(movies_df["movieId"])]

    cache = load_cache(cache_path)

    conn = get_pg_connection()
    try:
        with conn.cursor() as cur:
            # Create tables from schema.sql
            cur.execute(Path(schema_path).read_text(encoding="utf-8"))

            # 2. TRANSFORM & LOAD MOVIES + GENRES
            for row in movies_df.itertuples(index=False):
                movie_id = int(row.movieId)
                title, year = split_title_and_year(row.title)
                decade = get_decade(year)
                omdb = fetch_movie_from_omdb(title, year, api_key, cache, cache_path)

                cur.execute(
                    """
                    INSERT INTO movies (
                        movie_id, title, release_year, decade, imdb_id,
                        director, plot, box_office_usd, omdb_status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (movie_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        release_year = EXCLUDED.release_year,
                        decade = EXCLUDED.decade,
                        imdb_id = COALESCE(EXCLUDED.imdb_id, movies.imdb_id),
                        director = COALESCE(EXCLUDED.director, movies.director),
                        plot = COALESCE(EXCLUDED.plot, movies.plot),
                        box_office_usd = COALESCE(EXCLUDED.box_office_usd, movies.box_office_usd),
                        omdb_status = EXCLUDED.omdb_status
                    """,
                    (
                        movie_id,
                        title,
                        year,
                        decade,
                        omdb["imdb_id"],
                        omdb["director"],
                        omdb["plot"],
                        omdb["box_office_usd"],
                        omdb["status"],
                    ),
                )

                if isinstance(row.genres, str) and row.genres != "(no genres listed)":
                    for g in {item.strip() for item in row.genres.split("|") if item.strip()}:
                        cur.execute(
                            """
                            INSERT INTO genres (genre_name)
                            VALUES (%s)
                            ON CONFLICT (genre_name) DO NOTHING
                            """,
                            (g,),
                        )
                        cur.execute(
                            "SELECT genre_id FROM genres WHERE genre_name = %s",
                            (g,),
                        )
                        genre_id = cur.fetchone()[0]
                        cur.execute(
                            """
                            INSERT INTO movie_genres (movie_id, genre_id)
                            VALUES (%s, %s)
                            ON CONFLICT DO NOTHING
                            """,
                            (movie_id, genre_id),
                        )

            # 3. LOAD RATINGS (idempotent via UNIQUE constraint)
            rating_rows = [
                (int(r.userId), int(r.movieId), float(r.rating), int(r.timestamp))
                for r in ratings_df.itertuples(index=False)
            ]
            psycopg2.extras.execute_batch(
                cur,
                """
                INSERT INTO ratings (user_id, movie_id, rating, rating_timestamp)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (user_id, movie_id, rating_timestamp) DO NOTHING
                """,
                rating_rows,
                page_size=1000,
            )

        conn.commit()
        print(f"Done! Loaded {len(movies_df)} movies and {len(rating_rows)} ratings into PostgreSQL.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--movies", default="data/movies.csv")
    parser.add_argument("--ratings", default="data/ratings.csv")
    parser.add_argument("--schema", default="database/schema.sql")
    parser.add_argument("--cache", default="data/omdb_cache.json")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of movies for quick tests")
    args = parser.parse_args()

    run_pipeline(
        Path(args.movies),
        Path(args.ratings),
        Path(args.schema),
        Path(args.cache),
        args.limit,
    )