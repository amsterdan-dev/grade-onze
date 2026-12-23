export function cents(raw: string) {
  const value = raw.trim();
  if (!/^[0-9]{1,5}(,[0-9]{1,2})?$/.test(value)) return null;
  const [whole, part = ""] = value.split(",");
  const amount = Number(whole) * 100 + Number(part.padEnd(2, "0"));
  return amount > 0 && amount <= 1000000 ? amount : null;
}

export function deadline(raw: string, now: number) {
  const instant = Date.parse(raw);
  return Number.isFinite(instant) && instant > now && instant - now <= 365 * 86400000
    ? new Date(instant).toISOString()
    : null;
}

export const labels = {
  blue: "da camisa azul",
  white: "da camisa branca",
  kit: "do kit",
};

export type Group = keyof typeof labels;
export function groups(profile: "kit" | "shirts"): Group[] {
  return profile === "kit" ? ["kit"] : ["blue", "white"];
}
