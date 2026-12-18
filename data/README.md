# Data directory

Place the **Olist Brazilian E-Commerce Public Dataset** CSV files in `data/raw/olist/`:

1. Download: <https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce> (free Kaggle account; check the dataset's licence on that page).
2. Extract the ZIP **directly into** `data/raw/olist/` so the files sit at that level, not in a sub-folder.
3. Expected files (exact names):

```
olist_customers_dataset.csv          olist_order_reviews_dataset.csv
olist_geolocation_dataset.csv        olist_orders_dataset.csv
olist_order_items_dataset.csv        olist_products_dataset.csv
olist_order_payments_dataset.csv     olist_sellers_dataset.csv
product_category_name_translation.csv
```
4. Verify: `python -m blackbox inventory`

To keep the files elsewhere, set `BLACKBOX_DATA_DIR` in `.env` (absolute or project-relative path).

Rules: raw files are **read-only inputs** - no tool in this project modifies or overwrites them. The dataset is
git-ignored; never commit it. Currency in the source is BRL.
