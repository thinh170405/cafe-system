// End-to-end tests use the live APIs and may leave records in a local demo database.
const fixtureName = /^(QR|Payment|Saga) [0-9a-f]{10,12}$/i;

export function isFixtureTable(table) {
  return table.zone?.toLowerCase() === 'test' && fixtureName.test(table.name);
}

export function isFixtureCategory(category) {
  return fixtureName.test(category.name);
}

export function visibleCatalog(categories, products) {
  const shown = categories.filter((category) => !isFixtureCategory(category));
  const ids = new Set(shown.map((category) => category.id));
  return [shown, products.filter((product) => ids.has(product.category_id))];
}
