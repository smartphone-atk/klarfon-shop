<script setup lang="ts">
import type { BrandNav } from '~/composables/useApi'

const { t } = useI18n()
const config = useRuntimeConfig()
const fetched = await useFetch<BrandNav[]>('/api/v1/brands/', { default: () => [] })
await retryIfCancelled(fetched)
const { data: brands, error, status } = fetched
if (isCancelled(status)) throw createError(leftPageError())
// No brands because the API failed is not "no articles": show the error page.
if (error.value) throw createError({ statusCode: pageErrorStatus(error.value), fatal: true })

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
      </div>
      <QualityScale />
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

h2 { margin-block-start: 0; }
.brands { display: grid; gap: var(--space-3); grid-template-columns: repeat(auto-fill, minmax(18rem, 1fr)); margin: 0; padding: 0; list-style: none; }
.brand { display: grid; gap: var(--space-3); align-content: start; }
.brand-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-2); }
.brand h3 { margin: 0; font-size: var(--text-lg); }
.brand h3 a { color: inherit; text-decoration: none; }
.brand h3 a:hover { text-decoration: underline; }
.muted { font-size: var(--text-sm); }
.more { display: inline-flex; align-items: center; gap: var(--space-1); font-weight: 600; text-decoration: none; }

.points { display: grid; gap: var(--space-3); margin: 0; padding: 0; list-style: none; }
@media (min-width: 48rem) { .points { grid-template-columns: repeat(3, 1fr); } }
.points li { display: grid; gap: var(--space-2); align-content: start; }
.points h3, .points p { margin: 0; }
.points p { color: var(--color-muted); font-size: var(--text-sm); }
.point-icon { padding: 0.3rem; border-radius: 50%; background: var(--color-bg); box-sizing: content-box; }
</style>
