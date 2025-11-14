const fs = require('fs');
const path = require('path');
const { faker } = require('@faker-js/faker');

const outDir = path.join(__dirname, '..', 'data');
if (!fs.existsSync(outDir)) fs.mkdirSync(outDir, { recursive: true });

const NUM_PRODUCTS = 50;
const NUM_ORDERS = 200;

const products = Array.from({ length: NUM_PRODUCTS }).map((_, i) => ({
  id: i + 1,
  sku: faker.string.alphanumeric(8),
  name: faker.commerce.productName(),
  description: faker.commerce.productDescription(),
  price: Number(faker.commerce.price({ min: 5, max: 500, dec: 2 })),
  category: faker.commerce.department(),
  created_at: new Date().toISOString()
}));

const orders = Array.from({ length: NUM_ORDERS }).map((_, i) => {
  const product = faker.helpers.arrayElement(products);
  const quantity = faker.number.int({ min: 1, max: 5 });
  return {
    id: i + 1,
    order_number: `ORD-${faker.string.alphanumeric(10).toUpperCase()}`,
    product_id: product.id,
    quantity,
    unit_price: product.price,
    total: Number((product.price * quantity).toFixed(2)),
    customer_name: faker.person.fullName(),
    customer_email: faker.internet.email(),
    ordered_at: faker.date.recent({ days: 90 }).toISOString()
  };
});

fs.writeFileSync(path.join(outDir, 'products.json'), JSON.stringify(products, null, 2));
fs.writeFileSync(path.join(outDir, 'orders.json'), JSON.stringify(orders, null, 2));

console.log('Generated', products.length, 'products and', orders.length, 'orders in', outDir);
