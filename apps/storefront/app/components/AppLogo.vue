<script setup lang="ts">
// Wordmark as in the mockup: "klarfon" with the four grade colours underneath.
defineProps<{ inverse?: boolean }>()
</script>

<template>
  <span class="logo" :class="{ inverse }">
    <span class="word">klarfon</span>
    <span class="dashes" aria-hidden="true"><i /><i /><i /><i /></span>
  </span>
</template>

<style scoped>
.logo { display: inline-grid; gap: 0.2rem; color: var(--color-text); }
.logo.inverse { color: var(--color-inverse-text); }
.word { font-size: 1.75rem; font-weight: 700; letter-spacing: -0.04em; line-height: 1; }
.dashes { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.3rem; }
.dashes i { block-size: 3px; border-radius: 2px; }
.dashes i:nth-child(1) { background: var(--grade-2); }
.dashes i:nth-child(2) { background: var(--grade-5); }
.dashes i:nth-child(3) { background: var(--grade-4); }
.dashes i:nth-child(4) { background: var(--grade-3); }
</style>
