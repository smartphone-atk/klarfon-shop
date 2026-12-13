import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

import { buildCatalog, type WixCategory, type WixProduct } from '../server/wix/catalog.ts'
import { toCartState } from '../server/wix/cart.ts'
import { parseDescription } from '../server/wix/description.ts'
import { handleWix, type WixApi } from '../server/wix/handler.ts'
import { amountToCents } from '../server/wix/money.ts'
import { slugify } from '../server/wix/slug.ts'

// --- money ------------------------------------------------------------------------------

test('Wix amounts become integer cents without floating point', () => {
  assert.equal(amountToCents('119.9'), 11990)
  assert.equal(amountToCents('119.90'), 11990)
  assert.equal(amountToCents('0.1'), 10)
  assert.equal(amountToCents('19'), 1900)
  assert.equal(amountToCents('1234.56'), 123456)
  assert.equal(amountToCents('0.29'), 29) // 0.29 * 100 is 28.999… in floating point
})

test('anything that is not a plain amount is refused', () => {
  for (const bad of ['', '1,50', '12.345', '-1', 'abc', '1e3', undefined]) {
    assert.throws(() => amountToCents(bad as string), /amount/, String(bad))
  }
})

// --- slugs ------------------------------------------------------------------------------

test('slugs match the ones our own shop uses', () => {
  assert.equal(slugify('iPhone 13'), 'iphone-13')
  assert.equal(slugify('Apple'), 'apple')
  assert.equal(slugify('Galaxy S22 Ultra'), 'galaxy-s22-ultra')
  assert.equal(slugify('Rückseite / Glas'), 'rueckseite-glas')
  assert.equal(slugify('  Pixel 8 Pro  '), 'pixel-8-pro')
})

// --- description ------------------------------------------------------------------------

const EXPORTED = [
  'Soft-OLED mit Rahmen.',
  'Passend für: Apple iPhone 13',
  '',
  'Technische Daten:',
  'Panel: Soft-OLED',
  'Bildwiederholrate: 60 Hz',
  '',
  'Zustand: Nachbau',
  'Gewährleistung: 24 Monate',
  'Klarfon-Qualitätsbewertung (eigene Einschätzung): 4 von 5',
  '',
  'Hersteller: Demo Hersteller GmbH, Musterstraße 1, 10115 Berlin',
  'Verantwortliche Person in der EU: Demo EU GmbH, Berlin',
  'Sicherheitshinweise: Einbau nur durch Fachleute.',
].join('\n')

test('the lines our export writes are read back into the product fields', () => {
  const d = parseDescription(EXPORTED)
  assert.equal(d.description, 'Soft-OLED mit Rahmen.')
  assert.deepEqual(d.specs, [
    { label: 'Panel', value: 'Soft-OLED' },
    { label: 'Bildwiederholrate', value: '60 Hz' },
  ])
  assert.equal(d.condition, 'aftermarket')
  assert.equal(d.warrantyMonths, 24)
  assert.equal(d.qualityGrade, 4)
  assert.equal(d.manufacturerName, 'Demo Hersteller GmbH')
  assert.equal(d.manufacturerAddress, 'Musterstraße 1, 10115 Berlin')
  assert.equal(d.euContact, 'Demo EU GmbH, Berlin')
  assert.equal(d.safetyInfo, 'Einbau nur durch Fachleute.')
})

// Written by the Django export itself: apps/api/tests/test_wix_export.py checks that the
// export still produces exactly this text, so a label changed on one side fails a test.
const CONTRACT = readFileSync(new URL('./fixtures/wix-description.txt', import.meta.url), 'utf8')

test('the description the Django export writes is read back completely', () => {
  const d = parseDescription(CONTRACT)
  assert.equal(d.description, 'Soft-OLED mit Rahmen.')
  assert.deepEqual(d.specs, [{ label: 'Panel', value: 'Soft-OLED' }])
  assert.equal(d.condition, 'aftermarket')
  assert.equal(d.warrantyMonths, 24)
  assert.equal(d.qualityGrade, 4)
  assert.equal(d.manufacturerName, 'Demo Hersteller GmbH')
  assert.equal(d.manufacturerAddress, 'Musterstraße 1, 10115 Berlin')
  assert.equal(d.euContact, 'Demo EU GmbH, Berlin')
  assert.equal(d.safetyInfo, 'Einbau nur durch Fachleute.')
})

test('HTML from Wix is read the same way', () => {
  const html = '<p>Soft-OLED mit Rahmen.</p><p>Zustand: Original<br>Gewährleistung: 24 Monate</p>'
    + '<p>Klarfon-Qualitätsbewertung (eigene Einschätzung): 5 von 5</p><p>Preis &amp; Leistung</p>'
  const d = parseDescription(html)
  assert.equal(d.condition, 'original')
  assert.equal(d.qualityGrade, 5)
  assert.equal(d.description, 'Soft-OLED mit Rahmen.\nPreis & Leistung')
})

test('a description edited by hand in Wix is kept as it is', () => {
  const d = parseDescription('Nur ein Text.\nOhne Felder.')
  assert.equal(d.description, 'Nur ein Text.\nOhne Felder.')
  assert.equal(d.condition, null)
  assert.equal(d.qualityGrade, null)
  assert.deepEqual(d.specs, [])
})

// --- catalogue --------------------------------------------------------------------------

const CATEGORIES: WixCategory[] = [
  { _id: 'c-ip13', name: 'Apple iPhone 13', visible: true },
  { _id: 'c-ip14', name: 'Apple iPhone 14', visible: true },
  { _id: 'c-s22', name: 'Samsung Galaxy S22', visible: true },
  { _id: 'c-display', name: 'Display', visible: true },
  { _id: 'c-port', name: 'Ladebuchse', visible: true },
  { _id: 'c-sale', name: 'Angebote', visible: true }, // not a device or type: ignored
]

function product(over: Partial<WixProduct> & { _id: string, slug: string }): WixProduct {
  return {
    name: 'Teil',
    visible: true,
    brand: { name: 'Apple' },
    plainDescription: EXPORTED,
    actualPriceRange: { minValue: { amount: '119.9' } },
    inventory: { availabilityStatus: 'IN_STOCK' },
    directCategoriesInfo: { categories: [{ _id: 'c-ip13' }, { _id: 'c-display' }] },
    media: { itemsInfo: { items: [{ url: 'https://static.wixstatic.com/media/a.jpg', altText: 'Vorderseite' }] } },
    ...over,
  }
}

const PRODUCTS: WixProduct[] = [
  product({ _id: 'p1', slug: 'display-iphone-13-oled', name: 'Display iPhone 13 OLED' }),
  product({
    _id: 'p2', slug: 'display-iphone-13-incell', name: 'Display iPhone 13 Incell',
    actualPriceRange: { minValue: { amount: '59' } },
    plainDescription: EXPORTED.replace('4 von 5', '3 von 5').replace('Soft-OLED', 'Incell'),
  }),
  product({
    _id: 'p3', slug: 'ladebuchse-galaxy-s22', name: 'Ladebuchse Galaxy S22', brand: { name: 'Samsung' },
    directCategoriesInfo: { categories: [{ _id: 'c-s22' }, { _id: 'c-port' }] },
    inventory: { availabilityStatus: 'OUT_OF_STOCK' },
    media: { itemsInfo: { items: [] } },
  }),
  product({ _id: 'p4', slug: 'versteckt', visible: false }),
]

const catalog = buildCatalog(PRODUCTS, CATEGORIES)

test('navigation lists brands and devices with parts in stock, as our API does', () => {
  // Samsung's only part is out of stock, so Samsung is not in the navigation.
  assert.deepEqual(catalog.brands(), [
    { slug: 'apple', name: 'Apple', models: [{ slug: 'iphone-13', name: 'iPhone 13', part_count: 2 }] },
  ])
  assert.deepEqual(catalog.device('apple', 'iphone-13'), {
    slug: 'iphone-13', name: 'iPhone 13', brand: { slug: 'apple', name: 'Apple' },
  })
  // A device page exists without parts in stock (it just lists none).
  assert.equal(catalog.device('apple', 'iphone-14')!.name, 'iPhone 14')
  assert.equal(catalog.device('samsung', 'galaxy-s22')!.name, 'Galaxy S22')
  assert.equal(catalog.device('apple', 'gibt-es-nicht'), null)
  assert.equal(catalog.device('nokia', 'iphone-13'), null)
})

test('a device page lists its parts in our list shape, with type filter and paging', () => {
  const page = catalog.parts({ brand: 'apple', device: 'iphone-13' })
  assert.equal(page.count, 2)
  assert.deepEqual(page.part_types, ['display'])
  const first = page.results[0]!
  assert.equal(first.slug, 'display-iphone-13-incell') // by name, as in our API
  assert.equal(first.sale_price_gross_cents, 5900)
  assert.deepEqual(first.offer, { condition: 'aftermarket', quality_grade: 3 })
  assert.equal(first.image!.url, 'https://static.wixstatic.com/media/a.jpg')
  assert.equal(catalog.parts({ brand: 'apple', device: 'iphone-13', type: 'charging_port' }).count, 0)
  assert.equal(catalog.parts({ brand: 'apple', device: 'iphone-13', page: 2 }).results.length, 0)
})

test('the product page gets every field it shows, and quality variants for the same devices', () => {
  const part = catalog.part('display-iphone-13-oled', { ean: '4006381333931' })!
  assert.equal(part.title_de, 'Display iPhone 13 OLED')
  assert.equal(part.part_type, 'display')
  assert.equal(part.sale_price_gross_cents, 11990)
  assert.equal(part.ean, '4006381333931')
  assert.equal(part.description_de, 'Soft-OLED mit Rahmen.')
  assert.equal(part.manufacturer_name, 'Demo Hersteller GmbH')
  assert.deepEqual(part.devices, [{ slug: 'iphone-13', name: 'iPhone 13', brand: { slug: 'apple', name: 'Apple' } }])
  assert.deepEqual(part.offer, { condition: 'aftermarket', quality_grade: 4, warranty_months: 24, in_stock: true })
  assert.deepEqual(part.variants.map((v) => [v.slug, v.current]), [
    ['display-iphone-13-oled', true], ['display-iphone-13-incell', false],
  ])
  assert.equal(part.images[0]!.alt, 'Vorderseite')
})

test('a part out of stock has a page without offer and is in no list; hidden ones do not exist', () => {
  assert.equal(catalog.part('ladebuchse-galaxy-s22', {})!.offer, null)
  assert.equal(catalog.parts({ brand: 'samsung', device: 'galaxy-s22' }).count, 0)
  assert.equal(catalog.search('galaxy').parts.length, 0)
  assert.equal(catalog.part('versteckt', {}), null)
  assert.equal(catalog.part('gibt-es-nicht', {}), null)
})

test('search finds parts and devices by name', () => {
  const r = catalog.search('iphone 13')
  assert.deepEqual(r.devices.map((d) => d.slug), ['iphone-13'])
  assert.deepEqual(r.parts.map((p) => p.slug).sort(), ['display-iphone-13-incell', 'display-iphone-13-oled'])
  assert.equal(catalog.search('x').parts.length, 0) // too short
})

test('sitemap lists the indexable pages', () => {
  const s = catalog.sitemap()
  assert.deepEqual(s.brands, ['apple'])
  assert.deepEqual(s.devices, [{ brand: 'apple', slug: 'iphone-13' }])
  assert.deepEqual(s.parts.map((p) => p.slug).sort(), ['display-iphone-13-incell', 'display-iphone-13-oled'])
})

// --- cart -------------------------------------------------------------------------------

test('a Wix cart becomes our cart shape; shipping is only known at checkout', () => {
  // Wix's estimate has no delivery address yet, so its shipping figure is not shown.
  const state = toCartState({
    lineItems: [
      {
        _id: 'l1', quantity: 2, catalogReference: { catalogItemId: 'p1' },
        productName: { original: 'Display iPhone 13 OLED' }, price: { amount: '119.9' },
        availability: { status: 'AVAILABLE' },
      },
    ],
  }, catalog)
  assert.deepEqual(state, {
    lines: [{
      slug: 'display-iphone-13-oled', title: 'Display iPhone 13 OLED', qty: 2,
      unit_gross_cents: 11990, line_gross_cents: 23980, available: true,
    }],
    items_gross_cents: 23980, shipping_cents: 0, total_cents: 23980, checkout_ready: true,
    shipping_known: false,
  })
})

test('an empty or unavailable cart cannot go to checkout', () => {
  assert.equal(toCartState({ lineItems: [] }, catalog).checkout_ready, false)
  const state = toCartState({
    lineItems: [{
      _id: 'l1', quantity: 1, catalogReference: { catalogItemId: 'p3' }, productName: { original: 'X' },
      price: { amount: '9' }, availability: { status: 'NOT_AVAILABLE' },
    }],
  }, catalog)
  assert.equal(state.lines[0]!.available, false)
  assert.equal(state.checkout_ready, false)
  assert.equal(state.total_cents, 900)
})

// --- routing ----------------------------------------------------------------------------

function fakeApi(): WixApi & { calls: string[] } {
  const calls: string[] = []
  return {
    calls,
    catalog: async () => catalog,
    productVariant: async (slug) => (slug === 'versteckt' ? null : { productId: 'p1', variantId: 'v1', ean: '' }),
    cart: async () => ({ lineItems: [] }),
    addToCart: async (productId, variantId, qty) => { calls.push(`add ${productId} ${variantId} ${qty}`) },
    setQty: async (productId, qty) => { calls.push(`qty ${productId} ${qty}`) },
    removeLine: async (productId) => { calls.push(`remove ${productId}`) },
    checkoutUrl: async (email) => { calls.push(`checkout ${email}`); return 'https://pay.wix.example/x' },
    submitForm: async (formId) => { calls.push(`form ${formId}`) },
  }
}

test('catalogue paths are answered from Wix, everything else is not', async () => {
  const api = fakeApi()
  const brands = await handleWix({ method: 'GET', path: '/api/v1/brands/', query: {} }, api)
  assert.equal(brands!.status, 200)
  assert.equal((brands!.body as unknown[]).length, 1) // Samsung has nothing in stock
  const part = await handleWix({ method: 'GET', path: '/api/v1/parts/display-iphone-13-oled/', query: {} }, api)
  assert.equal((part!.body as { slug: string }).slug, 'display-iphone-13-oled')
  const missing = await handleWix({ method: 'GET', path: '/api/v1/parts/gibt-es-nicht/', query: {} }, api)
  assert.equal(missing!.status, 404)
  const device = await handleWix({ method: 'GET', path: '/api/v1/devices/apple/gibt-es-nicht/', query: {} }, api)
  assert.equal(device!.status, 404)
  for (const path of ['/api/v1/legal/agb/', '/api/v1/widerruf/', '/api/v1/orders/KF-1/']) {
    assert.equal(await handleWix({ method: 'GET', path, query: {} }, api), null, path)
  }
})

test('cart and checkout go to Wix with the right product and variant', async () => {
  const api = fakeApi()
  await handleWix({ method: 'POST', path: '/api/v1/cart/lines/', query: {}, body: { slug: 'display-iphone-13-oled', qty: 2 } }, api)
  await handleWix({ method: 'PATCH', path: '/api/v1/cart/lines/display-iphone-13-oled/', query: {}, body: { qty: 3 } }, api)
  await handleWix({ method: 'DELETE', path: '/api/v1/cart/lines/display-iphone-13-oled/', query: {} }, api)
  const res = await handleWix({ method: 'POST', path: '/api/v1/checkout/', query: {}, body: { email: 'kunde@example.com' } }, api)
  assert.deepEqual(res!.body, { checkout_url: 'https://pay.wix.example/x' })
  assert.deepEqual(api.calls, ['add p1 v1 2', 'qty p1 3', 'remove p1', 'checkout kunde@example.com'])
})

test('bad cart input is refused before reaching Wix', async () => {
  const api = fakeApi()
  for (const body of [{ slug: 'display-iphone-13-oled', qty: 0 }, { slug: 'display-iphone-13-oled', qty: 1.5 }, { qty: 1 }]) {
    const res = await handleWix({ method: 'POST', path: '/api/v1/cart/lines/', query: {}, body }, api)
    assert.equal(res!.status, 400, JSON.stringify(body))
  }
  const hidden = await handleWix({ method: 'POST', path: '/api/v1/cart/lines/', query: {}, body: { slug: 'versteckt', qty: 1 } }, api)
  assert.equal(hidden!.status, 404)
  assert.deepEqual(api.calls, [])
})
