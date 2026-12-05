/** Pure WAV math regressions (no microphone): zero-frame safety, cross-frame
 * interpolation boundaries, and byte-exact container layout. */
import { expect, test } from '@playwright/test'
import { encodeWav, resampleTo16k, TARGET_SAMPLE_RATE, WAV_HEADER_BYTES } from '../../src/v3/services/wav'

test('zero audio frames yield an empty PCM array instead of throwing', () => {
  expect(() => resampleTo16k([], TARGET_SAMPLE_RATE * 2)).not.toThrow()
  expect(resampleTo16k([], TARGET_SAMPLE_RATE * 2)).toHaveLength(0)
  // A frame list that only contains empty frames is equally dead audio.
  expect(resampleTo16k([new Float32Array(0)], TARGET_SAMPLE_RATE * 2)).toHaveLength(0)
})

test('resampling keeps continuity across frame boundaries without NaN', () => {
  // Two 4-sample frames, context rate 24kHz → ratio 1.5 → positions 0,1.5,3,4.5,6.
  // Comparisons use 4 decimals: PCM16 quantization step is 1/32767 ≈ 3.05e-5.
  const frames = [new Float32Array([0, 0.5, 1.0, 0.5]), new Float32Array([0.25, 0.5, 0.75, 1.0])]
  const output = resampleTo16k(frames, 24000)
  expect(output).toHaveLength(5)
  expect(output[0]).toBe(0) // position 0 → frame 1 sample 0
  expect(output[1] / 0x7fff).toBeCloseTo(0.75, 4) // mid-frame: between samples 1 and 2
  expect(output[2] / 0x7fff).toBeCloseTo(0.5, 4) // exact frame-tail sample of frame 1
  expect(output[3] / 0x7fff).toBeCloseTo(0.375, 4) // advanced to frame 2, mid-frame
  expect(output[4] / 0x7fff).toBeCloseTo(0.75, 4) // exact sample of frame 2
  for (const sample of output) expect(Number.isFinite(sample)).toBe(true)
})

test('positions in the seam between frames interpolate tail to next head', () => {
  // One 4-sample frame [0,0.5,1.0,0.5] + one [0.25,...]; ratio 3.5 → positions 0, 3.5.
  // Position 3.5 sits in the seam (last sample 0.5 → next head 0.25) → 0.375.
  const frames = [new Float32Array([0, 0.5, 1.0, 0.5]), new Float32Array([0.25, 0.5, 0.75, 1.0])]
  const output = resampleTo16k(frames, 24000 * 3.5 / 1.5)
  expect(output).toHaveLength(2)
  expect(output[0]).toBe(0)
  expect(output[1] / 0x7fff).toBeCloseTo(0.375, 4)
})

test('positions landing mid-frame interpolate between neighbouring samples only', () => {
  // Single 6-sample frame, context rate 24kHz → ratio 1.5 → positions 0,1.5,3,4.5.
  const frames = [new Float32Array([0, 1, 0, 0, 0, 0])]
  const output = resampleTo16k(frames, 24000)
  expect(output).toHaveLength(4)
  expect(output[0]).toBe(0)
  expect(output[1] / 0x7fff).toBeCloseTo(0.5, 4) // between samples 1 (1.0) and 2 (0.0)
  expect(output[2]).toBe(0) // lands exactly on sample 3
  for (const sample of output) expect(Number.isFinite(sample)).toBe(true)
})

test('encodeWav writes a byte-exact PCM16 mono 16kHz container', () => {
  const pcm = new Int16Array([0, 0x7fff, -0x8000])
  const blob = encodeWav(pcm, TARGET_SAMPLE_RATE)
  expect(blob.type).toBe('audio/wav')
  return blob.arrayBuffer().then(buffer => {
    const view = new DataView(buffer)
    expect(buffer.byteLength).toBe(WAV_HEADER_BYTES + pcm.length * 2)
    const text = (offset: number, length: number) =>
      String.fromCharCode(...new Uint8Array(buffer, offset, length))
    expect(text(0, 4)).toBe('RIFF')
    expect(view.getUint32(4, true)).toBe(36 + pcm.length * 2)
    expect(text(8, 4)).toBe('WAVE')
    expect(text(12, 4)).toBe('fmt ')
    expect(view.getUint32(16, true)).toBe(16)
    expect(view.getUint16(20, true)).toBe(1) // PCM
    expect(view.getUint16(22, true)).toBe(1) // mono
    expect(view.getUint32(24, true)).toBe(16000)
    expect(view.getUint32(28, true)).toBe(32000)
    expect(view.getUint16(32, true)).toBe(2)
    expect(view.getUint16(34, true)).toBe(16)
    expect(text(36, 4)).toBe('data')
    expect(view.getUint32(40, true)).toBe(pcm.length * 2)
    expect(view.getInt16(44, true)).toBe(0)
    expect(view.getInt16(46, true)).toBe(0x7fff)
    expect(view.getInt16(48, true)).toBe(-0x8000)
  })
})
