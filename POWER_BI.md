# Power BI setup

In Power BI Desktop, select **Home → Get data → Text/CSV** and import the
generated `output/order_fact.csv` and `output/category_fact.csv`. Choose
**Transform data** to check these types before loading:

| Column | Type |
| --- | --- |
| `order_id`, `customer_state`, `category` | Text |
| `purchase_date`, `delivered_date`, `estimated_date` | Date |
| `is_late`, `delivery_days` | Whole number |

Rename the tables to `order_fact` and `category_fact` if needed. Use each
table on its own page and remove any automatically created relationship
between the two tables. A single order can occupy several rows in the category
table. Add each expression below as a separate measure.

```dax
Delivered Orders = COUNTROWS(order_fact)
Late Orders = SUM(order_fact[is_late])
Late Rate = DIVIDE([Late Orders], [Delivered Orders])
Average Delivery Days = AVERAGE(order_fact[delivery_days])

Category Orders = DISTINCTCOUNT(category_fact[order_id])
Category Late Orders =
    CALCULATE(
        DISTINCTCOUNT(category_fact[order_id]),
        category_fact[is_late] = 1
    )
Category Late Rate =
    DIVIDE(COALESCE([Category Late Orders], 0), [Category Orders])
```

Format rates as percentages with two decimal places. Set order IDs, state
codes, and category labels to **Don't summarize**.

## Page 1 · Delivery overview

- Add cards for **Delivered Orders**, **Late Orders**, **Late Rate**, and
  **Average Delivery Days**.
- Add a horizontal bar chart with state and **Late Orders**. Sort by late
  order count, and add **Delivered Orders** and **Late Rate** as tooltips.
- Add a state table with delivered orders, late orders, and late rate. Use
  a date slicer on `order_fact[purchase_date]`.

With filters cleared, the cards should show **96,470**, **6,534**, and
**6.77%** for the first three measures. The state table should show **1,820**
late orders for SP and **1,495** for RJ.

## Page 2 · Product categories

- Add a matrix by category with **Category Orders**, **Category Late Orders**,
  and **Category Late Rate**. Sort by late orders.
- Add independent date and state slicers from `category_fact`.
- Label the table to indicate that orders may appear in multiple categories.
  The measure totals count distinct orders in the filtered set.

Save the report as `Supply Chain Performance.pbix`. The SQL exports are the
data source for this report. Keep them at the configured location for refresh.
