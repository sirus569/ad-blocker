// Start, the big red Stop (the kill switch), and log-only under Advanced.
import { useState } from 'react'
import { startServer, stopServer, type ControlState } from '../api'
import { serverView } from '../logic'

export function ServerPanel({ state, onChange }: { state: ControlState; onChange: () => void }) {
  const [busy, setBusy] = useState<'start' | 'stop' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [logOnly, setLogOnly] = useState(false)
  const view = serverView(state.server, state.status)

  const act = async (which: 'start' | 'stop') => {
    setBusy(which)
    setError(null)
    try {
      if (which === 'start') {
        await startServer(logOnly)
        setLogOnly(false) // a one-off: the next Start covers again unless ticked again
      } else {
        await stopServer()
      }
    } catch (e) {
      setError((e as Error).message)
    }
    setBusy(null)
    onChange()
  }

  return (
    <section className="panel server">
      <h2>Server</h2>
      <p className={`status-text tone-${view.tone}`}>
        <span className="dot" /> {busy === 'start' ? 'Starting…' : busy === 'stop' ? 'Stopping…' : view.label}
      </p>
      {view.detail && <p className="detail">{view.detail}</p>}
      {error && <p className="error">{error}</p>}
      <div className="buttons">
        <button className="start" disabled={!view.canStart || busy !== null} onClick={() => act('start')}>
          Start
        </button>
        <button className="stop" disabled={!view.canStop || busy !== null} onClick={() => act('stop')}
          title="Kill switch: the TV uncovers within about 2 s">
          Stop
        </button>
      </div>
      <details className="advanced">
        <summary>Advanced</summary>
        <label>
          <input type="checkbox" checked={logOnly} onChange={(e) => setLogOnly(e.target.checked)} />
          Start in log-only mode: record breaks, never cover
        </label>
        <p className="detail">
          Server port {state.server_port}
          {state.server.pid ? ` · pid ${state.server.pid}` : ''}
          {state.server.log_file ? <> · log <code>{state.server.log_file}</code></> : null}
        </p>
      </details>
    </section>
  )
}
