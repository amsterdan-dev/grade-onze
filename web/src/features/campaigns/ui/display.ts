import type { CampaignView } from "../api/campaign";

const reais = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const local = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Sao_Paulo",
});

export const price = (cents: number) => reais.format(cents / 100);
export const deadline = (date: string) => local.format(new Date(date));
export const roleName = (role: string) => (role === "keeper" ? "Goleira" : "Linha");
export const itemNames = {
  blue: "Camisa azul",
  white: "Camisa branca",
  kit: "Camisa do kit",
  shorts: "Calção",
  socks: "Meião",
};
export function groups(view: CampaignView) {
  const options = view.profile === "kit" ? (["kit"] as const) : (["blue", "white"] as const);
  return options.filter((group) => Object.hasOwn(view.prices, group));
}
