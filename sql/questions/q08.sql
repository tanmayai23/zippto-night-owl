-- Q8. Night repeat rate: customers with 2+ night orders / customers with 1+, since launch
WITH u AS (SELECT customer_id, count(*) AS n FROM orders_clean WHERE since_launch AND is_night GROUP BY 1)
SELECT count(*) AS night_customers, count(*) FILTER (n >= 2) AS repeat_customers,
       round(100.0 * count(*) FILTER (n >= 2) / count(*), 2) AS repeat_rate_pct
FROM u;
