-- Q5. On-time % (delivered_minutes <= promised_minutes), night and day, since launch
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM orders_clean WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;
