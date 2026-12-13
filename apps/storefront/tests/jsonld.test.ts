import assert from 'node:assert/strict'
import { test } from 'node:test'

import { breadcrumbJsonLd, isValidGtin, jsonLdScript, organizationJsonLd, productJsonLd } from '../app/utils/jsonld.ts'

const SITE = 'https://klarfon.example'
const part = {
  slug: 'display-a',
  title_de: 'Display passend für iPhone 13',
  description_de: 'Ein Display.',
  ean: '4006381333931',
  sale_price_gross_cents: 8990,
  images: [{ url: 'https://api.klarfon.example/media/parts/a.png', alt: 'A', width: 800, height: 800 }],
  offer: { condition: 'aftermarket', quality_grade: 4, warranty_months: 12, in_stock: true },
}

test('gtin checksum', () => {
  assert.equal(isValidGtin('4006381333931'), true)
  assert.equal(isValidGtin('4006381333932'), false)
  assert.equal(isValidGtin(''), false)
})

test('product has offer with price, currency, availability and condition', () => {
  const ld = productJsonLd(part as never, SITE)
  assert.equal(ld['@type'], 'Product')
  assert.equal(ld.name, part.title_de)
  assert.deepEqual(ld.image, [part.images[0].url])
  assert.equal(ld.gtin13, '4006381333931')
  assert.equal(ld.offers.price, '89.90')
  assert.equal(ld.offers.priceCurrency, 'EUR')
  assert.equal(ld.offers.availability, 'https://schema.org/InStock')
  assert.equal(ld.offers.itemCondition, 'https://schema.org/NewCondition')
  assert.equal(ld.offers.url, `${SITE}/teile/display-a`)
  assert.equal(ld.offers.shippingDetails.shippingRate.value, '0.00')
  assert.equal(ld.offers.shippingDetails.shippingDestination.addressCountry, 'DE')
})

test('product never claims ratings or a device brand', () => {
  const ld = productJsonLd(part as never, SITE) as Record<string, unknown>
  assert.equal('aggregateRating' in ld, false)
  assert.equal('review' in ld, false)
  assert.equal('brand' in ld, false)
})

test('invalid gtin is left out, refurbished maps correctly, no offer when unavailable', () => {
  const ld = productJsonLd({ ...part, ean: '123', offer: { ...part.offer, condition: 'refurbished' } } as never, SITE)
  assert.equal('gtin13' in ld, false)
  assert.equal(ld.offers.itemCondition, 'https://schema.org/RefurbishedCondition')
  const none = productJsonLd({ ...part, offer: null } as never, SITE) as Record<string, unknown>
  assert.equal('offers' in none, false)
})

test('breadcrumbs are absolute and ordered', () => {
  const ld = breadcrumbJsonLd([{ label: 'Start', to: '/' }, { label: 'Apple', to: '/geraete/apple' }, { label: 'X' }], SITE)
  assert.deepEqual(ld.itemListElement.map((i: { position: number }) => i.position), [1, 2, 3])
  assert.equal(ld.itemListElement[1].item, `${SITE}/geraete/apple`)
  assert.equal('item' in ld.itemListElement[2], false)
})

test('organization', () => {
  const ld = organizationJsonLd(SITE)
  assert.equal(ld['@type'], 'Organization')
  assert.equal(ld.url, SITE)
})

test('script content cannot close the script tag', () => {
  const out = jsonLdScript({ name: '</script><script>alert(1)</script>' })
  assert.equal(out.includes('</script>'), false)
  assert.equal(JSON.parse(out).name, '</script><script>alert(1)</script>')
})
