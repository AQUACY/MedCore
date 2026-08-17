<template>
  <q-page class="mc-page">
    <div class="text-h5 mc-brand q-mb-md">Audit log</div>
    <q-table flat bordered class="bg-white" :rows="rows" :columns="columns" row-key="id" />
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '@/boot/axios'

const rows = ref<any[]>([])
const columns = [
  { name: 'created_at', label: 'When', field: (r: any) => new Date(r.created_at).toLocaleString(), align: 'left' as const },
  { name: 'action', label: 'Action', field: 'action', align: 'left' as const },
  { name: 'entity_type', label: 'Entity', field: 'entity_type', align: 'left' as const },
  { name: 'ticket_id', label: 'Ticket', field: 'ticket_id', align: 'left' as const },
  { name: 'user_id', label: 'User', field: 'user_id', align: 'left' as const },
  { name: 'details', label: 'Details', field: 'details', align: 'left' as const }
]

onMounted(async () => {
  const { data } = await api.get('/api/v1/audit-logs')
  rows.value = data
})
</script>
