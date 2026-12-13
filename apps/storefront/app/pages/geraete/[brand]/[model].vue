<script setup lang="ts">
import type { Device, PartPage } from '~/composables/useApi'

const { t } = useI18n()
const route = useRoute()
const config = useRuntimeConfig()
const brandSlug = route.params.brand as string
const modelSlug = route.params.model as string

const fetched = await useFetch<Device>(`/api/v1/devices/${brandSlug}/${modelSlug}/`)
await retryIfCancelled(fetched)
const { data: device, error, status } = fetched
if (isCancelled(status)) throw createError(leftPageError())
if (error.value || !device.value) {
  throw createError({ statusCode: pageErrorStatus(error.value, { missing: isMissing(status) }), fatal: true })
}

const path = `/geraete/${brandSlug}/${modelSlug}`
const seo = computed(() => listingSeo(config.public.siteUrl, path, route.query))
const selectedType = computed(() => (route.query.typ ? String(route.query.typ) : undefined))

const { data: parts, error: partsError } = await useFetch<PartPage>('/api/v1/parts/', {
  query: computed(() => ({
    brand: brandSlug,
    device: modelSlug,
    type: selectedType.value,
    page: seo.value.page > 1 ? seo.value.page : undefined,
  })),
})
// A page number past the end has no content: 404 instead of an empty, indexable page.
// Any other failure is temporary and must not look like an empty device.
if (partsError.value) throw createError({ statusCode: pageErrorStatus(partsError.value), fatal: true })
const pages = computed(() => Math.max(1, Math.ceil((parts.value?.count ?? 0) / PAGE_SIZE)))
const deviceName = computed(() => `${device.value!.brand.name} ${device.value!.name}`)

useHead({
  link: () => preconnectLinks((parts.value?.results ?? []).flatMap((p) => (p.image ? [p.image.url] : [])), config.public.siteUrl),
  script: [ldHead(breadcrumbJsonLd([{ label: t('nav.home'), to: '/' }, { label: device.value!.brand.name, to: `/geraete/${device.value!.brand.slug}` }, { label: device.value!.name }], config.public.siteUrl))],
})

usePageSeo({
  title: () => `${t('device.title', { device: deviceName.value })} | Klarfon`,
  description: () => t('device.description', { device: deviceName.value, count: parts.value?.count ?? 0 }),
  canonical: () => seo.value.canonical,
  robots: () => seo.value.robots,
})
</script>

<template>
  <section v-if="device">
    <div class="page-head">
      <AppBreadcrumbs
        :items="[
          { label: t('nav.home'), to: '/' },
          { label: device.brand.name, to: `/geraete/${device.brand.slug}` },
          { label: device.name },
        ]"
      />
      <h1>{{ t('device.title', { device: deviceName }) }}</h1>
      <p class="lead">{{ t('device.lead') }}</p>
    </div>

    <nav v-if="parts && parts.part_types.length > 1" :aria-label="t('device.filterLabel')">
      <ul class="pills filters">
        <li><NuxtLink :to="{ path }" class="pill" :aria-current="!selectedType ? 'true' : undefined">{{ t('device.allTypes') }}</NuxtLink></li>
        <li v-for="type in parts.part_types" :key="type">
          <NuxtLink :to="{ path, query: { typ: type } }" class="pill" :aria-current="selectedType === type ? 'true' : undefined">
            {{ t(`partType.${type}`) }}
          </NuxtLink>
        </li>
      </ul>
    </nav>

    <div class="list-head">
      <h2>{{ t('device.partsHeading') }}</h2>
      <p class="muted">{{ t('device.count', parts?.count ?? 0) }}</p>
    </div>
    <ul v-if="parts && parts.results.length" class="card-grid">
      <!-- The first cards are above the fold on phones: load their images eagerly. -->
      <li v-for="(part, i) in parts.results" :key="part.slug">
        <PartCard :part="part" :eager="i < 2" :priority="i === 0" />
      </li>
    </ul>
    <p v-else class="panel panel-muted">{{ t('device.empty') }}</p>

    <AppPagination :page="seo.page" :pages="pages" :query="route.query" />
  </section>
</template>

<style scoped>
.filters { margin-block-end: var(--space-4); }
.list-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: var(--space-2); margin-block-end: var(--space-3); }
.list-head h2 { margin: 0; font-size: var(--text-lg); }
.list-head p { margin: 0; font-size: var(--text-sm); }
</style>
