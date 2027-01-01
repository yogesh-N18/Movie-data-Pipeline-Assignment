
-- 1. Movie with the highest average rating
-- (Add a HAVING COUNT(r.rating_id) >= 50 filter in production to avoid 1-rating outliers)
SELECT
    m.movie_id,
    m.title,
    m.release_year,
    ROUND(AVG(r.rating)::numeric, 2) AS avg_rating,
    COUNT(r.rating_id) AS rating_count
FROM movies m
JOIN ratings r ON r.movie_id = m.movie_id
GROUP BY m.movie_id, m.title, m.release_year
ORDER BY avg_rating DESC, rating_count DESC, m.title ASC
LIMIT 1;

-- 2. Top 5 movie genres with the highest average rating
SELECT
    g.genre_name,
    ROUND(AVG(r.rating)::numeric, 2) AS avg_rating,
    COUNT(r.rating_id) AS rating_count,
    COUNT(DISTINCT m.movie_id) AS movie_count
FROM genres g
JOIN movie_genres mg ON mg.genre_id = g.genre_id
JOIN movies m ON m.movie_id = mg.movie_id
JOIN ratings r ON r.movie_id = m.movie_id
GROUP BY g.genre_id, g.genre_name
HAVING COUNT(r.rating_id) >= 20
ORDER BY avg_rating DESC, rating_count DESC
LIMIT 5;

-- 3. Director with the most movies in this dataset
SELECT
    director,
    COUNT(*) AS movie_count,
    COUNT(*) FILTER (WHERE omdb_status = 'found') AS omdb_matched_movies
FROM movies
WHERE director IS NOT NULL
  AND BTRIM(director) <> ''
  AND UPPER(BTRIM(director)) <> 'N/A'
GROUP BY director
ORDER BY movie_count DESC, director ASC
LIMIT 1;

-- 4. Average rating of movies released each year
SELECT
    m.release_year,
    COUNT(DISTINCT m.movie_id) AS movie_count,
    COUNT(r.rating_id) AS rating_count,
    ROUND(AVG(r.rating)::numeric, 2) AS avg_rating
FROM movies m
JOIN ratings r ON r.movie_id = m.movie_id
WHERE m.release_year IS NOT NULL
GROUP BY m.release_year
ORDER BY m.release_year DESC;



SELECT 'movies' AS tbl, COUNT(*) FROM movies
UNION ALL
SELECT 'genres', COUNT(*) FROM genres
UNION ALL
SELECT 'movie_genres', COUNT(*) FROM movie_genres
UNION ALL
SELECT 'ratings', COUNT(*) FROM ratings;


