/**
 * The shop's catalogue built from Wix Stores products and categories (ADR 0030), in
 * the shapes our pages already use (app/composables/useApi.ts). Mirrors our own API:
 * lists, navigation, search and sitemap show only parts that can be bought; a product
 * page opens for every visible product, without an offer when it is out of stock.
 */
import type {
  BrandNav, Device, PartDetail, PartImage, PartListItem, PartPage, PartVariant, PopularRow,
} from '../../shared/types/api'
import { type Condition, parseDescription, type ParsedDescription } from './description.ts'
import { amountToCents } from './money.ts'
import { slugify } from './slug.ts'

// Only the fields we read; names as in @wix/auto_sdk_stores_products-v-3 (V3Product).
export interface WixProduct {
  _id: string
  slug: string
  name?: string | null
  visible?: boolean | null
  brand?: { name?: string | null } | null
  plainDescription?: string | null
  actualPriceRange?: { minValue?: { amount?: string } }
  inventory?: { availabilityStatus?: string }
  directCategoriesInfo?: { categories?: { _id?: string }[] }
  media?: { main?: WixMedia, itemsInfo?: { items?: WixMedia[] } }
  _updatedDate?: Date | string | null
}
interface WixMedia {
  url?: string
  // The SDK gives a wix:image://v1/<id>/<name>#originWidth=..&originHeight=.. URI,
  // the REST API an object with a full URL.
  image?: string | { url?: string, width?: number, height?: number } | null
  altText?: string | null
}

// @wix/auto_sdk_categories_categories (Category).
export interface WixCategory {
  _id?: string | null
  name?: string | null
  visible?: boolean | null
  parentCategory?: { _id?: string | null } | null
}

// PartType in apps/api/catalog/models.py: label in Wix → key our pages translate.
const PART_TYPES: Record<string, string> = {
  Display: 'display',
  Rückseite: 'back_cover',
  Ladebuchse: 'charging_port',
  Kamera: 'camera',
  Lautsprecher: 'speaker',
  Mikrofon: 'microphone',
  Tasten: 'buttons',
  Gehäuse: 'housing',
  Sonstiges: 'other',
}
// A shop that sorts devices in a tree (ADR 0031): "<DEVICE_ROOT> > Marke > (Serie >) Modell".
// The models are the leaves; the brand is the category right under the root.
const DEVICE_ROOT = 'Ersatzteile nach Gerät'
const BRAND_NAMES: Record<string, string> = { iPhone: 'Apple' }
// Part type from the product name where no type category is set (ADR 0031). Order
// matters: the first match wins; `not` keeps cables and covers out of the wrong type.
const TYPES_BY_NAME: { type: string, re: RegExp, not?: RegExp }[] = [
  { type: 'display', re: /\b(display|lcd|oled|bildschirm)\b/i, not: /displaykabel|lcd flex|display.?flex/i },
  { type: 'battery', re: /\b(akku|batterie|battery)\b/i },
  { type: 'back_cover', re: /backcover|back cover|rückseite|rückglas/i },
  { type: 'camera', re: /kamera|camera/i, not: /backcover/i },
  { type: 'charging_port', re: /ladebuchse|ladestecker|charging|dock/i },
  { type: 'speaker', re: /lautsprecher|hörmuschel|speaker/i },
  { type: 'microphone', re: /mikrofon/i },
]
// Condition from the product name where our labelled lines are missing.
function conditionFromName(name: string): Condition | null {
  if (/nachbau|oem-qualität/i.test(name)) return 'aftermarket'
  if (/original|pulled/i.test(name)) return 'original'
  return null
}
function typeFromName(name: string): string {
  return TYPES_BY_NAME.find((t) => t.re.test(name) && !(t.not && t.not.test(name)))?.type ?? 'other'
}
// "iPhone 13 Display – Soft OLED" → "Soft OLED"; names without a dash give nothing.
function variantFromName(name: string): string {
  return (name.split(/\s[–-]\s/)[1] ?? '').trim()
}

// Klarfon grade of the four display types sp-atk sells (own assessment), read from the
// text after the dash where our labelled grade line is missing. Order matters.
const DISPLAY_GRADES: [RegExp, number][] = [
  [/pulled|original/i, 5], // ORG-Pulled
  [/auto diagnostic/i, 4], // OEM Soft-OLED
  [/soft.?oled/i, 4], // D.D Soft-OLED
  [/incell/i, 3], // KBS Incell FHD
]
function gradeFromName(partType: string, variant: string): number | null {
  if (partType !== 'display') return null
  return DISPLAY_GRADES.find(([re]) => re.test(variant))?.[1] ?? null
}
// Newest model first: the highest model number, then Pro Max/Ultra > Pro/Plus > base.
function modelRank(name: string): number {
  const number = Math.max(0, ...(name.match(/\d+/g) ?? []).map(Number))
  const tier = /pro max|ultra/i.test(name) ? 3 : /pro|plus|\+/i.test(name) ? 2 : /mini|lite|\bfe\b|\be\b/i.test(name) ? 0 : 1
  return number * 10 + tier
}

const CONDITION_LABELS: Record<Condition, string> = {
  original: 'Original', refurbished: 'Refurbished', aftermarket: 'Nachbau',
}
const PAGE_SIZE = 24
const RELATED_LIMIT = 4
const SEARCH_MIN_LENGTH = 2
const SEARCH_DEVICES = 10
const SEARCH_PARTS = 24
// Fallback when Wix gives no image size; square photos are the norm for parts.
const IMAGE_EDGE = 800

interface DeviceEntry extends Device { categoryId: string, key: string }

interface Entry {
  product: WixProduct
  variantName: string
  slug: string
  title: string
  priceCents: number
  partType: string
  devices: DeviceEntry[]
  deviceKey: string
  parsed: ParsedDescription
  sellable: boolean
  images: PartImage[]
}

const POPULAR_TYPES = ['display', 'back_cover', 'camera', 'charging_port', 'battery']
const POPULAR_SIZE = 4

export interface PartsQuery { brand?: string, device?: string, type?: string, page?: number }
export interface Catalog {
  brands(): BrandNav[]
  device(brand: string, model: string): Device | null
  parts(query: PartsQuery): PartPage
  part(slug: string, extra: { ean?: string }): PartDetail | null
  popular(): PopularRow[]
  search(q: string): { query: string, devices: Device[], parts: PartListItem[] }
  sitemap(): { parts: { slug: string, updated_at: string }[], brands: string[], devices: { brand: string, slug: string }[] }
  productId(slug: string): string | null
  slugFor(productId: string): string | null
}

function byName<T extends { name: string }>(a: T, b: T) {
  return a.name.localeCompare(b.name, 'de')
}

const WIX_MEDIA = 'https://static.wixstatic.com/media/'

function mediaImage(m: WixMedia): PartImage | null {
  const alt = m.altText ?? ''
  const image = m.image
  if (typeof image === 'string') {
    const found = /^wix:image:\/\/v1\/([^/#]+)/.exec(image)
    if (!found) return null
    const size = new URLSearchParams(image.split('#')[1] ?? '')
    return {
      url: WIX_MEDIA + found[1], alt,
      width: Number(size.get('originWidth')) || IMAGE_EDGE,
      height: Number(size.get('originHeight')) || IMAGE_EDGE,
    }
  }
  if (image && typeof image.url === 'string' && image.url.startsWith('https://')) {
    return { url: image.url, alt, width: image.width || IMAGE_EDGE, height: image.height || IMAGE_EDGE }
  }
  if (typeof m.url === 'string' && m.url.startsWith('https://')) {
    return { url: m.url, alt, width: IMAGE_EDGE, height: IMAGE_EDGE }
  }
  return null
}

function images(product: WixProduct): PartImage[] {
  const items = product.media?.itemsInfo?.items?.length
    ? product.media.itemsInfo.items
    : product.media?.main ? [product.media.main] : []
  return items.map(mediaImage).filter((i): i is PartImage => i !== null)
}

function price(product: WixProduct): number | null {
  try {
    return amountToCents(product.actualPriceRange?.minValue?.amount)
  } catch {
    return null // no price: the product cannot be shown
  }
}

export function buildCatalog(products: WixProduct[], categories: WixCategory[]): Catalog {
  const brands = new Map<string, string>() // slug → name
  for (const p of products) {
    const name = p.brand?.name?.trim()
    if (p.visible !== false && name) brands.set(slugify(name), name)
  }
  // Longest brand first, so "Apple Watch" is not taken for "Apple".
  const brandNames = [...brands.values()].sort((a, b) => b.length - a.length)

  const devicesById = new Map<string, DeviceEntry>()
  const typesById = new Map<string, string>()

  // Device tree (ADR 0031): when the shop has it, brands and models come only from it
  // and Wix's "brand" field (there: the supplier) is not read.
  const visibleCats = categories.filter((c) => c._id && c.name?.trim() && c.visible !== false)
  const catById = new Map(visibleCats.map((c) => [c._id!, c]))
  const root = visibleCats.find((c) => c.name!.trim() === DEVICE_ROOT)
  if (root) {
    const parentOf = (c: WixCategory) => catById.get(c.parentCategory?._id ?? '')
    const hasChildren = new Set(visibleCats.map((c) => c.parentCategory?._id).filter(Boolean))
    for (const c of visibleCats) {
      if (hasChildren.has(c._id!)) continue // a brand or series, not a model
      let brandCat: WixCategory | undefined
      for (let up = c, p = parentOf(c); p; up = p, p = parentOf(p)) {
        if (p._id === root._id) { brandCat = up === c ? undefined : up; break }
      }
      if (!brandCat) continue
      const brandName = BRAND_NAMES[brandCat.name!.trim()] ?? brandCat.name!.trim()
      const model = c.name!.trim()
      devicesById.set(c._id!, {
        slug: slugify(model), name: model, brand: { slug: slugify(brandName), name: brandName },
        categoryId: c._id!, key: `${slugify(brandName)}/${slugify(model)}`,
      })
    }
    brands.clear()
  }

  for (const c of categories) {
    const id = c._id ?? ''
    const name = c.name?.trim() ?? ''
    if (!id || !name || c.visible === false) continue
    if (PART_TYPES[name]) {
      typesById.set(id, PART_TYPES[name]!)
      continue
    }
    if (root) continue // devices already come from the tree
    const brand = brandNames.find((b) => name.startsWith(`${b} `))
    if (!brand) continue // e.g. "Angebote": not a device
    const model = name.slice(brand.length + 1).trim()
    const entry = {
      slug: slugify(model), name: model, brand: { slug: slugify(brand), name: brand }, categoryId: id,
      key: `${slugify(brand)}/${slugify(model)}`,
    }
    devicesById.set(id, entry)
  }

  const entries: Entry[] = []
  for (const product of products) {
    const cents = price(product)
    if (product.visible === false || !product.slug || cents === null) continue
    const ids = (product.directCategoriesInfo?.categories ?? []).map((c) => c._id ?? '')
    const devices = ids.map((id) => devicesById.get(id)).filter((d): d is DeviceEntry => !!d)
    devices.sort((a, b) => a.brand.name.localeCompare(b.brand.name, 'de') || byName(a, b))
    const title = product.name?.trim() || product.slug
    const partType = ids.map((id) => typesById.get(id)).find(Boolean) ?? typeFromName(title)
    const status = product.inventory?.availabilityStatus
    const parsed = parseDescription(product.plainDescription)
    parsed.condition ??= conditionFromName(title)
    parsed.qualityGrade ??= gradeFromName(partType, variantFromName(title))
    entries.push({
      product,
      variantName: variantFromName(title),
      slug: product.slug,
      title,
      priceCents: cents,
      partType,
      devices,
      deviceKey: devices.map((d) => d.key).sort().join('|'),
      parsed,
      sellable: status === 'IN_STOCK' || status === 'PREORDER',
      images: images(product),
    })
  }
  const bySlug = new Map(entries.map((e) => [e.slug, e]))
  const byId = new Map(entries.map((e) => [e.product._id, e]))
  const sellable = entries.filter((e) => e.sellable).sort((a, b) => a.title.localeCompare(b.title, 'de'))

  const toDevice = (d: DeviceEntry): Device => ({ slug: d.slug, name: d.name, brand: { ...d.brand } })
  const offerOf = (e: Entry) =>
    e.sellable ? { condition: e.parsed.condition ?? 'aftermarket', quality_grade: e.parsed.qualityGrade ?? 0 } : null
  const listItem = (e: Entry): PartListItem => ({
    slug: e.slug,
    title_de: e.title,
    part_type: e.partType,
    sale_price_gross_cents: e.priceCents,
    offer: offerOf(e),
    image: e.images[0] ?? null,
  })
  // Name of a quality variant: the text after the dash in the product name where the
  // shop writes it there (ADR 0031), otherwise the condition as before.
  const variantName = (e: Entry) => e.variantName || CONDITION_LABELS[e.parsed.condition ?? 'aftermarket']

  function brandsNav(): BrandNav[] {
    const nav = new Map<string, BrandNav>()
    const counts = new Map<string, number>()
    for (const e of sellable) {
      for (const d of e.devices) {
        if (!nav.has(d.brand.slug)) nav.set(d.brand.slug, { ...d.brand, models: [] })
        const brand = nav.get(d.brand.slug)!
        if (!brand.models.some((m) => m.slug === d.slug)) brand.models.push({ slug: d.slug, name: d.name, part_count: 0 })
        counts.set(d.key, (counts.get(d.key) ?? 0) + 1)
      }
    }
    return [...nav.values()].sort(byName).map((b) => ({
      ...b,
      models: b.models.sort(byName).map((m) => ({ ...m, part_count: counts.get(`${b.slug}/${m.slug}`) ?? 0 })),
    }))
  }

  function matches(e: Entry, q: PartsQuery): boolean {
    if (q.brand && !e.devices.some((d) => d.brand.slug === q.brand)) return false
    if (q.brand && q.device && !e.devices.some((d) => d.key === `${q.brand}/${q.device}`)) return false
    return true
  }

  return {
    brands: brandsNav,
    device(brand, model) {
      const d = [...devicesById.values()].find((x) => x.key === `${brand}/${model}`)
      return d ? toDevice(d) : null
    },
    parts(q) {
      const scoped = sellable.filter((e) => matches(e, q))
      const typed = q.type ? scoped.filter((e) => e.partType === q.type) : scoped
      const page = Math.max(1, Math.floor(q.page ?? 1))
      const start = (page - 1) * PAGE_SIZE
      return {
        count: typed.length,
        next: start + PAGE_SIZE < typed.length ? `?page=${page + 1}` : null,
        previous: page > 1 ? `?page=${page - 1}` : null,
        results: typed.slice(start, start + PAGE_SIZE).map(listItem),
        part_types: [...new Set(scoped.map((e) => e.partType))].sort(),
      }
    },
    part(slug, extra) {
      const e = bySlug.get(slug)
      if (!e) return null
      // Quality variants as in ADR 0018: same type and exactly the same devices.
      const siblings = e.sellable && e.devices.length
        ? sellable.filter((s) => s.partType === e.partType && s.deviceKey === e.deviceKey)
        : e.sellable ? [e] : []
      const variants: PartVariant[] = siblings
        .map((s) => ({
          slug: s.slug,
          variant_name: variantName(s),
          sale_price_gross_cents: s.priceCents,
          condition: s.parsed.condition ?? 'aftermarket',
          quality_grade: s.parsed.qualityGrade ?? 0,
          specs: s.parsed.specs,
          current: s.slug === e.slug,
        }))
        .sort((a, b) => b.quality_grade - a.quality_grade
          || b.sale_price_gross_cents - a.sale_price_gross_cents || a.slug.localeCompare(b.slug))
      const keys = new Set(e.devices.map((d) => d.key))
      const related = sellable
        .filter((s) => s !== e && !siblings.includes(s) && s.devices.some((d) => keys.has(d.key)))
        .sort((a, b) => a.priceCents - b.priceCents || a.slug.localeCompare(b.slug))
        .slice(0, RELATED_LIMIT)
      return {
        slug: e.slug,
        ean: extra.ean ?? '',
        images: e.images,
        part_type: e.partType,
        title_de: e.title,
        variant_name: variantName(e),
        description_de: e.parsed.description,
        manufacturer_name: e.parsed.manufacturerName,
        manufacturer_address: e.parsed.manufacturerAddress,
        eu_contact: e.parsed.euContact,
        safety_info_de: e.parsed.safetyInfo,
        sale_price_gross_cents: e.priceCents,
        devices: e.devices.map(toDevice),
        offer: e.sellable
          ? {
              condition: e.parsed.condition ?? 'aftermarket',
              quality_grade: e.parsed.qualityGrade ?? 0,
              warranty_months: e.parsed.warrantyMonths ?? 24,
              in_stock: true,
            }
          : null,
        specs: e.parsed.specs,
        variants,
        related: related.map(listItem),
      }
    },
    popular() {
      const rank = (e: Entry) => Math.max(0, ...e.devices.map((d) => modelRank(d.name)))
      return POPULAR_TYPES.map((type) => {
        let pool = sellable.filter((e) => e.partType === type)
        // Displays: the iPhone types side by side, best grade first.
        if (type === 'display') pool = pool.filter((e) => e.devices.some((d) => d.brand.slug === 'apple'))
        pool = [...pool].sort((a, b) => rank(b) - rank(a) || a.title.localeCompare(b.title, 'de'))
        // One part per variant first (newest model of each), then fill with the newest.
        const seen = new Set<string>()
        const picked = pool.filter((e) => {
          const key = variantName(e)
          if (seen.has(key)) return false
          seen.add(key)
          return true
        }).slice(0, POPULAR_SIZE)
        for (const e of pool) if (picked.length < POPULAR_SIZE && !picked.includes(e)) picked.push(e)
        if (type === 'display') picked.sort((a, b) => (b.parsed.qualityGrade ?? 0) - (a.parsed.qualityGrade ?? 0))
        return { type, items: picked.map(listItem) }
      }).filter((row) => row.items.length)
    },
    search(raw) {
      const query = raw.trim().slice(0, 80)
      const words = query.toLowerCase().split(/\s+/).filter(Boolean)
      if (query.length < SEARCH_MIN_LENGTH || !words.length) return { query, devices: [], parts: [] }
      const deviceText = (d: DeviceEntry) => `${d.brand.name} ${d.name}`.toLowerCase()
      const devices = [...devicesById.values()]
        .filter((d) => words.every((w) => deviceText(d).includes(w)))
        .sort((a, b) => a.brand.name.localeCompare(b.brand.name, 'de') || byName(a, b))
        .slice(0, SEARCH_DEVICES)
      const parts = sellable
        .filter((e) => words.every((w) => e.title.toLowerCase().includes(w)
          || e.devices.some((d) => deviceText(d).includes(w))))
        .slice(0, SEARCH_PARTS)
      return { query, devices: devices.map(toDevice), parts: parts.map(listItem) }
    },
    sitemap() {
      const nav = brandsNav()
      return {
        parts: sellable.map((e) => {
          const updated = e.product._updatedDate ? new Date(e.product._updatedDate) : null
          const iso = updated && !Number.isNaN(updated.getTime()) ? updated.toISOString() : new Date(0).toISOString()
          return { slug: e.slug, updated_at: iso }
        }),
        brands: nav.map((b) => b.slug),
        devices: nav.flatMap((b) => b.models.map((m) => ({ brand: b.slug, slug: m.slug }))),
      }
    },
    productId: (slug) => bySlug.get(slug)?.product._id ?? null,
    slugFor: (id) => byId.get(id)?.slug ?? null,
  }
}

export { PAGE_SIZE }
