const numberFormatter = new Intl.NumberFormat("zh-CN");

export function formatTokens(value) {
  return Number.isFinite(Number(value)) ? numberFormatter.format(Number(value)) : "—";
}
