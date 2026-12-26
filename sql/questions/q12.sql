-- Q12. Night orders per ASSIGNED user since launch (users with zero night orders stay in the denominator)
WITH u AS (
    SELECT a.customer_id, a.experiment_group, count(o.order_id) AS n
    FROM assignment a
    LEFT JOIN orders_clean o ON o.customer_id = a.customer_id AND o.since_launch AND o.is_night
    GROUP BY ALL),
g AS (SELECT experiment_group, count(*) AS users, sum(n) AS night_orders, avg(n) AS per_user FROM u GROUP BY 1)
SELECT f.users AS free_users, f.night_orders AS free_night_orders, round(f.per_user, 4) AS free_per_user,
       c.users AS control_users, c.night_orders AS control_night_orders, round(c.per_user, 4) AS control_per_user,
       round(100.0 * (f.per_user / c.per_user - 1), 2) AS lift_pct
FROM g f, g c WHERE f.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
