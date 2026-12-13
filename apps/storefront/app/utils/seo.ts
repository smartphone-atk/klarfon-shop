// Pure SEO rules, shared by all pages. Tested in tests/seo.test.ts.
// Canonical URLs never end in a slash (except the root) and never carry filters.

export type Query = Record<string, unknown>

export interface ListingSeo {
  canonical: string
  robots: string
  page: number
}

const FILTER_PARAMS = ['typ']

export function normalizePath(path: string): string {
  const bare = path.split('?')[0] ?? ''
  const trimmed = bare.replace(/\/+$/, '')
  return trimmed === '' ? '/' : trimmed
}

export function canonicalPath(siteUrl: string, path: string): string {
  return siteUrl.replace(/\/+$/, '') + normalizePath(path)
}

export function pageFromQuery(query: Query): number {
  const n = Number.parseInt(String(query.seite ?? '1'), 10)
  return Number.isFinite(n) && n > 1 ? n : 1
}

/** Brand and model listings: filters are noindex, pagination stays indexable. */
export function listingSeo(siteUrl: string, path: string, query: Query): ListingSeo {
  const page = pageFromQuery(query)
  const filtered = FILTER_PARAMS.some((p) => query[p] !== undefined && query[p] !== '')
  const base = canonicalPath(siteUrl, path)
  return {
    page,
    robots: filtered ? 'noindex, follow' : 'index, follow',
    canonical: !filtered && page > 1 ? `${base}?seite=${page}` : base,
  }
}

// Product images come from the API domain; opening that connection early makes the
// main image (the largest element on product and device pages) appear sooner.
export function preconnectLinks(urls: string[], siteUrl: string): { rel: 'preconnect', href: string }[] {
  const own = new URL(siteUrl).origin
  const origins = new Set<string>()
  for (const url of urls) {
    try {
      const { origin } = new URL(url)
      if (origin !== own) origins.add(origin)
    } catch { /* relative or invalid: same origin or nothing to connect to */ }
  }
  return [...origins].map((href) => ({ rel: 'preconnect' as const, href }))
}
