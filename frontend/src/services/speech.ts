import { ref } from 'vue'
import { errorMessage, post, request, type ClientEvent, type V2 } from '../v2/api'
import { hostDetails } from '../v2/host'

const limit = 5 * 1024 * 1024
const playbackLimit = 2 * 1024 * 1024
const recordingMs = 29_000
const formats = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus']
type Capture = { id: string; recorder?: MediaRecorder; stream?: MediaStream; upload?: AbortController; timer?: number }

type PlaybackMode = 'local' | 'cloud' | 'disabled'
type Playback = { reply: V2['SpokenReply']; sequence: number; started: boolean; cleanup: () => void }
type PlaybackStatus = V2['PlaybackReceipt-Input']['status']

function playbackMode(): PlaybackMode {
  const configured = hostDetails()?.playback ?? import.meta.env.VITE_SPEECH_PLAYBACK_MODE
  if (configured === 'local' || configured === 'cloud') return configured
  const mode = import.meta.env.VITE_DRIVEMIND_MODE
  if (configured || (mode && mode !== 'dev' && mode !== 'contest')) return 'disabled'
  return 'local'
}

async function cloudAudio(session: string, id: string, signal: AbortSignal) {
  const response = await fetch(`/api/v2/speech/playback/${encodeURIComponent(id)}/audio?session_id=${encodeURIComponent(session)}`, {
    cache: 'no-store', signal,
  })
  if (response.status === 404) throw new Error('云播报接口尚未装配。')
  if (!response.ok || !response.body || response.headers.get('content-type')?.split(';')[0] !== 'audio/mpeg') {
    throw new Error('云播报音频不可用，可继续查看文字。')
  }
  const reader = response.body.getReader()
  const chunks: ArrayBuffer[] = []
  let size = 0
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > playbackLimit) throw new Error('云播报音频超过 2 MiB。')
      chunks.push(Uint8Array.from(value).buffer)
    }
  } finally {
    void reader.cancel().catch(() => {})
  }
  if (!size) throw new Error('云播报未返回音频。')
  return URL.createObjectURL(new Blob(chunks, { type: 'audio/mpeg' }))
}

export function voiceSession(session: string, send: (event: ClientEvent) => boolean,
                             onTranscript: (text: string, id: string) => void,
                             musicAudible: () => boolean = () => false, mode = playbackMode()) {
  const recording = ref(false)
  const transcribing = ref(false)
  const speaking = ref(false)
  const notice = ref('')
  let active: Capture | undefined
  let current: Playback | undefined

  function announce(playback: Playback, status: PlaybackStatus) {
    if (current !== playback) return
    const sent = send({
      type: 'playback_receipt', session_id: session, playback_id: playback.reply.playback_id,
      sequence: playback.sequence++, timestamp: new Date().toISOString(), status,
      error: status === 'error' ? { code: 'playback_error', message: '浏览器无法播报。' } : null,
    })
    if (!sent) notice.value = '连接已断开，语音回执未送达。'
  }

  function releasePlayback() {
    const playback = current
    current = undefined
    speaking.value = false
    playback?.cleanup()
  }

  function stopSpeaking(action: 'stop' | 'interrupt') {
    const playback = current
    if (!playback) return
    announce(playback, action === 'stop' ? 'stopped' : 'interrupted')
    releasePlayback()
    void post('/speech/playback/control', { session_id: session, playback_id: playback.reply.playback_id, action })
      .catch(cause => { if (!current && !active) notice.value = errorMessage(cause) })
  }

  function started(playback: Playback) {
    if (current !== playback || playback.started) return
    playback.started = true
    announce(playback, 'started')
  }

  function completed(playback: Playback) {
    if (current !== playback || !playback.started) return
    announce(playback, 'completed')
    releasePlayback()
  }

  function failed(playback: Playback, message: string) {
    if (current !== playback) return
    announce(playback, 'error')
    releasePlayback()
    notice.value = message
  }

  function speakCloud(reply: V2['SpokenReply']) {
    const controller = new AbortController()
    const audio = new Audio()
    let url: string | undefined
    const timeout = window.setTimeout(() => failed(playback, '云播报加载超时。'), 24_000)
    const playback: Playback = { reply, sequence: 0, started: false, cleanup: () => {
      controller.abort()
      window.clearTimeout(timeout)
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
      if (url) URL.revokeObjectURL(url)
    } }
    current = playback
    speaking.value = true
    audio.addEventListener('playing', event => {
      if (!event.isTrusted) return
      window.clearTimeout(timeout)
      started(playback)
    }, { signal: controller.signal })
    audio.addEventListener('ended', event => {
      if (event.isTrusted && audio.ended) completed(playback)
    }, { signal: controller.signal })
    audio.addEventListener('error', event => {
      if (event.isTrusted && audio.error) failed(playback, '浏览器无法播放云播报音频。')
    }, { signal: controller.signal })
    void cloudAudio(session, reply.playback_id, controller.signal).then(source => {
      if (current !== playback) {
        URL.revokeObjectURL(source)
        return
      }
      url = source
      audio.src = source
      return audio.play()
    }).catch(cause => failed(playback, errorMessage(cause)))
    return true
  }

  function speak(reply: V2['SpokenReply']) {
    if (active || musicAudible()) {
      notice.value = '请先结束录音或暂停音乐。'
      return false
    }
    stopSpeaking('interrupt')
    notice.value = ''
    if (mode === 'cloud') return speakCloud(reply)
    if (mode === 'disabled') {
      notice.value = '未启用语音播报，可继续查看文字。'
      return false
    }
    if (!window.speechSynthesis || typeof SpeechSynthesisUtterance === 'undefined') {
      notice.value = '此浏览器不支持本机播报。'
      return false
    }
    const speech = new SpeechSynthesisUtterance(reply.spoken_text)
    speech.lang = 'zh-CN'
    const voice = window.speechSynthesis.getVoices()
      .find(voice => voice.localService && voice.lang.toLowerCase().startsWith('zh'))
    if (!voice) {
      notice.value = '本机未找到中文语音，请在系统中安装中文语音包。'
      return false
    }
    speech.voice = voice
    const playback: Playback = { reply, sequence: 0, started: false, cleanup: () => {
      speech.onstart = speech.onend = speech.onerror = null
      window.speechSynthesis.cancel()
    } }
    current = playback
    speaking.value = true
    speech.onstart = () => started(playback)
    speech.onend = () => completed(playback)
    speech.onerror = () => failed(playback, '本机语音播报失败。')
    window.speechSynthesis.speak(speech)
    return true
  }

  function release(capture: Capture) {
    window.clearTimeout(capture.timer)
    capture.stream?.getTracks().forEach(track => track.stop())
  }

  function cancel() {
    const capture = active
    if (!capture) return
    active = undefined
    capture.upload?.abort()
    if (capture.recorder?.state === 'recording') capture.recorder.stop()
    release(capture)
    recording.value = false
    transcribing.value = false
    notice.value = ''
    if (capture.upload) {
      void post('/speech/transcriptions/cancel', { session_id: session, recording_id: capture.id }).catch(() => {})
    }
  }

  async function start() {
    if (active) return
    if (musicAudible()) {
      notice.value = '请先暂停音乐，以免音乐进入录音。'
      return
    }
    notice.value = ''
    stopSpeaking('interrupt')
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      notice.value = '此浏览器无法使用麦克风，请使用文字输入。'
      return
    }
    const format = formats.find(item => MediaRecorder.isTypeSupported(item))
    if (!format) {
      notice.value = '此浏览器没有可用录音格式，请使用文字输入。'
      return
    }
    const capture: Capture = { id: crypto.randomUUID() }
    active = capture
    notice.value = '等待麦克风授权…'
    try {
      capture.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true }, video: false })
      if (active !== capture) {
        release(capture)
        return
      }
      const recorder = new MediaRecorder(capture.stream, { mimeType: format, audioBitsPerSecond: 64000 })
      capture.recorder = recorder
      const chunks: Blob[] = []
      let size = 0
      const started = performance.now()
      recorder.ondataavailable = event => {
        size += event.data.size
        if (size > limit) {
          cancel()
          notice.value = '录音超过 5 MiB，请缩短录音。'
        } else if (active === capture) chunks.push(event.data)
      }
      recorder.onerror = () => {
        cancel()
        notice.value = '录音过程中出现错误，请使用文字。'
      }
      recorder.onstop = async () => {
        release(capture)
        if (active !== capture) return
        recording.value = false
        const mime = format.startsWith('audio/webm') ? 'audio/webm' : 'audio/ogg'
        const audio = new Blob(chunks, { type: mime })
        if (audio.size === 0) {
          cancel()
          notice.value = '未捕获到录音，请重试或使用文字。'
          return
        }
        const metadata: V2['AudioUpload'] = {
          session_id: session, recording_id: capture.id, mime_type: mime, size_bytes: audio.size,
          duration_ms: Math.min(30_000, Math.max(1, Math.round(performance.now() - started))),
        }
        const form = new FormData()
        form.set('metadata', JSON.stringify(metadata))
        form.set('audio', audio, mime === 'audio/webm' ? 'recording.webm' : 'recording.ogg')
        transcribing.value = true
        capture.upload = new AbortController()
        const deadline = window.setTimeout(() => capture.upload?.abort(new Error('转写超时，请使用文字。')), 24_000)
        try {
          const result = await request<V2['SpeechEvent-Output']>('/speech/transcriptions', {
            method: 'POST', body: form, signal: capture.upload.signal,
          })
          if (active !== capture || result.recording_id !== capture.id || result.session_id !== session) return
          if ((result.status === 'final' || result.status === 'low_confidence') && result.text) {
            onTranscript(result.text, result.recording_id)
            notice.value = result.status === 'low_confidence' ? '识别置信度较低，请核对转写。' : '请核对或编辑转写，再发送。'
          } else {
            notice.value = result.error?.message ?? '没有可用转写，请使用文字。'
          }
        } catch (cause) {
          if (active === capture) notice.value = errorMessage(cause)
        } finally {
          window.clearTimeout(deadline)
          if (active === capture) {
            active = undefined
            transcribing.value = false
          }
        }
      }
      recorder.start(250)
      recording.value = true
      notice.value = ''
      capture.timer = window.setTimeout(finish, recordingMs)
    } catch (cause) {
      if (active !== capture) return
      cancel()
      notice.value = cause instanceof DOMException && cause.name === 'NotAllowedError'
        ? '麦克风权限被拒绝，仍可使用文字。' : '无法打开麦克风，请检查设备或使用文字。'
    }
  }

  function finish() {
    if (active?.recorder?.state === 'recording') active.recorder.stop()
  }

  return { recording, transcribing, speaking, notice, start, finish, cancel, speak, stopSpeaking, disconnect: () => {
    cancel()
    releasePlayback()
  } }
}
