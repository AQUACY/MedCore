<template>
  <q-page class="mc-page">
    <div class="row items-center justify-between q-mb-md">
      <div>
        <div class="text-h5 mc-brand">Tickets</div>
        <div class="text-grey-7">Search and track support requests</div>
      </div>
      <q-btn color="primary" unelevated icon="add" label="Create ticket" to="/app/tickets/new" />
    </div>

    <div class="row q-col-gutter-sm q-mb-md">
      <div class="col-12 col-md-4">
        <q-input v-model="filters.q" dense outlined clearable placeholder="Search title, description, number" @keyup.enter="load" />
      </div>
      <div class="col-6 col-md-2">
        <q-select v-model="filters.status" :options="statusOptions" dense outlined clearable label="Status" emit-value map-options />
      </div>
      <div class="col-6 col-md-2">
        <q-select v-model="filters.priority" :options="priorityOptions" dense outlined clearable label="Priority" emit-value map-options />
      </div>
      <div class="col-6 col-md-2 flex items-center">
        <q-toggle v-model="filters.overdue_only" label="Overdue only" />
      </div>
      <div class="col-6 col-md-2">
        <q-btn class="full-width" color="primary" outline label="Search" @click="load" />
      </div>
    </div>

    <q-table
      flat
      bordered
      class="bg-white"
      :rows="rows"
      :columns="columns"
      row-key="id"
      :loading="loading"
      @row-click="(_, row) => $router.push(`/app/tickets/${row.id}`)"
    >
      <template #body-cell-is_overdue="props">
        <q-td :props="props">
          <q-badge v-if="props.row.is_overdue" color="negative">Overdue</q-badge>
        </q-td>
      </template>
    </q-table>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import api from '@/boot/axios'

const loading = ref(false)
const rows = ref<any[]>([])
const statusOptions = ref<{ label: string; value: string }[]>([])
const priorityOptions = ref<{ label: string; value: string }[]>([])
const filters = reactive({
  q: '',
  status: null as string | null,
  priority: null as string | null,
  overdue_only: false
})

const columns = [
  { name: 'ticket_number', label: 'Number', field: 'ticket_number', align: 'left' as const },
  { name: 'title', label: 'Title', field: 'title', align: 'left' as const },
  { name: 'status_name', label: 'Status', field: 'status_name', align: 'left' as const },
  { name: 'priority_name', label: 'Priority', field: 'priority_name', align: 'left' as const },
  { name: 'assigned_to_name', label: 'Assignee', field: 'assigned_to_name', align: 'left' as const },
  { name: 'is_overdue', label: '', field: 'is_overdue', align: 'center' as const },
  { name: 'created_at', label: 'Created', field: (r: any) => new Date(r.created_at).toLocaleString(), align: 'left' as const }
]

async function load() {
  loading.value = true
  try {
    const { data } = await api.get('/api/v1/tickets', {
      params: {
        q: filters.q || undefined,
        status: filters.status || undefined,
        priority: filters.priority || undefined,
        overdue_only: filters.overdue_only || undefined
      }
    })
    rows.value = data
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const [st, pr] = await Promise.all([api.get('/api/v1/config/statuses'), api.get('/api/v1/config/priorities')])
  statusOptions.value = st.data.map((s: any) => ({ label: s.name, value: s.code }))
  priorityOptions.value = pr.data.map((p: any) => ({ label: p.name, value: p.code }))
  await load()
})
</script>
