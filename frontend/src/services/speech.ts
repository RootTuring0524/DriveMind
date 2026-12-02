import { ref } from 'vue'
import { errorMessage, post, request, type ClientEvent, type V2 } from '../v2/api'

const limit = 5 * 1024 * 1024
const recordingMs = 29_000
const formats = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus']
type Capture = { id: string; recorder?: MediaRecorder; stream?: MediaStream; upload?: AbortController; timer?: number }

export function voiceSession(session: string, send: (event: ClientEvent) => boolean,
                             onTranscript: (text: string, id: string) => void) {
  const recording = ref(false)
  const transcribing = ref(false)
  const speaking = ref(false)
  const notice = ref('')
  let active: Capture | undefined
  let current: { reply: V2['SpokenReply']; sequence: number } | undefined

  function announce(status: V2['PlaybackReceipt-Input']['status']) {
    if (!current) return
    const sent = send({
      type: 'playback_receipt', session_id: session, playback_id: current.reply.playback_id,
      sequence: current.sequence++, timestamp: new Date().toISOString(), status,
      error: status === 'error' ? { code: 'playback_error', message: '浏览器无法播报。' } : null,
    })
    if (!sent) notice.value = '连接已断开，语音回执未送达。'
  }

  function stopSpeaking(action: 'stop' | 'interrupt') {
    if (!current) return
    const playback = current.reply.playback_id
    announce(action === 'stop' ? 'stopped' : 'interrupted')
    current = undefined
    speaking.value = false
    window.speechSynthesis.cancel()
    void post('/speech/playback/control', { session_id: session, playback_id: playback, action }).catch(cause => {
      notice.value = errorMessage(cause)
    })
  }

  function speak(reply: V2['SpokenReply']) {
    if (!window.speechSynthesis || typeof SpeechSynthesisUtterance === 'undefined') {
      notice.value = '此浏览器不支持本机播报。'
      return
    }
    stopSpeaking('interrupt')
    notice.value = ''
    const speech = new SpeechSynthesisUtterance(reply.spoken_text)
    speech.lang = 'zh-CN'
    const local = window.speechSynthesis.getVoices().filter(voice => voice.localService)
    const voice = local.find(voice => voice.lang.toLowerCase().startsWith('zh'))
    if (!voice) {
      notice.value = '本机未找到中文语音，请在系统中安装中文语音包。'
      return
    }
    speech.voice = voice
    current = { reply, sequence: 0 }
    speaking.value = true
    speech.onstart = () => {
      if (current?.reply === reply) announce('started')
    }
    speech.onend = () => {
      if (current?.reply !== reply) return
      announce('completed')
      current = undefined
      speaking.value = false
    }
    speech.onerror = () => {
      if (current?.reply !== reply) return
      announce('error')
      current = undefined
      speaking.value = false
      notice.value = '本机语音播报失败。'
    }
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

  return { recording, transcribing, speaking, notice, start, finish, cancel, speak, stopSpeaking }
}
