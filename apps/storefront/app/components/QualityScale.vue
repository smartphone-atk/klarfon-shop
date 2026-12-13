<script setup lang="ts">
// The five steps of the Klarfon quality score (own assessment), best first.
withDefaults(defineProps<{ link?: boolean }>(), { link: true })
const { t } = useI18n()
</script>

<template>
  <div class="scale panel">
    <p class="scale-title">{{ t('part.scoreLabel') }}</p>
    <ol>
      <li v-for="grade in [5, 4, 3, 2, 1]" :key="grade" :style="{ '--grade': `var(--grade-${grade})` }">
        <QualityBars :grade="grade" size="md" />
        <span class="value">{{ grade }}/5</span>
        <span>{{ t(`grade.${grade}`) }}</span>
      </li>
    </ol>
    <NuxtLink v-if="link" to="/qualitaetsbewertung" class="scale-link">
      {{ t('part.methodLink') }} <AppIcon name="arrow" :size="16" />
    </NuxtLink>
  </div>
</template>

<style scoped>
.scale { display: grid; gap: var(--space-3); align-content: start; }
.scale-title { margin: 0; font-weight: 600; }
ol { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
li { display: grid; grid-template-columns: 2rem 2.5rem 1fr; align-items: center; gap: var(--space-2); }
.value { font-weight: 600; font-variant-numeric: tabular-nums; }
.scale-link { display: inline-flex; align-items: center; gap: var(--space-1); font-weight: 600; text-decoration: none; }
.scale-link:hover { text-decoration: underline; }
</style>
