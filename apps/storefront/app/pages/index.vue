<script setup lang="ts">
import type { BrandNav, PopularRow } from '~/composables/useApi'

const { t } = useI18n()
const config = useRuntimeConfig()
const fetched = await useFetch<BrandNav[]>('/api/v1/brands/', { default: () => [] })
await retryIfCancelled(fetched)
const { data: brands, error, status } = fetched
if (isCancelled(status)) throw createError(leftPageError())
// No brands because the API failed is not "no articles": show the error page.
if (error.value) throw createError({ statusCode: pageErrorStatus(error.value), fatal: true })
// Popular rows are a bonus: without them the page still works.
const { data: popular } = await useFetch<PopularRow[]>('/api/v1/popular/', { default: () => [] })

useHead({ script: [ldHead(organizationJsonLd(config.public.siteUrl))] })

usePageSeo({
  title: () => t('site.homeTitle'),
  description: () => t('site.homeDescription'),
  canonical: () => canonicalPath(config.public.siteUrl, '/'),
})

const MODELS_SHOWN = 6
const query = ref('')
function search() {
  const q = query.value.trim()
  if (q.length >= 2) navigateTo({ path: '/suche', query: { q } })
}
const searchLink = (q: string) => ({ path: '/suche', query: { q } })

// Shop WhatsApp number for "which part fits?" questions and price list requests.
const WHATSAPP = 'https://wa.me/4915777770329'

const QUICK = ['iPhone 14 Display', 'Galaxy S23 Akku', 'iPhone 12 Backcover', 'Ladebuchse']

// The four iPhone display types and their Klarfon grade (own assessment, ADR 0033).
const SCREENS = [
  { name: 'ORG-Pulled', grade: 5, q: 'iPhone Pulled Display' },
  { name: 'OEM Soft-OLED', grade: 4, q: 'iPhone Auto Diagnostic' },
  { name: 'D.D Soft-OLED', grade: 4, q: 'iPhone Soft OLED' },
  { name: 'KBS Incell FHD', grade: 3, q: 'iPhone Incell' },
]

const tiles = computed(() => [
  { title: t('home.tileCameras'), text: t('home.tileCamerasText'), q: 'Kamera', img: '/img/home/kameras.webp' },
  { title: t('home.tileBatteries'), text: t('home.tileBatteriesText'), q: 'Akku', img: '/img/home/akkus.webp' },
  { title: t('home.tileBacks'), text: t('home.tileBacksText'), q: 'Backcover', img: '/img/home/rueckseiten.webp' },
  { title: t('home.tilePorts'), text: t('home.tilePortsText'), q: 'Ladebuchse', img: '/img/home/ladebuchse.webp' },
])

const ROWS: Record<string, { title: string, q: string }> = {
  display: { title: 'home.popularDisplay', q: 'iPhone Display' },
  back_cover: { title: 'home.popularBackCover', q: 'Backcover' },
  camera: { title: 'home.popularCamera', q: 'Kamera' },
  charging_port: { title: 'home.popularChargingPort', q: 'Ladebuchse' },
  battery: { title: 'home.popularBattery', q: 'Akku' },
}

const points = computed(() => [
  { title: t('home.pointSellerTitle'), text: t('home.pointSellerText') },
  { title: t('home.pointShippingTitle'), text: t('home.pointShippingText') },
  { title: t('home.pointQualityTitle'), text: t('home.pointQualityText') },
])
</script>

<template>
  <div class="home">
    <section class="hero">
      <div class="hero-text">
        <p class="chip">{{ t('home.chip') }}</p>
        <h1>{{ t('home.heading') }}</h1>
        <p class="lead">{{ t('home.lead') }}</p>
        <form role="search" class="hero-search" action="/suche" :aria-label="t('home.searchLabel')" @submit.prevent="search">
          <label for="home-search" class="visually-hidden">{{ t('search.label') }}</label>
          <AppIcon name="search" :size="20" class="hero-search-icon" />
          <input id="home-search" v-model="query" name="q" type="search" minlength="2" :placeholder="t('home.searchPlaceholder')" autocomplete="off">
          <button type="submit" class="button">{{ t('home.searchButton') }}</button>
        </form>
        <nav class="quick" :aria-label="t('home.quickSearch')">
          <span class="muted">{{ t('home.quickSearch') }}:</span>
          <NuxtLink v-for="q in QUICK" :key="q" :to="searchLink(q)" class="pill">{{ q }}</NuxtLink>
        </nav>
      </div>
      <QualityScale />
    </section>

    <section id="katalog" aria-labelledby="catalog-heading" class="catalog">
      <h2 id="catalog-heading">{{ t('home.catalogHeading') }}</h2>
      <div class="catalog-top">
        <article class="tile tile-screens">
          <div class="tile-body">
            <h3>{{ t('home.screensTitle') }}</h3>
            <p>{{ t('home.screensText') }}</p>
            <ul class="screens">
              <li v-for="s in SCREENS" :key="s.name">
                <NuxtLink :to="searchLink(s.q)" class="screen">
                  <QualityBars :grade="s.grade" size="md" />
                  <span class="screen-name">{{ s.name }}</span>
                  <span class="screen-grade">{{ s.grade }}/5</span>
                </NuxtLink>
              </li>
            </ul>
            <NuxtLink :to="searchLink('iPhone Display')" class="button">{{ t('home.screensCta') }}</NuxtLink>
          </div>
          <img src="/img/home/displays.webp" alt="" width="320" height="320" class="tile-img" loading="lazy">
        </article>
        <article class="tile tile-dark">
          <h3>{{ t('home.priceListTitle') }}</h3>
          <p>{{ t('home.priceListText') }}</p>
          <a :href="`${WHATSAPP}?text=${encodeURIComponent('Hallo, bitte senden Sie mir die aktuelle Preisliste.')}`" class="button button-light" target="_blank" rel="noopener">
            {{ t('home.priceListCta') }}
          </a>
        </article>
      </div>
      <ul class="tiles">
        <li v-for="tile in tiles" :key="tile.q">
          <NuxtLink :to="searchLink(tile.q)" class="tile tile-small">
            <span class="tile-text">
              <strong>{{ tile.title }}</strong>
              <span class="muted">{{ tile.text }}</span>
              <span class="more">{{ t('home.tileCta') }} <AppIcon name="arrow" :size="16" /></span>
            </span>
            <img :src="tile.img" alt="" width="120" height="120" loading="lazy">
          </NuxtLink>
        </li>
      </ul>
    </section>

    <section v-if="popular.length" aria-labelledby="popular-heading" class="popular">
      <h2 id="popular-heading">{{ t('home.popularHeading') }}</h2>
      <div v-for="row in popular" :key="row.type" class="row">
        <div class="row-head">
          <h3>{{ t(ROWS[row.type]?.title ?? `partType.${row.type}`) }}</h3>
          <NuxtLink :to="searchLink(ROWS[row.type]?.q ?? t(`partType.${row.type}`))" class="more">
            {{ t('home.popularAll') }} <AppIcon name="arrow" :size="16" />
          </NuxtLink>
        </div>
        <ul class="cards">
          <li v-for="part in row.items" :key="part.slug"><PartCard :part="part" /></li>
        </ul>
      </div>
    </section>

    <section aria-labelledby="brands-heading">
      <h2 id="brands-heading">{{ t('home.chooseBrand') }}</h2>
      <ul v-if="brands.length" class="brands">
        <li v-for="brand in brands" :key="brand.slug" class="brand panel">
          <div class="brand-head">
            <h3><NuxtLink :to="`/geraete/${brand.slug}`">{{ brand.name }}</NuxtLink></h3>
            <span class="muted">{{ t('home.models', brand.models.length) }}</span>
          </div>
          <ul class="pills">
            <li v-for="model in brand.models.slice(0, MODELS_SHOWN)" :key="model.slug">
              <NuxtLink :to="`/geraete/${brand.slug}/${model.slug}`" class="pill">{{ model.name }}</NuxtLink>
            </li>
          </ul>
          <NuxtLink v-if="brand.models.length > MODELS_SHOWN" :to="`/geraete/${brand.slug}`" class="more">
            {{ t('home.allModels', { brand: brand.name }) }} <AppIcon name="arrow" :size="16" />
          </NuxtLink>
        </li>
      </ul>
      <p v-else>{{ t('home.empty') }}</p>
    </section>

    <section aria-labelledby="points-heading">
      <h2 id="points-heading" class="visually-hidden">{{ t('home.pointsHeading') }}</h2>
      <ul class="points">
        <li v-for="point in points" :key="point.title" class="panel panel-muted">
          <AppIcon name="check" :size="20" class="point-icon" />
          <h3>{{ point.title }}</h3>
          <p>{{ point.text }}</p>
        </li>
      </ul>
    </section>

    <section class="help panel" aria-labelledby="help-heading">
      <div>
        <h2 id="help-heading">{{ t('home.helpTitle') }}</h2>
        <p>{{ t('home.helpText') }}</p>
      </div>
      <a :href="WHATSAPP" class="button" target="_blank" rel="noopener">{{ t('home.helpCta') }}</a>
    </section>
  </div>
</template>

<style scoped>
.home { display: grid; gap: var(--space-6); }
/* Grid children may shrink below their content (search field). */
.home > *, .hero > * { min-inline-size: 0; }
.hero { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-5); align-items: center; padding-block: var(--space-4) 0; }
@media (min-width: 64rem) { .hero { grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: var(--space-6); } }
.hero-text { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-3); }
.hero-text .chip { justify-self: start; margin: 0; }
.hero-text h1 { margin: 0; font-size: clamp(2.25rem, 1.4rem + 3.5vw, 3.5rem); font-weight: 700; letter-spacing: -0.02em; }
.hero-search { position: relative; display: flex; gap: var(--space-2); max-inline-size: 36rem; margin-block-start: var(--space-2); }
.hero-search input { flex: 1; inline-size: 100%; min-inline-size: 0; min-block-size: 3.25rem; padding-inline-start: 3rem; background: var(--color-surface); }
.hero-search-icon { position: absolute; inset-inline-start: 1rem; inset-block-start: 50%; translate: 0 -50%; color: var(--color-muted); }
.hero-search .button { min-block-size: 3.25rem; }
.quick { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); font-size: var(--text-sm); }

h2 { margin-block-start: 0; }
.muted { font-size: var(--text-sm); color: var(--color-muted); }
.more { display: inline-flex; align-items: center; gap: var(--space-1); font-weight: 600; text-decoration: none; }

/* Catalogue tiles */
.catalog { display: grid; gap: var(--space-3); }
.catalog h2 { margin: 0; }
.catalog-top { display: grid; gap: var(--space-3); }
@media (min-width: 64rem) { .catalog-top { grid-template-columns: 2fr 1fr; } }
.tile { display: flex; gap: var(--space-3); padding: var(--space-4); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-bg); color: inherit; text-decoration: none; }
.tile h3 { margin: 0; font-size: var(--text-lg); }
.tile p { margin: 0; color: var(--color-muted); }
.tile-screens { align-items: center; justify-content: space-between; }
.tile-body { display: grid; gap: var(--space-3); justify-items: start; }
.tile-img { display: none; inline-size: 14rem; block-size: auto; object-fit: contain; }
@media (min-width: 48rem) { .tile-img { display: block; } }
.screens { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; inline-size: 100%; }
@media (min-width: 36rem) { .screens { grid-template-columns: 1fr 1fr; } }
.screen { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius); color: inherit; text-decoration: none; }
.screen:hover { border-color: var(--color-text); }
.screen-name { flex: 1; font-weight: 600; }
.screen-grade { font-size: var(--text-sm); font-variant-numeric: tabular-nums; color: var(--color-muted); }
.tile-dark { flex-direction: column; justify-content: space-between; align-items: flex-start; background: var(--color-inverse-bg); color: var(--color-inverse-text); border-color: var(--color-inverse-bg); }
.tile-dark p { color: var(--color-inverse-muted); }
.button-light { background: var(--color-inverse-text); color: var(--color-inverse-bg); border-color: var(--color-inverse-text); }
.tiles { display: grid; gap: var(--space-3); grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 0; padding: 0; list-style: none; }
.tile-small { align-items: center; justify-content: space-between; block-size: 100%; box-sizing: border-box; }
.tile-small:hover { border-color: var(--color-text); }
.tile-text { display: grid; gap: var(--space-1); }
.tile-small img { inline-size: 5.5rem; block-size: 5.5rem; object-fit: contain; flex-shrink: 0; }
@media (min-width: 64rem) { .tiles { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
/* Two tiles side by side on phones: picture above the text. */
@media (max-width: 47.99rem) { .tile-small { flex-direction: column-reverse; align-items: flex-start; padding: var(--space-3); } .tile-small img { inline-size: 4.5rem; block-size: 4.5rem; } }

/* Popular rows */
.popular { display: grid; gap: var(--space-5); }
.popular h2 { margin: 0; }
.row { display: grid; gap: var(--space-3); }
.row-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-2); }
.row-head h3 { margin: 0; font-size: var(--text-lg); }
.cards { display: grid; gap: var(--space-3); grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 0; padding: 0; list-style: none; }
@media (min-width: 64rem) { .cards { grid-template-columns: repeat(4, minmax(0, 1fr)); } }

.brands { display: grid; gap: var(--space-3); grid-template-columns: repeat(auto-fill, minmax(18rem, 1fr)); margin: 0; padding: 0; list-style: none; }
.brand { display: grid; gap: var(--space-3); align-content: start; }
.brand-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-2); }
.brand h3 { margin: 0; font-size: var(--text-lg); }
.brand h3 a { color: inherit; text-decoration: none; }
.brand h3 a:hover { text-decoration: underline; }

.points { display: grid; gap: var(--space-3); margin: 0; padding: 0; list-style: none; }
@media (min-width: 48rem) { .points { grid-template-columns: repeat(3, 1fr); } }
.points li { display: grid; gap: var(--space-2); align-content: start; }
.points h3, .points p { margin: 0; }
.points p { color: var(--color-muted); font-size: var(--text-sm); }
.point-icon { padding: 0.3rem; border-radius: 50%; background: var(--color-bg); box-sizing: content-box; }

.help { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-3); }
.help h2 { margin: 0 0 var(--space-1); font-size: var(--text-lg); }
.help p { margin: 0; color: var(--color-muted); }
</style>
