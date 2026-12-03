import { ref } from 'vue'
import { errorMessage, post, request, type ClientEvent, type V2 } from './api'

type Dispatch = V2['MusicDispatch-Output']
type Status = V2['MusicPlayerReceipt-Input']['status']

export function musicPlayer(session: string, player: string, send: (event: ClientEvent) => boolean) {
  const state = ref<V2['MusicPlayerState-Output']>()
  const pending = ref('')
  const bound = ref(false)
  const current = ref(false)
  const error = ref('')
  const audio = new Audio()
  audio.preload = 'auto'
  let target = ''
  let sequence = 0
  let playing: Dispatch | undefined
  let command: Dispatch | undefined
  let timer: number | undefined
  let playbackGeneration = 0
  let loading: AbortController | undefined
  let expected: V2['MusicPlayerReceipt-Input'] | undefined

  async function refresh() {
    if (!bound.value) return
    const generation = playbackGeneration
    try {
      const observed = await request<V2['MusicPlayerState-Output']>(`/music/state?session_id=${encodeURIComponent(session)}`)
      if (generation === playbackGeneration && !current.value && !pending.value && !expected && observed.session_id === session
          && observed.revision >= (state.value?.revision ?? 0)) state.value = observed
    } catch (cause) {
      if (generation === playbackGeneration && !current.value) error.value = errorMessage(cause)
    }
  }

  function reconnect() {
    bound.value = true
    void refresh()
  }

  function receive(observed: V2['MusicPlayerState-Output']) {
    const receipt = observed.last_receipt
    if (!bound.value || !expected || !receipt || observed.session_id !== session
        || (state.value && observed.revision <= state.value.revision)
        || receipt.session_id !== expected.session_id || receipt.command_id !== expected.command_id
        || receipt.target.player_id !== player || receipt.target.playback_id !== expected.target.playback_id
        || receipt.target.track_id !== expected.target.track_id
        || receipt.sequence !== expected.sequence || receipt.status !== expected.status
        || receipt.position_ms !== expected.position_ms
        || Date.parse(receipt.timestamp) !== Date.parse(expected.timestamp)) return
    expected = undefined
    window.clearTimeout(timer)
    current.value = true
    state.value = observed
    if (command && observed.last_receipt?.command_id === command.command_id) {
      pending.value = ''
      command = undefined
      window.clearTimeout(timer)
    }
  }

  function receipt(dispatch: Dispatch, status: Status) {
    if (dispatch.target.playback_id !== target) {
      target = dispatch.target.playback_id
      sequence = 0
    }
    const event: V2['MusicPlayerReceipt-Input'] = {
      type: 'music_player_receipt', session_id: session, target: dispatch.target,
      command_id: dispatch.command_id, sequence: sequence++, timestamp: new Date().toISOString(), status,
      position_ms: Number.isFinite(audio.currentTime) ? Math.round(audio.currentTime * 1000) : null,
      error: status === 'error' ? { code: 'playback_error', message: '浏览器无法播放此音频。' } : null,
    }
    if (!send(event)) throw new Error('连接已断开，播放器回执未送达。')
    expected = event
    window.clearTimeout(timer)
    timer = window.setTimeout(() => {
      if (expected !== event) return
      error.value = '服务未确认播放回执，请重新选择曲目。'
      resetAudio()
    }, 5000)
  }

  audio.addEventListener('ended', event => {
    if (!event.isTrusted || !audio.ended || !playing || !bound.value) return
    try { receipt(playing, 'ended') } catch (cause) { error.value = errorMessage(cause) }
    playing = undefined
  })
  audio.addEventListener('error', event => {
    if (!event.isTrusted || !audio.error || !playing || !bound.value) return
    try { receipt(playing, 'error') } catch (cause) { error.value = errorMessage(cause) }
    playing = undefined
  })

  function load(asset: string) {
    return new Promise<void>((resolve, reject) => {
      const events = new AbortController()
      loading = events
      const finish = (success: boolean) => {
        window.clearTimeout(deadline)
        if (loading === events) loading = undefined
        if (success) resolve()
        else reject(new Error('音频加载失败。'))
        events.abort()
      }
      const deadline = window.setTimeout(() => finish(false), 8000)
      audio.addEventListener('loadeddata', () => finish(true), { signal: events.signal })
      audio.addEventListener('error', () => finish(false), { signal: events.signal })
      events.signal.addEventListener('abort', () => {
        window.clearTimeout(deadline)
        reject(new Error('音频加载已取消。'))
      })
      audio.src = `/api/v2/music/assets/${encodeURIComponent(asset)}?session_id=${encodeURIComponent(session)}`
      audio.load()
    })
  }

  async function apply(dispatch: Dispatch) {
    if (!bound.value || dispatch.session_id !== session || dispatch.target.player_id !== player || command || expected
        || dispatch.based_on_revision < (state.value?.revision ?? 0)) {
      throw new Error('播放器指令不属于当前会话，或前一条指令待确认。')
    }
    command = dispatch
    pending.value = '等待播放器实际回执…'
    error.value = ''
    const generation = playbackGeneration
    const action = dispatch.command.action
    try {
      if (action === 'play') {
        if (!current.value || target !== dispatch.target.playback_id || !audio.getAttribute('src')) {
          throw new Error('请重新选择曲目，等待音频加载。')
        }
        const resume = audio.currentTime > 0 && !audio.ended
        await audio.play()
        if (generation !== playbackGeneration) return
        playing = dispatch
        receipt(dispatch, resume ? 'resumed' : 'started')
      } else if (action === 'pause') {
        audio.pause()
        playing = undefined
        receipt(dispatch, 'paused')
      } else {
        playing = undefined
        audio.pause()
        const asset = dispatch.track.asset
        if (!asset) throw new Error('服务没有返回授权音频。')
        await load(asset.asset_id)
        if (generation !== playbackGeneration) return
        receipt(dispatch, 'loaded')
      }
    } catch (cause) {
      if (generation !== playbackGeneration) return
      error.value = errorMessage(cause)
      try {
        receipt(dispatch, 'error')
      } catch {
        resetAudio()
      }
    }
  }

  async function control(action: V2['MusicControlRequest']['command']) {
    if (!bound.value || command || expected || pending.value) return
    if (action.action !== 'select' && !current.value) return
    pending.value = '正在提交播放器指令…'
    error.value = ''
    const generation = playbackGeneration
    try {
      const dispatch = await post<Dispatch>('/music/control', {
        request_id: crypto.randomUUID(), session_id: session, command: action,
      })
      if (generation !== playbackGeneration) return
      await apply(dispatch)
    } catch (cause) {
      if (generation !== playbackGeneration) return
      error.value = errorMessage(cause)
      pending.value = ''
    }
  }

  function resetAudio() {
    playbackGeneration += 1
    loading?.abort()
    loading = undefined
    audio.pause()
    audio.removeAttribute('src')
    audio.load()
    playing = undefined
    command = undefined
    pending.value = ''
    current.value = false
    expected = undefined
    target = ''
    sequence = 0
    window.clearTimeout(timer)
  }

  function disconnect() {
    bound.value = false
    resetAudio()
  }

  return { state, pending, error, bound, current, receive, apply, control, disconnect, reconnect, refresh,
    isAudible: () => Boolean(playing || command || pending.value) }
}
