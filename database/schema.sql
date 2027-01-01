--CREATE DATABASE movies_db;

-- Main movies table (combines MovieLens CSV + OMDb API fields)

CREATE TABLE IF NOT EXISTS movies (
    movie_id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    release_year INTEGER,
    decade TEXT,
    imdb_id TEXT,
    director TEXT,
    plot TEXT,
    box_office_usd BIGINT,
    omdb_status TEXT NOT NULL DEFAULT 'pending'
);

-- Separate genres table so we don't store "Action|Comedy" in one cell
CREATE TABLE IF NOT EXISTS genres (
    genre_id SERIAL PRIMARY KEY,
    genre_name TEXT NOT NULL UNIQUE
);

-- Bridge table connecting movies and genres (many-to-many)
CREATE TABLE IF NOT EXISTS movie_genres (
    movie_id INTEGER NOT NULL,
    genre_id INTEGER NOT NULL,
    PRIMARY KEY (movie_id, genre_id),
    FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE,
    FOREIGN KEY (genre_id) REFERENCES genres(genre_id) ON DELETE CASCADE
);

-- User ratings table (UNIQUE constraint prevents duplicate rows on re-runs)
CREATE TABLE IF NOT EXISTS ratings (
    rating_id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    movie_id INTEGER NOT NULL,
    rating NUMERIC(2, 1) NOT NULL,
    rating_timestamp BIGINT NOT NULL,
    UNIQUE (user_id, movie_id, rating_timestamp),
    FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE
);



select * from movie_genres wher limit 10
