<script setup lang="ts">
// Tabs as in the WAI-ARIA pattern: arrow keys, Home and End move between tabs.
// Every panel is rendered (hidden ones too), so crawlers see all of them.
const props = defineProps<{ tabs: { id: string, label: string }[], label: string }>()
const active = ref(props.tabs[0]?.id ?? '')
const buttons = ref<HTMLButtonElement[]>([])

function select(index: number) {
  const tab = props.tabs[(index + props.tabs.length) % props.tabs.length]!
  active.value = tab.id
  nextTick(() => buttons.value.find((b) => b.id === `tab-${tab.id}`)?.focus())
}

function onKey(event: KeyboardEvent, index: number) {
  const moves: Record<string, number> = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: props.tabs.length - 1 }
  if (event.key in moves) {
    event.preventDefault()
    select(moves[event.key]!)
  }
}
</script>

<template>
  <div class="tabs">
    <div role="tablist" :aria-label="label" class="tablist">
      <button
        v-for="(tab, i) in tabs" :id="`tab-${tab.id}`" :key="tab.id" ref="buttons"
        type="button" role="tab" class="tab"
        :aria-selected="active === tab.id" :aria-controls="`panel-${tab.id}`" :tabindex="active === tab.id ? 0 : -1"
        @click="active = tab.id" @keydown="onKey($event, i)"
      >
        {{ tab.label }}
      </button>
    </div>
    <div
      v-for="tab in tabs" :id="`panel-${tab.id}`" :key="tab.id"
      role="tabpanel" :aria-labelledby="`tab-${tab.id}`" tabindex="0" class="panel" :hidden="active !== tab.id"
    >
      <slot :name="tab.id" />
    </div>
  </div>
</template>

<style scoped>
.tablist { display: flex; gap: var(--space-4); overflow-x: auto; border-block-end: 1px solid var(--color-border); }
.tab {
  flex: none; padding-block: var(--space-3); padding-inline: 0; border: 0; border-block-end: 2px solid transparent;
  margin-block-end: -1px; background: none; color: var(--color-muted); font: inherit; cursor: pointer;
}
.tab:hover { color: var(--color-text); }
.tab[aria-selected="true"] { border-block-end-color: var(--color-text); color: var(--color-text); font-weight: 600; }
.panel { padding-block: var(--space-4); }
.panel:focus-visible { outline-offset: 4px; }
</style>
