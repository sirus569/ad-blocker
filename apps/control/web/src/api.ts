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

export interface ControlState {
  ok: boolean
  env: string
  server_port: number
  server: ServerInfo
  status: ServerStatus | null
}

export async function getState(): Promise<ControlState> {
  const r = await fetch('/api/state')
  if (!r.ok) throw new Error(`/api/state: ${r.status}`)
  return r.json()
}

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
export const stopServer = () => post<{ ok: boolean; server: ServerInfo }>('/api/server/stop')
