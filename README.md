# E‑com Synthetic Data Demo

Small Node.js demo that generates synthetic e‑commerce data (products + orders) and ingests it into a local SQLite database.

One-line to run everything (Windows PowerShell):

npm install; npm run generate-csv; npm run generate-data; npm run ingest-db

Files of interest
- `scripts/generate-data.js` — generate JSON synthetic data into `data/`
- `scripts/ingest-db.js` — load JSON into `data/ecom.db` (SQLite)
- `scripts/generate-csv.js` — generate CSV datasets: `products.csv`, `customers.csv`, `orders.csv`, `order_items.csv`, `reviews.csv`
- `prompts/user-prompts.txt` — stored prompts you provided

See `package.json` for npm scripts and dependencies.
