<script setup lang="ts">
import { motion } from 'motion-v'
</script>

<template>
  <div class="seal" aria-hidden="true">
    <motion.svg
      viewBox="0 0 240 200"
      class="seal__svg"
      :animate="{ transform: ['translateY(0px)', 'translateY(-8px)', 'translateY(0px)'] }"
      :transition="{ duration: 5.4, repeat: Infinity, ease: 'easeInOut' }"
    >
      <ellipse cx="120" cy="176" rx="62" ry="10" fill="rgba(15,118,110,0.12)" />
      <motion.rect
        x="62"
        y="36"
        width="96"
        height="122"
        rx="16"
        fill="rgba(255,255,255,0.42)"
        stroke="rgba(15,118,110,0.18)"
        :animate="{ transform: ['rotate(-8deg)', 'rotate(-5deg)', 'rotate(-8deg)'] }"
        :transition="{ duration: 6.2, repeat: Infinity, ease: 'easeInOut' }"
        style="transform-origin: 110px 97px"
      />
      <motion.rect
        x="76"
        y="24"
        width="96"
        height="122"
        rx="16"
        fill="rgba(255,255,255,0.92)"
        stroke="rgba(15,118,110,0.28)"
        :animate="{ transform: ['translateY(0px)', 'translateY(5px)', 'translateY(0px)'] }"
        :transition="{ duration: 4.6, repeat: Infinity, ease: 'easeInOut' }"
      />
      <path d="M94 54h52M94 70h38M94 86h46M94 102h28" stroke="#0f766e" stroke-width="3" stroke-linecap="round" opacity="0.42" />
      <motion.circle
        cx="156"
        cy="124"
        r="22"
        fill="#14b8a6"
        :animate="{ transform: ['scale(1)', 'scale(1.07)', 'scale(1)'] }"
        :transition="{ duration: 3.2, repeat: Infinity, ease: 'easeInOut' }"
        style="transform-origin: 156px 124px"
      />
      <path d="M148 124l5 5 11-12" fill="none" stroke="white" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" />
      <motion.circle
        cx="48"
        cy="58"
        r="3.2"
        fill="#5eead4"
        :animate="{ opacity: [0.35, 1, 0.35], transform: ['translateY(0px)', 'translateY(-6px)', 'translateY(0px)'] }"
        :transition="{ duration: 3.8, repeat: Infinity, ease: 'easeInOut' }"
      />
      <motion.circle
        cx="198"
        cy="46"
        r="2.4"
        fill="#0f766e"
        :animate="{ opacity: [0.2, 0.9, 0.2], transform: ['translateY(0px)', 'translateY(5px)', 'translateY(0px)'] }"
        :transition="{ duration: 4.4, repeat: Infinity, ease: 'easeInOut', delay: 0.6 }"
      />
      <motion.path
        d="M204 88c6 2 8 8 6 12"
        fill="none"
        stroke="#14b8a6"
        stroke-width="2"
        stroke-linecap="round"
        :animate="{ opacity: [0.2, 0.8, 0.2] }"
        :transition="{ duration: 3.6, repeat: Infinity, ease: 'easeInOut' }"
      />
    </motion.svg>
  </div>
</template>

<style scoped>
.seal {
  width: 240px;
  height: 200px;
  pointer-events: none;
}
.seal__svg {
  width: 100%;
  height: 100%;
  filter: drop-shadow(0 22px 36px rgba(15, 118, 110, 0.18));
}
</style>
