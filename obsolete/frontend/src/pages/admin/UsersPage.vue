<template>
  <q-page class="mc-page">
    <div class="text-h5 mc-brand q-mb-md">Users</div>
    <q-btn color="primary" unelevated icon="person_add" label="Add user" class="q-mb-md" @click="openCreate" />
    <q-table flat bordered class="bg-white" :rows="users" :columns="columns" row-key="id" />

    <q-dialog v-model="show">
      <q-card style="min-width: 420px">
        <q-card-section class="text-h6">New user</q-card-section>
        <q-card-section class="q-gutter-md">
          <q-input v-model="form.full_name" label="Full name" outlined />
          <q-input v-model="form.email" label="Email" outlined />
          <q-input v-model="form.username" label="Username" outlined />
          <q-input v-model="form.password" label="Password" type="password" outlined />
          <q-select v-model="form.role_codes" :options="roleOptions" label="Roles" multiple outlined emit-value map-options />
          <q-select v-model="form.department_id" :options="deptOptions" label="Department" outlined emit-value map-options clearable />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn color="primary" label="Create" @click="create" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { Notify } from 'quasar'
import api from '@/boot/axios'

const users = ref<any[]>([])
const show = ref(false)
const deptOptions = ref<any[]>([])
const roleOptions = [
  { label: 'Staff', value: 'staff' },
  { label: 'Technician', value: 'technician' },
  { label: 'Support Lead', value: 'support_lead' },
  { label: 'Admin', value: 'admin' }
]
const form = reactive({
  full_name: '',
  email: '',
  username: '',
  password: '',
  role_codes: ['staff'] as string[],
  department_id: null as number | null
})
const columns = [
  { name: 'full_name', label: 'Name', field: 'full_name', align: 'left' as const },
  { name: 'username', label: 'Username', field: 'username', align: 'left' as const },
  { name: 'email', label: 'Email', field: 'email', align: 'left' as const },
  { name: 'roles', label: 'Roles', field: (r: any) => r.roles.map((x: any) => x.name).join(', '), align: 'left' as const },
  { name: 'is_active', label: 'Active', field: 'is_active', align: 'left' as const }
]

function openCreate() {
  show.value = true
}

async function create() {
  await api.post('/api/v1/users', form)
  Notify.create({ type: 'positive', message: 'User created' })
  show.value = false
  await load()
}

async function load() {
  const { data } = await api.get('/api/v1/users')
  users.value = data
}

onMounted(async () => {
  await load()
  const { data } = await api.get('/api/v1/departments')
  deptOptions.value = data.map((d: any) => ({ label: d.name, value: d.id }))
})
</script>
