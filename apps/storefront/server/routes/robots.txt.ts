// robots.txt. Staging sets NUXT_PUBLIC_INDEXABLE=false so it is never indexed.
export default defineEventHandler((event) => {
  const { public: { siteUrl, indexable } } = useRuntimeConfig(event)
  setHeader(event, 'Content-Type', 'text/plain; charset=utf-8')
  if (String(indexable) !== 'true') return 'User-agent: *\nDisallow: /\n'
  const base = siteUrl.replace(/\/+$/, '')
  return [
    'User-agent: *',
    'Disallow: /warenkorb',
    'Disallow: /bestellung/',
    'Disallow: /widerruf-erklaeren',
    'Disallow: /suche',
    'Disallow: /api/',
    '',
    `Sitemap: ${base}/sitemap.xml`,
    '',
  ].join('\n')
})
