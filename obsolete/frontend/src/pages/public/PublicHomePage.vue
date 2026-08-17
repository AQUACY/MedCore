<template>
  <q-page class="mc-page">
    <div class="mc-hero-panel q-mb-xl">
      <div class="text-h4 mc-brand">MedCore Support</div>
      <p class="text-body1 q-mt-sm" style="opacity: 0.92; max-width: 36rem">
        Report a hospital ICT or operational issue. You will get a ticket number and PIN to track progress — no staff login required.
      </p>
      <div class="row q-gutter-sm q-mt-md">
        <q-btn color="white" text-color="teal-9" unelevated size="lg" icon="add" label="Report an Issue" to="/report" />
        <q-btn outline color="white" size="lg" icon="forum" label="Ask MedCore AI" to="/help" />
        <q-btn outline color="white" size="lg" icon="search" label="Track a Ticket" to="/track" />
      </div>
    </div>

    <div class="row q-col-gutter-md">
      <div class="col-12 col-md-3">
        <div class="mc-stat">
          <div class="text-weight-bold">1. Ask AI</div>
          <div class="text-grey-7 q-mt-xs">Optional: get quick checks before filing a ticket.</div>
        </div>
      </div>
      <div class="col-12 col-md-3">
        <div class="mc-stat">
          <div class="text-weight-bold">2. Report</div>
          <div class="text-grey-7 q-mt-xs">Describe the issue and your department. Include your name.</div>
        </div>
      </div>
      <div class="col-12 col-md-3">
        <div class="mc-stat">
          <div class="text-weight-bold">3. Keep number + PIN</div>
          <div class="text-grey-7 q-mt-xs">Use both to track progress — no staff login.</div>
        </div>
      </div>
      <div class="col-12 col-md-3">
        <div class="mc-stat">
          <div class="text-weight-bold">4. Confirm when fixed</div>
          <div class="text-grey-7 q-mt-xs">Close or reopen after support marks it resolved.</div>
        </div>
      </div>
    </div>
  </q-page>
</template>
