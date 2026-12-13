<script setup lang="ts">
import type { PartDetail, PartVariant } from '~/composables/useApi'

const { t } = useI18n()
const route = useRoute()
const config = useRuntimeConfig()
const slug = route.params.slug as string

const fetched = await useFetch<PartDetail>(`/api/v1/parts/${slug}/`)
await retryIfCancelled(fetched)
const { data: part, error, status } = fetched
if (isCancelled(status)) throw createError(leftPageError())
if (error.value || !part.value) {
  const statusCode = pageErrorStatus(error.value, { missing: isMissing(status) })
  throw createError({ statusCode, statusMessage: statusCode === 404 ? t('part.notFound') : undefined, fatal: true })
}
// A former slug: send browsers and crawlers to the current URL for good.
if (part.value.slug !== slug) {
  await navigateTo(`/teile/${part.value.slug}`, { redirectCode: 301 })
}

const firstDevice = computed(() => part.value?.devices[0])
// Repair request with this part, device and repair type already chosen (ADR 0034).
const REPAIR_KEYS: Record<string, string> = {
  display: 'display', battery: 'akku', charging_port: 'ladebuchse', back_cover: 'rueckseite',
  camera: 'kamera', speaker: 'audio', microphone: 'audio', buttons: 'tasten',
}
const repairLink = computed(() => ({
  path: '/reparatur',
  query: {
    produkt: part.value?.title_de,
    marke: firstDevice.value?.brand.slug,
    modell: firstDevice.value?.slug,
    art: REPAIR_KEYS[part.value?.part_type ?? ''],
  },
}))
const breadcrumbs = computed(() => {
  const items: { label: string, to?: string }[] = [{ label: t('nav.home'), to: '/' }]
  const d = firstDevice.value
  if (d) {
    items.push({ label: d.brand.name, to: `/geraete/${d.brand.slug}` })
    items.push({ label: d.name, to: `/geraete/${d.brand.slug}/${d.slug}` })
  }
  items.push({ label: part.value!.title_de })
  return items
})

useHead({
  link: preconnectLinks(part.value!.images.map((img) => img.url), config.public.siteUrl),
  script: [
    ldHead(productJsonLd(part.value as never, config.public.siteUrl)),
    ldHead(breadcrumbJsonLd(breadcrumbs.value, config.public.siteUrl)),
  ],
})

usePageSeo({
  title: () => t('part.metaTitle', { title: part.value!.title_de }),
  description: () => t('part.metaDescription', {
    title: part.value!.title_de,
    price: formatCents(part.value!.sale_price_gross_cents),
  }),
  canonical: () => canonicalPath(config.public.siteUrl, `/teile/${part.value!.slug}`),
})

const grade = computed(() => part.value?.offer?.quality_grade ?? 0)
const gradeStyle = (value: number) => value ? { '--grade': `var(--grade-${value})`, '--grade-soft': `var(--grade-${value}-soft)` } : undefined
const variantName = (v: PartVariant) => v.variant_name || t(`condition.${v.condition}`)
const variants = computed(() => (part.value?.variants.length ?? 0) > 1 ? part.value!.variants : [])
const rows = computed(() => compareRows(variants.value))

const tabs = computed(() => [
  { id: 'beschreibung', label: t('part.tabDescription') },
  ...(part.value?.specs.length ? [{ id: 'daten', label: t('part.tabSpecs') }] : []),
  ...(rows.value.length ? [{ id: 'vergleich', label: t('part.tabCompare') }] : []),
  { id: 'versand', label: t('part.tabShipping') },
])

const mainImage = ref(0)

const { add } = useCart()
const MAX_QTY = 20
const qty = ref(1)
const submitting = ref(false)
const added = ref(false)
const addError = ref('')

function step(delta: number) {
  qty.value = Math.min(MAX_QTY, Math.max(1, (qty.value || 1) + delta))
}

async function addToCart() {
  submitting.value = true
  addError.value = ''
  added.value = false
  try {
    await add(part.value!.slug, qty.value)
    added.value = true
  } catch {
    addError.value = t('part.addError')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <article v-if="part" class="product">
    <AppBreadcrumbs :items="breadcrumbs" />

    <div class="top">
      <section v-if="part.images.length" class="gallery" :aria-label="t('part.imagesLabel')">
        <div class="gallery-frame" :class="{ graded: grade }" :style="gradeStyle(grade)">
          <img
            :src="part.images[mainImage]!.url" :srcset="srcset(part.images[mainImage]!)" :sizes="IMAGE_SIZES.gallery"
            :alt="part.images[mainImage]!.alt"
            :width="part.images[mainImage]!.width" :height="part.images[mainImage]!.height"
            fetchpriority="high" class="gallery-main"
          >
          <span v-if="grade" class="grade-badge" aria-hidden="true"><QualityBars :grade="grade" />{{ grade }}/5</span>
        </div>
        <div v-if="part.images.length > 1" class="gallery-thumbs">
          <button
            v-for="(img, i) in part.images" :key="img.url" type="button" :aria-pressed="i === mainImage"
            :style="gradeStyle(grade)" @click="mainImage = i"
          >
            <img :src="img.url" :srcset="srcset(img)" :sizes="IMAGE_SIZES.thumb" :alt="img.alt" width="64" height="64" loading="lazy">
          </button>
        </div>
      </section>

      <div class="info">
        <p class="chip">
          {{ t(`partType.${part.part_type}`) }}<template v-if="firstDevice"> · {{ firstDevice.name }}</template>
        </p>
        <h1>{{ part.title_de }}</h1>
        <p class="facts">
          <span v-if="part.offer" class="stock">{{ t('part.inStock') }}</span>
          <span v-if="part.ean">{{ t('part.ean', { ean: part.ean }) }}</span>
        </p>
        <p class="price">
          {{ formatCents(part.sale_price_gross_cents) }}
          <small>{{ t('part.priceNote') }}</small>
        </p>

        <template v-if="part.offer">
          <div class="score" :style="gradeStyle(grade)">
            <QualityBars :grade="grade" size="lg" />
            <div>
              <p class="score-title">{{ t('part.scoreTitle', { grade, label: t(`grade.${grade}`) }) }}</p>
              <p class="score-label">{{ t('part.scoreLabel') }}</p>
            </div>
            <NuxtLink to="/qualitaetsbewertung" class="score-link">
              {{ t('part.methodLink') }} <AppIcon name="arrow" :size="16" />
            </NuxtLink>
          </div>

          <nav v-if="variants.length" class="variants" aria-labelledby="variants-heading">
            <h2 id="variants-heading" class="small-heading">{{ t('part.chooseQuality') }}</h2>
            <ul>
              <li v-for="v in variants" :key="v.slug">
                <NuxtLink
                  :to="`/teile/${v.slug}`" class="variant" :class="{ current: v.current }" :style="gradeStyle(v.quality_grade)"
                  :aria-current="v.current ? 'page' : undefined"
                >
                  <QualityBars :grade="v.quality_grade" size="md" />
                  <span class="variant-text">
                    <span class="variant-name">{{ variantName(v) }}</span>
                    <span class="variant-meta">{{ t('part.variantMeta', { grade: v.quality_grade, label: t(`grade.${v.quality_grade}`) }) }}</span>
                  </span>
                  <span class="variant-price">{{ formatCents(v.sale_price_gross_cents) }}</span>
                </NuxtLink>
              </li>
            </ul>
          </nav>

          <form class="buy" @submit.prevent="addToCart">
            <div class="stepper">
              <button type="button" class="step" :aria-label="t('part.qtyDecrease')" :disabled="qty <= 1" @click="step(-1)">
                <AppIcon name="minus" :size="16" />
              </button>
              <label for="qty" class="visually-hidden">{{ t('part.quantity') }}</label>
              <input id="qty" v-model.number="qty" type="number" inputmode="numeric" min="1" :max="MAX_QTY" required>
              <button type="button" class="step" :aria-label="t('part.qtyIncrease')" :disabled="qty >= MAX_QTY" @click="step(1)">
                <AppIcon name="plus" :size="16" />
              </button>
            </div>
            <button class="button add" type="submit" :disabled="submitting">{{ t('part.addToCart') }}</button>
            <p v-if="added" class="note" role="status">{{ t('part.added') }} <NuxtLink to="/warenkorb">{{ t('part.toCart') }}</NuxtLink></p>
            <p v-if="addError" class="note error" role="alert">{{ addError }}</p>
          </form>
          <NuxtLink :to="repairLink" class="button button-secondary button-block">{{ t('part.repairLink') }}</NuxtLink>

          <ul class="benefits">
            <li><AppIcon name="check" :size="16" />{{ t('part.benefitShipping') }}</li>
            <li><AppIcon name="check" :size="16" />{{ t('part.benefitWarranty', { months: part.offer.warranty_months }) }}</li>
            <li><AppIcon name="check" :size="16" />{{ t('part.benefitWithdrawal') }}</li>
          </ul>
        </template>
        <p v-else class="unavailable">{{ t('part.unavailable') }}</p>
      </div>
    </div>

    <AppTabs :tabs="tabs" :label="t('part.tabsLabel')" class="details">
      <template #beschreibung>
        <p v-if="part.description_de" class="prose">{{ part.description_de }}</p>
        <template v-if="part.devices.length">
          <h2 class="small-heading">{{ t('part.fitsFor') }}</h2>
          <ul class="fits">
            <li v-for="d in part.devices" :key="`${d.brand.slug}/${d.slug}`">
              <NuxtLink :to="`/geraete/${d.brand.slug}/${d.slug}`">{{ d.brand.name }} {{ d.name }}</NuxtLink>
            </li>
          </ul>
        </template>
      </template>

      <template #daten>
        <dl class="specs">
          <template v-for="s in part.specs" :key="s.label">
            <dt>{{ s.label }}</dt>
            <dd>{{ s.value }}</dd>
          </template>
        </dl>
      </template>

      <template #vergleich>
        <div class="compare" tabindex="0" role="region" :aria-label="t('part.compareCaption')">
          <table>
            <caption class="visually-hidden">{{ t('part.compareCaption') }}</caption>
            <thead>
              <tr>
                <th scope="col">{{ t('part.compareCriterion') }}</th>
                <th v-for="v in variants" :key="v.slug" scope="col" :class="{ current: v.current }" :style="gradeStyle(v.quality_grade)">
                  <NuxtLink v-if="!v.current" :to="`/teile/${v.slug}`">{{ variantName(v) }}</NuxtLink>
                  <template v-else>{{ variantName(v) }}</template>
                  <QualityBars :grade="v.quality_grade" />
                  <span class="visually-hidden">{{ t('part.qualityShort', { grade: v.quality_grade }) }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="row.label">
                <th scope="row">{{ row.label }}</th>
                <td v-for="(value, i) in row.values" :key="i" :class="{ current: variants[i]!.current }" :style="gradeStyle(variants[i]!.quality_grade)">
                  {{ value ?? '–' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="muted note">{{ t('part.compareNote') }}</p>
      </template>

      <template #versand>
        <p v-if="part.offer" class="prose">{{ t('part.shippingText', { months: part.offer.warranty_months }) }}</p>
        <p class="links">
          <NuxtLink to="/versand-und-zahlung">{{ t('part.shippingLink') }}</NuxtLink>
          <NuxtLink to="/widerruf">{{ t('part.withdrawalLink') }}</NuxtLink>
        </p>
      </template>
    </AppTabs>

    <section class="gpsr" aria-labelledby="gpsr-heading">
      <h2 id="gpsr-heading" class="small-heading">{{ t('part.gpsrHeading') }}</h2>
      <p v-if="part.manufacturer_name">
        {{ t('part.manufacturer') }}: {{ part.manufacturer_name }}<br>{{ part.manufacturer_address }}
      </p>
      <p v-if="part.eu_contact">{{ t('part.euContact') }}: {{ part.eu_contact }}</p>
      <p v-if="part.safety_info_de">{{ t('part.safety') }}: {{ part.safety_info_de }}</p>
    </section>

    <section v-if="part.related.length" aria-labelledby="related-heading">
      <h2 id="related-heading">{{ t('part.related') }}</h2>
      <ul class="related">
        <li v-for="p in part.related" :key="p.slug"><PartCard :part="p" /></li>
      </ul>
    </section>
  </article>
</template>

<style scoped>
.product { display: grid; gap: var(--space-4); }
.top { display: grid; gap: var(--space-5); align-items: start; }
/* Grid children may shrink below their content (tab bar, wide table scroll inside). */
.product > *, .top > * { min-inline-size: 0; }
@media (min-width: 64rem) { .top { grid-template-columns: 1fr 1fr; gap: var(--space-6); } }

/* Gallery: large framed picture in the grade colour, thumbnails below. */
.gallery { display: grid; gap: var(--space-3); }
.gallery-frame { position: relative; border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-bg); overflow: hidden; }
.gallery-frame.graded { border: 2px solid var(--grade); box-shadow: 0 0 0 6px var(--grade-soft); }
.gallery-main { display: block; inline-size: 100%; block-size: auto; aspect-ratio: 1; object-fit: contain; }
.grade-badge {
  position: absolute; inset-block-start: var(--space-3); inset-inline-end: var(--space-3);
  display: inline-flex; align-items: center; gap: var(--space-1);
  padding-block: 0.25rem; padding-inline: 0.65rem; border: 1px solid var(--color-border); border-radius: var(--radius-pill);
  background: var(--color-bg); font-size: var(--text-sm); font-weight: 600;
}
.gallery-thumbs { display: grid; grid-template-columns: repeat(4, 1fr); gap: var(--space-3); }
.gallery-thumbs button { padding: var(--space-1); border: 1px solid var(--color-border); border-radius: var(--radius); background: var(--color-bg); cursor: pointer; }
.gallery-thumbs button[aria-pressed="true"] { border: 2px solid var(--grade, var(--color-text)); }
.gallery-thumbs img { display: block; inline-size: 100%; block-size: auto; aspect-ratio: 1; object-fit: contain; }

/* Buying column. */
.info { display: grid; gap: var(--space-3); align-content: start; }
.info .chip { justify-self: start; margin: 0; }
.info h1 { margin: 0; }
.facts { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-3); margin: 0; font-size: var(--text-sm); color: var(--color-muted); }
.stock::before { content: ""; display: inline-block; inline-size: 0.5rem; block-size: 0.5rem; margin-inline-end: var(--space-2); border-radius: 50%; background: var(--color-ok); }
.price { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-1) var(--space-3); margin: 0; font-size: var(--text-xl); font-weight: 600; }
.price small { font-size: var(--text-sm); font-weight: 400; color: var(--color-muted); }

.score {
  display: grid; grid-template-columns: auto 1fr; align-items: center; gap: var(--space-2) var(--space-3);
  padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius);
}
.score p { margin: 0; }
.score-title { font-size: var(--text-lg); font-weight: 600; }
.score-label { font-size: var(--text-sm); color: var(--color-muted); }
.score-link { grid-column: 1 / -1; display: inline-flex; align-items: center; gap: var(--space-1); font-weight: 600; text-decoration: none; }
.score-link:hover { text-decoration: underline; }
@media (min-width: 40rem) { .score { grid-template-columns: auto 1fr auto; } .score-link { grid-column: auto; } }

.small-heading { margin-block: var(--space-2); font-size: var(--text-md); }
.variants ul { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
@media (min-width: 30rem) { .variants ul { grid-template-columns: 1fr 1fr; } }
.variant {
  display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: var(--space-3);
  min-block-size: 4.5rem; padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius);
  color: inherit; text-decoration: none;
}
.variant:hover { border-color: var(--color-muted); }
.variant.current { border: 2px solid var(--grade); box-shadow: 0 0 0 3px var(--grade-soft); }
.variant-text { display: grid; }
.variant-name { font-weight: 600; }
.variant-meta { font-size: var(--text-xs); color: var(--color-muted); }
.variant-price { font-weight: 600; }

.buy { display: grid; grid-template-columns: auto 1fr; gap: var(--space-3); margin-block-start: var(--space-2); }
.stepper { display: flex; align-items: center; border: 1px solid var(--color-border); border-radius: var(--radius); }
.stepper input { inline-size: 3rem; min-block-size: 3rem; padding: 0; border: 0; text-align: center; -moz-appearance: textfield; }
.stepper input::-webkit-inner-spin-button, .stepper input::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
.step { display: grid; place-items: center; inline-size: 2.75rem; block-size: 3rem; border: 0; background: none; color: var(--color-text); cursor: pointer; }
.step:disabled { color: var(--color-border); cursor: default; }
.add { min-block-size: 3.25rem; }
.note { grid-column: 1 / -1; margin: 0; font-size: var(--text-sm); }
.note.error { color: var(--color-error); }
.benefits { display: grid; gap: var(--space-2); margin: var(--space-2) 0 0; padding: 0; list-style: none; font-size: var(--text-sm); }
.benefits li { display: flex; align-items: center; gap: var(--space-2); }
.benefits :deep(svg) { padding: 0.2rem; border-radius: 50%; background: var(--color-surface-strong); box-sizing: content-box; }
.unavailable { padding: var(--space-3); border-radius: var(--radius); background: var(--color-surface); }

/* Tabs content. */
.details { margin-block-start: var(--space-4); }
.prose { max-inline-size: 65ch; margin-block-start: 0; }
.fits { display: flex; flex-wrap: wrap; gap: var(--space-2); padding: 0; list-style: none; }
.fits a { display: inline-block; padding-block: var(--space-1); padding-inline: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius-pill); text-decoration: none; }
.specs { display: grid; grid-template-columns: minmax(8rem, 14rem) 1fr; max-inline-size: 48rem; margin: 0; }
.specs dt, .specs dd { margin: 0; padding-block: var(--space-2); border-block-end: 1px solid var(--color-border); }
.specs dt { font-weight: 600; }
.compare { position: relative; overflow-x: auto; /* also clips the hidden screen-reader texts */ border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.compare table { inline-size: 100%; min-inline-size: 40rem; border-collapse: collapse; font-size: var(--text-sm); }
.compare th, .compare td { padding: var(--space-3); border-block-end: 1px solid var(--color-border); text-align: start; vertical-align: middle; }
.compare tbody tr:last-child > * { border-block-end: 0; }
.compare thead th { font-weight: 600; white-space: nowrap; }
.compare thead th a { color: inherit; }
.compare thead th .bars { margin-inline-start: var(--space-2); }
.compare thead th:first-child, .compare tbody th { color: var(--color-muted); font-weight: 500; }
.compare tbody th { color: var(--color-text); }
.compare td { color: var(--color-muted); }
.compare .current { background: var(--grade-soft); color: var(--color-text); }
.links { display: flex; flex-wrap: wrap; gap: var(--space-4); }

.gpsr { font-size: var(--text-sm); color: var(--color-muted); }
.gpsr h2 { color: var(--color-text); }
.related { display: grid; gap: var(--space-3); grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); margin: 0; padding: 0; list-style: none; }
</style>
