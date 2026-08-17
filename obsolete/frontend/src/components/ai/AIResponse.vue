<template>
  <div class="ai-response" :class="{ 'ai-response--error': !ok }">
    <div class="ai-response__badge">MedCore AI suggestion</div>
    <div v-if="error" class="text-negative">{{ error }}</div>
    <div v-else class="ai-response__body" style="white-space: pre-wrap">{{ content }}</div>
    <div v-if="disclaimer" class="text-caption text-grey-7 q-mt-sm">{{ disclaimer }}</div>
    <div v-if="sources?.length" class="q-mt-sm">
      <div class="text-caption text-weight-medium">Sources</div>
      <q-chip v-for="s in sources" :key="`${s.type}-${s.id}`" dense outline color="teal" size="sm">
        {{ s.label }}
      </q-chip>
    </div>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  ok?: boolean
  content?: string | null
  error?: string | null
  disclaimer?: string | null
  sources?: { type: string; id: string; label: string }[]
}>()
</script>

<style scoped lang="scss">
.ai-response {
  border: 1px dashed rgba(15, 118, 110, 0.45);
  background: rgba(15, 118, 110, 0.06);
  border-radius: 0.85rem;
  padding: 0.85rem 1rem;
}
.ai-response--error {
  border-color: rgba(220, 38, 38, 0.45);
  background: rgba(220, 38, 38, 0.06);
}
.ai-response__badge {
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #0f766e;
  margin-bottom: 0.4rem;
}
</style>
