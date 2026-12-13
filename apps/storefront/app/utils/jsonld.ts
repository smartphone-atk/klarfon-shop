// schema.org structured data for Google. Pure functions; tested in tests/jsonld.test.ts.
// Rules: no ratings or reviews (the quality score is our own assessment, not customer
// reviews), and no device brand as "brand" (a part "passend für iPhone" is not by Apple).

interface Img { url: string, alt: string, width: number, height: number }
interface LdPart {
  slug: string
  title_de: string
  description_de: string
  ean: string
  sale_price_gross_cents: number
  images: Img[]
  offer: { condition: 'original' | 'refurbished' | 'aftermarket', in_stock: boolean } | null
}
interface Crumb { label: string, to?: string }

const CONDITION: Record<string, string> = {
  original: 'https://schema.org/NewCondition',
  aftermarket: 'https://schema.org/NewCondition',
  refurbished: 'https://schema.org/RefurbishedCondition',
}

const euros = (cents: number) => (cents / 100).toFixed(2)
const base = (siteUrl: string) => siteUrl.replace(/\/+$/, '')

export function isValidGtin(code: string): boolean {
  if (!/^\d+$/.test(code) || ![8, 12, 13, 14].includes(code.length)) return false
  const digits = [...code].map(Number)
  const check = digits.pop()!
  const total = digits.reverse().reduce((sum, d, i) => sum + d * (i % 2 === 0 ? 3 : 1), 0)
  return (10 - (total % 10)) % 10 === check
}

export function productJsonLd(part: LdPart, siteUrl: string) {
  const url = `${base(siteUrl)}/teile/${part.slug}`
  const ld: Record<string, any> = {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: part.title_de,
    description: part.description_de || part.title_de,
    sku: part.slug,
    image: part.images.map((i) => i.url),
  }
  if (isValidGtin(part.ean)) ld[`gtin${part.ean.length}`] = part.ean
  if (part.offer) {
    ld.offers = {
      '@type': 'Offer',
      url,
      price: euros(part.sale_price_gross_cents),
      priceCurrency: 'EUR',
      availability: part.offer.in_stock ? 'https://schema.org/InStock' : 'https://schema.org/OutOfStock',
      itemCondition: CONDITION[part.offer.condition],
      seller: { '@type': 'Organization', name: 'Klarfon' },
      // Shipping is free while the fee is 0 EUR (admin: shipping policy).
      shippingDetails: {
        '@type': 'OfferShippingDetails',
        shippingRate: { '@type': 'MonetaryAmount', value: '0.00', currency: 'EUR' },
        shippingDestination: { '@type': 'DefinedRegion', addressCountry: 'DE' },
      },
      // hasMerchantReturnPolicy follows once the AGB return terms are final.
    }
  }
  return ld
}

export function breadcrumbJsonLd(items: Crumb[], siteUrl: string) {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: items.map((c, i) => ({
      '@type': 'ListItem',
      position: i + 1,
      name: c.label,
      ...(c.to ? { item: `${base(siteUrl)}${c.to === '/' ? '' : c.to}` || base(siteUrl) } : {}),
    })),
  }
}

export function organizationJsonLd(siteUrl: string) {
  return { '@context': 'https://schema.org', '@type': 'Organization', name: 'Klarfon', url: base(siteUrl) }
}

/** JSON for a <script type="application/ld+json"> that cannot break out of the tag. */
export function jsonLdScript(data: unknown): string {
  return JSON.stringify(data).replace(/</g, '\\u003c')
}

/** useHead entry for one JSON-LD block. */
export function ldHead(data: unknown) {
  return { type: 'application/ld+json' as const, innerHTML: jsonLdScript(data) }
}
