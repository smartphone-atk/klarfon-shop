<script setup lang="ts">
// Where Wix's checkout sends the customer after paying (ADR 0030). Wix sends the
// order confirmation and invoice by email, so this page stays general.
const { t } = useI18n()
const { refresh } = useCart()
useSeoMeta({ title: () => t('thanks.title'), robots: 'noindex, nofollow' })

// The paid cart is gone in Wix now; show the empty count in the header.
onMounted(() => refresh().catch(() => {}))
</script>

<template>
  <section class="thanks">
    <div class="page-head">
      <h1>{{ t('thanks.heading') }}</h1>
      <p class="lead">{{ t('thanks.text') }}</p>
    </div>
    <div class="panel">
      <p>{{ t('thanks.next') }}</p>
      <p>
        {{ t('thanks.withdraw') }}
        <NuxtLink to="/widerruf">{{ t('footer.withdrawal') }}</NuxtLink>
      </p>
    </div>
    <NuxtLink to="/" class="button">{{ t('thanks.continue') }}</NuxtLink>
  </section>
</template>

<style scoped>
.thanks { display: grid; gap: var(--space-4); justify-items: start; }
.thanks .panel { display: grid; gap: var(--space-2); }
.thanks .panel p { margin: 0; }
</style>
