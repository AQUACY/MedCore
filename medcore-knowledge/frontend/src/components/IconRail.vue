<script setup lang="ts">
import { motion } from 'motion-v'

defineProps<{
  active: string
  dark?: boolean
  initials?: string
  showWork?: boolean
  showCompose?: boolean
  showGovern?: boolean
  unreadWork?: number
}>()

const emit = defineEmits<{
  (e: 'navigate', view: string): void
  (e: 'toggle-theme'): void
}>()
</script>

<template>
  <aside class="rail" aria-label="Primary">
    <motion.button
      class="rail__logo"
      title="MedCore Knowledge"
      :whileHover="{ scale: 1.06 }"
      :whilePress="{ scale: 0.94 }"
      @click="emit('navigate', 'discover')"
    >
      <span class="rail__mark">K</span>
    </motion.button>

    <nav class="rail__nav">
      <motion.button
        class="rail__btn"
        :class="{ 'is-active': active === 'assistant' }"
        title="Assistant"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', 'assistant')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <path d="M12 4a4 4 0 0 1 4 4v1h1a3 3 0 0 1 0 6h-1v1a4 4 0 0 1-8 0v-1H7a3 3 0 0 1 0-6h1V8a4 4 0 0 1 4-4Z" />
          <path d="M9.5 10.5h.01M14.5 10.5h.01" />
        </svg>
      </motion.button>
      <motion.button
        class="rail__btn"
        :class="{ 'is-active': active === 'discover' }"
        title="Discover"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', 'discover')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </svg>
      </motion.button>
      <motion.button
        v-if="showWork"
        class="rail__btn"
        :class="{ 'is-active': active === 'work' }"
        title="My work"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', 'work')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <path d="M8 7h8M8 12h8M8 17h5" />
          <rect x="4" y="4" width="16" height="16" rx="3" />
        </svg>
        <i v-if="unreadWork" class="dot" />
      </motion.button>
      <motion.button
        v-if="showCompose"
        class="rail__btn"
        :class="{ 'is-active': active === 'compose' }"
        title="New document"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', 'compose')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <path d="M12 5v14M5 12h14" />
        </svg>
      </motion.button>
      <motion.button
        class="rail__btn"
        :class="{ 'is-active': active === 'events' }"
        title="Events"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', 'events')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <rect x="4" y="5" width="16" height="16" rx="3" />
          <path d="M8 3v4M16 3v4M4 11h16" />
        </svg>
      </motion.button>
      <motion.button
        v-if="showGovern"
        class="rail__btn"
        :class="{ 'is-active': active === 'governance' }"
        title="Governance"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', 'governance')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <path d="M12 3 4 7v4c0 5 3.4 9.4 8 10 4.6-.6 8-5 8-10V7l-8-4Z" />
        </svg>
      </motion.button>
    </nav>

    <div class="rail__foot">
      <motion.button
        class="rail__btn"
        type="button"
        :title="dark ? 'Light mode' : 'Dark mode'"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('toggle-theme')"
      >
        <svg v-if="dark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
        <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <path d="M21 14.5A8.5 8.5 0 1 1 9.5 3 7 7 0 0 0 21 14.5Z" />
        </svg>
      </motion.button>
      <button type="button" class="rail__avatar" title="Your profile" @click="emit('navigate', 'profile')">{{ initials || 'K' }}</button>
    </div>
  </aside>
</template>

<style scoped>
.rail {
  width: 72px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 18px 0;
  gap: 18px;
  background: linear-gradient(180deg, #0b1f1c 0%, #071412 100%);
  border-radius: 28px;
  box-shadow: 0 20px 50px rgba(7, 20, 18, 0.35);
  color: #e7fffa;
}
.rail__logo {
  width: 42px;
  height: 42px;
  border-radius: 14px;
  background: linear-gradient(145deg, #14b8a6, #0f766e);
  display: grid;
  place-items: center;
  color: white;
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 1.05rem;
  box-shadow: 0 8px 20px rgba(20, 184, 166, 0.35);
}
.rail__nav {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
}
.rail__btn {
  position: relative;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  color: rgba(231, 255, 250, 0.55);
  display: grid;
  place-items: center;
}
.dot {
  position: absolute;
  top: 8px;
  right: 8px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #5eead4;
}
.rail__btn svg { width: 20px; height: 20px; }
.rail__btn:hover { color: #fff; background: rgba(255, 255, 255, 0.06); }
.rail__btn.is-active {
  color: #fff;
  background: rgba(20, 184, 166, 0.22);
  box-shadow: inset 0 0 0 1px rgba(94, 234, 212, 0.35);
}
.rail__foot {
  margin-top: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.rail__avatar {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 0.72rem;
  font-weight: 600;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #99f6e4;
  cursor: pointer;
}
</style>
