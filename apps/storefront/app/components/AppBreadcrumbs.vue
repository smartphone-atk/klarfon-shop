<script setup lang="ts">
defineProps<{ items: { label: string, to?: string }[] }>()
const { t } = useI18n()
</script>

<template>
  <nav :aria-label="t('nav.breadcrumb')" class="breadcrumbs">
    <ol>
      <li v-for="(item, i) in items" :key="i">
        <NuxtLink v-if="item.to" :to="item.to">{{ item.label }}</NuxtLink>
        <span v-else aria-current="page">{{ item.label }}</span>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.breadcrumbs ol { display: flex; flex-wrap: wrap; gap: var(--space-1); margin: 0; padding: 0; list-style: none; font-size: var(--text-sm); color: var(--color-muted); }
.breadcrumbs li + li::before { content: "›"; margin-inline-end: var(--space-1); }
</style>
