import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {randomUUID} from 'node:crypto'
import {createRequire} from 'node:module'
import {join} from 'node:path'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'

const [repo] = process.argv.slice(2)
const require = createRequire(join(repo, 'frontend', 'package.json'))
const {chromium} = require('@playwright/test')
const bridge = spawn(join(repo, '.venv', 'bin', 'python'), [
  fileURLToPath(new URL('./backend.py', import.meta.url)), repo,
], {stdio: ['pipe', 'pipe', 'inherit']})
const replies = createInterface({input: bridge.stdout})[Symbol.asyncIterator]()
const exchange = async (request) => {
  bridge.stdin.write(JSON.stringify(request) + '\n')
  const response = await replies.next()
  assert.equal(response.done, false, 'MusicService subprocess did not respond')
  return JSON.parse(response.value)
}
const service = async (request) => {
  const response = await exchange(request)
  assert.ok(response.result, JSON.stringify(response))
  return response.result
}
const session_id = randomUUID()
const player_id = randomUUID()
let browser
try {
  browser = await chromium.launch({executablePath: '/usr/bin/chromium', args: ['--autoplay-policy=no-user-gesture-required']})
  const page = await browser.newPage()
  await page.evaluate(() => {
    window.testPlayer = new Audio()
    window.playbackSequences = new Map()
    window.awaitMusicEvent = (dispatch, event, status) => new Promise((resolve, reject) => {
      const audio = window.testPlayer
      const fail = () => reject(new Error('HTMLAudioElement emitted error'))
      const timeout = setTimeout(() => reject(new Error('Timed out waiting for ' + event)), 4500)
      audio.addEventListener('error', fail, {once: true})
      audio.addEventListener(event, (event) => {
        clearTimeout(timeout)
        audio.removeEventListener('error', fail)
        const playbackId = dispatch.target.playback_id
        const sequence = (window.playbackSequences.get(playbackId) ?? -1) + 1
        window.playbackSequences.set(playbackId, sequence)
        resolve({
          observed: event.type, trusted: event.isTrusted,
          payload: {
            type: 'music_player_receipt', session_id: dispatch.session_id,
            command_id: dispatch.command_id, target: dispatch.target, sequence,
            timestamp: new Date().toISOString(), status, position_ms: Math.floor(audio.currentTime * 1000),
          },
        })
      }, {once: true})
    })
  })
  const initial = await service({op: 'bind', payload: {type: 'music_subscribe', session_id, player_id}})
  assert.equal(initial.status, 'idle')
  assert.equal(initial.revision, 0)
  const unassigned = await exchange({op: 'asset', session_id, player_id, asset_id: 'synthetic_tone'})
  assert.equal(unassigned.code, 'permission_denied')
  const applyReceipt = async (receipt, expectedState, revision) => {
    assert.equal(receipt.trusted, true, 'Playback observation must be an actual Chromium event')
    assert.ok(receipt.payload.position_ms >= 0)
    const state = await service({op: 'receipt', payload: receipt.payload})
    assert.equal(state.status, expectedState)
    assert.equal(state.revision, revision)
    assert.equal(state.last_receipt.command_id, receipt.payload.command_id)
    assert.equal(state.last_receipt.sequence, receipt.payload.sequence)
    console.log(JSON.stringify({
      event: receipt.observed, receipt: receipt.payload.status, observedState: state.status,
      track: state.current_track.entity_id, revision: state.revision, positionMs: receipt.payload.position_ms,
    }))
    return state
  }
  const dispatch = async (command, before) => {
    const pending = await service({op: 'dispatch', payload: {request_id: randomUUID(), session_id, command}})
    assert.equal(pending.status, 'pending')
    assert.equal(pending.based_on_revision, before.revision)
    assert.deepEqual(await service({op: 'state', session_id}), before)
    return pending
  }
  const load = async (command, before, trackId) => {
    const pending = await dispatch(command, before)
    assert.equal(pending.target.track_id, trackId)
    const asset_id = pending.track.asset.asset_id
    const clip = await service({op: 'asset', session_id, player_id, asset_id})
    assert.equal(clip.mime, 'audio/wav')
    const unauthorized = await exchange({op: 'asset', session_id: randomUUID(), player_id, asset_id})
    assert.equal(unauthorized.code, 'permission_denied')
    const observation = await page.evaluate(async ({pending, clip}) => {
      const done = window.awaitMusicEvent(pending, 'loadeddata', 'loaded')
      window.testPlayer.src = 'data:' + clip.mime + ';base64,' + clip.base64
      return done
    }, {pending, clip})
    return applyReceipt(observation, 'ready', before.revision + 1)
  }
  const ready = await load({action: 'select', track_id: 'song_demo'}, initial, 'song_demo')
  const start = await dispatch({action: 'play'}, ready)
  const started = await page.evaluate(async (pending) => {
    const done = window.awaitMusicEvent(pending, 'playing', 'started')
    await window.testPlayer.play()
    return done
  }, start)
  const playing = await applyReceipt(started, 'playing', 2)
  await page.waitForFunction(() => window.testPlayer.currentTime >= 0.15)
  const pause = await dispatch({action: 'pause'}, playing)
  const paused = await page.evaluate(async (pending) => {
    const done = window.awaitMusicEvent(pending, 'pause', 'paused')
    window.testPlayer.pause()
    return done
  }, pause)
  assert.ok(paused.payload.position_ms >= 150 && paused.payload.position_ms < 2000)
  const pausedState = await applyReceipt(paused, 'paused', 3)
  const resume = await dispatch({action: 'play'}, pausedState)
  await page.evaluate((pending) => {
    window.endedObservation = window.awaitMusicEvent(pending, 'ended', 'ended')
  }, resume)
  const resumed = await page.evaluate(async (pending) => {
    const done = window.awaitMusicEvent(pending, 'playing', 'resumed')
    await window.testPlayer.play()
    return done
  }, resume)
  assert.ok(resumed.payload.position_ms >= paused.payload.position_ms && resumed.payload.position_ms < 2000)
  await applyReceipt(resumed, 'playing', 4)
  const ended = await page.evaluate(() => window.endedObservation)
  assert.equal(ended.payload.position_ms, 2000)
  const endedState = await applyReceipt(ended, 'ended', 5)
  const next = await load({action: 'next'}, endedState, 'song_dawn')
  const previous = await load({action: 'previous'}, next, 'song_demo')
  assert.equal(previous.revision, 7)
  assert.deepEqual(await service({op: 'state', session_id}), previous)
  console.log('PASS: chromium audio observations reached MusicService through select/load, start, pause, resume, end, next and previous.')
} finally {
  bridge.stdin.end()
  if (browser) await browser.close()
}
