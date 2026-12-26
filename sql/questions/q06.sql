-- Q6. Contribution margin per order, night and day, since launch.
-- Store cost comes from store_nights, so a store-night with no orders would still be charged.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period, count(*) AS orders,
       round((sum(variable_margin)
              - CASE WHEN is_night THEN (SELECT sum(store_cost) FROM store_nights) ELSE 0 END)
             / count(*), 2) AS contribution_per_order
FROM order_margin WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;
