<script setup lang="ts">
// Dark footer from the mockup: four link columns, address line, payment methods.
const { t } = useI18n()
const config = useRuntimeConfig()
const year = new Date().getFullYear()
const payments = computed(() => String(config.public.paymentMethods || '').split(',').map((s) => s.trim()).filter(Boolean))

const columns = computed(() => [
  { title: t('footer.shop'), links: [
    { to: '/', label: t('footer.allParts') },
    { to: '/suche?q=Display', label: t('footer.displays') },
    { to: '/suche?q=Rückseite', label: t('footer.backCovers') },
    { to: '/suche?q=Ladebuchse', label: t('footer.ports') },
  ] },
  { title: t('footer.service'), links: [
    { to: '/reparatur', label: t('nav.repair') },
    { to: '/qualitaetsbewertung', label: t('footer.method') },
    { to: '/versand-und-zahlung', label: t('footer.shipping') },
  ] },
  { title: t('site.name'), links: [
    { to: '/ueber-uns', label: t('nav.about') },
    { to: '/impressum', label: t('footer.contact') },
  ] },
  { title: t('footer.legal'), links: [
    { to: '/impressum', label: t('footer.imprint') },
    { to: '/agb', label: t('footer.terms') },
    { to: '/datenschutz', label: t('footer.privacy') },
    { to: '/widerruf', label: t('footer.withdrawal') },
    { to: '/widerruf-erklaeren', label: t('footer.withdrawalButton'), strong: true },
  ] },
])
</script>

<template>
  <footer class="footer">
    <div class="container grid">
      <div class="about">
        <AppLogo inverse />
        <p>{{ t('footer.tagline') }}</p>
      </div>
      <nav v-for="col in columns" :key="col.title" :aria-label="col.title" class="col">
        <h2>{{ col.title }}</h2>
        <ul>
          <li v-for="link in col.links" :key="link.to + link.label">
            <NuxtLink :to="link.to" :class="{ strong: link.strong }">{{ link.label }}</NuxtLink>
          </li>
        </ul>
      </nav>
    </div>
    <div class="container bottom">
      <p>© {{ year }} {{ t('site.name') }} · {{ t('footer.place') }}</p>
      <ul v-if="payments.length" class="payments" :aria-label="t('footer.payments')">
        <li v-for="p in payments" :key="p">{{ p }}</li>
      </ul>
    </div>
  </footer>
</template>

<style scoped>
.footer { background: var(--color-inverse-bg); color: var(--color-inverse-muted); font-size: var(--text-sm); }
.grid { display: grid; gap: var(--space-5) var(--space-4); padding-block: var(--space-6) var(--space-5); grid-template-columns: repeat(2, minmax(0, 1fr)); }
.about { grid-column: 1 / -1; max-inline-size: 22rem; }
.about p { line-height: 1.6; }
.col h2 { margin: 0 0 var(--space-3); font-size: var(--text-sm); color: var(--color-inverse-text); }
.col ul { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
.col a { color: var(--color-inverse-muted); text-decoration: none; }
.col a:hover { color: var(--color-inverse-text); text-decoration: underline; }
.col a.strong { color: var(--color-inverse-text); font-weight: 600; }
.bottom { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: var(--space-3); padding-block: var(--space-4); border-block-start: 1px solid #262626; }
.bottom p { margin: 0; }
.payments { display: flex; flex-wrap: wrap; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
.payments li { padding-block: 0.35rem; padding-inline: var(--space-3); border-radius: var(--radius-sm); background: #1f1f1f; color: var(--color-inverse-text); font-weight: 600; }
@media (min-width: 64rem) {
  .grid { grid-template-columns: 2fr repeat(4, 1fr); }
  .about { grid-column: auto; }
}
</style>
