-- Q9. Refunded GMV as % of GMV, night and day, by the time of the original order
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct
FROM orders_clean WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;
