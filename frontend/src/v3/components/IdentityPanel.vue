<script setup lang="ts">
/** Simulated occupant identity, local recovery and explicit preferences (INT-06).
 * The recovery capability is treated as a secret: it is only ever shown to the user
 * once at enrolment, never logged, never embedded in URLs, drawers or screenshots.
 * "local_simulated" identity is labelled as simulated — never as driver
 * authentication. Restored tasks arrive safely paused and require re-authorisation. */
import { computed, ref, watch } from 'vue'
import type { components } from '../contracts'

type Preferences = components['schemas']['Preferences']
type Task = components['schemas']['TaskRecord']

const props = defineProps<{
  busy: boolean
  enrolled: boolean
  speaker: 'driver' | 'passenger'
  preferences: Preferences | null
  recoverableTasks: Task[]
}>()
const emit = defineEmits<{
  enroll: [speaker: 'driver' | 'passenger']
  restore: [recoveryKey: string]
  revoke: []
  'pref-save': [values: Preferences]
  'pref-clear': []
}>()

const recoveryInput = ref('')
const musicGenre = ref('')
const comfortTemp = ref<number | ''>('')

// Saved preferences backfill the inputs so the occupant edits what exists
// instead of silently overwriting it.
watch(() => props.preferences, prefs => {
  if (!prefs) return
  if (prefs.music_genre != null && musicGenre.value === '') musicGenre.value = prefs.music_genre
  if (prefs.comfort_temperature_c != null && comfortTemp.value === '') comfortTemp.value = prefs.comfort_temperature_c
}, { immediate: true })
const justIssuedKey = ref('')
const confirmRevoke = ref(false)

const canEnroll = computed(() => !props.enrolled)
const prefFilled = computed(() =>
  (musicGenre.value.trim().length > 0) || (comfortTemp.value !== '' && comfortTemp.value !== null))

function enroll() {
  emit('enroll', props.speaker)
}
function savePrefs() {
  const values: Preferences = {
    ...(musicGenre.value.trim() ? { music_genre: musicGenre.value.trim() } : {}),
    ...(comfortTemp.value !== '' && comfortTemp.value !== null ? { comfort_temperature_c: Number(comfortTemp.value) } : {}),
  }
  emit('pref-save', values)
}
</script>

<template>
  <div class="tcard" data-testid="identity-panel" style="margin-top:4px">
    <div class="th"><b>身份与偏好(本地模拟)</b>
      <span class="tstate" :class="enrolled ? 'completed' : 'done'">{{ enrolled ? `${speaker === 'driver' ? '主驾' : '副驾'}身份已登记` : '未登记' }}</span></div>

    <div v-if="!enrolled" class="rops">
      <button type="button" class="pill-btn" :disabled="busy || !canEnroll" data-testid="identity-enroll"
              title="仅限全新空会话;恢复能力只显示一次,请妥善保存"
              @click="enroll">登记{{ speaker === 'driver' ? '主驾' : '副驾' }}本地身份</button>
      <small style="color:var(--ink-3)">模拟乘员身份,非真实驾驶员认证</small>
    </div>

    <template v-else>
      <div class="ctrl-row" style="margin-top:4px">
        <input v-model="recoveryInput" data-testid="recovery-key-input" placeholder="粘贴恢复能力(recovery key)"
               style="flex:1;background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)"
               autocomplete="off">
        <button type="button" class="pill-btn" :disabled="busy || !recoveryInput.trim()" data-testid="identity-restore"
                @click="emit('restore', recoveryInput.trim())">恢复</button>
      </div>
      <small style="color:var(--ink-3)">恢复开启全新会话;未完成任务进入安全暂停,旧确认不可复用,写入需重新授权。</small>

      <div class="ctrl-row" style="margin-top:6px">
        <input v-model="musicGenre" data-testid="pref-music" placeholder="音乐偏好(显式保存)"
               style="flex:1;background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
        <input v-model.number="comfortTemp" data-testid="pref-temp" type="number" min="16" max="30"
               placeholder="舒适温度" style="width:88px;background:var(--panel-deep);border:1px solid var(--line);border-radius:8px;padding:6px 10px;color:var(--ink)">
        <button type="button" class="pill-btn" :disabled="busy || !prefFilled" data-testid="pref-save"
                @click="savePrefs">保存</button>
        <button type="button" class="pill-btn" :disabled="busy" data-testid="pref-clear" @click="emit('pref-clear'); musicGenre=''; comfortTemp=''">清除</button>
      </div>
      <small v-if="preferences && (preferences.music_genre || preferences.comfort_temperature_c != null)" data-testid="pref-current">
        当前偏好:{{ preferences.music_genre ?? '音乐未设' }} · 舒适温度 {{ preferences.comfort_temperature_c ?? '未设' }}
      </small>

      <div v-if="confirmRevoke" class="rops">
        <small style="color:var(--danger)">撤销后恢复能力与本地档案授权失效,历史仅可查看。确认撤销?</small>
        <button type="button" class="pill-btn" :disabled="busy" data-testid="identity-revoke-confirm" @click="emit('revoke'); confirmRevoke = false">确认撤销</button>
        <button type="button" class="pill-btn" @click="confirmRevoke = false">取消</button>
      </div>
      <div v-else class="rops">
        <button type="button" class="pill-btn" :disabled="busy" data-testid="identity-revoke" @click="confirmRevoke = true">撤销身份授权</button>
      </div>
    </template>
  </div>
</template>
