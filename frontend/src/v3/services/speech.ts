/** Browser-side speech capabilities. Cloud ASR/TTS is preferred; these helpers are the
 * explicit fallbacks whose engine label is shown in the UI, never presented as cloud output. */

export type SpeakEngine = 'cloud' | 'browser'

interface RecognitionResultLike {
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>
  resultIndex: number
}

interface RecognitionLike extends EventTarget {
  lang: string
  interimResults: boolean
  maxAlternatives: number
  continuous: boolean
  start(): void
  stop(): void
  abort(): void
  onresult: ((event: RecognitionResultLike) => void) | null
  onerror: ((event: { error?: string }) => void) | null
  onend: (() => void) | null
}

type RecognitionCtor = new () => RecognitionLike

function recognitionCtor(): RecognitionCtor | null {
  const scope = window as unknown as Record<string, RecognitionCtor | undefined>
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null
}

export const browserTtsAvailable = typeof window.speechSynthesis?.speak === 'function'
export const browserAsrAvailable = recognitionCtor() !== null

export function browserSpeak(text: string, onEnd?: () => void): void {
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'zh-CN'
  if (onEnd) utterance.onend = onEnd
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(utterance)
}

export function stopBrowserSpeak(): void {
  window.speechSynthesis?.cancel()
}

/** Live microphone capture uploaded to the cloud ASR endpoint as one file. */
export interface Recorder {
  stop(): Promise<{ blob: Blob; format: string }>
  cancel(): void
}

export async function createRecorder(): Promise<Recorder | null> {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') return null
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  } catch {
    return null
  }
  const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find(
    candidate => MediaRecorder.isTypeSupported(candidate),
  )
  const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
  const chunks: Blob[] = []
  recorder.ondataavailable = event => {
    if (event.data.size > 0) chunks.push(event.data)
  }
  recorder.start()
  const finished = new Promise<{ blob: Blob; format: string }>(resolve => {
    recorder.onstop = () => {
      const format = (recorder.mimeType ?? mime ?? 'audio/webm').split(';')[0]
      resolve({ blob: new Blob(chunks, { type: format }), format: format.split('/')[1] ?? 'webm' })
    }
  })
  return {
    stop: async () => {
      // The native stop triggers dataavailable+stop; awaiting `finished` before it deadlocks.
      if (recorder.state !== 'inactive') recorder.stop()
      const result = await finished
      stream.getTracks().forEach(track => track.stop())
      return result
    },
    cancel: () => {
      if (recorder.state !== 'inactive') recorder.stop()
      stream.getTracks().forEach(track => track.stop())
    },
  }
}

/** One-shot live recognition via the browser engine; resolves the final transcript. */
export function browserRecognize(): Promise<{ transcript: string } | null> {
  const Ctor = recognitionCtor()
  if (!Ctor) return Promise.resolve(null)
  return new Promise(resolve => {
    const recognition = new Ctor()
    let transcript = ''
    let settled = false
    const finish = (value: { transcript: string } | null) => {
      if (!settled) {
        settled = true
        resolve(value)
      }
    }
    recognition.lang = 'zh-CN'
    recognition.interimResults = true
    recognition.maxAlternatives = 1
    recognition.continuous = false
    recognition.onresult = event => {
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        if (event.results[i].isFinal) transcript += event.results[i][0].transcript
      }
    }
    recognition.onerror = event => {
      recognition.abort()
      finish(event.error === 'aborted' && transcript ? { transcript } : null)
    }
    recognition.onend = () => finish(transcript ? { transcript } : null)
    try {
      recognition.start()
    } catch {
      finish(null)
    }
  })
}
