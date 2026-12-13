export type {
  BrandNav, BrandRef, Condition, Device, PartDetail, PartImage, PartListItem, PartPage, PopularRow, PartVariant,
} from '../../shared/types/api'

export const PAGE_SIZE = 24

/** Set title, description, canonical and robots for the current page. */
export function usePageSeo(opts: {
  title: () => string
  description: () => string
  canonical: () => string
  robots?: () => string
}) {
  useHead({ link: [{ rel: 'canonical', href: opts.canonical }] })
  useSeoMeta({
    title: opts.title,
    description: opts.description,
    ogTitle: opts.title,
    ogDescription: opts.description,
    robots: opts.robots ?? (() => 'index, follow'),
  })
}
