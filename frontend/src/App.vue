<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Cockpit from './views/Cockpit.vue'
import CockpitV2 from './v2/CockpitV2.vue'
import { post } from './v2/api'
import { readHost, type HostDetails } from './v2/host'

const v2 = window.location.pathname.replace(/\/$/, '') === '/v2'
const host = ref<HostDetails>()
const session = ref('')
const token = ref('')
const busy = ref(v2)
const notice = ref('')
const ready = ref(false)

async function connect() {
  host.value = await readHost()
  if (host.value?.authenticated) session.value = (await post<{ session_id: string }>('/host/session', {})).session_id
  ready.value = true
}

onMounted(async () => {
  if (!v2) return
  try { await connect() } catch (error) {
    notice.value = error instanceof Error ? error.message : '座舱无法连接。'
  } finally { busy.value = false }
})

async function signIn() {
  if (busy.value || !token.value) return
  busy.value = true
  notice.value = ''
  try {
    await post('/host/login', { token: token.value })
    await connect()
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '登录失败。'
  } finally {
    token.value = ''
    busy.value = false
  }
}

async function signOut() {
  notice.value = ''
  try {
    await post('/host/logout', {})
    session.value = ''
    await connect()
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '退出失败。'
  }
}
</script>

<template>
  <Cockpit v-if="!v2" />
  <template v-else-if="ready && (!host || session)">
    <CockpitV2 :key="session" :session-id="session || undefined" :music-enabled="host?.music ?? true"
      :formal="!!host" @logout="signOut" />
    <p v-if="notice" class="s2-host-status" role="status">{{ notice }}</p>
  </template>
  <main v-else class="s2-host-status">
    <h1>DriveMind 智能座舱</h1>
    <form v-if="host" @submit.prevent="signIn">
      <label for="host-token">座舱访问凭据</label>
      <input id="host-token" v-model="token" type="password" autocomplete="current-password" maxlength="256" required />
      <button type="submit" :disabled="busy">登录</button>
    </form>
    <p role="status">{{ notice || (busy ? '正在连接座舱服务…' : '') }}</p>
  </main>
</template>

<style scoped>
.s2-host-status { max-width: 32rem; margin: 4rem auto; padding: 1.5rem; }
.s2-host-status form { display: grid; gap: 0.75rem; }
</style>
