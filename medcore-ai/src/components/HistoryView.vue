<script setup lang="ts">
import { motion } from 'motion-v'

export type HistoryItem = { id: string; title: string; updated_at?: string | null }
export type HistoryGroup = { label: string; items: HistoryItem[] }

const props = defineProps<{
  groups: HistoryGroup[]
  activeId?: string | null
  loading?: boolean
  isDark?: boolean
}>()

const emit = defineEmits<{
  (e: 'open', id: string): void
  (e: 'new'): void
  (e: 'delete', id: string): void
  (e: 'toggle-theme'): void
}>()
</script>

<template>
  <section class="history">
    <header class="history__top">
      <div>
        <div class="history__kicker">MedCore AI</div>
        <h1 class="history__title">History</h1>
      </div>
      <div class="history__actions">
        <button class="theme-toggle glass" type="button" @click="emit('toggle-theme')">
          <span class="theme-toggle__icon">{{ isDark ? '☀' : '☾' }}</span>
          {{ isDark ? 'Light' : 'Dark' }}
        </button>
        <button class="history__new" type="button" @click="emit('new')">New conversation</button>
      </div>
    </header>

    <div class="history__panel glass-strong">
      <div class="history__label">History</div>

      <div v-if="loading" class="history__empty">Loading conversations…</div>
      <div v-else-if="!groups.length" class="history__empty">
        No conversations yet. Ask MedCore AI something to start one.
      </div>

      <div v-else class="history__groups">
        <div v-for="group in groups" :key="group.label" class="history__group">
          <div class="history__group-label">{{ group.label }}</div>
          <motion.button
            v-for="item in group.items"
            :key="item.id"
            type="button"
            class="history__item"
            :class="{ 'is-active': item.id === activeId }"
            :whileHover="{ x: 2 }"
            :whilePress="{ scale: 0.99 }"
            @click="emit('open', item.id)"
          >
            <span class="history__item-title">{{ item.title }}</span>
            <button
              class="history__delete"
              type="button"
              title="Delete"
              @click.stop="emit('delete', item.id)"
            >
              ×
            </button>
          </motion.button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.history {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
  gap: 16px;
}

.history__top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.history__kicker {
  font-size: 0.78rem;
  color: var(--muted);
  font-weight: 600;
}

.history__title {
  margin: 4px 0 0;
  font-family: var(--font-display);
  font-size: 2rem;
  letter-spacing: -0.04em;
  font-weight: 650;
}

.history__actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.history__new {
  padding: 8px 14px;
  border-radius: 999px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-size: 0.82rem;
  font-weight: 600;
}

.history__panel {
  flex: 1;
  min-height: 0;
  overflow: auto;
  border-radius: var(--radius-xl);
  padding: 22px 22px 28px;
  max-width: 520px;
}

.history__label {
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.14em;
  color: var(--muted);
  font-weight: 650;
  margin-bottom: 18px;
}

.history__empty {
  color: var(--muted);
  font-size: 0.92rem;
  line-height: 1.5;
}

.history__groups {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.history__group-label {
  font-size: 0.78rem;
  color: var(--muted);
  margin-bottom: 8px;
  font-weight: 500;
}

.history__item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  text-align: left;
  padding: 8px 6px;
  border-radius: 10px;
  color: var(--text);
  font-size: 0.98rem;
  font-weight: 500;
}

.history__item:hover,
.history__item.is-active {
  background: var(--surface-hover);
}

.history__item-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history__delete {
  opacity: 0;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  color: var(--muted);
  font-size: 1.05rem;
  line-height: 1;
}

.history__item:hover .history__delete,
.history__item.is-active .history__delete {
  opacity: 1;
}

.history__delete:hover {
  color: var(--text);
  background: var(--surface-soft);
}
</style>
