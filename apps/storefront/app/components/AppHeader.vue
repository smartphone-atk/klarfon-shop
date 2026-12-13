<script setup lang="ts">
// Header from the mockup: logo, main navigation, search, cart. On phones the
// navigation and search fold into a menu.
const { t } = useI18n()
const route = useRoute()
const open = ref(false)
const query = ref('')

const links = computed(() => [
  { to: '/#katalog', label: t('nav.parts') },
  { to: '/reparatur', label: t('nav.repair') },
  { to: '/qualitaetsbewertung', label: t('nav.quality') },
  { to: '/ueber-uns', label: t('nav.about') },
])

watch(() => route.fullPath, () => { open.value = false })
watch(() => route.query.q, (q) => { query.value = typeof q === 'string' ? q : '' }, { immediate: true })

function submit() {
  const q = query.value.trim()
  if (q.length >= 2) navigateTo({ path: '/suche', query: { q } })
}
</script>

<template>
  <header class="header">
    <div class="container bar">
      <NuxtLink to="/" class="home" :aria-label="t('nav.homeLabel')"><AppLogo /></NuxtLink>

      <nav :aria-label="t('nav.main')" class="nav" :class="{ open }">
        <NuxtLink v-for="link in links" :key="link.to" :to="link.to">{{ link.label }}</NuxtLink>
      </nav>

      <form role="search" class="search" :class="{ open }" action="/suche" :aria-label="t('search.label')" @submit.prevent="submit">
        <label for="site-search" class="visually-hidden">{{ t('search.label') }}</label>
        <AppIcon name="search" :size="18" class="search-icon" />
        <input id="site-search" v-model="query" name="q" type="search" minlength="2" :placeholder="t('search.placeholder')" autocomplete="off">
      </form>

      <div class="actions">
        <ClientOnly>
          <CartLink />
          <template #fallback>
            <NuxtLink to="/warenkorb" class="cart-fallback"><AppIcon name="bag" :size="24" /><span class="visually-hidden">{{ t('nav.cart') }}</span></NuxtLink>
          </template>
        </ClientOnly>
        <button type="button" class="menu-button" :aria-expanded="open" aria-controls="site-menu" @click="open = !open">
          <AppIcon :name="open ? 'close' : 'menu'" :size="24" />
          <span class="visually-hidden">{{ open ? t('nav.menuClose') : t('nav.menuOpen') }}</span>
        </button>
      </div>
    </div>
    <div v-if="open" id="site-menu" class="container mobile-panel">
      <form role="search" class="search-mobile" action="/suche" :aria-label="t('search.label')" @submit.prevent="submit">
        <label for="site-search-mobile" class="visually-hidden">{{ t('search.label') }}</label>
        <input id="site-search-mobile" v-model="query" name="q" type="search" minlength="2" :placeholder="t('search.placeholder')">
      </form>
      <nav :aria-label="t('nav.main')">
        <NuxtLink v-for="link in links" :key="link.to" :to="link.to">{{ link.label }}</NuxtLink>
      </nav>
    </div>
  </header>
</template>

<style scoped>
.header { border-block-end: 1px solid var(--color-border); background: var(--color-bg); }
.bar { display: flex; align-items: center; gap: var(--space-4); min-block-size: var(--header-height); }
.home { display: inline-flex; text-decoration: none; }
.nav { display: none; gap: var(--space-5); margin-inline-start: var(--space-5); }
.nav a, .mobile-panel a { color: var(--color-text); text-decoration: none; font-weight: 500; }
.nav a:hover, .nav a.router-link-active { text-decoration: underline; text-underline-offset: 0.4em; }
.search { display: none; position: relative; margin-inline-start: auto; inline-size: 20rem; }
.search input { inline-size: 100%; padding-inline-start: 2.75rem; background: var(--color-surface); border-color: var(--color-border); }
.search-icon { position: absolute; inset-inline-start: 1rem; inset-block-start: 50%; translate: 0 -50%; color: var(--color-muted); }
.actions { display: flex; align-items: center; gap: var(--space-2); margin-inline-start: auto; }
.cart-fallback { display: inline-grid; place-items: center; inline-size: 2.75rem; block-size: 2.75rem; color: var(--color-text); }
.menu-button { display: inline-grid; place-items: center; inline-size: 2.75rem; block-size: 2.75rem; border: 0; background: none; color: var(--color-text); cursor: pointer; border-radius: var(--radius-sm); }
.mobile-panel { display: grid; gap: var(--space-3); padding-block: var(--space-3) var(--space-4); }
.mobile-panel nav { display: grid; gap: var(--space-3); }
.search-mobile input { inline-size: 100%; background: var(--color-surface); }

@media (min-width: 64rem) {
  .nav { display: flex; }
  .search { display: block; }
  .actions { margin-inline-start: 0; }
  .menu-button, .mobile-panel { display: none; }
}
</style>
