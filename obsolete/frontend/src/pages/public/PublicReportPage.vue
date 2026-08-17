<template>
  <q-page class="mc-page" style="max-width: 760px">
    <div class="text-h5 mc-brand q-mb-xs">Report an Issue</div>
    <div class="text-grey-7 q-mb-lg">No login needed. You will receive a ticket number and PIN to track this request.</div>

    <q-form class="bg-white q-pa-lg" style="border-radius: 1rem; border: 1px solid var(--mc-line)" @submit.prevent="submit">
      <q-input v-model="form.requester_name" label="Your name *" outlined class="q-mb-md" :rules="[(v) => (v && v.length >= 2) || 'Required']" />
      <q-input v-model="form.title" label="Title *" outlined class="q-mb-md" :rules="[(v) => !!v || 'Required']" />
      <q-input
        v-model="form.description"
        label="Description *"
        type="textarea"
        outlined
        autogrow
        class="q-mb-md"
        :rules="[(v) => (v && v.length >= 5) || 'Provide more detail']"
      />
      <div class="row q-col-gutter-md">
        <div class="col-12 col-sm-6">
          <q-select
            v-model="form.department_id"
            :options="departments"
            label="Department *"
            outlined
            emit-value
            map-options
            :rules="[(v) => !!v || 'Required']"
          />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.location_id" :options="locations" label="Location" outlined emit-value map-options clearable />
        </div>
        <div class="col-12 col-sm-6">
          <q-select
            v-model="form.category_id"
            :options="categories"
            label="Category *"
            outlined
            emit-value
            map-options
            @update:model-value="loadSubcategories"
            :rules="[(v) => !!v || 'Required']"
          />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.subcategory_id" :options="subcategories" label="Subcategory" outlined emit-value map-options clearable />
        </div>
        <div class="col-12 col-sm-6">
          <q-select v-model="form.priority_id" :options="priorities" label="Priority *" outlined emit-value map-options :rules="[(v) => !!v || 'Required']" />
        </div>
        <div class="col-12 col-sm-6">
          <q-input v-model="form.contact_phone" label="Contact phone" outlined />
        </div>
      </div>
      <div class="q-mt-lg row justify-end q-gutter-sm">
        <q-btn flat label="Cancel" to="/" />
        <q-btn type="submit" color="primary" unelevated label="Submit ticket" :loading="loading" />
      </div>
    </q-form>

    <q-dialog v-model="showSuccess" persistent>
      <q-card style="min-width: 360px; max-width: 480px">
        <q-card-section>
          <div class="text-h6 text-positive">Ticket submitted</div>
          <p class="q-mt-sm">Save these details to track your issue:</p>
          <div class="q-pa-md bg-grey-2 rounded-borders">
            <div><strong>Ticket number</strong></div>
            <div class="text-h5 mc-brand">{{ created?.ticket_number }}</div>
            <div class="q-mt-md"><strong>Access PIN</strong></div>
            <div class="text-h5 mc-brand">{{ created?.access_pin }}</div>
          </div>
          <p class="text-caption text-grey-7 q-mt-md">{{ created?.pin_message }}</p>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Home" to="/" v-close-popup />
          <q-btn color="primary" unelevated label="Track this ticket" @click="goTrack" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Notify } from 'quasar'
import api from '@/boot/axios'

const router = useRouter()
const loading = ref(false)
const showSuccess = ref(false)
const created = ref<any>(null)
const categories = ref<any[]>([])
const subcategories = ref<any[]>([])
const departments = ref<any[]>([])
const locations = ref<any[]>([])
const priorities = ref<any[]>([])

const form = reactive({
  requester_name: '',
  title: '',
  description: '',
  category_id: null as number | null,
  subcategory_id: null as number | null,
  department_id: null as number | null,
  location_id: null as number | null,
  priority_id: null as number | null,
  contact_phone: '',
  contact_email: ''
})

async function loadSubcategories(categoryId: number) {
  form.subcategory_id = null
  const { data } = await api.get('/api/v1/public/subcategories', { params: { category_id: categoryId } })
  subcategories.value = data.map((s: any) => ({ label: s.name, value: s.id }))
}

async function submit() {
  loading.value = true
  try {
    const { data } = await api.post('/api/v1/public/tickets', form)
    created.value = data
    sessionStorage.setItem(
      'mc_public_ticket',
      JSON.stringify({ ticket_number: data.ticket_number, access_pin: data.access_pin })
    )
    showSuccess.value = true
  } catch {
    Notify.create({ type: 'negative', message: 'Could not submit ticket. Check the form and try again.' })
  } finally {
    loading.value = false
  }
}

function goTrack() {
  showSuccess.value = false
  router.push('/track')
}

onMounted(async () => {
  const [c, d, l, p] = await Promise.all([
    api.get('/api/v1/public/categories'),
    api.get('/api/v1/public/departments'),
    api.get('/api/v1/public/locations'),
    api.get('/api/v1/public/priorities')
  ])
  categories.value = c.data.map((x: any) => ({ label: x.name, value: x.id }))
  departments.value = d.data.map((x: any) => ({ label: x.name, value: x.id }))
  locations.value = l.data.map((x: any) => ({ label: x.name, value: x.id }))
  priorities.value = p.data.map((x: any) => ({ label: x.name, value: x.id }))
  const normal = p.data.find((x: any) => x.code === 'normal')
  if (normal) form.priority_id = normal.id
})
</script>
