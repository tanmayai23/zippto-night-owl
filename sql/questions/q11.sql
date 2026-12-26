-- Q11. Raw rows stamped in UTC (counted before any cleaning)
SELECT count(*) FILTER (created_at LIKE '%Z') AS utc_rows, count(*) AS raw_rows FROM raw_orders;
