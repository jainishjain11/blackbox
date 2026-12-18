# Synthetic test fixtures

These files use the Olist column headers but every value is **invented** for unit tests.
They are NOT Olist data and must never be cited as findings. Designed properties (asserted by tests):

- 5 orders. `o005` has no items and no payments; `o004` has an item but no payment row.
- `o001` has 2 items and 2 payment rows (multi-row grain).
- 3 reviews (orders o001-o003); `o004`, `o005` have none.
- `geolocation` has a repeated zip prefix and one exact duplicate row.
- seller `s002` has a zip prefix that is absent from geolocation (lookup-coverage case).
- product `p003` has no category (NULL).
