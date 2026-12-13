<script setup lang="ts">
import type { BrandNav } from '~/composables/useApi'

// Repair request in five steps (ADR 0034): device, repair, device data, shipping,
// contact. Sent to the Wix form "Reparaturanfrage"; the customer gets a cost estimate
// by email and decides afterwards. Pre-selection from a product page:
// /reparatur?produkt=<title>&marke=<brand>&modell=<model>&art=<repair key>
const { t } = useI18n()
const route = useRoute()
const config = useRuntimeConfig()

usePageSeo({
  title: () => `${t('repairForm.title')} | Klarfon`,
  description: () => t('repairForm.description'),
  canonical: () => canonicalPath(config.public.siteUrl, '/reparatur'),
})

const { data: brands } = await useFetch<BrandNav[]>('/api/v1/brands/', { default: () => [] })

const REPAIRS = [
  ['display', 'rDisplay'], ['akku', 'rBattery'], ['ladebuchse', 'rPort'], ['rueckseite', 'rBack'],
  ['kamera', 'rCamera'], ['frontkamera', 'rFront'], ['audio', 'rAudio'], ['tasten', 'rButtons'],
  ['wasser', 'rWater'], ['software', 'rSoftware'], ['diagnose', 'rUnknown'],
] as const
const LOCKS = [
  ['none', 'lockNone'], ['swipe', 'lockSwipe'], ['pin4', 'lockPin4'], ['pin6', 'lockPin6'],
  ['password', 'lockPassword'], ['pattern', 'lockPattern'], ['bio', 'lockBio'], ['later', 'lockLater'],
] as const
const NEEDS_CODE = ['pin4', 'pin6', 'password']
const SHIPPING = [
  { value: 'Per Post einsenden', label: 'shipPost', text: 'shipPostText' },
  { value: 'Im Laden abgeben', label: 'shipShop', text: 'shipShopText' },
] as const
const STEPS = ['step1', 'step2', 'step3', 'step4', 'step5'] as const
const OTHER = '__other'

const q = (key: string) => (typeof route.query[key] === 'string' ? (route.query[key] as string).slice(0, 200) : '')
const preBrand = brands.value.find((b) => b.name.toLowerCase() === q('marke').toLowerCase() || b.slug === q('marke'))
const preModel = preBrand?.models.find((m) => m.name.toLowerCase() === q('modell').toLowerCase() || m.slug === q('modell'))

const form = reactive({
  brand: preBrand?.slug ?? '',
  model: preModel?.slug ?? '',
  otherBrand: '',
  otherModel: '',
  repairs: REPAIRS.filter(([key]) => q('art').split(',').includes(key)).map(([key]) => key) as string[],
  description: '',
  product: q('produkt'),
  imei: '',
  lock: '',
  code: '',
  pattern: [] as number[],
  liability: false,
  shipping: SHIPPING[0].value as string,
  name: '',
  phone: '',
  email: '',
  privacy: false,
  website: '', // honeypot
})

const step = ref(preModel ? (form.repairs.length ? 2 : 1) : 0)
const showErrors = ref(false)
const sending = ref(false)
const sendError = ref('')
const done = ref<{ id: string, email: string } | null>(null)
const card = ref<HTMLElement>()

const brand = computed(() => brands.value.find((b) => b.slug === form.brand))
const isOther = computed(() => form.brand === OTHER || form.model === OTHER)
const deviceBrand = computed(() => (form.brand === OTHER ? form.otherBrand.trim() : brand.value?.name ?? ''))
const deviceModel = computed(() => (isOther.value
  ? form.otherModel.trim()
  : brand.value?.models.find((m) => m.slug === form.model)?.name ?? ''))
const repairLabels = computed(() => REPAIRS.filter(([key]) => form.repairs.includes(key)).map(([, label]) => t(`repairForm.${label}`)))
const lockLabel = computed(() => LOCKS.find(([key]) => key === form.lock)?.[1])

function chooseBrand(slug: string) {
  form.brand = slug
  form.model = slug === OTHER ? OTHER : ''
}
function toggleRepair(key: string) {
  form.repairs = form.repairs.includes(key) ? form.repairs.filter((r) => r !== key) : [...form.repairs, key]
}
function tapDot(n: number) {
  if (!form.pattern.includes(n)) form.pattern.push(n)
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const valid = computed(() => [
  !!deviceBrand.value && !!deviceModel.value,
  form.repairs.length > 0,
  !!form.lock && form.liability
    && (!NEEDS_CODE.includes(form.lock) || !!form.code.trim())
    && (form.lock !== 'pattern' || form.pattern.length >= 4),
  !!form.shipping,
  !!form.name.trim() && !!form.phone.trim() && EMAIL.test(form.email.trim()) && form.privacy,
])

function go(to: number) {
  step.value = to
  showErrors.value = false
  nextTick(() => card.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}
function next() {
  if (!valid.value[step.value]) {
    showErrors.value = true
    return
  }
  go(step.value + 1)
}

async function submit() {
  if (!valid.value.every(Boolean)) {
    showErrors.value = true
    return
  }
  sending.value = true
  sendError.value = ''
  const code = form.lock === 'pattern' ? form.pattern.join('-') : NEEDS_CODE.includes(form.lock) ? form.code.trim() : ''
  try {
    const res = await $fetch<{ id: string }>('/api/v1/reparatur/', {
      method: 'POST',
      body: {
        marke: deviceBrand.value,
        modell: deviceModel.value,
        reparatur: repairLabels.value,
        beschreibung: form.description,
        produkt: form.product,
        imei: form.imei,
        sperre: lockLabel.value ? t(`repairForm.${lockLabel.value}`) : '',
        sperrcode: code,
        haftung: form.liability,
        versand: form.shipping,
        name: form.name,
        telefon: form.phone,
        email: form.email.trim(),
        datenschutz: form.privacy,
        website: form.website,
      },
    })
    done.value = { id: res.id, email: form.email.trim() }
    nextTick(() => card.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  } catch (e) {
    const detail = (e as { data?: { detail?: string } }).data?.detail
    sendError.value = detail || t('repairForm.error')
  } finally {
    sending.value = false
  }
}

function again() {
  Object.assign(form, {
    brand: '', model: '', otherBrand: '', otherModel: '', repairs: [], description: '', product: '',
    imei: '', lock: '', code: '', pattern: [], liability: false, shipping: SHIPPING[0].value,
  })
  done.value = null
  go(0)
}
</script>

<template>
  <div class="repair">
    <section class="head">
      <p class="chip">{{ t('repairForm.chip') }}</p>
      <h1>{{ t('repairForm.heading') }}</h1>
      <p class="lead">{{ t('repairForm.lead') }}</p>
    </section>

    <section aria-labelledby="flow-heading">
      <h2 id="flow-heading" class="visually-hidden">{{ t('repairForm.flowHeading') }}</h2>
      <ol class="flow">
        <li v-for="n in 4" :key="n" class="panel panel-muted">
          <span class="flow-n">{{ n }}</span>
          <strong>{{ t(`repairForm.flow${n}Title`) }}</strong>
          <span class="muted">{{ t(`repairForm.flow${n}Text`) }}</span>
        </li>
      </ol>
    </section>

    <div ref="card" class="form-wrap">
      <!-- Done -->
      <section v-if="done" class="panel done" role="status">
        <span class="done-icon"><AppIcon name="check" :size="28" /></span>
        <h2>{{ t('repairForm.doneHeading') }}</h2>
        <p class="muted">{{ t('repairForm.doneNumber') }}</p>
        <p class="done-number">{{ done.id }}</p>
        <p>{{ t('repairForm.doneText', { email: done.email }) }}</p>
        <h3>{{ t('repairForm.doneNext') }}</h3>
        <ol class="done-next">
          <li>{{ t('repairForm.doneNext1') }}</li>
          <li>{{ t('repairForm.doneNext2') }}</li>
          <li>{{ t('repairForm.doneNext3') }}</li>
        </ol>
        <div class="actions">
          <NuxtLink to="/" class="button button-secondary">{{ t('repairForm.doneHome') }}</NuxtLink>
          <button type="button" class="button" @click="again">{{ t('repairForm.doneAgain') }}</button>
        </div>
      </section>

      <form v-else class="panel steps-form" novalidate @submit.prevent="step === STEPS.length - 1 ? submit() : next()">
        <input v-model="form.website" type="text" name="website" tabindex="-1" autocomplete="off" class="hp" aria-hidden="true">

        <ol class="progress" :aria-label="t('repairForm.progress')">
          <li v-for="(s, i) in STEPS" :key="s" :class="{ current: i === step, finished: i < step }" :aria-current="i === step ? 'step' : undefined">
            <button type="button" :disabled="i > step" @click="go(i)">
              <span class="dot"><AppIcon v-if="i < step" name="check" :size="14" /><template v-else>{{ i + 1 }}</template></span>
              <span class="progress-label">{{ t(`repairForm.${s}`) }}</span>
            </button>
          </li>
        </ol>
        <p class="muted step-of">{{ t('repairForm.stepOf', { n: step + 1, total: STEPS.length }) }}</p>

        <div v-if="form.product" class="product">
          <AppIcon name="check" :size="18" />
          <span><small class="muted">{{ t('repairForm.installFor') }}</small> {{ form.product }}</span>
        </div>

        <!-- 1 Device -->
        <fieldset v-if="step === 0">
          <legend>{{ t('repairForm.deviceHeading') }}</legend>
          <p class="label">{{ t('repairForm.brand') }}</p>
          <div class="options" role="radiogroup" :aria-label="t('repairForm.brand')">
            <button
              v-for="b in brands" :key="b.slug" type="button" role="radio" class="option"
              :aria-checked="form.brand === b.slug" @click="chooseBrand(b.slug)"
            >
              {{ b.name }}
            </button>
            <button type="button" role="radio" class="option" :aria-checked="form.brand === OTHER" @click="chooseBrand(OTHER)">
              {{ t('repairForm.otherBrand') }}
            </button>
          </div>
          <label v-if="brand" class="field">
            <span>{{ t('repairForm.model') }} *</span>
            <select v-model="form.model" :aria-invalid="showErrors && !form.model">
              <option value="" disabled>{{ t('repairForm.chooseModel') }}</option>
              <option v-for="m in brand.models" :key="m.slug" :value="m.slug">{{ brand.name }} {{ m.name }}</option>
              <option :value="OTHER">{{ t('repairForm.otherModel') }}</option>
            </select>
          </label>
          <div v-if="isOther" class="two">
            <label v-if="form.brand === OTHER" class="field">
              <span>{{ t('repairForm.brandInput') }} *</span>
              <input v-model="form.otherBrand" maxlength="60" :placeholder="t('repairForm.brandPlaceholder')" :aria-invalid="showErrors && !form.otherBrand.trim()">
            </label>
            <label class="field">
              <span>{{ t('repairForm.modelInput') }} *</span>
              <input v-model="form.otherModel" maxlength="100" :placeholder="t('repairForm.modelPlaceholder')" :aria-invalid="showErrors && !form.otherModel.trim()">
            </label>
          </div>
        </fieldset>

        <!-- 2 Repair -->
        <fieldset v-if="step === 1">
          <legend>{{ t('repairForm.repairHeading') }}</legend>
          <p class="muted">{{ t('repairForm.repairHint') }}</p>
          <div class="tiles">
            <button
              v-for="[key, label] in REPAIRS" :key="key" type="button" role="checkbox" class="tile"
              :aria-checked="form.repairs.includes(key)" @click="toggleRepair(key)"
            >
              <strong>{{ t(`repairForm.${label}`) }}</strong>
              <span class="muted">{{ t(`repairForm.${label}Text`) }}</span>
              <span class="tick"><AppIcon name="check" :size="14" /></span>
            </button>
          </div>
          <label class="field">
            <span>{{ t('repairForm.describe') }}</span>
            <textarea v-model="form.description" rows="3" maxlength="2000" :placeholder="t('repairForm.describePlaceholder')" />
          </label>
        </fieldset>

        <!-- 3 Device data -->
        <fieldset v-if="step === 2">
          <legend>{{ t('repairForm.dataHeading') }}</legend>
          <label class="field">
            <span>{{ t('repairForm.imei') }}</span>
            <input v-model="form.imei" inputmode="numeric" maxlength="40" autocomplete="off">
            <small class="muted">{{ t('repairForm.imeiHint') }}</small>
          </label>
          <p class="label">{{ t('repairForm.lock') }} *</p>
          <p class="muted hint">{{ t('repairForm.lockHint') }}</p>
          <div class="options" role="radiogroup" :aria-label="t('repairForm.lock')">
            <button
              v-for="[key, label] in LOCKS" :key="key" type="button" role="radio" class="option"
              :aria-checked="form.lock === key" @click="form.lock = key"
            >
              {{ t(`repairForm.${label}`) }}
            </button>
          </div>
          <label v-if="NEEDS_CODE.includes(form.lock)" class="field">
            <span>{{ t('repairForm.code') }} *</span>
            <input v-model="form.code" maxlength="64" autocomplete="off" :inputmode="form.lock === 'password' ? 'text' : 'numeric'" :aria-invalid="showErrors && !form.code.trim()">
          </label>
          <div v-if="form.lock === 'pattern'" class="pattern-wrap">
            <p class="muted hint">{{ t('repairForm.pattern') }}</p>
            <div class="pattern" :class="{ invalid: showErrors && form.pattern.length < 4 }">
              <button
                v-for="n in 9" :key="n" type="button" class="dot-btn" :class="{ on: form.pattern.includes(n) }"
                :aria-label="`Punkt ${n}`" @click="tapDot(n)"
              >
                <span v-if="form.pattern.includes(n)">{{ form.pattern.indexOf(n) + 1 }}</span>
              </button>
            </div>
            <button type="button" class="link-button" @click="form.pattern = []">{{ t('repairForm.patternReset') }}</button>
          </div>
          <label class="check" :class="{ invalid: showErrors && !form.liability }">
            <input v-model="form.liability" type="checkbox">
            <span>{{ t('repairForm.liability') }}</span>
          </label>
        </fieldset>

        <!-- 4 Shipping -->
        <fieldset v-if="step === 3">
          <legend>{{ t('repairForm.shippingHeading') }}</legend>
          <div class="ship" role="radiogroup" :aria-label="t('repairForm.shippingHeading')">
            <button
              v-for="s in SHIPPING" :key="s.value" type="button" role="radio" class="tile"
              :aria-checked="form.shipping === s.value" @click="form.shipping = s.value"
            >
              <strong>{{ t(`repairForm.${s.label}`) }}</strong>
              <span class="muted">{{ t(`repairForm.${s.text}`) }}</span>
              <span class="tick"><AppIcon name="check" :size="14" /></span>
            </button>
          </div>
        </fieldset>

        <!-- 5 Contact and summary -->
        <fieldset v-if="step === 4">
          <legend>{{ t('repairForm.contactHeading') }}</legend>
          <div class="two">
            <label class="field">
              <span>{{ t('repairForm.name') }} *</span>
              <input v-model="form.name" autocomplete="name" maxlength="80" :aria-invalid="showErrors && !form.name.trim()">
            </label>
            <label class="field">
              <span>{{ t('repairForm.phone') }} *</span>
              <input v-model="form.phone" type="tel" autocomplete="tel" maxlength="40" :aria-invalid="showErrors && !form.phone.trim()">
            </label>
          </div>
          <label class="field">
            <span>{{ t('repairForm.email') }} *</span>
            <input v-model="form.email" type="email" autocomplete="email" maxlength="120" :aria-invalid="showErrors && !EMAIL.test(form.email.trim())">
            <small class="muted">{{ t('repairForm.emailHint') }}</small>
          </label>

          <dl class="summary panel panel-muted">
            <p class="label">{{ t('repairForm.summary') }}</p>
            <div><dt>{{ t('repairForm.summaryDevice') }}</dt><dd>{{ deviceBrand }} {{ deviceModel }}</dd></div>
            <div><dt>{{ t('repairForm.summaryRepair') }}</dt><dd>{{ repairLabels.join(', ') }}</dd></div>
            <div><dt>{{ t('repairForm.summaryShipping') }}</dt><dd>{{ form.shipping }}</dd></div>
          </dl>

          <label class="check" :class="{ invalid: showErrors && !form.privacy }">
            <input v-model="form.privacy" type="checkbox">
            <i18n-t keypath="repairForm.privacy" tag="span">
              <template #link><NuxtLink to="/datenschutz" target="_blank">{{ t('repairForm.privacyLink') }}</NuxtLink></template>
            </i18n-t>
          </label>
        </fieldset>

        <p v-if="showErrors && !valid[step]" class="note error" role="alert">{{ t('repairForm.required') }}</p>
        <p v-if="sendError" class="note error" role="alert">{{ sendError }}</p>

        <div class="actions">
          <button v-if="step > 0" type="button" class="button button-secondary" @click="go(step - 1)">{{ t('repairForm.back') }}</button>
          <button type="submit" class="button" :disabled="sending">
            {{ step === STEPS.length - 1 ? (sending ? t('repairForm.sending') : t('repairForm.submit')) : t('repairForm.next') }}
          </button>
        </div>
      </form>
    </div>
  </div>
</template>

<style scoped>
.repair { display: grid; gap: var(--space-5); max-inline-size: 52rem; margin-inline: auto; }
.head { display: grid; gap: var(--space-2); justify-items: start; padding-block-start: var(--space-4); }
.head h1 { margin: 0; font-size: clamp(2rem, 1.4rem + 2.5vw, 3rem); letter-spacing: -0.02em; }
.head .chip { margin: 0; }
.muted { color: var(--color-muted); font-size: var(--text-sm); }
.hint { margin: 0; }

.flow { display: grid; gap: var(--space-2); grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 0; padding: 0; list-style: none; }
@media (min-width: 48rem) { .flow { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
.flow li { display: grid; gap: var(--space-1); align-content: start; padding: var(--space-3); }
.flow-n { display: inline-grid; place-items: center; inline-size: 1.75rem; block-size: 1.75rem; border-radius: 50%; background: var(--color-text); color: var(--color-bg); font-weight: 700; font-size: var(--text-sm); }

.form-wrap { scroll-margin-block-start: var(--space-5); }
.steps-form { display: grid; gap: var(--space-4); }
fieldset { display: grid; gap: var(--space-3); margin: 0; padding: 0; border: 0; min-inline-size: 0; }
legend { margin-block-end: var(--space-2); padding: 0; font-size: var(--text-lg); font-weight: 700; }
.label { margin: 0; font-weight: 600; }
.hp { position: absolute; inset-inline-start: -9999px; inline-size: 1px; block-size: 1px; opacity: 0; }

.progress { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: var(--space-1); margin: 0; padding: 0; list-style: none; }
.progress button { display: grid; justify-items: center; gap: var(--space-1); inline-size: 100%; padding: 0; border: 0; background: none; color: var(--color-muted); font: inherit; font-size: var(--text-sm); cursor: pointer; }
.progress button:disabled { cursor: default; }
.progress li { position: relative; }
.progress li + li::before { content: ''; position: absolute; inset-block-start: 1rem; inset-inline: -50% 50%; block-size: 2px; background: var(--color-border); z-index: 0; translate: 0 -50%; margin-inline: 1.25rem; }
.progress li.finished + li::before, .progress li.current::before { background: var(--color-text); }
.dot { position: relative; z-index: 1; display: grid; place-items: center; inline-size: 2rem; block-size: 2rem; border-radius: 50%; border: 2px solid var(--color-border); background: var(--color-bg); font-weight: 700; }
.current .dot, .finished .dot { border-color: var(--color-text); }
.current .dot { background: var(--color-text); color: var(--color-bg); }
.current button, .finished button { color: var(--color-text); }
.current .progress-label { font-weight: 600; }
@media (max-width: 35.99rem) { .progress-label { display: none; } .current .progress-label { display: none; } }
.step-of { margin: 0; text-align: center; }

.product { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius); }
.product small { display: block; }

.options { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.option { min-block-size: 2.75rem; padding-inline: var(--space-3); border: 1px solid var(--color-border); border-radius: 999px; background: var(--color-bg); color: var(--color-text); font: inherit; font-weight: 500; cursor: pointer; }
.option:hover { border-color: var(--color-text); }
.option[aria-checked='true'] { background: var(--color-text); border-color: var(--color-text); color: var(--color-bg); }

.tiles { display: grid; gap: var(--space-2); grid-template-columns: repeat(auto-fill, minmax(9.5rem, 1fr)); }
.ship { display: grid; gap: var(--space-2); }
@media (min-width: 48rem) { .ship { grid-template-columns: 1fr 1fr; } }
.tile { position: relative; display: grid; gap: var(--space-1); align-content: start; padding: var(--space-3); padding-inline-end: var(--space-6); border: 1px solid var(--color-border); border-radius: var(--radius); background: var(--color-bg); color: var(--color-text); font: inherit; text-align: start; cursor: pointer; }
.tile:hover { border-color: var(--color-text); }
.tile[aria-checked='true'] { border: 2px solid var(--color-text); padding: calc(var(--space-3) - 1px); padding-inline-end: calc(var(--space-6) - 1px); }
.tick { position: absolute; inset-block-start: var(--space-3); inset-inline-end: var(--space-3); display: grid; place-items: center; inline-size: 1.25rem; block-size: 1.25rem; border: 1px solid var(--color-border); border-radius: 50%; color: transparent; }
.tile[aria-checked='true'] .tick { background: var(--color-text); border-color: var(--color-text); color: var(--color-bg); }

.two { display: grid; gap: var(--space-3); }
@media (min-width: 40rem) { .two { grid-template-columns: 1fr 1fr; } }
select { inline-size: 100%; }
[aria-invalid='true'] { border-color: var(--color-error); }

.pattern-wrap { display: grid; gap: var(--space-2); justify-items: start; }
.pattern { display: grid; grid-template-columns: repeat(3, 3.25rem); gap: var(--space-3); padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius); }
.pattern.invalid { border-color: var(--color-error); }
.dot-btn { display: grid; place-items: center; inline-size: 3.25rem; block-size: 3.25rem; border: 2px solid var(--color-border); border-radius: 50%; background: var(--color-bg); color: var(--color-bg); font: inherit; font-weight: 700; cursor: pointer; }
.dot-btn.on { background: var(--color-text); border-color: var(--color-text); }
.link-button { padding: 0; border: 0; background: none; color: var(--color-link); font: inherit; font-size: var(--text-sm); text-decoration: underline; cursor: pointer; }

.check { display: flex; gap: var(--space-2); align-items: flex-start; padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius); font-size: var(--text-sm); cursor: pointer; }
.check input { margin-block-start: 0.2rem; inline-size: 1.1rem; block-size: 1.1rem; flex-shrink: 0; }
.check.invalid { border-color: var(--color-error); }

.summary { display: grid; gap: var(--space-2); margin: 0; }
.summary div { display: grid; grid-template-columns: 7rem 1fr; gap: var(--space-2); }
.summary dt { color: var(--color-muted); font-size: var(--text-sm); }
.summary dd { margin: 0; font-weight: 500; }

.note { margin: 0; }
.error { color: var(--color-error); }
.actions { display: flex; flex-wrap: wrap; justify-content: space-between; gap: var(--space-2); }
.actions .button:only-child { margin-inline-start: auto; }

.done { display: grid; gap: var(--space-2); justify-items: center; text-align: center; padding-block: var(--space-5); }
.done h2 { margin: 0; }
.done h3 { margin: var(--space-3) 0 0; font-size: var(--text-base); }
.done p { margin: 0; }
.done-icon { display: grid; place-items: center; inline-size: 3.5rem; block-size: 3.5rem; border-radius: 50%; background: var(--grade-5-soft); color: var(--grade-5); }
.done-number { font-size: var(--text-xl, 1.5rem); font-weight: 700; letter-spacing: 0.08em; font-variant-numeric: tabular-nums; }
.done-next { display: grid; gap: var(--space-1); margin: 0; padding-inline-start: 1.25rem; text-align: start; }
.done .actions { justify-content: center; margin-block-start: var(--space-3); }
</style>
