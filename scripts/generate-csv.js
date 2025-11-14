const fs = require('fs');
const path = require('path');
const { faker } = require('@faker-js/faker');

const outDir = path.join(__dirname, '..', 'data');
if (!fs.existsSync(outDir)) fs.mkdirSync(outDir, { recursive: true });

function escapeCSV(v) {
  if (v === null || v === undefined) return '';
  const s = String(v);
  if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
  return s;
}

// Row counts per user request
const COUNTS = {
  products: 100,
  customers: 300,
  orders: 500,
  order_items: 1000,
  reviews: 50
};

// Generate products
const products = Array.from({ length: COUNTS.products }).map((_, i) => {
  const price = faker.number.float({ min: 5, max: 500, precision: 0.01 });
  const cost = Number((price * faker.number.float({ min: 0.4, max: 0.85, precision: 0.01 })).toFixed(2));
  return {
    product_id: i + 1,
    name: faker.commerce.productName(),
    category: faker.commerce.department(),
    price: Number(price.toFixed(2)),
    cost,
    stock: faker.number.int({ min: 0, max: 1000 }),
    created_at: faker.date.past({ years: 3 }).toISOString()
  };
});

// Generate customers
const customers = Array.from({ length: COUNTS.customers }).map((_, i) => {
  const first_name = faker.person.firstName();
  const last_name = faker.person.lastName();
  return {
    customer_id: i + 1,
    first_name,
    last_name,
    email: faker.internet.email({ firstName: first_name, lastName: last_name }).toLowerCase(),
    join_date: faker.date.past({ years: 5 }).toISOString(),
    country: faker.location.country()
  };
});

// Generate orders (total_amount will be computed after order_items generation)
const orders = Array.from({ length: COUNTS.orders }).map((_, i) => ({
  order_id: i + 1,
  customer_id: faker.number.int({ min: 1, max: COUNTS.customers }),
  order_date: faker.date.recent({ days: 365 }).toISOString(),
  total_amount: 0.0,
  status: faker.helpers.arrayElement(['pending','processing','shipped','delivered','cancelled'])
}));

// Generate order_items and accumulate totals per order
const orderItems = [];
const orderTotals = Array(COUNTS.orders + 1).fill(0);

for (let i = 0; i < COUNTS.order_items; i++) {
  const order_id = faker.number.int({ min: 1, max: COUNTS.orders });
  const product = faker.helpers.arrayElement(products);
  const quantity = faker.number.int({ min: 1, max: 5 });
  const unit_price = product.price;
  const lineTotal = Number((unit_price * quantity).toFixed(2));
  orderItems.push({
    order_item_id: i + 1,
    order_id,
    product_id: product.product_id,
    quantity,
    unit_price
  });
  orderTotals[order_id] += lineTotal;
}

// Write back totals to orders
for (let o of orders) {
  o.total_amount = Number(orderTotals[o.order_id].toFixed(2));
}

// Generate reviews
const reviews = Array.from({ length: COUNTS.reviews }).map((_, i) => ({
  review_id: i + 1,
  product_id: faker.number.int({ min: 1, max: COUNTS.products }),
  customer_id: faker.number.int({ min: 1, max: COUNTS.customers }),
  rating: faker.number.int({ min: 1, max: 5 }),
  comment: faker.lorem.sentence(),
  review_date: faker.date.recent({ days: 365 }).toISOString()
}));

// Helper to write CSV file
function writeCSV(filename, rows, headers) {
  const file = path.join(outDir, filename);
  const lines = [headers.join(',')];
  for (const r of rows) {
    const cols = headers.map(h => escapeCSV(r[h]));
    lines.push(cols.join(','));
  }
  fs.writeFileSync(file, lines.join('\n'));
  console.log('Wrote', file);
}

// Now write files with exact headers requested
writeCSV('products.csv', products, ['product_id','name','category','price','cost','stock','created_at']);
writeCSV('customers.csv', customers, ['customer_id','first_name','last_name','email','join_date','country']);
writeCSV('orders.csv', orders, ['order_id','customer_id','order_date','total_amount','status']);
writeCSV('order_items.csv', orderItems, ['order_item_id','order_id','product_id','quantity','unit_price']);
writeCSV('reviews.csv', reviews, ['review_id','product_id','customer_id','rating','comment','review_date']);

console.log('CSV generation complete.');
