const fs = require('fs');
const path = require('path');
const sqlite3 = require('sqlite3').verbose();

const dataDir = path.join(__dirname, '..', 'data');
const dbPath = path.join(dataDir, 'ecom.db');
const productsPath = path.join(dataDir, 'products.json');
const ordersPath = path.join(dataDir, 'orders.json');

if (!fs.existsSync(dataDir)) {
  console.error('data/ directory not found. Run `npm run generate-data` first.');
  process.exit(1);
}

if (!fs.existsSync(productsPath) || !fs.existsSync(ordersPath)) {
  console.error('products.json or orders.json not found in data/. Run `npm run generate-data`.');
  process.exit(1);
}

const products = JSON.parse(fs.readFileSync(productsPath, 'utf8'));
const orders = JSON.parse(fs.readFileSync(ordersPath, 'utf8'));

const db = new sqlite3.Database(dbPath);

db.serialize(() => {
  db.run(`PRAGMA foreign_keys = ON;`);
  db.run(`CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    sku TEXT,
    name TEXT,
    description TEXT,
    price REAL,
    category TEXT,
    created_at TEXT
  );`);

  db.run(`CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    order_number TEXT,
    product_id INTEGER,
    quantity INTEGER,
    unit_price REAL,
    total REAL,
    customer_name TEXT,
    customer_email TEXT,
    ordered_at TEXT,
    FOREIGN KEY(product_id) REFERENCES products(id)
  );`);

  const insertProduct = db.prepare(`INSERT OR REPLACE INTO products (id, sku, name, description, price, category, created_at) VALUES (?, ?, ?, ?, ?, ?, ?);`);
  products.forEach(p => {
    insertProduct.run(p.id, p.sku, p.name, p.description, p.price, p.category, p.created_at);
  });
  insertProduct.finalize();

  const insertOrder = db.prepare(`INSERT OR REPLACE INTO orders (id, order_number, product_id, quantity, unit_price, total, customer_name, customer_email, ordered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);`);
  orders.forEach(o => {
    insertOrder.run(o.id, o.order_number, o.product_id, o.quantity, o.unit_price, o.total, o.customer_name, o.customer_email, o.ordered_at);
  });
  insertOrder.finalize();

  console.log('Ingested data into', dbPath);
});

db.close();
