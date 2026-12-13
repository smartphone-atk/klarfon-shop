/**
 * Pages that our Django API serves, for a storefront that runs on Wix alone without
 * that API (NUXT_SHOP_BACKEND=wix and an empty NUXT_API_ORIGIN, ADR 0032). Legal and
 * info pages get a short placeholder until their texts have a home; everything else
 * our API would answer (withdrawal form, order page) says it is not available.
 */
const PAGES: Record<string, string> = {
  impressum: 'Impressum',
  agb: 'Allgemeine Geschäftsbedingungen',
  widerruf: 'Widerrufsbelehrung',
  datenschutz: 'Datenschutzerklärung',
  'versand-und-zahlung': 'Versand und Zahlung',
  reparatur: 'Reparatur',
  'ueber-uns': 'Über uns',
  qualitaetsbewertung: 'So bewerten wir',
}
const SINCE = '2026-12-13'

export interface PlaceholderResponse { status: number, body: unknown }

export function placeholderResponse(path: string): PlaceholderResponse {
  const slug = /^\/api\/v1\/legal\/([a-z0-9-]+)\/?$/.exec(path.split('?')[0]!)?.[1]
  const title = slug ? PAGES[slug] : undefined
  if (slug && title) {
    return {
      status: 200,
      body: { slug, title, version: 0, effective_from: SINCE, html: '<p>Dieser Text wird vor dem Start ergänzt.</p>' },
    }
  }
  if (slug) return { status: 404, body: { detail: 'Nicht gefunden.' } }
  return { status: 503, body: { detail: 'Diese Funktion ist hier noch nicht verfügbar.' } }
}
