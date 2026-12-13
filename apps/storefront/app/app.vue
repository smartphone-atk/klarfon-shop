<script setup lang="ts">
const { t } = useI18n()
</script>

<template>
  <div class="site">
    <NuxtRouteAnnouncer />
    <a href="#inhalt" class="skip-link">{{ t('nav.skipToContent') }}</a>
    <AppHeader />
    <main id="inhalt" class="site-main container" tabindex="-1">
      <NuxtPage />
    </main>
    <AppFooter />
  </div>
</template>
