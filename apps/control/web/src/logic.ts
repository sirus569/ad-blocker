// What the dashboard concludes from the control app's state. Pure functions,
// tested in logic.test.ts; the components only draw what these return.
import type { ChromesInfo, ControlState, LogoTemplate, ServerInfo, ServerStatus } from './api'

/** Lead at or above this covers a typical break whole (most run 2-3 min). */
export const LEAD_GOOD_S = 180
/** Below this, most of a break will play before the cover can know about it. */
export const LEAD_LOW_S = 60
/** A side whose last report is older than this counts as not connected (server's ALIVE_S). */
export const CONNECTED_S = 10

export type Tone = 'good' | 'warn' | 'bad' | 'off'

/** "4:32", "-0:05", "1:02:03". */
export function clock(totalS: number): string {
  const sign = totalS < 0 ? '-' : ''
  const s = Math.abs(Math.round(totalS))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const ss = String(s % 60).padStart(2, '0')
  return h ? `${sign}${h}:${String(m).padStart(2, '0')}:${ss}` : `${sign}${m}:${ss}`
}

export interface LeadView {
  tone: Tone
  big: string // "4:32 ahead" or "—"
  note: string | null
}

export function leadView(st: ServerStatus | null): LeadView {
  if (!st) return { tone: 'off', big: '—', note: 'The server is not running.' }
  if (!st.detector?.ok || !st.tv?.ok) {
    return { tone: 'off', big: '—', note: 'Shown once the detector and the TV are both connected.' }
  }
  if (st.channel_mismatch) return { tone: 'bad', big: '—', note: 'The TV and the detector are on different channels.' }
  if (st.tv_at_live) {
    return { tone: 'bad', big: 'At live', note: 'The TV is at live: no lead. Pause the TV to rebuild it (about 5 min).' }
  }
  const lead = st.lead_s
  if (lead === null) return { tone: 'off', big: '—', note: 'Waiting for the TV and the detector to report a position.' }
  const big = lead < 0 ? `${clock(-lead)} behind` : `${clock(lead)} ahead`
  if (lead >= LEAD_GOOD_S) return { tone: 'good', big, note: null }
  const note = lead < 0
    ? 'The TV is ahead of the detector: nothing can be covered. Pause the TV to fall behind it (about 5 min).'
    : 'Low: the start of breaks may show. Pause the TV to rebuild it (about 5 min).'
  return { tone: lead >= LEAD_LOW_S ? 'warn' : 'bad', big, note }
}

export interface ServerView {
  tone: Tone
  label: string
  detail: string | null
  canStart: boolean
  canStop: boolean
}

export function serverView(server: ServerInfo, st: ServerStatus | null): ServerView {
  switch (server.state) {
    case 'running':
      return {
        tone: st ? (st.log_only ? 'warn' : 'good') : 'warn',
        label: st ? (st.log_only ? 'Running, log-only (never covers)' : 'Running') : 'Starting…',
        detail: null,
        canStart: false,
        canStop: true,
      }
    case 'external':
      return {
        tone: 'warn',
        label: 'Running outside the control app',
        detail: 'Started from a terminal. Stop it there (Ctrl+C) to control it from here.',
        canStart: false,
        canStop: false,
      }
    case 'exited':
      return {
        tone: 'bad',
        label: 'Stopped unexpectedly',
        detail: `The server quit by itself (exit code ${server.exit_code}). See the Raw log.`,
        canStart: true,
        canStop: false,
      }
    default:
      return { tone: 'off', label: 'Stopped', detail: null, canStart: true, canStop: false }
  }
}

export const LOGO_LABEL: Record<string, string> = { learning: 'Learning', ok: 'Found', none: 'None' }

export interface CheckItem {
  id: string
  label: string
  hint: string // what to do while it isn't done
  state: 'done' | 'waiting' | 'todo'
}

/** The README's "Easy start" steps, ticked as the server confirms them. */
export function checklist(s: ControlState | null): CheckItem[] {
  const st = s?.status ?? null
  const running = s?.server.state === 'running' || s?.server.state === 'external'
  const det = st?.detector ?? null
  const tv = st?.tv ?? null
  const detSeen = !!det && det.age_s <= CONNECTED_S
  const tvSeen = !!tv && tv.age_s <= CONNECTED_S
  const item = (id: string, label: string, hint: string, done: boolean, waiting = false): CheckItem =>
    ({ id, label, hint, state: done ? 'done' : waiting ? 'waiting' : 'todo' })
  return [
    item('server', 'Server running', 'Press Start.', running && !!st),
    item('detector', 'Detector Chrome on YouTube TV', 'Press Open the Chromes. Keep the detector window on the laptop screen: tune to the channel, lowest quality, window visible.', detSeen),
    item('capture', 'Capture started', 'In the detector Chrome popup: pick the Program, press Start capture.', detSeen && !!det?.capture_ok),
    item('logo', 'Logo found', det?.logo === 'learning' ? 'Learning the logo: about 90 s of normal play.' : 'Starts once capture runs.',
      detSeen && det?.logo === 'ok', detSeen && det?.logo === 'learning'),
    item('tv', 'TV Chrome started', 'Drag the TV window to the TV: same channel, then press Start in the extension popup.', tvSeen),
    item('channel', 'Same channel on both', 'Change channels on the TV only; the detector follows.', detSeen && tvSeen && !st?.channel_mismatch),
    item('lead', 'Lead built', 'Fullscreen, pause the TV about 5 min, then play. Don\'t press Live.',
      (st?.lead_s ?? -1) >= LEAD_GOOD_S && !st?.tv_at_live, (st?.lead_s ?? -1) > 0 && !st?.tv_at_live),
  ]
}

export interface ChromeLine { name: string; tone: Tone; text: string }

export function chromeLines(c: ChromesInfo): ChromeLine[] {
  const tv: ChromeLine = c.tv.own_profile
    ? { name: 'TV Chrome', tone: c.tv.open ? 'good' : 'off', text: c.tv.open ? 'Open' : 'Closed' }
    : { name: 'TV Chrome', tone: 'off', text: c.tv.open ? 'Your normal Chrome is open' : 'Your normal Chrome is closed' }
  const det: ChromeLine = !c.detector.open
    ? { name: 'Detector Chrome', tone: 'off', text: 'Closed' }
    : c.detector.gpu_off
      ? { name: 'Detector Chrome', tone: 'good', text: 'Open (GPU off)' }
      : { name: 'Detector Chrome', tone: 'bad', text: 'Open WITHOUT GPU off: capture gives black frames. Close all its windows, then Open the Chromes.' }
  return [tv, det]
}

/** The server prints one of these every 5 s; the Raw log can hide them. */
export const isStatusLine = (text: string) => /^detector [✓✗]/.test(text)

export function timeOfDay(unixS: number): string {
  return new Date(unixS * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' })
}

export const CORNER_NAMES = ['top left', 'top right', 'bottom left', 'bottom right']

export interface Rect { x: number; y: number; w: number; h: number }

/** Where the template's corner sits in its frame (the extension's cornerRect). */
export function cornerRect(t: LogoTemplate): Rect {
  return { x: t.corner & 1 ? t.cropW - t.w : 0, y: t.corner & 2 ? t.cropH - t.h : 0, w: t.w, h: t.h }
}

/** An SVG path of the mask's pixels in corner coordinates, one rectangle per run along a row. */
export function maskPath(t: LogoTemplate): string {
  const on = new Set(t.mask)
  const parts: string[] = []
  for (let y = 0; y < t.h; y++) {
    for (let x = 0; x < t.w; x++) {
      if (!on.has(y * t.w + x)) continue
      const start = x
      while (x + 1 < t.w && on.has(y * t.w + x + 1)) x++
      parts.push(`M${start} ${y}h${x - start + 1}v1h${-(x - start + 1)}z`)
    }
  }
  return parts.join('')
}
