import { ref } from 'vue'
import { errorMessage, post, type ClientEvent, type V2 } from './api'

type Dispatch = V2['MusicDispatch-Output']
type Status = V2['MusicPlayerReceipt-Input']['status']

export function musicPlayer(session: string, player: string, send: (event: ClientEvent) => boolean) {
  const state = ref<V2['MusicPlayerState-Output']>()
  const pending = ref('')
  const error = ref('')
  const audio = new Audio()
  audio.preload = 'auto'
  let target = ''
  let sequence = 0
  let playing: Dispatch | undefined
  let command: Dispatch | undefined
  let timer: number | undefined
  let playbackGeneration = 0

  function receive(observed: V2['MusicPlayerState-Output']) {
    if (observed.session_id !== session || (state.value && observed.revision < state.value.revision)) return
    if (observed.last_receipt && observed.last_receipt.target.playback_id !== target) return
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
    const sent = send({
      type: 'music_player_receipt', session_id: session, target: dispatch.target,
      command_id: dispatch.command_id, sequence: sequence++, timestamp: new Date().toISOString(), status,
      position_ms: Number.isFinite(audio.currentTime) ? Math.round(audio.currentTime * 1000) : null,
      error: status === 'error' ? { code: 'playback_error', message: '浏览器无法播放此音频。' } : null,
    })
    if (!sent) throw new Error('连接已断开，播放器回执未送达。')
  }

  audio.addEventListener('ended', () => {
    if (!playing) return
    try { receipt(playing, 'ended') } catch (cause) { error.value = errorMessage(cause) }
    playing = undefined
  })
  audio.addEventListener('error', () => {
    if (!playing) return
    try { receipt(playing, 'error') } catch (cause) { error.value = errorMessage(cause) }
    playing = undefined
  })

  function load(asset: string) {
    return new Promise<void>((resolve, reject) => {
      const events = new AbortController()
      const finish = (success: boolean) => {
        window.clearTimeout(deadline)
        events.abort()
        if (success) resolve()
        else reject(new Error('音频加载失败。'))
      }
      const deadline = window.setTimeout(() => finish(false), 8000)
      audio.addEventListener('loadeddata', () => finish(true), { signal: events.signal })
      audio.addEventListener('error', () => finish(false), { signal: events.signal })
      audio.src = `/api/v2/music/assets/${encodeURIComponent(asset)}?session_id=${encodeURIComponent(session)}`
      audio.load()
    })
  }

  async function apply(dispatch: Dispatch) {
    if (dispatch.session_id !== session || dispatch.target.player_id !== player || command) {
      throw new Error('播放器指令不属于当前会话，或前一条指令待确认。')
    }
    command = dispatch
    pending.value = '等待播放器实际回执…'
    error.value = ''
    const generation = playbackGeneration
    const action = dispatch.command.action
    try {
      if (action === 'play') {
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
        command = undefined
        pending.value = ''
        return
      }
    }
    timer = window.setTimeout(() => {
      if (command?.command_id !== dispatch.command_id) return
      error.value = '服务未确认播放回执。'
      pending.value = ''
      command = undefined
    }, 5000)
  }

  async function control(action: V2['MusicControlRequest']['command']) {
    if (command || pending.value) return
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

  function disconnect() {
    playbackGeneration += 1
    audio.pause()
    audio.removeAttribute('src')
    audio.load()
    playing = undefined
    command = undefined
    pending.value = ''
    state.value = undefined
    target = ''
    sequence = 0
    window.clearTimeout(timer)
  }

  return { state, pending, error, receive, apply, control, disconnect }
}
