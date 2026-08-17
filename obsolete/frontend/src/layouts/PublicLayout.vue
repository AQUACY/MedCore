<template>
  <q-layout view="hHh lpR fFf" class="portal-layout">
    <q-header elevated class="portal-header text-white">
      <q-toolbar>
        <q-toolbar-title class="mc-brand cursor-pointer" @click="$router.push('/')">MedCore</q-toolbar-title>
        <q-btn flat label="Report an Issue" to="/report" />
        <q-btn flat label="MedCore AI" to="/help" />
        <q-btn flat label="Track Ticket" to="/track" />
        <q-space />
        <q-btn outline color="white" label="Support login" to="/login" dense />
      </q-toolbar>
    </q-header>
    <q-page-container>
      <router-view />
    </q-page-container>
  </q-layout>
</template>

<style scoped>
.portal-header {
  background: linear-gradient(90deg, #0f766e, #134e4a 55%, #1e293b);
}
</style>
