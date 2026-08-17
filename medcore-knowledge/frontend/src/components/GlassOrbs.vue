<script setup lang="ts">
import { motion } from 'motion-v'
</script>

<template>
  <div class="orbs" aria-hidden="true">
    <motion.span
      class="orb orb--teal"
      :animate="{ transform: ['translate3d(0,0,0) scale(1)', 'translate3d(18px,-28px,0) scale(1.06)', 'translate3d(0,0,0) scale(1)'] }"
      :transition="{ duration: 9, repeat: Infinity, ease: 'easeInOut' }"
    />
    <motion.span
      class="orb orb--sky"
      :animate="{ transform: ['translate3d(0,0,0)', 'translate3d(-22px,16px,0)', 'translate3d(0,0,0)'] }"
      :transition="{ duration: 11, repeat: Infinity, ease: 'easeInOut' }"
    />
    <motion.span
      class="orb orb--warm"
      :animate="{ transform: ['translate3d(0,0,0) scale(1)', 'translate3d(12px,22px,0) scale(0.94)', 'translate3d(0,0,0) scale(1)'] }"
      :transition="{ duration: 13, repeat: Infinity, ease: 'easeInOut' }"
    />
  </div>
</template>

<style scoped>
.orbs {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
}
.orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(2px);
}
.orb--teal {
  width: 280px;
  height: 280px;
  top: 8%;
  left: 6%;
  background: radial-gradient(circle at 35% 35%, rgba(94, 234, 212, 0.55), rgba(20, 184, 166, 0.08) 62%, transparent 72%);
}
.orb--sky {
  width: 220px;
  height: 220px;
  top: 10%;
  right: 8%;
  background: radial-gradient(circle at 40% 30%, rgba(186, 230, 253, 0.55), rgba(125, 211, 252, 0.08) 60%, transparent 72%);
}
.orb--warm {
  width: 260px;
  height: 260px;
  bottom: 4%;
  right: 18%;
  background: radial-gradient(circle at 50% 40%, rgba(253, 230, 198, 0.42), rgba(251, 191, 36, 0.06) 58%, transparent 72%);
}
</style>
