const number = new Intl.NumberFormat('pt-BR')
const rating = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** 40 → "40 min", 70 → "1 h 10 min", 120 → "2 h" */
export function formatMinutes(min: number | null | undefined): string | null {
  if (!min || min <= 0) return null
  const h = Math.floor(min / 60)
  const m = min % 60
  if (!h) return `${m} min`
  return m ? `${h} h ${m} min` : `${h} h`
}

export const formatRating = (r: number) => rating.format(r)
export const formatCount = (n: number) => number.format(n)

const YIELD_UNITS: Record<string, [string, string]> = {
  serving: ['porção', 'porções'],
  servings: ['porção', 'porções'],
  item: ['unidade', 'unidades'],
  items: ['unidade', 'unidades'],
}

/** recipe-scrapers returns "8 servings" / "30 items"; translates the unit when it knows it. */
export function formatYields(y: string | null | undefined): string | null {
  if (!y) return null
  const match = y.trim().match(/^(\d+)\s+(\w+)$/)
  if (!match) return y
  const [, qty, unit] = match
  const words = YIELD_UNITS[unit.toLowerCase()]
  if (!words) return y
  return `${qty} ${Number(qty) === 1 ? words[0] : words[1]}`
}

export function plural(n: number, one: string, many: string) {
  return `${n} ${n === 1 ? one : many}`
}

/** created_at comes as ISO UTC; "agora" if under a minute ago. */
export function isJustNow(iso: string) {
  const t = Date.parse(iso)
  return Number.isFinite(t) && Date.now() - t < 60_000
}

export function hostOf(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return null
  }
}

/** "PARA O GELO DE LARANJA" → "Para o gelo de laranja"; names already capitalized stay as they are. */
export function formatHeading(name: string): string {
  const letters = name.replace(/[^\p{L}]/gu, '')
  if (!letters || letters !== letters.toLocaleUpperCase('pt-BR')) return name
  const lower = name.toLocaleLowerCase('pt-BR')
  return lower.charAt(0).toLocaleUpperCase('pt-BR') + lower.slice(1)
}

/** Short site name ("Panelinha"), falling back to the domain. */
export const siteName = (r: { site: { name: string } | null; host: string | null }) => r.site?.name ?? r.host

/** The author is only worth showing when it isn't the site itself ("Panelinha" by "Panelinha"). */
export function distinctAuthor(r: { author: { name: string; slug: string } | null; site: { name: string } | null }) {
  if (!r.author) return null
  const norm = (s: string) => s.normalize('NFKD').replace(/[^\p{L}\p{N}]/gu, '').toLowerCase()
  return r.site && norm(r.site.name) === norm(r.author.name) ? null : r.author
}
