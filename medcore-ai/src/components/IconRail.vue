<script setup lang="ts">
import { motion } from 'motion-v'

defineProps<{
  active: 'home' | 'chat' | 'systems' | 'search' | 'history'
  dark?: boolean
  initials?: string
}>()

const emit = defineEmits<{
  (e: 'navigate', view: 'home' | 'chat' | 'systems' | 'search' | 'history'): void
  (e: 'toggle-theme'): void
}>()

const items = [
  { id: 'home' as const, label: 'Home', path: 'M12 5v14M5 12h14' },
  { id: 'search' as const, label: 'Search', path: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm10 2-4.35-4.35' },
  { id: 'systems' as const, label: 'Systems', path: 'M4 4h7v7H4V4Zm9 0h7v7h-7V4ZM4 13h7v7H4v-7Zm9 0h7v7h-7v-7Z' },
  { id: 'history' as const, label: 'History', path: 'M12 8v5l3 2M21 12a9 9 0 1 1-9-9' },
]
</script>

<template>
  <aside class="rail" aria-label="Primary">
    <motion.button
      class="rail__logo"
      title="MedCore AI"
      :whileHover="{ scale: 1.06 }"
      :whilePress="{ scale: 0.94 }"
      @click="emit('navigate', 'home')"
    >
      <span class="rail__mark">M</span>
    </motion.button>

    <nav class="rail__nav">
      <motion.button
        v-for="item in items"
        :key="item.id"
        class="rail__btn"
        :class="{ 'is-active': active === item.id }"
        :title="item.label"
        :aria-label="item.label"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('navigate', item.id)"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path :d="item.path" />
        </svg>
      </motion.button>
    </nav>

    <div class="rail__foot">
      <motion.button
        class="rail__btn"
        type="button"
        :title="dark ? 'Switch to light mode' : 'Switch to dark mode'"
        :aria-label="dark ? 'Switch to light mode' : 'Switch to dark mode'"
        :whileHover="{ scale: 1.08 }"
        :whilePress="{ scale: 0.92 }"
        @click="emit('toggle-theme')"
      >
        <svg v-if="dark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
        <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 14.5A8.5 8.5 0 1 1 9.5 3 7 7 0 0 0 21 14.5Z" />
        </svg>
      </motion.button>
      <div class="rail__avatar" :title="initials || 'You'">{{ initials || 'MC' }}</div>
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

.rail__mark {
  letter-spacing: -0.04em;
}

.rail__nav {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
}

.rail__btn {
  width: 44px;
  height: 44px;
  border-radius: 14px;
  color: rgba(231, 255, 250, 0.55);
  display: grid;
  place-items: center;
  transition: color 0.2s ease, background 0.2s ease;
}

.rail__btn svg {
  width: 20px;
  height: 20px;
}

.rail__btn:hover {
  color: #fff;
  background: rgba(255, 255, 255, 0.06);
}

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
}

@media (max-width: 720px) {
  .rail {
    width: 100%;
    height: 64px;
    flex-direction: row;
    border-radius: 22px;
    padding: 0 14px;
    gap: 10px;
  }

  .rail__nav {
    flex-direction: row;
    justify-content: center;
  }

  .rail__foot {
    margin-top: 0;
    flex-direction: row;
  }
}
</style>
