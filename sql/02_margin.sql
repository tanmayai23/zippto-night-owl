-- 02_margin.sql : contribution margin for every clean delivered order.
-- net revenue  = 22% x (GMV - discount) + delivery fee
-- contribution = net revenue - rider cost for that hour - packaging - share of the night store cost

-- Every night-enabled store pays Rs 2,300 every night since launch, with or without orders.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, d::DATE AS night_date,
       count(o.order_id)                              AS night_orders,
       (SELECT night_store_cost FROM cost_sheet)      AS store_cost
FROM stores s
CROSS JOIN range(DATE '2026-09-28', DATE '2026-11-23', INTERVAL 1 DAY) t(d)
LEFT JOIN orders_clean o
       ON o.store_id = s.store_id AND o.order_date = d::DATE AND o.is_night AND o.since_launch
WHERE s.night_enabled
GROUP BY ALL;

CREATE OR REPLACE TABLE order_margin AS
SELECT
    o.*,
    CASE WHEN order_hour < 4  THEN '1 Night 00-04'
         WHEN order_hour < 12 THEN '2 Morning 04-12'
         WHEN order_hour < 17 THEN '3 Afternoon 12-17'
         WHEN order_hour < 22 THEN '4 Evening 17-22'
         ELSE '5 Late evening 22-24' END                      AS hour_band,
    c.gross_margin * (o.gmv - o.discount)                     AS goods_margin,
    c.gross_margin * (o.gmv - o.discount) + o.delivery_fee    AS net_revenue,
    rc.rider_cost_per_order                                   AS rider_cost,
    c.packaging_cost                                          AS packaging_cost,
    CASE WHEN o.is_night THEN sn.store_cost / sn.night_orders ELSE 0 END AS store_cost,
    c.gross_margin * (o.gmv - o.discount) + o.delivery_fee
        - rc.rider_cost_per_order - c.packaging_cost          AS variable_margin,     -- before store cost
    c.gross_margin * (o.gmv - o.discount) + o.delivery_fee
        - rc.rider_cost_per_order - c.packaging_cost
        - CASE WHEN o.is_night THEN sn.store_cost / sn.night_orders ELSE 0 END AS contribution
FROM orders_clean o
CROSS JOIN cost_sheet c
JOIN rider_cost rc ON rc.hour = o.order_hour
LEFT JOIN store_nights sn ON sn.store_id = o.store_id AND sn.night_date = o.order_date AND o.is_night;
