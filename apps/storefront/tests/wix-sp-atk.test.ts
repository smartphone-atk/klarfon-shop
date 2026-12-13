import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

import { buildCatalog, type WixCategory, type WixProduct } from '../server/wix/catalog.ts'
import { cleanWording } from '../server/wix/description.ts'
import { placeholderResponse } from '../server/wix/placeholder.ts'

// A real sample of the shop the storefront reads now (sp-atk.de on Wix, ADR 0031):
// devices sit in a category tree "Ersatzteile nach Gerät > Marke > (Serie >) Modell",
// the part type is in the product name, and Wix's "brand" field holds the supplier.
const fixture = JSON.parse(readFileSync(new URL('./fixtures/wix-sp-atk.json', import.meta.url), 'utf8')) as {
  categories: WixCategory[]
  products: WixProduct[]
}
const catalog = buildCatalog(fixture.products, fixture.categories)

test('brands and models come from the device tree, not from the supplier in "brand"', () => {
  const slugs = catalog.brands().map((b) => b.slug)
  assert.ok(slugs.includes('apple'))
  assert.ok(!slugs.includes('d-d') && !slugs.includes('horizon') && !slugs.includes('spatk'))
  const apple = catalog.brands().find((b) => b.slug === 'apple')!
  assert.equal(apple.name, 'Apple')
  assert.ok(apple.models.some((m) => m.slug === 'iphone-17-pro-max' && m.name === 'iPhone 17 Pro Max'))
  // Samsung models sit one level deeper (A-, S-Serie …); the series is not a model.
  assert.deepEqual(catalog.device('samsung', 'galaxy-s24-ultra'), {
    slug: 'galaxy-s24-ultra', name: 'Galaxy S24 Ultra', brand: { slug: 'samsung', name: 'Samsung' },
  })
  assert.equal(catalog.device('samsung', 'a-serie'), null)
})

test('only visible parts in stock are listed (in this sample Samsung has none)', () => {
  const hiddenInStock = fixture.products.filter((p) => p.visible === false && p.inventory?.availabilityStatus === 'IN_STOCK')
  assert.ok(hiddenInStock.length > 0)
  for (const p of hiddenInStock) assert.equal(catalog.part(p.slug, {}), null)
  assert.ok(!catalog.brands().some((b) => b.slug === 'samsung'))
})

test('a device page of this shop lists its parts with types from the product names', () => {
  const page = catalog.parts({ brand: 'apple', device: 'iphone-17-pro-max' })
  assert.ok(page.count > 0)
  assert.ok(page.part_types.includes('display'))
  for (const r of page.results) assert.ok(r.title_de.startsWith('iPhone 17 Pro Max'), r.title_de)
  const backs = catalog.parts({ brand: 'apple', device: 'iphone-17-pro-max', type: 'back_cover' })
  for (const r of backs.results) assert.match(r.title_de, /Backcover/)
})

test('batteries get their own type', () => {
  // One visible battery in stock on a Samsung model of the real tree.
  const a17 = fixture.categories.find((c) => c.name === 'Galaxy A17')!
  const battery: WixProduct = {
    _id: 'akku-test', slug: 'samsung-galaxy-a17-akku-standard', name: 'Samsung Galaxy A17 Akku – Standard Kapazität',
    visible: true, actualPriceRange: { minValue: { amount: '21.23' } }, inventory: { availabilityStatus: 'IN_STOCK' },
    directCategoriesInfo: { categories: [{ _id: a17._id! }] },
  }
  const withBattery = buildCatalog([...fixture.products, battery], fixture.categories)
  const page = withBattery.parts({ brand: 'samsung', device: 'galaxy-a17' })
  assert.deepEqual(page.part_types, ['battery'])
  assert.equal(withBattery.part(battery.slug, {})!.variant_name, 'Standard Kapazität')
})

test('quality variants are named by the text after the dash and share type and device', () => {
  const display = fixture.products.find((p) => p.name === 'iPhone 17 Pro Max Display – Soft OLED')!
  const page = catalog.part(display.slug, {})!
  assert.equal(page.variant_name, 'Soft OLED')
  const names = page.variants.map((v) => v.variant_name)
  assert.ok(names.includes('Soft OLED'))
  for (const v of page.variants) assert.ok(!/Backcover|Akku|Kamera/.test(v.variant_name), v.variant_name)
})

test('no product text shown in Klarfon mentions Berlin or uses words our rules forbid', () => {
  for (const p of fixture.products) {
    const part = catalog.part(p.slug, {})
    if (!part) continue
    assert.doesNotMatch(part.description_de, /berlin|neukölln|sonnenallee|geprüft|zertifiziert|testsieger|unabhängig/i, p.name ?? '')
  }
})

test('the wording cleaner drops whole sentences and keeps the rest', () => {
  assert.equal(
    cleanWording('Kräftige Farben. Auf Wunsch übernehmen wir den Einbau in unserem Shop in Berlin-Neukölln. Passgenau.'),
    'Kräftige Farben. Passgenau.',
  )
  assert.equal(cleanWording('Wir versenden aus Berlin mit DHL – innerhalb Deutschlands in 1–2 Tagen.'),
    'Wir versenden mit DHL – innerhalb Deutschlands in 1–2 Tagen.')
  assert.equal(cleanWording('Geprüft und sofort lieferbar.'), '')
  assert.equal(cleanWording('Ohne Treffer bleibt alles.'), 'Ohne Treffer bleibt alles.')
})

// --- running on Wix alone (ADR 0032) -------------------------------------------------------

test('without our API, legal and info pages get a placeholder and the rest is unavailable', () => {
  for (const slug of ['impressum', 'agb', 'widerruf', 'datenschutz', 'versand-und-zahlung', 'reparatur', 'ueber-uns']) {
    const res = placeholderResponse(`/api/v1/legal/${slug}/`)
    assert.equal(res.status, 200, slug)
    const body = res.body as { slug: string, title: string, html: string }
    assert.equal(body.slug, slug)
    assert.ok(body.title)
    assert.doesNotMatch(body.html, /<script/i)
  }
  assert.equal(placeholderResponse('/api/v1/legal/gibt-es-nicht/').status, 404)
  assert.equal(placeholderResponse('/api/v1/widerruf/').status, 503)
  assert.equal(placeholderResponse('/api/v1/orders/KF-1/').status, 503)
})

test('product photos come from the Wix media image field', () => {
  const a17 = fixture.categories.find((c) => c.name === 'Galaxy A17')!
  const base = {
    visible: true, actualPriceRange: { minValue: { amount: '19.90' } }, inventory: { availabilityStatus: 'IN_STOCK' },
    directCategoriesInfo: { categories: [{ _id: a17._id! }] },
  }
  // SDK shape: image is a wix:image URI with the original size in the hash.
  const sdk: WixProduct = {
    ...base, _id: 'bild-sdk', slug: 'samsung-galaxy-a17-akku-bild-sdk', name: 'Samsung Galaxy A17 Akku – Bild SDK',
    media: { itemsInfo: { items: [{
      image: 'wix:image://v1/67bbeb_c8addb~mv2.webp/s-l1600.webp#originWidth=1600&originHeight=1066',
      altText: 'Akku',
    }] } },
  }
  // REST shape: image is an object with a full URL.
  const rest: WixProduct = {
    ...base, _id: 'bild-rest', slug: 'samsung-galaxy-a17-akku-bild-rest', name: 'Samsung Galaxy A17 Akku – Bild REST',
    media: { itemsInfo: { items: [{
      image: { url: 'https://static.wixstatic.com/media/67bbeb_aa~mv2.jpg', width: 1000, height: 1000 },
    }] } },
  }
  const catalog = buildCatalog([...fixture.products, sdk, rest], fixture.categories)
  assert.deepEqual(catalog.part(sdk.slug, {})!.images, [
    { url: 'https://static.wixstatic.com/media/67bbeb_c8addb~mv2.webp', alt: 'Akku', width: 1600, height: 1066 },
  ])
  assert.deepEqual(catalog.part(rest.slug, {})!.images, [
    { url: 'https://static.wixstatic.com/media/67bbeb_aa~mv2.jpg', alt: '', width: 1000, height: 1000 },
  ])
  const card = catalog.parts({ brand: 'samsung', device: 'galaxy-a17' }).results.find((p) => p.slug === sdk.slug)!
  assert.equal(card.image!.url, 'https://static.wixstatic.com/media/67bbeb_c8addb~mv2.webp')
})

test('the four iPhone display types get a quality grade from their name', () => {
  const grades = new Map<string, number>()
  for (const p of fixture.products) {
    if (!/Display/.test(p.name ?? '')) continue
    const part = catalog.part(p.slug, {})
    if (part?.offer) grades.set(part.variant_name, part.offer.quality_grade)
  }
  const gradeOf = (re: RegExp) => [...grades].filter(([name]) => re.test(name)).map(([, g]) => g)
  assert.ok(gradeOf(/Pulled/).every((g) => g === 5))
  assert.ok(gradeOf(/Auto Diagnostic/).every((g) => g === 4))
  assert.ok(gradeOf(/^Soft OLED( ohne Rahmen)?$/).every((g) => g === 4))
  assert.ok(gradeOf(/Incell/).every((g) => g === 3))
  assert.ok(gradeOf(/./).length > 0)
})

test('popular rows: one row per part type, at most four parts, newest models first', () => {
  const rows = catalog.popular()
  assert.deepEqual(rows.map((r) => r.type).filter((t) => t === 'display').length, 1)
  for (const row of rows) {
    assert.ok(row.items.length > 0 && row.items.length <= 4)
    for (const item of row.items) assert.equal(item.part_type, row.type)
  }
  const displays = rows.find((r) => r.type === 'display')!
  // iPhone displays only, one per type, best grade first.
  for (const item of displays.items) assert.match(item.title_de, /^iPhone/)
  const grades = displays.items.map((i) => i.offer!.quality_grade)
  assert.deepEqual(grades, [...grades].sort((a, b) => b - a))
})
