<script setup lang="ts">
import type { Device, PartListItem } from '~/composables/useApi'

interface SearchResult { query: string, devices: Device[], parts: PartListItem[] }

const { t } = useI18n()
const route = useRoute()
const q = computed(() => (typeof route.query.q === 'string' ? route.query.q.trim() : ''))
const { data, error } = await useFetch<SearchResult>('/api/v1/search/', {
  query: { q },
  watch: [q],
})

useHead({ title: t('search.title'), meta: [{ name: 'robots', content: 'noindex, follow' }, { name: 'description', content: t('search.description') }] })
</script>

<template>
  <section class="search-page">
    <div class="page-head">
      <h1>{{ q ? t('search.resultsFor', { query: q }) : t('search.heading') }}</h1>
    </div>
    <p v-if="error" role="alert" class="alert">{{ t('search.error') }}</p>
    <p v-else-if="q.length < 2">{{ t('search.tooShort') }}</p>
    <template v-else-if="data">
      <p v-if="!data.devices.length && !data.parts.length" class="panel panel-muted">{{ t('search.none', { query: q }) }}</p>
      <template v-if="data.devices.length">
        <h2>{{ t('search.devices') }}</h2>
        <ul class="pills">
          <li v-for="d in data.devices" :key="`${d.brand.slug}/${d.slug}`">
            <NuxtLink :to="`/geraete/${d.brand.slug}/${d.slug}`" class="pill">{{ d.brand.name }} {{ d.name }}</NuxtLink>
          </li>
        </ul>
      </template>
      <template v-if="data.parts.length">
        <h2>{{ t('search.parts') }}</h2>
        <ul class="card-grid">
          <li v-for="(part, i) in data.parts" :key="part.slug"><PartCard :part="part" :eager="i < 2" /></li>
        </ul>
      </template>
    </template>
  </section>
</template>

<style scoped>
.search-page { display: grid; gap: var(--space-3); }
.page-head { margin: 0; }
h2 { margin-block: var(--space-4) 0; font-size: var(--text-lg); }
</style>
