-- Q7. Contribution margin per night order by city, worst first
WITH fixed AS (SELECT city, sum(store_cost) AS store_cost FROM store_nights GROUP BY city)
SELECT m.city, count(*) AS night_orders,
       round((sum(m.variable_margin) - any_value(f.store_cost)) / count(*), 2) AS contribution_per_order
FROM order_margin m JOIN fixed f USING (city)
WHERE m.since_launch AND m.is_night GROUP BY m.city ORDER BY contribution_per_order;
