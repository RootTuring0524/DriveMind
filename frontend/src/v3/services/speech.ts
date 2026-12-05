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
 * standard RIFF/WAV container — no MediaRecorder codec roulette, no server-side ffmpeg.
 * The pure math lives in wav.ts so regressions can test it without a microphone. */
import { encodeWav, resampleTo16k, TARGET_SAMPLE_RATE } from './wav'

export interface Recorder {
  stop(): Promise<{ blob: Blob; format: string; sampleRate: number; durationMs: number } | null>
  cancel(): void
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
      // for real frames instead of returning silence.
      const deadline = Date.now() + 600
      while (frames.length === 0 && Date.now() < deadline) {
        await new Promise(resolve => window.setTimeout(resolve, 50))
      }
      // The device is always released, even when packaging throws (dead context, OOM).
      let packaged: { blob: Blob; pcm16: Int16Array }
      try {
        const pcm16 = resampleTo16k(frames, context.sampleRate)
        packaged = { blob: encodeWav(pcm16, TARGET_SAMPLE_RATE), pcm16 }
      } finally {
        release()
      }
      if (packaged.pcm16.length === 0) return null
      return {
        blob: packaged.blob,
        sampleRate: TARGET_SAMPLE_RATE,
        durationMs: Math.round((packaged.pcm16.length / TARGET_SAMPLE_RATE) * 1000),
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
