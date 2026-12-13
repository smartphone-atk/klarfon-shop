<script setup lang="ts">
import type { NuxtError } from '#app'

const props = defineProps<{ error: NuxtError }>()
const { t } = useI18n()
const notFound = computed(() => props.error.statusCode === 404)
useSeoMeta({ title: () => (notFound.value ? t('error.notFound') : t('error.generic')), robots: 'noindex' })
</script>

<template>
  <main class="site-main container error-page">
    <AppLogo />
    <p class="code">{{ error.statusCode }}</p>
    <h1>{{ notFound ? t('error.notFound') : t('error.generic') }}</h1>
    <p class="lead">{{ notFound ? t('error.notFoundText') : t('error.genericText') }}</p>
    <NuxtLink to="/" class="button" @click.prevent="clearError({ redirect: '/' })">{{ t('error.back') }}</NuxtLink>
  </main>
</template>

<style scoped>
.error-page { display: grid; justify-items: start; gap: var(--space-3); padding-block: var(--space-6); }
.code { margin: var(--space-4) 0 0; font-size: clamp(3rem, 2rem + 5vw, 5rem); font-weight: 700; line-height: 1; color: var(--color-muted); }
h1 { margin: 0; }
.lead { margin-block-end: var(--space-2); }
</style>
