<script setup lang="ts">
const props = defineProps<{ page: number, pages: number, query: Record<string, unknown> }>()
const { t } = useI18n()
const route = useRoute()

function linkFor(page: number) {
  const query = { ...props.query, seite: page > 1 ? String(page) : undefined }
  return { path: route.path, query }
}
</script>

<template>
  <nav v-if="pages > 1" :aria-label="t('pagination.label')" class="pagination">
    <NuxtLink v-if="page > 1" :to="linkFor(page - 1)" rel="prev" class="button button-secondary">{{ t('pagination.previous') }}</NuxtLink>
    <span class="muted">{{ t('pagination.page', { page, pages }) }}</span>
    <NuxtLink v-if="page < pages" :to="linkFor(page + 1)" rel="next" class="button button-secondary">{{ t('pagination.next') }}</NuxtLink>
  </nav>
</template>

<style scoped>
.pagination { display: flex; flex-wrap: wrap; gap: var(--space-3); align-items: center; justify-content: center; margin-block-start: var(--space-5); }
</style>
