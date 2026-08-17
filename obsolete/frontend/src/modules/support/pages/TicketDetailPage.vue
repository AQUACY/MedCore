<template>
  <q-page v-if="ticket" class="mc-page">
    <div class="row items-start justify-between q-mb-md q-col-gutter-md">
      <div class="col-12 col-md-8">
        <div class="text-caption text-teal-8">{{ ticket.ticket_number }}</div>
        <div class="text-h5 mc-brand">{{ ticket.title }}</div>
        <div class="q-mt-sm row q-gutter-sm items-center">
          <q-badge color="primary">{{ ticket.status_name }}</q-badge>
          <q-badge :style="{ background: priorityColor }">{{ ticket.priority_name }}</q-badge>
          <q-badge v-if="ticket.is_overdue" color="negative">Overdue</q-badge>
          <q-badge v-if="ticket.escalated" color="warning">Escalated</q-badge>
        </div>
      </div>
      <div class="col-12 col-md-4 text-right">
        <div class="text-caption text-grey-7">Requester</div>
        <div>{{ ticket.requester_name }}</div>
        <div class="text-caption text-grey-7 q-mt-sm">Assignee</div>
        <div>{{ ticket.assigned_to_name || 'Unassigned' }}</div>
      </div>
    </div>

    <div class="row q-col-gutter-md">
      <div class="col-12 col-md-8">
        <div class="bg-white q-pa-md q-mb-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="text-subtitle2">Description</div>
          <div class="q-mt-sm" style="white-space: pre-wrap">{{ ticket.description }}</div>
          <div v-if="ticket.resolution_note" class="q-mt-md">
            <div class="text-subtitle2">Resolution</div>
            <div class="q-mt-sm">{{ ticket.resolution_note }}</div>
          </div>
        </div>

        <div class="bg-white q-pa-md q-mb-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="text-subtitle2 q-mb-md">Communication</div>
          <div v-for="c in ticket.comments" :key="c.id" class="q-mb-md">
            <div class="row items-center justify-between">
              <div class="text-weight-medium">
                {{ c.author_name || 'User' }}
                <q-badge v-if="c.is_internal" color="secondary" class="q-ml-sm">Internal</q-badge>
              </div>
              <div class="text-caption text-grey-6">{{ formatDate(c.created_at) }}</div>
            </div>
            <div class="q-mt-xs" style="white-space: pre-wrap">{{ c.body }}</div>
          </div>
          <q-separator class="q-my-md" />
          <q-input v-model="commentBody" type="textarea" autogrow outlined label="Add a comment" />
          <div class="row items-center justify-between q-mt-sm">
            <q-toggle
              v-if="auth.hasPermission('ticket.internal_note')"
              v-model="commentInternal"
              label="Internal note"
            />
            <q-btn color="primary" unelevated label="Post" :disable="!commentBody" @click="postComment" />
          </div>
        </div>

        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="text-subtitle2 q-mb-sm">Attachments</div>
          <q-list v-if="ticket.attachments?.length" dense>
            <q-item v-for="a in ticket.attachments" :key="a.id">
              <q-item-section>{{ a.filename }}</q-item-section>
              <q-item-section side>
                <q-btn flat dense icon="download" :href="`/api/v1/tickets/${ticket.id}/attachments/${a.id}/download`" target="_blank" />
              </q-item-section>
            </q-item>
          </q-list>
          <q-file v-model="uploadFile" dense outlined label="Upload file" class="q-mt-sm" @update:model-value="upload" />
        </div>
      </div>

      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md q-mb-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="text-subtitle2 q-mb-md">Actions</div>
          <div class="column q-gutter-sm">
            <q-btn
              v-if="auth.hasPermission('ticket.accept') && ticket.status_code !== 'in_progress'"
              outline
              color="primary"
              label="Accept"
              @click="accept"
            />
            <q-btn
              v-if="auth.hasPermission('ticket.assign')"
              outline
              color="primary"
              label="Assign / Reassign"
              @click="showAssign = true"
            />
            <q-select
              v-if="auth.hasPermission('ticket.update_status')"
              v-model="nextStatus"
              :options="transitionOptions"
              dense
              outlined
              label="Change status"
              emit-value
              map-options
              @update:model-value="changeStatus"
            />
            <q-btn
              v-if="auth.hasPermission('ticket.resolve') && ['in_progress', 'pending', 'assigned'].includes(ticket.status_code)"
              color="primary"
              unelevated
              label="Resolve"
              @click="showResolve = true"
            />
            <template v-if="ticket.status_code === 'resolved' && (isRequester || auth.hasPermission('ticket.view_all'))">
              <div class="text-body2">Is the issue fixed?</div>
              <q-btn color="positive" unelevated label="Yes, Close Ticket" @click="closeTicket" />
              <q-btn color="warning" outline label="No, Reopen Ticket" @click="showReopen = true" />
            </template>
          </div>
        </div>

        <div
          v-if="auth.hasPermission('ai.use', 'ticket.view_assigned', 'ticket.view_team', 'ticket.view_all', 'ticket.update_status')"
          class="bg-white q-pa-md q-mb-md"
          style="border-radius: 1rem; border: 1px dashed rgba(15, 118, 110, 0.4)"
        >
          <div class="text-subtitle2 q-mb-sm">MedCore AI</div>
          <div class="text-caption text-grey-7 q-mb-sm">Suggestions only — review before acting.</div>
          <div class="column q-gutter-sm">
            <AIAssistantButton label="Analyze ticket" :loading="aiLoading === 'analyze'" @click="runAi('analyze')" />
            <AIAssistantButton label="Suggest resolution" :loading="aiLoading === 'suggest'" @click="runAi('suggest')" />
            <AIAssistantButton label="Generate response" :loading="aiLoading === 'generate'" @click="runAi('generate')" />
            <AIAssistantButton label="Summarize" :loading="aiLoading === 'summarize'" @click="runAi('summarize')" />
          </div>
          <AIResponse
            v-if="aiResult"
            class="q-mt-md"
            :ok="aiResult.ok"
            :content="aiResult.content"
            :error="aiResult.error"
            :disclaimer="aiResult.disclaimer"
            :sources="aiResult.sources"
          />
          <q-btn
            v-if="aiResult?.ok && aiResult.content && aiAction === 'generate'"
            class="q-mt-sm"
            color="primary"
            outline
            dense
            label="Copy draft into comment"
            @click="useDraftComment"
          />
          <div class="q-mt-md">
            <MedCoreAIChat
              channel="support"
              module="ticketing"
              :context-id="ticket.id"
              subtitle="Ask about this ticket"
              empty-hint="Ask MedCore AI about causes, next steps, or wording."
              placeholder="Ask about this ticket…"
            />
          </div>
        </div>

        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="text-subtitle2 q-mb-sm">Status history</div>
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
      </div>
    </div>

    <q-dialog v-model="showAssign">
      <q-card style="min-width: 360px">
        <q-card-section class="text-h6">Assign ticket</q-card-section>
        <q-card-section>
          <q-select v-model="assignUserId" :options="techOptions" label="Technician" outlined emit-value map-options clearable />
          <q-select v-model="assignTeamId" :options="teamOptions" label="Team" outlined emit-value map-options clearable class="q-mt-md" />
          <q-input v-model="reassignReason" label="Reassignment reason (if applicable)" outlined class="q-mt-md" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn color="primary" label="Assign" @click="assign" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="showResolve">
      <q-card style="min-width: 420px">
        <q-card-section class="text-h6">Resolve ticket</q-card-section>
        <q-card-section>
          <q-input v-model="resolutionNote" type="textarea" autogrow outlined label="Resolution note" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn color="primary" label="Resolve" :disable="!resolutionNote" @click="resolve" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="showReopen">
      <q-card style="min-width: 420px">
        <q-card-section class="text-h6">Reopen ticket</q-card-section>
        <q-card-section>
          <q-input v-model="reopenReason" type="textarea" outlined label="Why is it not fixed?" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn color="warning" label="Reopen" :disable="!reopenReason" @click="reopen" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
  <q-page v-else class="flex flex-center"><q-spinner color="primary" size="40px" /></q-page>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Notify } from 'quasar'
import api from '@/boot/axios'
import { useAuthStore } from '@/stores/auth'
import MedCoreAIChat from '@/components/ai/MedCoreAIChat.vue'
import AIAssistantButton from '@/components/ai/AIAssistantButton.vue'
import AIResponse from '@/components/ai/AIResponse.vue'

const route = useRoute()
const auth = useAuthStore()
const ticket = ref<any>(null)
const commentBody = ref('')
const commentInternal = ref(false)
const uploadFile = ref<File | null>(null)
const showAssign = ref(false)
const showResolve = ref(false)
const showReopen = ref(false)
const assignUserId = ref<number | null>(null)
const assignTeamId = ref<number | null>(null)
const reassignReason = ref('')
const resolutionNote = ref('')
const reopenReason = ref('')
const nextStatus = ref<string | null>(null)
const techOptions = ref<any[]>([])
const teamOptions = ref<any[]>([])
const priorities = ref<any[]>([])
const aiLoading = ref<string | null>(null)
const aiResult = ref<any>(null)
const aiAction = ref<string | null>(null)

const transitions: Record<string, string[]> = {
  new: ['acknowledged', 'assigned', 'in_progress'],
  acknowledged: ['assigned', 'in_progress'],
  assigned: ['in_progress', 'pending', 'acknowledged'],
  in_progress: ['pending', 'resolved', 'assigned'],
  pending: ['in_progress', 'resolved'],
  resolved: ['closed', 'reopened'],
  closed: ['reopened'],
  reopened: ['assigned', 'in_progress']
}

const isRequester = computed(() => ticket.value?.requester_id === auth.user?.id)
const priorityColor = computed(() => priorities.value.find((p) => p.id === ticket.value?.priority_id)?.color || '#64748b')
const transitionOptions = computed(() => {
  const code = ticket.value?.status_code
  return (transitions[code] || []).map((c) => ({ label: c.replace('_', ' '), value: c }))
})

function formatDate(v: string) {
  return new Date(v).toLocaleString()
}

async function runAi(kind: 'analyze' | 'suggest' | 'generate' | 'summarize') {
  aiLoading.value = kind === 'generate' ? 'generate' : kind
  aiAction.value = kind
  aiResult.value = null
  const path =
    kind === 'analyze'
      ? '/api/v1/ai/analyze'
      : kind === 'suggest'
        ? '/api/v1/ai/suggest'
        : kind === 'summarize'
          ? '/api/v1/ai/summarize'
          : '/api/v1/ai/generate-response'
  try {
    const { data } = await api.post(path, { ticket_id: ticket.value.id }, { timeout: 180000 })
    aiResult.value = data
    if (!data.ok) {
      Notify.create({ type: 'warning', message: data.error || 'MedCore AI unavailable' })
    }
  } catch (e: any) {
    const timedOut = e?.code === 'ECONNABORTED' || String(e?.message || '').includes('timeout')
    aiResult.value = {
      ok: false,
      error: timedOut
        ? 'MedCore AI is still processing (local model is slow). Please try again.'
        : 'MedCore AI is currently unavailable. Ticketing still works normally.'
    }
  } finally {
    aiLoading.value = null
  }
}

function useDraftComment() {
  if (aiResult.value?.content) {
    commentBody.value = aiResult.value.content
    commentInternal.value = false
    Notify.create({ type: 'positive', message: 'Draft copied — review before posting' })
  }
}

async function load() {
  const id = route.params.id
  const { data } = await api.get(`/api/v1/tickets/${id}`)
  ticket.value = data
}

async function postComment() {
  await api.post(`/api/v1/tickets/${ticket.value.id}/comments`, {
    body: commentBody.value,
    is_internal: commentInternal.value
  })
  commentBody.value = ''
  commentInternal.value = false
  await load()
}

async function upload(file: File | null) {
  if (!file) return
  const fd = new FormData()
  fd.append('file', file)
  await api.post(`/api/v1/tickets/${ticket.value.id}/attachments`, fd)
  uploadFile.value = null
  Notify.create({ type: 'positive', message: 'Attachment uploaded' })
  await load()
}

async function accept() {
  await api.post(`/api/v1/tickets/${ticket.value.id}/accept`)
  await load()
}

async function assign() {
  await api.post(`/api/v1/tickets/${ticket.value.id}/assign`, {
    assigned_to_id: assignUserId.value,
    assigned_team_id: assignTeamId.value,
    reassignment_reason: reassignReason.value || null
  })
  showAssign.value = false
  await load()
}

async function changeStatus(code: string) {
  await api.post(`/api/v1/tickets/${ticket.value.id}/status`, { status_code: code })
  nextStatus.value = null
  await load()
}

async function resolve() {
  await api.post(`/api/v1/tickets/${ticket.value.id}/resolve`, { resolution_note: resolutionNote.value })
  showResolve.value = false
  resolutionNote.value = ''
  await load()
}

async function closeTicket() {
  await api.post(`/api/v1/tickets/${ticket.value.id}/close`)
  await load()
}

async function reopen() {
  await api.post(`/api/v1/tickets/${ticket.value.id}/reopen`, { reason: reopenReason.value })
  showReopen.value = false
  reopenReason.value = ''
  await load()
}

onMounted(async () => {
  await load()
  const [users, teams, pr] = await Promise.all([
    api.get('/api/v1/users').catch(() => ({ data: [] })),
    api.get('/api/v1/teams').catch(() => ({ data: [] })),
    api.get('/api/v1/config/priorities')
  ])
  techOptions.value = users.data.map((u: any) => ({ label: u.full_name, value: u.id }))
  teamOptions.value = teams.data.map((t: any) => ({ label: t.name, value: t.id }))
  priorities.value = pr.data
})
</script>
