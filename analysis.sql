-- One row per delivered order with a usable actual and estimated date.
CREATE VIEW order_fact AS
SELECT o.order_id, date(o.order_purchase_timestamp) AS purchase_date,
       COALESCE(NULLIF(trim(c.customer_state), ''), 'Unknown') AS customer_state,
       date(o.order_delivered_customer_date) AS delivered_date,
       date(o.order_estimated_delivery_date) AS estimated_date,
       CASE WHEN date(o.order_delivered_customer_date) > date(o.order_estimated_delivery_date)
            THEN 1 ELSE 0 END AS is_late,
       CASE WHEN date(o.order_delivered_customer_date) >= date(o.order_purchase_timestamp)
            THEN CAST(julianday(date(o.order_delivered_customer_date))
                    - julianday(date(o.order_purchase_timestamp)) AS INTEGER) END AS delivery_days
FROM orders AS o
LEFT JOIN customers AS c USING (customer_id)
WHERE o.order_status = 'delivered'
  AND date(o.order_delivered_customer_date) IS NOT NULL
  AND date(o.order_estimated_delivery_date) IS NOT NULL;

-- Preserve one row per order/category pair. Orders can span several categories.
CREATE VIEW category_fact AS
SELECT DISTINCT f.order_id, f.purchase_date, f.customer_state, f.is_late,
       COALESCE(NULLIF(t.product_category_name_english, ''),
                NULLIF(p.product_category_name, ''), 'Unknown') AS category
FROM order_fact AS f
LEFT JOIN order_items AS i USING (order_id)
LEFT JOIN products AS p USING (product_id)
LEFT JOIN category_names AS t USING (product_category_name);

CREATE VIEW regional_summary AS
WITH totals AS (
  SELECT customer_state, COUNT(*) AS delivered_orders, SUM(is_late) AS late_orders,
         AVG(is_late) AS late_rate, AVG(delivery_days) AS average_delivery_days
  FROM order_fact
  GROUP BY customer_state
)
SELECT *, 1.0 * late_orders / NULLIF(SUM(late_orders) OVER (), 0) AS share_of_late_orders
FROM totals;

CREATE VIEW category_summary AS
SELECT category, COUNT(*) AS delivered_orders, SUM(is_late) AS late_orders, AVG(is_late) AS late_rate
FROM category_fact
GROUP BY category;

CREATE VIEW data_quality AS
SELECT 'source_orders' AS metric, COUNT(*) AS value FROM orders
UNION ALL SELECT 'non_delivered_orders', COUNT(*) FROM orders WHERE order_status IS NOT 'delivered'
UNION ALL SELECT 'delivered_without_usable_dates', COUNT(*) FROM orders
  WHERE order_status = 'delivered'
    AND (date(order_delivered_customer_date) IS NULL OR date(order_estimated_delivery_date) IS NULL)
UNION ALL SELECT 'eligible_delivered_orders', COUNT(*) FROM order_fact
UNION ALL SELECT 'late_orders', COALESCE(SUM(is_late), 0) FROM order_fact
UNION ALL SELECT 'missing_customer_state', COUNT(*) FROM order_fact WHERE customer_state = 'Unknown'
UNION ALL SELECT 'invalid_delivery_duration', COUNT(*) FROM order_fact WHERE delivery_days IS NULL
UNION ALL SELECT 'eligible_orders_with_multiple_categories', COUNT(*) FROM (
  SELECT order_id FROM category_fact GROUP BY order_id HAVING COUNT(*) > 1
);
