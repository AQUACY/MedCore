<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api, type MyWork, type Notice } from '../lib/api'

const router = useRouter()
const work = ref<MyWork | null>(null)
const notices = ref<Notice[]>([])

onMounted(async () => {
  work.value = await api.myWork()
  try {
    notices.value = await api.notices()
  } catch {
    notices.value = []
  }
})

async function openNotice(item: Notice) {
  if (!item.read) {
    try {
      await api.markNoticeRead(item.id)
      item.read = true
    } catch {
      /* still open the document */
    }
  }
  if (item.document_ref) router.push(`/documents/${item.document_ref}`)
}
</script>

<template>
  <div class="work k-scroll">
    <h1>My work</h1>
    <p class="lede">Drafts you own, items waiting on you, and versions ready to become official.</p>
    <section v-if="notices.length" class="glass-strong notices">
      <h2>Review notices</h2>
      <p class="hint">Due and overdue reviews stay effective. These only flag work — they never unpublish.</p>
      <button
        v-for="item in notices"
        :key="item.id"
        type="button"
        class="row"
        :class="{ unread: !item.read }"
        @click="openNotice(item)"
      >
        <b>{{ item.title }}</b>
        <span>{{ item.body }}</span>
      </button>
    </section>
    <div v-if="work" class="cols">
      <section class="glass-strong">
        <h2>Drafts</h2>
        <motion.button
          v-for="(d, i) in work.drafts"
          :key="d.document_ref"
          class="row"
          :initial="{ opacity: 0, y: 8 }"
          :animate="{ opacity: 1, y: 0 }"
          :transition="{ delay: i * 0.04 }"
          @click="router.push(`/documents/${d.document_ref}`)"
        >
          <b>{{ d.title }}</b>
          <span>{{ d.document_ref }} · {{ d.lifecycle_state.replace('_', ' ') }}</span>
        </motion.button>
        <p v-if="!work.drafts.length" class="empty">Nothing in draft.</p>
      </section>
      <section class="glass-strong">
        <h2>Waiting on you</h2>
        <motion.button
          v-for="(d, i) in work.inbox"
          :key="d.stage_id"
          class="row"
          :initial="{ opacity: 0, y: 8 }"
          :animate="{ opacity: 1, y: 0 }"
          :transition="{ delay: i * 0.04 }"
          @click="router.push(`/documents/${d.document_ref}`)"
        >
          <b>{{ d.title }}</b>
          <span>{{ d.stage_name }} · {{ d.document_ref }}</span>
        </motion.button>
        <p v-if="!work.inbox.length" class="empty">No approvals waiting.</p>
      </section>
      <section class="glass-strong">
        <h2>Ready to publish</h2>
        <motion.button
          v-for="d in work.ready_to_publish"
          :key="d.document_ref"
          class="row"
          @click="router.push(`/documents/${d.document_ref}`)"
        >
          <b>{{ d.title }}</b>
          <span>{{ d.document_ref }} · v{{ d.version_label }}</span>
        </motion.button>
        <p v-if="!work.ready_to_publish.length" class="empty">None approved and waiting.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.work { padding: 8px 8px 32px; }
h1 { margin: 0; font-family: var(--font-display); letter-spacing: -0.04em; color: var(--ink); }
.lede { color: var(--muted); margin: 6px 0 18px; }
.notices { border-radius: 24px; padding: 16px; margin-bottom: 14px; display: flex; flex-direction: column; gap: 8px; }
.hint { margin: 0 0 4px; color: var(--muted); font-size: 0.8rem; }
.unread { box-shadow: inset 3px 0 0 var(--teal); }
.cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
section { border-radius: 24px; padding: 16px; display: flex; flex-direction: column; gap: 8px; }
h2 { margin: 0 0 6px; font-size: 0.95rem; font-family: var(--font-display); }
.row {
  text-align: left;
  border-radius: 16px;
  padding: 12px;
  background: var(--surface-soft);
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.row span { color: var(--muted); font-size: 0.78rem; }
.empty { color: var(--muted); font-size: 0.85rem; }
@media (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
</style>
