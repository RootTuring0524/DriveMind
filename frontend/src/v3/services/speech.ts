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

/** Live microphone capture for the cloud ASR endpoint. Per D-006 the browser records
 * actual 16kHz mono PCM16 WAV: capture at the context rate, resample, then package a
 * standard RIFF/WAV container — no MediaRecorder codec roulette, no server-side ffmpeg. */

export interface Recorder {
  stop(): Promise<{ blob: Blob; format: string; sampleRate: number; durationMs: number } | null>
  cancel(): void
}

const TARGET_SAMPLE_RATE = 16000
/** RIFF/WAVE header size; a blob at or below this has no audio samples. */
export const WAV_HEADER_BYTES = 44

function encodeWav(pcm16: Int16Array, sampleRate: number): Blob {
  const buffer = new ArrayBuffer(WAV_HEADER_BYTES + pcm16.length * 2)
  const view = new DataView(buffer)
  const writeText = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i))
  }
  writeText(0, 'RIFF')
  view.setUint32(4, 36 + pcm16.length * 2, true)
  writeText(8, 'WAVE')
  writeText(12, 'fmt ')
  view.setUint32(16, 16, true) // PCM chunk size
  view.setUint16(20, 1, true) // PCM format
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true) // byte rate
  view.setUint16(32, 2, true) // block align
  view.setUint16(34, 16, true) // bits per sample
  writeText(36, 'data')
  view.setUint32(40, pcm16.length * 2, true)
  let offset = 44
  for (let i = 0; i < pcm16.length; i += 1, offset += 2) view.setInt16(offset, pcm16[i], true)
  return new Blob([buffer], { type: 'audio/wav' })
}

/** Linear-interpolation resample of accumulated mono float frames to the target rate. */
function resampleTo16k(frames: Float32Array[], contextRate: number): Int16Array {
  const inputLength = frames.reduce((total, frame) => total + frame.length, 0)
  const ratio = contextRate / TARGET_SAMPLE_RATE
  const outputLength = Math.max(1, Math.floor(inputLength / ratio))
  const output = new Int16Array(outputLength)
  let frameIndex = 0
  let frameOffset = 0
  for (let i = 0; i < outputLength; i += 1) {
    const position = i * ratio
    while (frameIndex < frames.length - 1 && frameOffset + frames[frameIndex].length <= position) {
      frameOffset += frames[frameIndex].length
      frameIndex += 1
    }
    const frame = frames[frameIndex]
    const next = frames[frameIndex + 1] ?? frame
    const local = position - frameOffset
    const sample = local < frame.length
      ? frame[Math.floor(local)] + (frame[Math.ceil(local)] - frame[Math.floor(local)]) * (local - Math.floor(local))
      : next[0] ?? frame[frame.length - 1]
    const clamped = Math.max(-1, Math.min(1, sample))
    output[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff
  }
  return output
}

export async function createRecorder(): Promise<Recorder | null> {
  if (!navigator.mediaDevices?.getUserMedia || typeof AudioContext === 'undefined') return null
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    })
  } catch {
    return null
  }
  const context = new AudioContext()
  // Headless and autoplay-policy contexts can start suspended; without running audio
  // ScriptProcessor never fires and the recording would be empty.
  if (context.state === 'suspended') {
    try {
      await context.resume()
    } catch {
      // Keep going: empty recordings surface as explicit notices instead of hangs.
    }
  }
  const source = context.createMediaStreamSource(stream)
  // ScriptProcessorNode is deprecated but universally available; AudioWorklet needs a
  // separate module file — revisit only if a browser drops ScriptProcessor.
  const processor = context.createScriptProcessor(4096, 1, 1)
  const frames: Float32Array[] = []
  processor.onaudioprocess = event => {
    frames.push(new Float32Array(event.inputBuffer.getChannelData(0)))
  }
  source.connect(processor)
  processor.connect(context.destination)

  const release = () => {
    processor.disconnect()
    source.disconnect()
    stream.getTracks().forEach(track => track.stop())
    void context.close()
  }
  const encode = () => {
    const pcm16 = resampleTo16k(frames, context.sampleRate)
    return { blob: encodeWav(pcm16, TARGET_SAMPLE_RATE), pcm16 }
  }

  return {
    stop: async () => {
      // Very short taps may stop before the first audio callback arrives; wait briefly
      // for real frames instead of returning silence, then release honestly.
      const deadline = Date.now() + 600
      while (frames.length === 0 && Date.now() < deadline) {
        await new Promise(resolve => window.setTimeout(resolve, 50))
      }
      const { blob, pcm16 } = encode()
      release()
      if (pcm16.length === 0) return null
      return {
        blob,
        sampleRate: TARGET_SAMPLE_RATE,
        durationMs: Math.round((pcm16.length / TARGET_SAMPLE_RATE) * 1000),
        format: 'wav',
      }
    },
    cancel: () => {
      frames.length = 0
      release()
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
