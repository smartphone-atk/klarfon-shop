<script setup lang="ts">
// Online withdrawal function (§356a BGB): step 1 "Vertrag widerrufen" (enter data),
// step 2 "Widerruf bestätigen" (submit), then an immediate confirmation of receipt.
// Wording and flow: lawyer review.
const { t } = useI18n()
useSeoMeta({ title: () => t('withdraw.title'), robots: 'noindex, follow' })

const form = reactive({ name: '', email: '', order_number: '', message: '' })
const step = ref<'form' | 'review' | 'done'>('form')
const busy = ref(false)
const error = ref('')
const reference = ref('')

async function confirm() {
  busy.value = true
  error.value = ''
  try {
    const res = await $fetch<{ reference: string }>('/api/v1/widerruf/', { method: 'POST', body: form })
    reference.value = res.reference
    step.value = 'done'
  } catch (e: unknown) {
    error.value = (e as { statusCode?: number }).statusCode === 429 ? t('withdraw.tooMany') : t('withdraw.error')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="withdraw">
    <h1 class="title">{{ step === 'done' ? t('withdraw.doneHeading') : t('withdraw.heading') }}</h1>

    <form v-if="step === 'form'" class="fields panel" @submit.prevent="step = 'review'">
      <p>{{ t('withdraw.intro') }}</p>
      <label class="field">{{ t('withdraw.name') }} <input v-model.trim="form.name" required maxlength="200" autocomplete="name"></label>
      <label class="field">{{ t('withdraw.email') }} <input v-model.trim="form.email" type="email" required autocomplete="email"></label>
      <label class="field">{{ t('withdraw.orderNumber') }} <input v-model.trim="form.order_number" maxlength="30"></label>
      <label class="field">{{ t('withdraw.message') }} <textarea v-model="form.message" rows="3" maxlength="2000" /></label>
      <div class="actions">
        <button class="button" type="submit">{{ t('withdraw.next') }}</button>
        <NuxtLink to="/widerruf">{{ t('withdraw.policyLink') }}</NuxtLink>
      </div>
    </form>

    <div v-else-if="step === 'review'" class="fields panel">
      <h2>{{ t('withdraw.reviewHeading') }}</h2>
      <dl class="review">
        <dt>{{ t('withdraw.name') }}</dt><dd>{{ form.name }}</dd>
        <dt>{{ t('withdraw.email') }}</dt><dd>{{ form.email }}</dd>
        <dt>{{ t('withdraw.orderNumber') }}</dt><dd>{{ form.order_number || '–' }}</dd>
        <dt>{{ t('withdraw.message') }}</dt><dd>{{ form.message || '–' }}</dd>
      </dl>
      <div class="actions">
        <button class="button" type="button" :disabled="busy" @click="confirm">{{ t('withdraw.confirm') }}</button>
        <button class="link-button" type="button" :disabled="busy" @click="step = 'form'">{{ t('withdraw.edit') }}</button>
      </div>
      <p v-if="error" role="alert" class="alert">{{ error }}</p>
    </div>

    <p v-else role="status" class="panel done">{{ t('withdraw.doneText', { reference, email: form.email }) }}</p>
  </section>
</template>

<style scoped>
.withdraw { max-inline-size: 40rem; display: grid; gap: var(--space-4); }
.title { margin: 0; }
.fields { display: grid; gap: var(--space-3); }
.fields > p { margin: 0; }
.fields h2 { margin: 0; font-size: var(--text-lg); }
.review { display: grid; grid-template-columns: max-content 1fr; gap: var(--space-2) var(--space-4); margin: 0; }
.review dt { color: var(--color-muted); }
.review dd { margin: 0; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: var(--space-4); align-items: center; }
.done { margin: 0; border-color: var(--grade-5); background: var(--grade-5-soft); }
</style>
