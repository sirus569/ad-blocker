// Types and calls for the control app's API (apps/control/kas_control/app.py).
// The dashboard talks only to its own origin.

export type ServerState = 'stopped' | 'running' | 'exited' | 'external'

export interface ServerInfo {
  state: ServerState
  pid: number | null
  log_only: boolean
  started_at: string | null
  exit_code: number | null
  log_file: string | null
}

/** The server's own GET /status (apps/server/server.py, State.status). */
export interface ServerStatus {
  ok: boolean
  env: string
  log_only: boolean
  detector: {
    ok: boolean
    age_s: number
    capture_ok: boolean
    channel: string | null
    program: string | null
    logo: string | null
    at_live: boolean | null
    paused: boolean | null
  } | null
  tv: {
    ok: boolean
    age_s: number
    channel: string | null
    at_live: boolean | null
    paused: boolean | null
    in_break: boolean
  } | null
  lead_s: number | null
  tv_at_live: boolean | null
  channel_mismatch: boolean
  breaks: { total: number; open: number }
  events_seq: number
}

/** Which Chromes are open (apps/control/kas_control/chromes.py). */
export interface ChromesInfo {
  chrome: string | null // path of Chrome, null when not found
  tv: { open: boolean; own_profile: boolean }
  detector: { open: boolean; gpu_off: boolean | null }
}

export interface ControlState {
  ok: boolean
  env: string
  server_port: number
  server: ServerInfo
  status: ServerStatus | null
  chromes: ChromesInfo
}

export interface OpenChromesResult {
  ok: boolean
  done: { tv?: string; detector?: string }
  warnings: string[]
}

export interface StopResult {
  ok: boolean
  server: ServerInfo
  detector: { closed: boolean; was_open: boolean; still_open: boolean }
}

/** One entry of the server's GET /events (Events.add in server.py). */
export interface ServerEvent {
  seq: number
  at: number // Unix seconds
  level: 'info' | 'warning' | 'error'
  kind: string
  text: string
}

export interface EventsPage {
  ok: boolean // false while the server isn't answering
  seq: number
  events: ServerEvent[]
}

/** Raw lines the server printed (the control app tails its console log). */
export interface ConsolePage {
  ok: boolean
  seq: number
  lines: { seq: number; text: string }[]
}

/** A learned logo (the server's GET /template; learned in apps/extension/offscreen.js).
 *  The mask holds pixel indexes (y * w + x) inside one corner of a cropW x cropH frame. */
export interface LogoTemplate {
  corner: 0 | 1 | 2 | 3 // 0 top left, 1 top right, 2 bottom left, 3 bottom right
  w: number
  h: number
  cropW: number
  cropH: number
  mask: number[]
  baseline: number
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r.json()
}

export const getState = () => get<ControlState>('/api/state')
export const getEvents = (since: number) => get<EventsPage>(`/api/events?since=${since}`)
export const getConsole = (since: number) => get<ConsolePage>(`/api/console?since=${since}`)
export const getTemplate = (name: string) =>
  get<{ ok: boolean; template?: LogoTemplate | null; error?: string }>(`/api/template?name=${encodeURIComponent(name)}`)

async function post<T>(path: string, body: object = {}): Promise<T> {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const data = await r.json()
  if (!r.ok) throw new Error(data.detail ?? `${path}: ${r.status}`)
  return data
}

export const startServer = (logOnly = false) =>
  post<{ ok: boolean; server: ServerInfo }>('/api/server/start', { log_only: logOnly })
export const stopServer = () => post<StopResult>('/api/server/stop')
export const openChromes = () => post<OpenChromesResult>('/api/chromes/open')
export const quitApp = () => post<{ ok: boolean }>('/api/quit')
