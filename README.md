# Movie Data Pipeline Assignment

An end-to-end ETL and analytical SQL pipeline that combines MovieLens movie and rating datasets with film metadata from the OMDb API, loads them into a normalized PostgreSQL database, and answers core product and catalog questions idempotently.

## Overview

This project solves a practical data engineering problem: merging static CSV exports with a rate-limited third-party REST API without creating duplicates, losing previously enriched metadata, or crashing on partial or malformed payloads.

At a high level, the pipeline:
1. Reads and validates `movies.csv` and `ratings.csv`.
2. Parses movie titles and release years, then enriches records via OMDb with local JSON caching (`data/omdb_cache.json`).
3. Applies a normalized PostgreSQL schema (`movies`, `genres`, `movie_genres`, `ratings`).
4. Upserts records idempotently so re-runs are safe and repeatable.
5. Executes analytical SQL queries in `database/queries.sql`.

## Repository Structure

```text
Movie-data-Pipeline-Assignment/
├── data/
│   ├── movies.csv          # Source MovieLens movie catalog (movieId, title, genres)
│   ├── ratings.csv         # Source MovieLens user ratings (userId, movieId, rating, timestamp)
│   └── omdb_cache.json     # Local JSON cache of OMDb API responses to avoid repeat calls
├── database/
│   ├── schema.sql          # Normalized PostgreSQL tables, constraints, and indexes
│   └── queries.sql         # Analytical SQL queries answering the assignment questions
├── check_omdb.py           # Standalone smoke-test script to verify OMDb API key & payload parsing
├── etl.py                  # Main ETL script (extract, OMDb enrichment, caching, transform, idempotent load)
├── requirements.txt        # Python dependencies
└── README.md               # Project documentation, setup guide, results, and design notes
```

### File-by-File Breakdown

- **`etl.py`** — The main pipeline script. It reads the MovieLens CSVs, splits titles from release years, checks `data/omdb_cache.json` before calling OMDb, cleans fields like `BoxOffice` and pipe-separated genres, and upserts rows into PostgreSQL without creating duplicates on re-runs.
- **`check_omdb.py`** — A small sanity-check script I used before running the full load. It pulls `OMDB_API_KEY` from `.env`, requests one movie (*Guardians of the Galaxy Vol. 2*), and confirms the HTTP response and fields (`Response`, `imdbID`, `Director`, `BoxOffice`, `Plot`) parse the way I expect.
- **`database/schema.sql`** — Creates the `movies`, `genres`, `movie_genres`, and `ratings` tables along with primary keys, foreign keys, uniqueness rules, and indexes.
- **`database/queries.sql`** — Holds the four SQL queries for the assignment questions.
- **`data/movies.csv` & `data/ratings.csv`** — The input MovieLens files (`movieId`, `title`, `genres`, and `userId`, `movieId`, `rating`, `timestamp`).
- **`data/omdb_cache.json`** — Local cache of OMDb responses keyed by title and year so repeated runs do not waste daily API requests.
- **`requirements.txt`** — Lists the Python dependencies (`pandas`, `requests`, `python-dotenv`, `psycopg2-binary`).

Keep `.env` out of the repo so your API key and database password stay private.

## Setup and Execution

### 1. Prerequisites
- Python 3.10+
- PostgreSQL 14+ running locally or on a reachable host
- An OMDb API key

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Add a `.env` file in the project root:
```env
OMDB_API_KEY=your_omdb_api_key
DB_HOST=localhost
DB_PORT=5432
DB_NAME=movies_db
DB_USER=postgres
DB_PASSWORD=your_password
```

### 4. Initialize the Database and Run the Pipeline
```bash
psql -h localhost -p 5432 -U postgres -d movies_db -f database/schema.sql
python etl.py --limit 25
```

- `--limit <N>` caps how many movies are processed in a run. I used `--limit 25` for fast local testing and quota safety; leave it off to process the full file.
- To force fresh OMDb lookups after fixing a key or clearing bad cached entries, delete or trim `data/omdb_cache.json`, truncate the tables with `RESTART IDENTITY CASCADE` if needed, and run `etl.py` again.

### 5. Run Analytical Queries
```bash
psql -h localhost -p 5432 -U postgres -d movies_db -f database/queries.sql
```

## How I Handled the Data

Working with CSV exports plus a third-party API gets messy fast, so I broke the data handling into a few practical steps:

- **Title and year cleanup:** MovieLens bundles the year inside `title` (for example, `Toy Story (1995)`). Stripping that trailing year makes OMDb `t` + `y` lookups much more reliable.
- **Cache-first API calls:** Before making a network request, `etl.py` checks `data/omdb_cache.json`. That keeps re-runs fast and protects the free daily OMDb quota.
- **Safe field normalization:** OMDb uses `"N/A"` for missing values and formatted strings like `"$389,813,101"` for box office. I map missing/unusable values to `NULL` instead of letting type casts crash the batch.
- **Genre splitting:** Pipe-delimited genres from MovieLens are split and loaded into `genres` and `movie_genres` rather than left as one string.
- **Non-destructive upserts:** `movies` updates on `movie_id` using `COALESCE` so a later partial or failed lookup does not wipe out good metadata already stored, and `ratings` skips duplicates on re-runs.

## Design Choices and Assumptions

- **Why PostgreSQL (Indexing & MVCC):** I went with PostgreSQL for proper foreign keys, B-tree/composite indexes on join and filter columns, and MVCC so reads do not block writes during loads.
- **Normalized Schema:** Keeping `genres` and `movie_genres` separate avoids repeating genre strings and makes aggregations cleaner.
- **Idempotency:** Conflict handling on `movies` and `ratings` lets me re-run batches safely after schema or cache fixes.
- **Assumptions:**
  - Most titles follow `Title (YYYY)`, with fallback handling when a year is missing.
  - Currency fields normalize to nullable numeric/integer columns.
  - Capped `--limit` batches are sensible on a free OMDb key.

## Analytical Questions and Results

These results come from running `database/queries.sql` against `movies_db`. Markdown tables keep the numbers easy to verify; charts are better saved for the walkthrough.
> **Note on sample size:** These results come from a `--limit 25` test batch (all from 1995) used to validate the end-to-end pipeline while staying within OMDb's free daily API quota. Omit `--limit` to process the full dataset.

### 1. Which movie has the highest average rating?

| movie_id | title | release_year | avg_rating | rating_count |
| :---: | :--- | :---: | :---: | :---: |
| 6 | Heat | 1995 | 3.95 | 102 |

### 2. What are the top 5 movie genres that have the highest average rating?

| genre_name | avg_rating | rating_count | movie_count |
| :---: | :---: | :---: | :---: |
| Animation | 3.89 | 223 | 2 |
| Fantasy | 3.76 | 325 | 2 |
| Children | 3.72 | 341 | 4 |
| Adventure | 3.64 | 486 | 6 |
| Crime | 3.64 | 340 | 6 |

### 3. Who is the director with the most movies in this dataset?

| director | movie_count | omdb_matched_movies |
| :--- | :---: | :---: |
| Allison Anders, Alexandre Rockwell, Robert Rodriguez, Quentin Tarantino | 1 | 1 |

In a 25-movie slice, every matched director credit had `movie_count = 1`, so `ORDER BY movie_count DESC, director ASC` broke the tie alphabetically. Genre and movie rankings also depend on sample size and any `HAVING` rating-count cutoffs, so scaling past `--limit 25` is needed for broader conclusions.

### 4. What is the average rating of movies released each year?

| release_year | movie_count | rating_count | avg_rating |
| :---: | :---: | :---: | :---: |
| 1995 | 25 | 1390 | 3.50 |

## Challenges Faced and How I Solved Them

1. **API Validation & Quota Limits:** Early runs hit `401` errors when `.env` was not loaded, plus `"Response": "False"` and `"N/A"` fields. Validating responses upfront and caching in `data/omdb_cache.json` prevented wasted calls.
2. **Constraints, Atomicity & Durability:** Ordered loads, foreign keys, uniqueness checks, and batch transactions kept failed runs from leaving half-written data, backed by PostgreSQL WAL durability.
3. **NULLs & Verification:** Early `NULL` columns came down to stale error entries in the cache, `.env` loading issues, and field mapping—not an API outage. I fixed it by checking one live payload with `check_omdb.py`, confirming `.env` loading, clearing bad cache entries, resetting tables with `RESTART IDENTITY CASCADE`, and re-running `etl.py` twice to confirm identical counts.

## Future Improvements & Scaling

- Move `omdb_cache.json` into a database table or object store and add `--offset` / incremental checkpoints to drain larger catalogs across rate-limit windows.
- Schedule runs with Airflow, cron, or GitHub Actions, and log run metrics (`omdb_status` counts, duration, rejected rows) with alerts on error spikes.
- Add `pytest` checks for parsing and idempotency, normalize co-directors into a bridge table, and enforce minimum rating thresholds in production queries.
