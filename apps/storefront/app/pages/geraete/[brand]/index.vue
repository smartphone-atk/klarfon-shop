<script setup lang="ts">
import type { BrandNav } from '~/composables/useApi'

const { t } = useI18n()
const route = useRoute()
const config = useRuntimeConfig()
const brandSlug = route.params.brand as string

const fetched = await useFetch<BrandNav[]>('/api/v1/brands/', { default: () => [] })
await retryIfCancelled(fetched)
const { data: brands, error, status } = fetched
if (isCancelled(status)) throw createError(leftPageError())
if (error.value) throw createError({ statusCode: pageErrorStatus(error.value), fatal: true })
const brand = computed(() => brands.value.find((b) => b.slug === brandSlug))
// A brand without sellable parts has no page (avoids thin, empty pages).
if (!brand.value) throw createError({ statusCode: pageErrorStatus(null, { missing: isMissing(status) }), fatal: true })

useHead({ script: [ldHead(breadcrumbJsonLd([{ label: t('nav.home'), to: '/' }, { label: brand.value!.name }], config.public.siteUrl))] })

usePageSeo({
  title: () => `${t('brand.title', { brand: brand.value!.name })} | Klarfon`,
  description: () => t('brand.description', { brand: brand.value!.name }),
  canonical: () => canonicalPath(config.public.siteUrl, `/geraete/${brandSlug}`),
})
</script>

<template>
  <section v-if="brand">
    <div class="page-head">
      <AppBreadcrumbs :items="[{ label: t('nav.home'), to: '/' }, { label: brand.name }]" />
      <h1>{{ t('brand.title', { brand: brand.name }) }}</h1>
      <p class="lead">{{ t('brand.lead', { brand: brand.name }) }}</p>
    </div>
    <h2>{{ t('brand.chooseModel') }}</h2>
    <ul class="models">
      <li v-for="model in brand.models" :key="model.slug">
        <NuxtLink :to="`/geraete/${brand.slug}/${model.slug}`" class="model panel">
          <span class="model-name">{{ brand.name }} {{ model.name }}</span>
          <span class="muted">{{ t('brand.parts', model.part_count) }}</span>
          <AppIcon name="arrow" :size="18" class="model-arrow" />
        </NuxtLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
h2 { margin-block-start: 0; font-size: var(--text-lg); }
.models { display: grid; gap: var(--space-3); grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); margin: 0; padding: 0; list-style: none; }
.model {
  display: grid; grid-template-columns: 1fr auto; gap: var(--space-1) var(--space-3); align-items: center;
  padding: var(--space-3) var(--space-4); color: inherit; text-decoration: none;
}
.model:hover { border-color: var(--color-text); }
.model-name { font-weight: 600; }
.model .muted { grid-row: 2; font-size: var(--text-sm); }
.model-arrow { grid-row: 1 / span 2; grid-column: 2; }
</style>
