-- Q10. Duplicate rows removed (extra copies of an order_id, refund rows included)
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM orders_typed;
