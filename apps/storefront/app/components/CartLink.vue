<script setup lang="ts">
const { t } = useI18n()
const { count, loaded, refresh } = useCart()
onMounted(() => { if (!loaded.value) refresh().catch(() => {}) })
</script>

<template>
  <!-- Name read out: "Warenkorb" or "Warenkorb 2 Artikel"; the visible number is part of it. -->
  <NuxtLink to="/warenkorb" class="cart-link">
    <AppIcon name="bag" :size="24" />
    <span class="visually-hidden">{{ t('nav.cart') }}</span>
    <span v-if="count > 0" class="badge">{{ count }}<span class="visually-hidden"> {{ t('nav.cartItems') }}</span></span>
  </NuxtLink>
</template>

<style scoped>
.cart-link { position: relative; display: inline-grid; place-items: center; inline-size: 2.75rem; block-size: 2.75rem; color: var(--color-text); border-radius: var(--radius-sm); }
.badge {
  position: absolute; inset-block-start: 0.2rem; inset-inline-end: 0.15rem;
  min-inline-size: 1.15rem; block-size: 1.15rem; padding-inline: 0.25rem;
  border-radius: var(--radius-pill); background: var(--color-accent); color: var(--color-accent-text);
  font-size: 0.7rem; font-weight: 700; line-height: 1.15rem; text-align: center;
}
</style>
