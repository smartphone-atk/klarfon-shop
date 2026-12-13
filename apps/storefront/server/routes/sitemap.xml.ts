import { wixApi } from '../wix/api'
import { handleWix } from '../wix/handler'

// sitemap.xml from the API: only pages that are indexable (sellable parts, brands and
// models with sellable parts, published legal pages). Filtered or paged lists are left out.
interface SitemapData {
  parts: { slug: string, updated_at: string }[]
  brands: string[]
  devices: { brand: string, slug: string }[]
  legal: string[]
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

export default defineEventHandler(async (event) => {
  const { apiOrigin, shopBackend, wixClientId, public: { siteUrl } } = useRuntimeConfig(event)
  const data = shopBackend === 'wix' && wixClientId
    ? (await handleWix({ method: 'GET', path: '/api/v1/sitemap/', query: {} }, wixApi({
        clientId: String(wixClientId), siteUrl, tokens: undefined, saveTokens: () => {},
      })))!.body as SitemapData
    : await $fetch<SitemapData>(`${apiOrigin}/api/v1/sitemap/`)
  const base = siteUrl.replace(/\/+$/, '')
  const urls: { loc: string, lastmod?: string }[] = [
    { loc: `${base}/` },
    ...data.brands.map((b) => ({ loc: `${base}/geraete/${b}` })),
    ...data.devices.map((d) => ({ loc: `${base}/geraete/${d.brand}/${d.slug}` })),
    ...data.parts.map((p) => ({ loc: `${base}/teile/${p.slug}`, lastmod: p.updated_at.slice(0, 10) })),
    ...data.legal.map((slug) => ({ loc: `${base}/${slug}` })),
  ]
  const body = urls
    .map((u) => `  <url><loc>${esc(u.loc)}</loc>${u.lastmod ? `<lastmod>${u.lastmod}</lastmod>` : ''}</url>`)
    .join('\n')
  setHeader(event, 'Content-Type', 'application/xml; charset=utf-8')
  setHeader(event, 'Cache-Control', 'public, max-age=3600')
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`
})
