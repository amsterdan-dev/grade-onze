export function selectedCode(value: unknown) {
  return typeof value === "string" &&
    value.length >= 3 &&
    value.length <= 48 &&
    /^[A-Z0-9]+(-[A-Z0-9]+)*$/.test(value)
    ? value
    : undefined;
}

function suffix(port: string) {
  if (!port) return "";
  if (!/^[1-9]\d{0,4}$/.test(port) || Number(port) > 65535) throw new Error("Porta inválida");
  return ":" + port;
}

export function centralHref(port: string) {
  return "//central.localhost" + suffix(port) + "/colecoes";
}

export function itemHref(host: string, sku: string, port: string) {
  if ((host !== "aurora.localhost" && host !== "mare.localhost") || !selectedCode(sku))
    throw new Error("Camisa indisponível");
  // TanStack's default search parser treats numeric literals as numbers.
  const camisa = Number.isFinite(Number(sku)) ? JSON.stringify(sku) : sku;
  return "//" + host + suffix(port) + "/loja?" + new URLSearchParams({ camisa }).toString();
}
