<template>
  <q-page class="mc-page" style="max-width: 760px">
    <div class="text-h5 mc-brand q-mb-xs">Report an Issue</div>
    <div class="text-grey-7 q-mb-lg">Describe the problem. You will receive a ticket number to track progress.</div>

    <q-form class="bg-white q-pa-lg" style="border-radius: 1rem; border: 1px solid var(--mc-line)" @submit.prevent="submit">
      <q-input v-model="form.title" label="Title" outlined class="q-mb-md" :rules="[(v) => !!v || 'Required']" />
      <q-input
        v-model="form.description"
        label="Description"
        type="textarea"
        outlined
        autogrow
        class="q-mb-md"
        :rules="[(v) => (v && v.length >= 5) || 'Provide more detail']"
      />
      <div class="row q-col-gutter-md">
        <div class="col-12 col-sm-6">
          <q-select
            v-model="form.category_id"
            :options="categories"
            label="Category"
            outlined
            emit-value
            map-options
            @update:model-value="loadSubcategories"
          />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.subcategory_id" :options="subcategories" label="Subcategory" outlined emit-value map-options clearable />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.department_id" :options="departments" label="Department" outlined emit-value map-options clearable />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.location_id" :options="locations" label="Location" outlined emit-value map-options clearable />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.priority_id" :options="priorities" label="Priority" outlined emit-value map-options />
        </div>
        <div class="col-12 col-sm-6">
          <q-input v-model="form.contact_phone" label="Contact phone (optional)" outlined />
        </div>
      </div>
      <q-file v-model="files" label="Attachments (optional)" outlined multiple counter class="q-mt-md" accept=".jpg,.jpeg,.png,.pdf,.doc,.docx,.txt" />
      <div class="q-mt-lg row justify-end q-gutter-sm">
        <q-btn flat label="Cancel" to="/app/tickets" />
        <q-btn type="submit" color="primary" unelevated label="Submit ticket" :loading="loading" />
      </div>
    </q-form>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Notify } from 'quasar'
import api from '@/boot/axios'

const router = useRouter()
const loading = ref(false)
const files = ref<File[] | null>(null)
const categories = ref<any[]>([])
const subcategories = ref<any[]>([])
const departments = ref<any[]>([])
const locations = ref<any[]>([])
const priorities = ref<any[]>([])

const form = reactive({
  title: '',
  description: '',
  category_id: null as number | null,
  subcategory_id: null as number | null,
  department_id: null as number | null,
  location_id: null as number | null,
  priority_id: null as number | null,
  contact_phone: '',
  contact_email: '',
  requester_name: ''
})

async function loadSubcategories(categoryId: number) {
  form.subcategory_id = null
  const { data } = await api.get('/api/v1/config/subcategories', { params: { category_id: categoryId } })
  subcategories.value = data.map((s: any) => ({ label: s.name, value: s.id }))
}

async function submit() {
  if (!form.category_id || !form.priority_id) {
    Notify.create({ type: 'negative', message: 'Category and priority are required' })
    return
  }
  loading.value = true
  try {
    const { data } = await api.post('/api/v1/tickets', form)
    if (files.value?.length) {
      for (const f of files.value) {
        const fd = new FormData()
        fd.append('file', f)
        await api.post(`/api/v1/tickets/${data.id}/attachments`, fd)
      }
    }
    Notify.create({ type: 'positive', message: `Ticket ${data.ticket_number} created` })
    await router.push(`/app/tickets/${data.id}`)
  } catch {
    Notify.create({ type: 'negative', message: 'Could not create ticket' })
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const [c, d, l, p] = await Promise.all([
    api.get('/api/v1/config/categories'),
    api.get('/api/v1/departments'),
    api.get('/api/v1/locations'),
    api.get('/api/v1/config/priorities')
  ])
  categories.value = c.data.map((x: any) => ({ label: x.name, value: x.id }))
  departments.value = d.data.map((x: any) => ({ label: x.name, value: x.id }))
  locations.value = l.data.map((x: any) => ({ label: x.name, value: x.id }))
  priorities.value = p.data.map((x: any) => ({ label: x.name, value: x.id }))
  const normal = p.data.find((x: any) => x.code === 'normal')
  if (normal) form.priority_id = normal.id
})
</script>
