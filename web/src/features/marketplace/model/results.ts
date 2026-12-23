type Listing = { host: string; product: { offer_id: string } };

export function listings<T extends Listing>(pages: { items: T[] }[]) {
  const unique = new Map<string, T>();
  for (const page of pages) {
    for (const item of page.items) unique.set(item.host + "/" + item.product.offer_id, item);
  }
  return Array.from(unique.values());
}

export function nextCursor(value: string | null, history: (string | null)[]) {
  return value && !history.includes(value) ? value : undefined;
}
