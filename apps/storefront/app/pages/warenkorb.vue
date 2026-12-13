<script setup lang="ts">
const { t } = useI18n()
const { cart, loaded, refresh, setQty, remove } = useCart()
useSeoMeta({ title: () => t('cart.title'), robots: 'noindex, nofollow' })

onMounted(() => refresh().catch(() => {}))

const email = ref('')
const busy = ref(false)
const error = ref('')

async function changeQty(slug: string, event: Event) {
  const qty = Number((event.target as HTMLInputElement).value)
  error.value = ''
  try {
    await setQty(slug, qty)
  } catch {
    error.value = t('cart.updateError')
    await refresh()
  }
}

async function order() {
  busy.value = true
  error.value = ''
  try {
    const res = await $fetch<{ checkout_url: string }>('/api/v1/checkout/', {
      method: 'POST',
      body: { email: email.value },
    })
    window.location.href = res.checkout_url
  } catch {
    error.value = t('cart.orderError')
    busy.value = false
    await refresh()
  }
}
</script>

<template>
  <section class="cart">
    <div class="page-head">
      <h1>{{ t('cart.heading') }}</h1>
    </div>

    <p v-if="!loaded" aria-busy="true">…</p>
    <div v-else-if="cart.lines.length === 0" class="empty panel panel-muted">
      <AppIcon name="bag" :size="32" />
      <p>{{ t('cart.empty') }}</p>
      <NuxtLink to="/" class="button">{{ t('cart.continue') }}</NuxtLink>
    </div>

    <div v-else class="layout">
      <ul class="lines">
        <li v-for="line in cart.lines" :key="line.slug" class="line" :class="{ unavailable: !line.available }">
          <div class="line-main">
            <NuxtLink :to="`/teile/${line.slug}`" class="line-title">{{ line.title }}</NuxtLink>
            <span class="muted">{{ t('cart.unitPrice') }}: {{ formatCents(line.unit_gross_cents) }}</span>
          </div>
          <label class="line-qty">
            <span class="muted">{{ t('cart.quantity') }}</span>
            <input type="number" min="1" max="20" :value="line.qty" @change="changeQty(line.slug, $event)">
          </label>
          <strong class="line-total">{{ formatCents(line.line_gross_cents) }}</strong>
          <button type="button" class="link-button line-remove" @click="remove(line.slug)">{{ t('cart.remove') }}</button>
          <p v-if="!line.available" role="alert" class="alert line-alert">{{ t('cart.unavailable') }}</p>
        </li>
      </ul>

      <aside class="summary panel" :aria-label="t('cart.summary')">
        <dl class="totals">
          <dt>{{ t('cart.items') }}</dt>
          <dd>{{ formatCents(cart.items_gross_cents) }}</dd>
          <dt>{{ t('cart.shipping') }}</dt>
          <dd v-if="cart.shipping_known === false">{{ t('cart.shippingAtCheckout') }}</dd>
          <dd v-else>{{ cart.shipping_cents === 0 ? t('cart.shippingFree') : formatCents(cart.shipping_cents) }}</dd>
          <dt class="grand">{{ cart.shipping_known === false ? t('cart.totalWithoutShipping') : t('cart.total') }}</dt>
          <dd class="grand">{{ formatCents(cart.total_cents) }}</dd>
        </dl>

        <form class="checkout" @submit.prevent="order">
          <label class="field">
            {{ t('cart.email') }}
            <input v-model="email" type="email" required autocomplete="email">
          </label>
          <!-- Legal texts (AGB, Widerruf) and their placement come with the lawyer's review. -->
          <button class="button button-block" type="submit" :disabled="busy || !cart.checkout_ready">{{ t('cart.order') }}</button>
          <p class="hint">{{ t('cart.orderHint') }}</p>
        </form>
      </aside>
    </div>
    <p v-if="error" role="alert" class="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.cart { display: grid; gap: var(--space-3); }
.empty { display: grid; justify-items: center; gap: var(--space-3); padding-block: var(--space-6); text-align: center; }
.empty p { margin: 0; font-size: var(--text-lg); }
.layout { display: grid; gap: var(--space-4); align-items: start; }
@media (min-width: 64rem) { .layout { grid-template-columns: 1fr 22rem; gap: var(--space-5); } }
.lines { display: grid; margin: 0; padding: 0; list-style: none; border-block-start: 1px solid var(--color-border); }
.line {
  display: grid; grid-template-columns: 1fr auto; gap: var(--space-2) var(--space-3); align-items: center;
  padding-block: var(--space-4); border-block-end: 1px solid var(--color-border);
}
@media (min-width: 40rem) { .line { grid-template-columns: 1fr auto 7rem auto; } }
.line.unavailable .line-title { color: var(--color-error); }
.line-main { display: grid; gap: var(--space-1); }
.line-title { font-weight: 600; color: inherit; text-decoration: none; }
.line-title:hover { text-decoration: underline; }
.muted { font-size: var(--text-sm); }
.line-qty { display: flex; align-items: center; gap: var(--space-2); }
.line-qty input { inline-size: 4.5rem; min-block-size: 2.5rem; }
.line-total { text-align: end; }
.line-remove { justify-self: start; font-size: var(--text-sm); }
.line-alert { grid-column: 1 / -1; font-size: var(--text-sm); }
.summary { display: grid; gap: var(--space-4); }
@media (min-width: 64rem) { .summary { position: sticky; inset-block-start: var(--space-4); } }
.totals { display: grid; grid-template-columns: 1fr auto; row-gap: var(--space-2); margin: 0; }
.totals dd { margin: 0; padding-inline-start: var(--space-3); text-align: end; }
.totals .grand { padding-block-start: var(--space-3); border-block-start: 1px solid var(--color-border); font-size: var(--text-lg); font-weight: 600; }
.checkout { display: grid; gap: var(--space-3); }
.hint { margin: 0; color: var(--color-muted); font-size: var(--text-sm); }
</style>
