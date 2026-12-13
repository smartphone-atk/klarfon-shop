// srcset for product photos (ADR 0015): the API sends 400 and 800 px WebP copies
// next to the original, and the browser picks by layout width and screen density.

export interface ImageVariant { url: string, width: number }
export interface ImageWithVariants { url: string, width: number, variants?: ImageVariant[] }

export function srcset(image: ImageWithVariants): string | undefined {
  if (!image.variants?.length) return undefined
  return [...image.variants, { url: image.url, width: image.width }]
    .sort((a, b) => a.width - b.width)
    .map((v) => `${v.url} ${v.width}w`)
    .join(', ')
}

// Rendered widths, kept in line with the CSS: .gallery max-inline-size 28rem,
// product grid columns of at least 14rem (one column on phones), thumbs 4rem.
export const IMAGE_SIZES = {
  gallery: '(min-width: 30rem) 28rem, 100vw',
  card: '(min-width: 64rem) 18rem, (min-width: 32rem) 50vw, 100vw',
  thumb: '4rem',
} as const
