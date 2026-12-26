-- 01_clean.sql : raw CSV rows -> one trusted row per order, all in IST.
-- Tables raw_orders / customers / stores / riders / assignment / rider_cost / cost_sheet
-- are loaded by src/pipeline.py. raw_orders is loaded as text, so nothing is coerced silently.

-- Step 1. Parse types, convert UTC to IST and standardise the city.
-- legacy_pos stamps UTC with a trailing 'Z'; app stamps IST with no suffix. IST = UTC + 5h30m.
CREATE OR REPLACE TABLE orders_typed AS
SELECT
    row_id, order_id, customer_id, store_id, rider_id,
    city                                   AS city_raw,
    CASE lower(trim(city))
        WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'    WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'  WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd'       THEN 'Hyderabad'
    END                                    AS city,          -- NULL = unknown spelling, caught by tests
    created_at                             AS created_at_raw,
    created_at LIKE '%Z'                   AS is_utc,
    CASE WHEN created_at LIKE '%Z'
         THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
         ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S')
    END                                    AS created_ist,
    source_system, status,
    gmv::DECIMAL(12,2)                     AS gmv,
    discount::DECIMAL(12,2)                AS discount,
    delivery_fee::DECIMAL(12,2)            AS delivery_fee,
    promo_code,
    promised_minutes::INT                  AS promised_minutes,
    delivered_minutes::DOUBLE              AS delivered_minutes,
    is_test::BOOLEAN                       AS is_test
FROM raw_orders;

-- Step 2. Drop duplicates: keep one row per order_id.
-- Copies can differ in city spelling and in timestamp format, so comparing whole raw rows misses most of them.
CREATE OR REPLACE TABLE orders_dedup AS
SELECT * EXCLUDE (copy_no)
FROM (SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY row_id) AS copy_no FROM orders_typed)
WHERE copy_no = 1;

-- Step 3. Refunds are negative rows with id '<order_id>-R'. Move them onto the parent order.
-- A refund is stamped 6 hours after its order, so its own hour must not decide night or day.
CREATE OR REPLACE TABLE refunds AS
SELECT replace(order_id, '-R', '') AS order_id, -gmv AS refund_amount, created_ist AS refunded_ist
FROM orders_dedup
WHERE status = 'REFUNDED' AND NOT is_test;

-- Step 4. Clean delivered orders: no tests, no cancellations, refund as a column.
CREATE OR REPLACE TABLE orders_clean AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.created_ist,
    o.created_ist::DATE                                AS order_date,
    hour(o.created_ist)                                AS order_hour,
    hour(o.created_ist) < 4                            AS is_night,
    o.created_ist >= TIMESTAMP '2026-09-28 00:00:00'   AS since_launch,
    datediff('day', DATE '2026-08-03', o.created_ist::DATE) // 7 + 1 AS week_no,   -- 1..16, launch = week 9
    o.gmv, o.discount, o.delivery_fee, o.promo_code,
    coalesce(r.refund_amount, 0)::DECIMAL(12,2)        AS refund_amount,
    o.promised_minutes, o.delivered_minutes,
    o.delivered_minutes <= o.promised_minutes          AS on_time,
    a.experiment_group
FROM orders_dedup o
LEFT JOIN refunds    r USING (order_id)
LEFT JOIN assignment a USING (customer_id)
WHERE o.status = 'DELIVERED' AND NOT o.is_test;
