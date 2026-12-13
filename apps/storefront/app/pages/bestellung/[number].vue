<script setup lang="ts">
interface GuestOrder {
  number: string
  status: 'pending_payment' | 'paid' | 'completed' | 'cancelled'
  lines: { title: string, qty: number, unit_gross_cents: number, line_gross_cents: number }[]
  items_gross_cents: number
  shipping_cents: number
  total_cents: number
  shipments: { status: string, carrier: string, tracking_number: string }[]
  invoice_number: string | null
  refunded_cents: number
}

const { t } = useI18n()
const route = useRoute()
const number = route.params.number as string
const code = String(route.query.code ?? '')

// The code in the URL is a key: never index this page or leak it in a Referer header.
useHead({ meta: [{ name: 'referrer', content: 'no-referrer' }] })
useSeoMeta({ title: () => t('order.title'), robots: 'noindex, nofollow' })

const order = ref<GuestOrder | null>(null)
const statusIcon = { pending_payment: 'bag', paid: 'check', completed: 'check', cancelled: 'close' } as const
const notFound = ref(false)
const loadFailed = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

async function load(attempt = 0) {
  try {
    order.value = await $fetch<GuestOrder>(`/api/v1/orders/${encodeURIComponent(number)}/`, { query: { code } })
    loadFailed.value = false
    // Right after Stripe the webhook may still be on its way: check again for a while.
    if (order.value.status === 'pending_payment' && attempt < 10) {
      timer = setTimeout(() => load(attempt + 1), 3000)
    }
  } catch (e) {
    if (pageErrorStatus(e as { statusCode?: number }) === 404) {
      notFound.value = true
    } else if (attempt < 10) {
      // A dropped connection is not a missing order: keep what is shown and try again.
      loadFailed.value = !order.value
      timer = setTimeout(() => load(attempt + 1), 3000)
    } else {
      loadFailed.value = true
    }
  }
}

onMounted(() => load())
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <section class="order">
    <template v-if="!order">
      <h1>{{ t('order.pageHeading') }}</h1>
      <p v-if="notFound" role="alert" class="panel panel-muted">{{ t('order.notFound') }}</p>
      <p v-else-if="loadFailed" role="alert" class="panel panel-muted">{{ t('order.loadFailed') }}</p>
      <p v-else aria-busy="true">{{ t('order.loading') }}</p>
    </template>
    <template v-else>
      <div class="page-head">
        <h1>{{ t('order.heading', { number: order.number }) }}</h1>
      </div>
      <div class="status panel" :class="`status-${order.status}`">
        <AppIcon :name="statusIcon[order.status]" :size="20" class="status-icon" />
        <div>
          <p role="status" class="status-text">{{ t(`order.status.${order.status}`) }}</p>
          <p v-if="order.status === 'pending_payment'" class="muted">{{ t('order.thanks') }}</p>
        </div>
      </div>

      <div class="layout">
        <div class="panel">
          <h2>{{ t('order.items') }}</h2>
          <ul class="lines">
            <li v-for="(line, i) in order.lines" :key="i">
              <span>{{ line.qty }} × {{ line.title }}</span>
              <span class="amount">{{ formatCents(line.line_gross_cents) }}</span>
            </li>
          </ul>
          <dl class="totals">
            <dt>{{ t('cart.items') }}</dt>
            <dd>{{ formatCents(order.items_gross_cents) }}</dd>
            <dt>{{ t('cart.shipping') }}</dt>
            <dd>{{ order.shipping_cents === 0 ? t('cart.shippingFree') : formatCents(order.shipping_cents) }}</dd>
            <dt class="grand">{{ t('cart.total') }}</dt>
            <dd class="grand">{{ formatCents(order.total_cents) }}</dd>
            <template v-if="order.refunded_cents">
              <dt>{{ t('order.refunded') }}</dt>
              <dd>−{{ formatCents(order.refunded_cents) }}</dd>
            </template>
          </dl>
          <a
            v-if="order.invoice_number" class="button button-secondary"
            :href="`/api/v1/orders/${encodeURIComponent(order.number)}/rechnung/?code=${encodeURIComponent(code)}`" download
          >
            {{ t('order.invoice', { number: order.invoice_number }) }}
          </a>
        </div>

        <div v-if="order.shipments.length" class="panel">
          <h2>{{ t('order.shipments') }}</h2>
          <ol class="shipments">
            <li v-for="(s, i) in order.shipments" :key="i">
              <span class="shipment-name">{{ t('order.shipment', { n: i + 1 }) }}</span>
              <span class="chip">{{ t(`order.shipmentStatus.${s.status}`) }}</span>
              <span v-if="s.tracking_number" class="muted tracking">{{ t('order.tracking', { carrier: s.carrier, number: s.tracking_number }) }}</span>
            </li>
          </ol>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.order { display: grid; gap: var(--space-4); }
.order > h1 { margin: 0; }
.page-head { margin: 0; }
.status { display: flex; gap: var(--space-3); align-items: flex-start; }
.status p { margin: 0; }
.status-text { font-size: var(--text-lg); font-weight: 600; }
.status-icon { flex: none; padding: 0.35rem; border-radius: 50%; background: var(--color-surface-strong); box-sizing: content-box; }
.status-paid, .status-completed { border-color: var(--grade-5); background: var(--grade-5-soft); }
.status-paid .status-icon, .status-completed .status-icon { background: var(--grade-5); color: #fff; }
.status-cancelled { background: var(--color-surface); }
.layout { display: grid; gap: var(--space-4); align-items: start; }
@media (min-width: 64rem) { .layout { grid-template-columns: 3fr 2fr; } }
.layout .panel { display: grid; gap: var(--space-3); }
h2 { margin: 0; font-size: var(--text-lg); }
.lines { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
.lines li { display: flex; justify-content: space-between; gap: var(--space-3); }
.amount { white-space: nowrap; }
.totals { display: grid; grid-template-columns: 1fr auto; gap: var(--space-2) var(--space-3); margin: 0; padding-block-start: var(--space-3); border-block-start: 1px solid var(--color-border); }
.totals dd { margin: 0; text-align: end; }
.totals .grand { font-weight: 600; }
.shipments { display: grid; gap: var(--space-3); margin: 0; padding: 0; list-style: none; }
.shipments li { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.shipment-name { font-weight: 600; }
.tracking { flex-basis: 100%; font-size: var(--text-sm); }
.layout .button { justify-self: start; }
</style>
