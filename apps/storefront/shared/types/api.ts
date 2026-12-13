// Response shapes of our shop API (/api/v1/...), used by the pages and by the Wix
// adapter in server/wix/ (ADR 0030). No app or server code here: both sides import it.
export interface Spec { label: string, value: string }

export interface BrandRef { slug: string, name: string }
export interface Device { slug: string, name: string, brand: BrandRef }
export interface BrandNav extends BrandRef {
  models: { slug: string, name: string, part_count: number }[]
}
export type Condition = 'original' | 'refurbished' | 'aftermarket'

export interface PartListItem {
  slug: string
  title_de: string
  part_type: string
  sale_price_gross_cents: number
  offer: { condition: Condition, quality_grade: number } | null
  image: PartImage | null
}

// One row of popular parts on the home page (Wix adapter: /api/v1/popular/).
export interface PopularRow { type: string, items: PartListItem[] }

export interface PartPage {
  count: number
  next: string | null
  previous: string | null
  results: PartListItem[]
  part_types: string[]
}

export interface PartVariant {
  slug: string
  variant_name: string
  sale_price_gross_cents: number
  condition: Condition
  quality_grade: number
  specs: Spec[]
  current: boolean
}

export interface PartDetail {
  slug: string
  ean: string
  images: PartImage[]
  part_type: string
  title_de: string
  variant_name: string
  description_de: string
  manufacturer_name: string
  manufacturer_address: string
  eu_contact: string
  safety_info_de: string
  sale_price_gross_cents: number
  devices: Device[]
  offer: { condition: Condition, quality_grade: number, warranty_months: number, in_stock: boolean } | null
  specs: Spec[]
  // Quality variants for the same devices, best first; includes this part.
  variants: PartVariant[]
  related: PartListItem[]
}

export interface PartImage {
  url: string
  alt: string
  width: number
  height: number
  // WebP copies (400 and 800 px) for srcset; may be missing for older images.
  variants?: { url: string, width: number, height: number }[]
}
