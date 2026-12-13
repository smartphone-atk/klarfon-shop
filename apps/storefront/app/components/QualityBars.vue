<script setup lang="ts">
// Signal bars for the Klarfon quality grade (own assessment), coloured per grade.
const props = withDefaults(defineProps<{ grade: number, size?: 'sm' | 'md' | 'lg' }>(), { size: 'sm' })
const level = computed(() => Math.min(5, Math.max(1, Math.round(props.grade))))
</script>

<template>
  <span class="bars" :class="`size-${size}`" :style="{ '--grade': `var(--grade-${level})` }" aria-hidden="true">
    <i v-for="n in 5" :key="n" :class="{ on: n <= level }" :style="{ blockSize: `${20 + n * 16}%` }" />
  </span>
</template>

<style scoped>
.bars { display: inline-flex; align-items: flex-end; gap: 2px; block-size: 0.9rem; }
.size-md { block-size: 1.6rem; gap: 3px; }
.size-lg { block-size: 2.75rem; gap: 4px; }
.bars i { inline-size: 3px; border-radius: 2px; background: var(--color-border); }
.size-md i { inline-size: 4px; }
.size-lg i { inline-size: 7px; border-radius: 3px; }
.bars i.on { background: var(--grade); }
</style>
