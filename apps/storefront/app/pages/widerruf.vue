<script setup lang="ts">
const { t } = useI18n()
</script>

<template>
  <LegalPage slug="widerruf">
    <div class="panel panel-muted cta">
      <p>{{ t('withdraw.ctaText') }}</p>
      <NuxtLink to="/widerruf-erklaeren" class="button">{{ t('footer.withdrawalButton') }}</NuxtLink>
    </div>
  </LegalPage>
</template>

<style scoped>
.cta { display: grid; gap: var(--space-3); justify-items: start; }
.cta p { margin: 0; }
</style>
