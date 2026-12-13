<script setup lang="ts">
import type { PartListItem } from '~/composables/useApi'

// Product card from the mockup: framed image in the grade colour, grade badge,
// type line, title, price and a quick "add to cart" button.
const props = defineProps<{ part: PartListItem, eager?: boolean, priority?: boolean }>()
const { t } = useI18n()
const { add } = useCart()
const grade = computed(() => props.part.offer?.quality_grade ?? 0)
const state = ref<'idle' | 'busy' | 'added' | 'error'>('idle')

async function addToCart() {
  state.value = 'busy'
  try {
    await add(props.part.slug, 1)
    state.value = 'added'
  } catch {
    state.value = 'error'
  }
}
</script>

<template>
  <article class="card" :style="grade ? { '--grade': `var(--grade-${grade})`, '--grade-soft': `var(--grade-${grade}-soft)` } : undefined">
    <NuxtLink :to="`/teile/${part.slug}`" class="card-image" :class="{ graded: grade }" tabindex="-1" aria-hidden="true">
      <img
        v-if="part.image" :src="part.image.url" :srcset="srcset(part.image)" :sizes="IMAGE_SIZES.card" :alt="part.image.alt"
        :width="part.image.width" :height="part.image.height" :loading="eager ? 'eager' : 'lazy'"
        :fetchpriority="priority ? 'high' : undefined" decoding="async"
      >
      <span v-if="grade" class="grade-badge"><QualityBars :grade="grade" />{{ grade }}/5</span>
    </NuxtLink>
    <div class="card-body">
      <p class="card-meta">
        {{ t(`partType.${part.part_type}`) }}<template v-if="part.offer"> · {{ t(`condition.${part.offer.condition}`) }}</template>
      </p>
      <h3 class="card-title">
        <NuxtLink :to="`/teile/${part.slug}`">{{ part.title_de }}</NuxtLink>
      </h3>
      <p v-if="part.offer" class="visually-hidden">{{ t('part.qualityShort', { grade }) }}</p>
      <div class="card-foot">
        <p class="card-price">{{ formatCents(part.sale_price_gross_cents) }}</p>
        <button
          type="button" class="button button-icon" :disabled="state === 'busy'"
          :aria-label="t('part.addNamed', { title: part.title_de })" @click="addToCart"
        >
          <AppIcon :name="state === 'added' ? 'check' : 'plus'" />
        </button>
      </div>
      <p v-if="state === 'added'" class="note" role="status">{{ t('part.added') }}</p>
      <p v-else-if="state === 'error'" class="note error" role="alert">{{ t('part.addError') }}</p>
    </div>
  </article>
</template>

<style scoped>
.card { display: grid; gap: var(--space-3); padding: var(--space-2); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-bg); box-shadow: var(--shadow-card); }
.card-image { position: relative; display: block; border: 1px solid var(--color-border); border-radius: var(--radius); background: var(--color-bg); overflow: hidden; }
.card-image.graded { border: 2px solid var(--grade); box-shadow: 0 0 0 4px var(--grade-soft); }
.card-image img { display: block; inline-size: 100%; block-size: auto; aspect-ratio: 1; object-fit: contain; }
.grade-badge {
  position: absolute; inset-block-start: var(--space-2); inset-inline-end: var(--space-2);
  display: inline-flex; align-items: center; gap: var(--space-1);
  padding-block: 0.2rem; padding-inline: 0.55rem; border: 1px solid var(--color-border); border-radius: var(--radius-pill);
  background: var(--color-bg); font-size: var(--text-xs); font-weight: 600;
}
.card-body { display: grid; gap: var(--space-1); padding-inline: var(--space-2); padding-block-end: var(--space-2); }
.card-meta { margin: 0; font-size: var(--text-xs); color: var(--color-muted); }
.card-title { margin: 0; font-size: var(--text-md); font-weight: 500; }
.card-title a { color: inherit; text-decoration: none; }
.card-title a:hover { text-decoration: underline; }
.card-foot { display: flex; align-items: center; justify-content: space-between; margin-block-start: var(--space-2); }
.card-price { margin: 0; font-size: var(--text-lg); font-weight: 600; }
.note { margin: 0; font-size: var(--text-xs); color: var(--color-muted); }
.note.error { color: var(--color-error); }
</style>
