// Step 3 placeholder: proves the page, the API and the build fit together.
// The real dashboard (cards, lead, checklist, logs) comes in step 4.
import { useEffect, useState } from 'react'
import { getState, startServer, stopServer, type ControlState } from './api'

const POLL_MS = 1000

export default function App() {
  const [state, setState] = useState<ControlState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let alive = true
    const poll = async () => {
      try {
        const s = await getState()
        if (alive) { setState(s); setError(null) }
      } catch {
        if (alive) setError('The control app is not answering.')
      }
    }
    poll()
    const id = setInterval(poll, POLL_MS)
    return () => { alive = false; clearInterval(id) }
  }, [])

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    try { await fn(); setError(null) } catch (e) { setError(String((e as Error).message)) }
    setBusy(false)
  }

  const server = state?.server
  const running = server?.state === 'running'
  return (
    <main>
      <h1>Kid Ad Shield{state && state.env !== 'prod' ? ' (DEV)' : ''}</h1>
      {error && <p className="error">{error}</p>}
      {server && (
        <section>
          <p>Server: <strong>{server.state}</strong>{server.log_only ? ' (log-only)' : ''}</p>
          <button disabled={busy || running || server.state === 'external'} onClick={() => act(() => startServer())}>Start</button>
          <button className="stop" disabled={busy || !running} onClick={() => act(stopServer)}>Stop</button>
          {state.status && (
            <p>Detector: {state.status.detector ? 'connected' : 'not connected'} · TV: {state.status.tv ? 'connected' : 'not connected'}</p>
          )}
        </section>
      )}
    </main>
  )
}
