import { describe, expect, it } from 'vitest'
import type { ControlState, LogoTemplate, ServerInfo, ServerStatus } from './api'
import { checklist, chromeLines, clock, cornerRect, isStatusLine, leadView, maskPath, serverView } from './logic'

const det = { ok: true, age_s: 0.5, capture_ok: true, channel: 'ESPN', program: 'MNF', logo: 'ok', at_live: true, paused: false }
const tv = { ok: true, age_s: 0.5, channel: 'ESPN', at_live: false, paused: false, in_break: false }
const status = (over: Partial<ServerStatus> = {}): ServerStatus => ({
  ok: true, env: 'dev', log_only: false, detector: det, tv, lead_s: 272, tv_at_live: false,
  channel_mismatch: false, breaks: { total: 0, open: 0 }, events_seq: 0, ...over,
})
const running: ServerInfo = { state: 'running', pid: 1, log_only: false, started_at: 'x', exit_code: null, log_file: null }
const control = (st: ServerStatus | null, server = running): ControlState =>
  ({ ok: true, env: 'dev', server_port: 8797, server, status: st, chromes: {
    chrome: '/usr/bin/google-chrome', tv: { open: true, own_profile: true }, detector: { open: true, gpu_off: true } } })

describe('clock', () => {
  it('formats', () => {
    expect(clock(272)).toBe('4:32')
    expect(clock(5)).toBe('0:05')
    expect(clock(-5)).toBe('-0:05')
    expect(clock(3723)).toBe('1:02:03')
  })
})

describe('leadView', () => {
  it('green when a break fits', () => expect(leadView(status())).toMatchObject({ tone: 'good', big: '4:32 ahead', note: null }))
  it('amber when low', () => expect(leadView(status({ lead_s: 90 })).tone).toBe('warn'))
  it('red when very low', () => expect(leadView(status({ lead_s: 20 }))).toMatchObject({ tone: 'bad', big: '0:20 ahead' }))
  it('red when the TV is ahead', () => expect(leadView(status({ lead_s: -30 }))).toMatchObject({ tone: 'bad', big: '0:30 behind' }))
  it('red at live', () => expect(leadView(status({ tv_at_live: true }))).toMatchObject({ tone: 'bad', big: 'At live' }))
  it('red on channel mismatch', () => expect(leadView(status({ channel_mismatch: true })).tone).toBe('bad'))
  it('off until both connect', () => {
    expect(leadView(null).tone).toBe('off')
    expect(leadView(status({ tv: null })).tone).toBe('off')
    expect(leadView(status({ detector: { ...det, ok: false } })).tone).toBe('off')
  })
})

describe('serverView', () => {
  it('running', () => expect(serverView(running, status())).toMatchObject({ label: 'Running', canStop: true, canStart: false }))
  it('log-only', () => expect(serverView(running, status({ log_only: true })).tone).toBe('warn'))
  it('external cannot be stopped here', () =>
    expect(serverView({ ...running, state: 'external' }, status())).toMatchObject({ canStart: false, canStop: false }))
  it('exited says so', () =>
    expect(serverView({ ...running, state: 'exited', exit_code: 1 }, null)).toMatchObject({ tone: 'bad', canStart: true }))
})

describe('checklist', () => {
  const states = (s: ControlState | null) => Object.fromEntries(checklist(s).map((i) => [i.id, i.state]))
  it('all done in a good setup', () => expect(Object.values(states(control(status())))).toEqual(Array(7).fill('done')))
  it('nothing done before start', () =>
    expect(Object.values(states(control(null, { ...running, state: 'stopped' })))).toEqual(Array(7).fill('todo')))
  it('learning logo is waiting', () =>
    expect(states(control(status({ detector: { ...det, logo: 'learning' } }))).logo).toBe('waiting'))
  it('stale detector is not done', () => {
    const s = states(control(status({ detector: { ...det, age_s: 60, ok: false } })))
    expect([s.detector, s.capture, s.logo, s.channel]).toEqual(['todo', 'todo', 'todo', 'todo'])
  })
  it('small lead is waiting', () => expect(states(control(status({ lead_s: 40 }))).lead).toBe('waiting'))
  it('mismatch blocks channel', () => expect(states(control(status({ channel_mismatch: true }))).channel).toBe('todo'))
})

it('spots the status line', () => {
  expect(isStatusLine('detector ✓ ch=ESPN prog="MNF" logo ok    tv ✓ ch=ESPN  lead 4:32')).toBe(true)
  expect(isStatusLine('detector ✗  tv ✗')).toBe(true)
  expect(isStatusLine('[break] ESPN open')).toBe(false)
})

describe('chromeLines', () => {
  const info = (tv: boolean, own: boolean, det: boolean, gpuOff: boolean | null) =>
    ({ chrome: 'x', tv: { open: tv, own_profile: own }, detector: { open: det, gpu_off: gpuOff } })
  it('both open', () => expect(chromeLines(info(true, true, true, true)).map((l) => l.tone)).toEqual(['good', 'good']))
  it('detector with GPU on is red', () => expect(chromeLines(info(true, true, true, false))[1].tone).toBe('bad'))
  it('normal-profile TV is only informational', () =>
    expect(chromeLines(info(true, false, false, null))[0]).toMatchObject({ tone: 'off', text: 'Your normal Chrome is open' }))
})

describe('logo picture', () => {
  const t = (over: Partial<LogoTemplate> = {}): LogoTemplate =>
    ({ corner: 1, w: 120, h: 68, cropW: 480, cropH: 270, mask: [], baseline: 0.9, ...over })

  it('places each corner like the extension does', () => {
    expect(cornerRect(t({ corner: 0 }))).toEqual({ x: 0, y: 0, w: 120, h: 68 })
    expect(cornerRect(t({ corner: 1 }))).toEqual({ x: 360, y: 0, w: 120, h: 68 })
    expect(cornerRect(t({ corner: 2 }))).toEqual({ x: 0, y: 202, w: 120, h: 68 })
    expect(cornerRect(t({ corner: 3 }))).toEqual({ x: 360, y: 202, w: 120, h: 68 })
  })

  it('joins runs along a row and keeps rows apart', () => {
    // Row 0: x 2-4 and x 7; row 1: x 0; the last pixel of row 0 doesn't run into row 1.
    const m = t({ w: 10, h: 3, mask: [2, 3, 4, 7, 9, 10] })
    expect(maskPath(m)).toBe('M2 0h3v1h-3zM7 0h1v1h-1zM9 0h1v1h-1zM0 1h1v1h-1z')
    expect(maskPath(t())).toBe('')
  })
})
