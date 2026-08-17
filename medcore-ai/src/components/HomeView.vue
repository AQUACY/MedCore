<script setup lang="ts">
import { computed } from 'vue'
import { motion } from 'motion-v'
import { systems as fallbackSystems, capabilityPills } from '../data/mock'
import Composer from './Composer.vue'

const props = defineProps<{
  draft: string
  userName: string
  isDark?: boolean
  systems?: {
    system_id: string
    name: string
    short: string
    status: string
    description?: string | null
    accent: string
    connector_ready?: boolean
  }[]
}>()

const emit = defineEmits<{
  (e: 'update:draft', value: string): void
  (e: 'submit', text?: string): void
  (e: 'prompt', value: string): void
  (e: 'open-system', id: string): void
  (e: 'toggle-theme'): void
}>()

const displaySystems = computed(() => {
  if (props.systems?.length) {
    return props.systems.map((s) => ({
      id: s.system_id,
      name: s.name,
      short: s.short,
      status: s.status,
      description: s.description || '',
      accent: s.accent,
    }))
  }
  return fallbackSystems
})

const cardVariants = {
  hidden: { opacity: 0, y: 22 },
  show: (i: unknown) => ({
    opacity: 1,
    y: 0,
    transition: {
      delay: 0.12 + (Number(i) || 0) * 0.08,
      type: 'spring' as const,
      stiffness: 260,
      damping: 22,
    },
  }),
}

function statusLabel(status: string) {
  if (status === 'online') return 'Connected'
  if (status === 'degraded') return 'Degraded'
  if (status === 'offline') return 'Offline'
  return 'Coming soon'
}
</script>

<template>
  <section class="home">
    <header class="home__top">
      <div class="home__brand-row">
        <button class="home__version glass" type="button">
          MedCore AI
          <span class="home__chev">▾</span>
        </button>
        <span class="home__phase glass">Phase 1 · Ticketing + HMS</span>
      </div>
      <div class="home__actions">
        <motion.button
          class="theme-toggle glass"
          type="button"
          :whileHover="{ y: -1 }"
          :whilePress="{ scale: 0.98 }"
          @click="emit('toggle-theme')"
        >
          <span class="theme-toggle__icon">{{ isDark ? '☀' : '☾' }}</span>
          {{ isDark ? 'Light' : 'Dark' }}
        </motion.button>
        <motion.button
          class="home__cta"
          type="button"
          :whileHover="{ y: -1 }"
          :whilePress="{ scale: 0.98 }"
        >
          <span class="home__spark">✦</span>
          Admin
        </motion.button>
      </div>
    </header>

    <motion.div
      class="home__hero"
      :initial="{ opacity: 0, y: 18 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ type: 'spring', stiffness: 220, damping: 24 }"
    >
      <p class="home__hello">Hi {{ userName }},</p>
      <h1 class="home__title">Ready to orchestrate hospital systems?</h1>
      <p class="home__sub">
        Ask in natural language. MedCore AI routes to the right connected application — never the database.
      </p>
    </motion.div>

    <div class="home__cards">
      <motion.button
        v-for="(sys, i) in displaySystems"
        :key="sys.id"
        class="sys-card glass"
        type="button"
        :custom="i"
        :initial="'hidden'"
        :animate="'show'"
        :variants="cardVariants"
        :whileHover="{ y: -4, transition: { duration: 0.2 } }"
        @click="emit('open-system', sys.id)"
      >
        <div class="sys-card__icon" :style="{ background: `${sys.accent}18`, color: sys.accent }">
          <span>{{ sys.short.slice(0, 1) }}</span>
        </div>
        <div class="sys-card__body">
          <div class="sys-card__name">{{ sys.name }}</div>
          <div class="sys-card__desc">{{ sys.description }}</div>
        </div>
        <div class="sys-card__status" :data-status="sys.status">
          <i />
          {{ statusLabel(sys.status) }}
        </div>
      </motion.button>
    </div>

    <div class="home__composer-wrap">
      <div class="home__meta">
        <span>Orchestrator · local preview</span>
        <span>Permissions-aware tools</span>
      </div>
      <Composer
        :model-value="draft"
        placeholder="How many open tickets do I have?"
        @update:model-value="emit('update:draft', $event)"
        @submit="(text: string) => emit('submit', text)"
      />
      <div class="home__pills">
        <motion.button
          v-for="pill in capabilityPills"
          :key="pill.id"
          class="pill"
          type="button"
          :whileHover="{ y: -2 }"
          :whilePress="{ scale: 0.97 }"
          @click="emit('prompt', pill.prompt)"
        >
          {{ pill.label }}
        </motion.button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.home {
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 8px 8px 4px;
  min-height: 0;
}

.home__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 28px;
}

.home__brand-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.home__version,
.home__phase {
  border-radius: 999px;
  padding: 8px 14px;
  font-size: 0.86rem;
  font-weight: 500;
  color: var(--text);
}

.home__chev {
  margin-left: 6px;
  opacity: 0.55;
}

.home__phase {
  color: var(--muted);
}

.home__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.home__cta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border-radius: 999px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 560;
  font-size: 0.88rem;
  box-shadow: var(--shadow-soft);
}

.home__spark {
  color: var(--teal-glow);
}

.home__hero {
  max-width: 720px;
  margin: 0 auto 28px;
  text-align: center;
}

.home__hello {
  margin: 0 0 6px;
  font-size: 1.15rem;
  color: var(--muted);
  font-weight: 500;
}

.home__title {
  margin: 0;
  font-family: var(--font-display);
  font-size: clamp(1.85rem, 3.6vw, 2.55rem);
  line-height: 1.15;
  letter-spacing: -0.03em;
  font-weight: 700;
  color: var(--ink);
}

.home__sub {
  margin: 14px auto 0;
  max-width: 34rem;
  color: var(--muted);
  font-size: 1rem;
  line-height: 1.5;
}

.home__cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  max-width: 920px;
  width: 100%;
  margin: 0 auto auto;
}

.sys-card {
  text-align: left;
  border-radius: var(--radius-lg);
  padding: 18px 16px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 190px;
  transition: box-shadow 0.2s ease;
}

.sys-card:hover {
  box-shadow: var(--shadow);
}

.sys-card__icon {
  width: 42px;
  height: 42px;
  border-radius: 14px;
  display: grid;
  place-items: center;
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 1.05rem;
}

.sys-card__name {
  font-weight: 650;
  font-size: 1rem;
  letter-spacing: -0.01em;
}

.sys-card__desc {
  margin-top: 6px;
  color: var(--muted);
  font-size: 0.86rem;
  line-height: 1.45;
}

.sys-card__status {
  margin-top: auto;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 0.78rem;
  font-weight: 550;
  color: var(--muted);
}

.sys-card__status i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--status-idle);
}

.sys-card__status[data-status='online'] {
  color: var(--teal);
}

.sys-card__status[data-status='online'] i {
  background: var(--teal-bright);
  box-shadow: 0 0 0 4px rgba(20, 184, 166, 0.18);
}

.sys-card__status[data-status='planned'] i {
  background: var(--status-idle);
}

.home__composer-wrap {
  max-width: 820px;
  width: 100%;
  margin: 28px auto 8px;
}

.home__meta {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 0 10px 10px;
  font-size: 0.75rem;
  color: var(--muted);
}

.home__pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
  margin-top: 14px;
}

.pill {
  padding: 9px 14px;
  border-radius: 999px;
  background: var(--pill-bg);
  color: var(--pill-fg);
  font-size: 0.82rem;
  font-weight: 500;
  box-shadow: var(--shadow-soft);
  border: 1px solid var(--glass-border);
}

@media (max-width: 900px) {
  .home__cards {
    grid-template-columns: 1fr;
  }

  .sys-card {
    min-height: 0;
  }
}
</style>
