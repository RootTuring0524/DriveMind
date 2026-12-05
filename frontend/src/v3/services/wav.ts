/** Pure 16kHz mono PCM16 WAV helpers (D-006). No DOM access at import time so unit
 * tests can exercise the math directly; speech.ts owns the capture wiring. */

export const TARGET_SAMPLE_RATE = 16000
/** RIFF/WAVE header size; a blob at or below this has no audio samples. */
export const WAV_HEADER_BYTES = 44

export function encodeWav(pcm16: Int16Array, sampleRate: number): Blob {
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

/** Linear-interpolation resample of accumulated mono float frames to the target rate.
 * Samples landing in the gap between a frame's last element and the next frame's head
 * interpolate across the seam instead of clamping, so long captures stay continuous.
 * Zero input yields an empty array instead of throwing — a dead capture surfaces as
 * "no audio", never as an exception. */
export function resampleTo16k(frames: Float32Array[], contextRate: number): Int16Array {
  const inputLength = frames.reduce((total, frame) => total + frame.length, 0)
  if (inputLength === 0) return new Int16Array(0)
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
    const local = position - frameOffset
    let mixed: number
    if (local <= frame.length - 1 || frameIndex === frames.length - 1) {
      const clampedLocal = Math.min(Math.max(local, 0), frame.length - 1)
      const lower = Math.floor(clampedLocal)
      const upper = Math.min(lower + 1, frame.length - 1)
      mixed = lower === upper
        ? frame[lower]
        : frame[lower] + (frame[upper] - frame[lower]) * (clampedLocal - lower)
    } else {
      // Seam between frame tail and next frame head.
      const tail = frame[frame.length - 1]
      const head = frames[frameIndex + 1][0] ?? tail
      mixed = tail + (head - tail) * (local - (frame.length - 1))
    }
    const clamped = Number.isFinite(mixed) ? Math.max(-1, Math.min(1, mixed)) : 0
    output[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff
  }
  return output
}
