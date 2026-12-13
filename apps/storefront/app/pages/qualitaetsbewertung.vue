<template>
  <LegalPage slug="qualitaetsbewertung" :show-version="false">
    <template #before>
      <QualityScale :link="false" class="scale" />
    </template>
  </LegalPage>
</template>

<style scoped>
.scale { max-inline-size: 26rem; }
</style>
