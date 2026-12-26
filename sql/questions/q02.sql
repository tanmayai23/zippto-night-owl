-- Q2. Net GMV by city since launch, ranked (refunds follow the order they belong to)
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS rnk, city,
       sum(gmv) AS gmv, sum(refund_amount) AS refunds, sum(gmv - refund_amount) AS net_gmv
FROM orders_clean WHERE since_launch GROUP BY city ORDER BY rnk;
