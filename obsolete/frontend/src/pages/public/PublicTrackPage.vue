<template>
  <q-page class="mc-page" style="max-width: 860px">
    <div class="text-h5 mc-brand q-mb-xs">Track a Ticket</div>
    <div class="text-grey-7 q-mb-lg">Enter the ticket number and PIN you received when you reported the issue.</div>

    <q-form class="bg-white q-pa-lg q-mb-lg" style="border-radius: 1rem; border: 1px solid var(--mc-line)" @submit.prevent="lookup">
      <div class="row q-col-gutter-md">
        <div class="col-12 col-sm-6">
          <q-input v-model="ticketNumber" label="Ticket number" outlined hint="e.g. MED-ICT-2026-00001" />
        </div>
        <div class="col-12 col-sm-4">
          <q-input v-model="accessPin" label="Access PIN" outlined type="password" />
        </div>
        <div class="col-12 col-sm-2 flex items-end">
          <q-btn type="submit" color="primary" class="full-width" unelevated label="Find" :loading="loading" />
        </div>
      </div>
      <q-banner v-if="error" class="bg-red-1 text-negative q-mt-md" rounded dense>{{ error }}</q-banner>
    </q-form>

    <div v-if="ticket" class="bg-white q-pa-lg" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
      <div class="row items-start justify-between q-mb-md">
        <div>
          <div class="text-caption text-teal-8">{{ ticket.ticket_number }}</div>
          <div class="text-h6">{{ ticket.title }}</div>
          <div class="q-mt-sm row q-gutter-sm">
            <q-badge color="primary">{{ ticket.status_name }}</q-badge>
            <q-badge color="secondary">{{ ticket.priority_name }}</q-badge>
          </div>
        </div>
        <div class="text-right text-caption text-grey-7">
          <div>Requested by</div>
          <div class="text-body2 text-dark">{{ ticket.requester_name }}</div>
        </div>
      </div>

      <div class="q-mb-md" style="white-space: pre-wrap">{{ ticket.description }}</div>
      <div v-if="ticket.resolution_note" class="q-mb-md">
        <div class="text-subtitle2">Resolution note</div>
        <div>{{ ticket.resolution_note }}</div>
      </div>

      <template v-if="ticket.status_code === 'resolved'">
        <q-banner class="bg-teal-1 q-mb-md" rounded>
          Your issue has been marked as resolved. Is the issue fixed?
        </q-banner>
        <div class="row q-gutter-sm q-mb-lg">
          <q-btn color="positive" unelevated label="Yes, Close Ticket" :loading="acting" @click="closeTicket" />
          <q-btn color="warning" outline label="No, Reopen Ticket" @click="showReopen = true" />
        </div>
      </template>

      <div class="text-subtitle2 q-mb-sm">Updates</div>
      <div v-for="c in ticket.comments" :key="c.id" class="q-mb-md">
        <div class="row justify-between">
          <strong>{{ c.author_name || 'Support' }}</strong>
          <span class="text-caption text-grey-6">{{ formatDate(c.created_at) }}</span>
        </div>
        <div class="q-mt-xs" style="white-space: pre-wrap">{{ c.body }}</div>
      </div>

      <q-separator class="q-my-md" />
      <q-input v-model="commentBody" type="textarea" autogrow outlined label="Add a comment" />
      <div class="row justify-end q-mt-sm">
        <q-btn color="primary" unelevated label="Post comment" :disable="!commentBody" :loading="commenting" @click="postComment" />
      </div>

      <div class="text-subtitle2 q-mt-lg q-mb-sm">Status history</div>
      <q-timeline color="primary" dense>
        <q-timeline-entry
          v-for="h in ticket.status_history"
          :key="h.id"
          :title="`${h.from_status_code || '—'} → ${h.to_status_code}`"
          :subtitle="formatDate(h.created_at)"
          :body="h.note || ''"
        />
      </q-timeline>
    </div>

    <q-dialog v-model="showReopen">
      <q-card style="min-width: 400px">
        <q-card-section class="text-h6">Reopen ticket</q-card-section>
        <q-card-section>
          <q-input v-model="reopenReason" type="textarea" outlined label="What is still wrong?" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn color="warning" label="Reopen" :disable="!reopenReason" :loading="acting" @click="reopenTicket" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Notify } from 'quasar'
import api from '@/boot/axios'

const ticketNumber = ref('')
const accessPin = ref('')
const loading = ref(false)
const commenting = ref(false)
const acting = ref(false)
const error = ref('')
const ticket = ref<any>(null)
const commentBody = ref('')
const showReopen = ref(false)
const reopenReason = ref('')

function formatDate(v: string) {
  return new Date(v).toLocaleString()
}

function saveCreds() {
  sessionStorage.setItem(
    'mc_public_ticket',
    JSON.stringify({ ticket_number: ticketNumber.value.trim(), access_pin: accessPin.value.trim() })
  )
}

async function lookup() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.post('/api/v1/public/tickets/lookup', {
      ticket_number: ticketNumber.value.trim(),
      access_pin: accessPin.value.trim()
    })
    ticket.value = data
    saveCreds()
  } catch {
    ticket.value = null
    error.value = 'Ticket not found or PIN is incorrect'
  } finally {
    loading.value = false
  }
}

async function refresh() {
  if (!ticketNumber.value || !accessPin.value) return
  const { data } = await api.post('/api/v1/public/tickets/lookup', {
    ticket_number: ticketNumber.value.trim(),
    access_pin: accessPin.value.trim()
  })
  ticket.value = data
}

async function postComment() {
  commenting.value = true
  try {
    await api.post('/api/v1/public/tickets/comments', {
      ticket_number: ticketNumber.value.trim(),
      access_pin: accessPin.value.trim(),
      body: commentBody.value
    })
    commentBody.value = ''
    await refresh()
    Notify.create({ type: 'positive', message: 'Comment posted' })
  } catch {
    Notify.create({ type: 'negative', message: 'Could not post comment' })
  } finally {
    commenting.value = false
  }
}

async function closeTicket() {
  acting.value = true
  try {
    await api.post('/api/v1/public/tickets/close', {
      ticket_number: ticketNumber.value.trim(),
      access_pin: accessPin.value.trim()
    })
    await refresh()
    Notify.create({ type: 'positive', message: 'Ticket closed — thank you' })
  } catch {
    Notify.create({ type: 'negative', message: 'Could not close ticket' })
  } finally {
    acting.value = false
  }
}

async function reopenTicket() {
  acting.value = true
  try {
    await api.post('/api/v1/public/tickets/reopen', {
      ticket_number: ticketNumber.value.trim(),
      access_pin: accessPin.value.trim(),
      reason: reopenReason.value
    })
    showReopen.value = false
    reopenReason.value = ''
    await refresh()
    Notify.create({ type: 'warning', message: 'Ticket reopened' })
  } catch {
    Notify.create({ type: 'negative', message: 'Could not reopen ticket' })
  } finally {
    acting.value = false
  }
}

onMounted(() => {
  const raw = sessionStorage.getItem('mc_public_ticket')
  if (!raw) return
  try {
    const saved = JSON.parse(raw)
    ticketNumber.value = saved.ticket_number || ''
    accessPin.value = saved.access_pin || ''
    if (ticketNumber.value && accessPin.value) lookup()
  } catch {
    /* ignore */
  }
})
</script>
