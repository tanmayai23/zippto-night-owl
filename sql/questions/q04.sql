-- Q4. Average order value (GMV), night and day, since launch
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period, round(avg(gmv), 2) AS aov
FROM orders_clean WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;
