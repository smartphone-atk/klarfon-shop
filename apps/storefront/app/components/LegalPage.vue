<script setup lang="ts">
interface Legal { slug: string, title: string, version: number, effective_from: string, html: string }
// showVersion: legal texts show their version; info pages (Reparatur, Über uns) do not.
const props = withDefaults(defineProps<{ slug: string, showVersion?: boolean }>(), { showVersion: true })
const { t } = useI18n()
const config = useRuntimeConfig()

const fetched = await useFetch<Legal>(`/api/v1/legal/${props.slug}/`)
await retryIfCancelled(fetched)
const { data: page, error, status } = fetched
if (isCancelled(status)) throw createError(leftPageError())
if (error.value || !page.value) {
  throw createError({ statusCode: pageErrorStatus(error.value, { missing: isMissing(status) }), fatal: true })
}

usePageSeo({
  title: () => `${page.value!.title} | Klarfon`,
  description: () => t(`legal.descriptions.${props.slug}`),
  canonical: () => canonicalPath(config.public.siteUrl, `/${props.slug}`),
})
const since = computed(() => new Date(page.value!.effective_from).toLocaleDateString('de-DE'))
</script>

<template>
  <article v-if="page" class="legal">
    <div class="page-head">
      <h1>{{ page.title }}</h1>
      <p v-if="showVersion" class="muted">{{ t('legal.version', { version: page.version, date: since }) }}</p>
    </div>
    <slot name="before" />
    <!-- html is rendered server-side from escaped text (content/render.py); no raw admin HTML. -->
    <!-- eslint-disable-next-line vue/no-v-html -->
    <div class="legal-body" v-html="page.html" />
    <slot />
  </article>
</template>

<style scoped>
.legal { display: grid; gap: var(--space-3); max-inline-size: 46rem; }
.page-head { margin: 0; }
.page-head .muted { margin: 0; font-size: var(--text-sm); }
.legal-body { line-height: 1.65; }
.legal-body :deep(h2) { font-size: var(--text-lg); margin-block: var(--space-5) var(--space-2); }
.legal-body :deep(h2:first-child) { margin-block-start: 0; }
.legal-body :deep(h3) { font-size: var(--text-md); margin-block: var(--space-4) var(--space-1); }
.legal-body :deep(p), .legal-body :deep(li) { max-inline-size: 70ch; }
.legal-body :deep(ul), .legal-body :deep(ol) { padding-inline-start: var(--space-4); }
</style>
