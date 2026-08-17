<template>
  <q-btn
    :outline="outline"
    :unelevated="!outline"
    color="primary"
    :icon="icon"
    :label="label"
    :loading="loading"
    @click="$emit('click')"
  />
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    label?: string
    icon?: string
    outline?: boolean
    loading?: boolean
  }>(),
  {
    label: 'Ask MedCore AI',
    icon: 'auto_awesome',
    outline: true,
    loading: false
  }
)
defineEmits<{ (e: 'click'): void }>()
</script>
