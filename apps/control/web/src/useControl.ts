// Polls the control app once a second: state (server + its /status), new
// events, new console lines. Events and lines are appended as they arrive.
import { useEffect, useRef, useState } from 'react'
import { getConsole, getEvents, getState, type ControlState, type ServerEvent } from './api'

const POLL_MS = 1000
const MAX_EVENTS = 500
const MAX_LINES = 3000

export interface ConsoleLine { seq: number; text: string }

export interface Control {
  state: ControlState | null
  reachable: boolean // false when the control app itself doesn't answer
  events: ServerEvent[]
  lines: ConsoleLine[]
  refresh: () => void
}

export function useControl(): Control {
  const [state, setState] = useState<ControlState | null>(null)
  const [reachable, setReachable] = useState(true)
  const [events, setEvents] = useState<ServerEvent[]>([])
  const [lines, setLines] = useState<ConsoleLine[]>([])
  // session: started_at of the last server session seen (kept after it stops)
  const cursor = useRef({ events: 0, lines: 0, session: null as string | null })
  const kick = useRef<() => void>(() => {})

  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout> | undefined
    let running = false

    const poll = async () => {
      if (running) return
      running = true
      clearTimeout(timer)
      try {
        const s = await getState()
        if (!alive) return
        setState(s)
        setReachable(true)
        const c = cursor.current

        // A new server session starts both logs over (the server counts events from 1 again).
        // After Stop or a crash the last session's logs stay until the next one starts.
        const session = s.server.started_at
        if (session !== null && session !== c.session) {
          if (c.session !== null) {
            setEvents([])
            setLines([])
            c.events = 0
            c.lines = 0
          }
          c.session = session
        }

        if (s.status) {
          if (s.status.events_seq < c.events) { setEvents([]); c.events = 0 }
          if (s.status.events_seq > c.events) {
            const page = await getEvents(c.events)
            if (alive && page.ok) {
              c.events = page.seq
              setEvents((old) => [...old, ...page.events].slice(-MAX_EVENTS))
            }
          }
        }

        const con = await getConsole(c.lines)
        if (alive && con.lines.length) {
          c.lines = con.seq
          setLines((old) => [...old, ...con.lines].slice(-MAX_LINES))
        }
      } catch {
        if (alive) setReachable(false)
      } finally {
        running = false
        if (alive) timer = setTimeout(poll, POLL_MS)
      }
    }

    kick.current = poll
    poll()
    return () => { alive = false; clearTimeout(timer) }
  }, [])

  return { state, reachable, events, lines, refresh: () => kick.current() }
}
