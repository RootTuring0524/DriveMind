<script setup lang="ts">
import Cockpit from './views/Cockpit.vue'
import CockpitV2 from './v2/CockpitV2.vue'

const v2 = window.location.pathname.replace(/\/$/, '') === '/v2'
</script>

<template>
  <CockpitV2 v-if="v2" />
  <Cockpit v-else />
</template>
