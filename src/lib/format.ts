const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function formatIso(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [year, month, day] = iso.split("-").map(Number);
  if (!year || !month || !day) return iso;
  return `${MONTHS[month - 1]} ${day}, ${year}`;
}

export function isExpired(iso: string | null | undefined, today = new Date()): boolean {
  if (!iso) return false;
  const stamp = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const [year, month, day] = iso.split("-").map(Number);
  return Date.UTC(year, month - 1, day) < stamp;
}

export function minIso(values: Array<string | null | undefined>): string | null {
  const dates = values.filter((value): value is string => Boolean(value));
  return dates.length ? dates.reduce((a, b) => (a < b ? a : b)) : null;
}

export function maxIso(values: Array<string | null | undefined>): string | null {
  const dates = values.filter((value): value is string => Boolean(value));
  return dates.length ? dates.reduce((a, b) => (a > b ? a : b)) : null;
}

export function titleCaseIngredient(name: string): string {
  return name
    .toLowerCase()
    .split(" ")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : part))
    .join(" ");
}

export function moleculeHref(slug: string): string {
  return `#/m/${encodeURIComponent(slug)}`;
}

export function parseRoute(): string | null {
  const hash = window.location.hash.replace(/^#/, "");
  const hashMatch = hash.match(/^\/?m\/([^/?#]+)/);
  if (hashMatch) return decodeURIComponent(hashMatch[1]);
  const params = new URLSearchParams(window.location.search);
  const querySlug = params.get("m");
  return querySlug ? querySlug : null;
}

export function shareUrl(slug: string): string {
  const url = new URL(window.location.href);
  url.search = "";
  url.hash = `/m/${encodeURIComponent(slug)}`;
  return url.toString();
}
