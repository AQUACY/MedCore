<script setup lang="ts">
import { motion } from 'motion-v'
import type { DocumentListItem } from '../lib/api'

const props = defineProps<{ item: DocumentListItem; index?: number }>()

const accessLabel: Record<string, string> = {
  public: 'Open',
  internal: 'Staff',
  restricted: 'Restricted',
  confidential: 'Confidential',
}
</script>

<template>
  <motion.article
    class="card glass-strong"
    :initial="{ opacity: 0, y: 16 }"
    :animate="{ opacity: 1, y: 0 }"
    :transition="{ type: 'spring', visualDuration: 0.4, bounce: 0.06, delay: (props.index || 0) * 0.05 }"
    :whileHover="{ y: -4 }"
  >
    <header>
      <span class="type">{{ item.document_type }}</span>
      <span class="k-status" :class="item.lifecycle_state">{{ item.lifecycle_state.replace('_', ' ') }}</span>
    </header>
    <h3>{{ item.title }}</h3>
    <p class="ref">{{ item.document_ref }} · v{{ item.version || '—' }}</p>
    <p v-if="item.file || item.page" class="loc">
      {{ item.file || item.document_ref }}<template v-if="item.page"> · p.{{ item.page }}</template>
    </p>
    <p v-if="item.snippet" class="snip">{{ item.snippet }}</p>
    <div class="tags">
      <span class="k-chip">{{ item.department }}</span>
      <span class="k-chip access" :class="item.classification">{{ accessLabel[item.classification] || item.classification }}</span>
    </div>
    <footer>
      <span>{{ item.owner_name || 'Unassigned' }}</span>
      <span>{{ item.next_review_date || 'No review date' }}</span>
    </footer>
  </motion.article>
</template>

<style scoped>
.card {
  border-radius: 24px;
  padding: 18px 18px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  cursor: pointer;
  min-height: 188px;
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.type {
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--teal);
}
h3 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.05rem;
  letter-spacing: -0.03em;
  line-height: 1.3;
  color: var(--ink);
}
.ref, footer {
  margin: 0;
  font-size: 0.8rem;
  color: var(--muted);
}
.loc { margin: 0; font-size: 0.72rem; color: var(--teal); font-weight: 600; }
.snip {
  margin: 0;
  font-size: 0.8rem;
  color: var(--muted);
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.tags { display: flex; gap: 6px; flex-wrap: wrap; }
.access.restricted, .access.confidential { color: #be123c; }
footer {
  margin-top: auto;
  display: flex;
  justify-content: space-between;
  padding-top: 8px;
}
</style>
