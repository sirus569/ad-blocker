// Start, the big red Stop (the kill switch, which also closes the detector
// Chrome), Open the Chromes, and log-only under Advanced.
import { useState } from 'react'
import { openChromes, quitApp, startServer, stopServer, type ControlState } from '../api'
import { chromeLines, serverView } from '../logic'

type Busy = 'start' | 'stop' | 'chromes' | 'quit' | null

export function ServerPanel({ state, onChange }: { state: ControlState; onChange: () => void }) {
  const [busy, setBusy] = useState<Busy>(null)
  const [error, setError] = useState<string | null>(null)
  const [notes, setNotes] = useState<string[]>([])
  const [logOnly, setLogOnly] = useState(false)
  const view = serverView(state.server, state.status)

  const act = async (which: Exclude<Busy, null>) => {
    setBusy(which)
    setError(null)
    setNotes([])
    try {
      if (which === 'start') {
        await startServer(logOnly)
        setLogOnly(false) // a one-off: the next Start covers again unless ticked again
      } else if (which === 'stop') {
        const r = await stopServer()
        if (r.detector.still_open) setError('The detector Chrome did not close. Close it by hand.')
        else if (r.detector.closed) setNotes(['Closed the detector Chrome.'])
      } else if (which === 'quit') {
        await quitApp()
        setNotes(['The control app has quit. Open it again from its icon.'])
      } else {
        const r = await openChromes()
        setNotes([...Object.values(r.done), ...r.warnings])
      }
    } catch (e) {
      setError((e as Error).message)
    }
    setBusy(null)
    onChange()
  }

  const label = { start: 'Starting…', stop: 'Stopping…', chromes: null, quit: null }[busy ?? 'chromes'] ?? view.label
  return (
    <section className="panel server">
      <h2>Server</h2>
      <p className={`status-text tone-${view.tone}`}>
        <span className="dot" /> {label}
      </p>
      {view.detail && <p className="detail">{view.detail}</p>}
      <div className="buttons">
        <button className="start" disabled={!view.canStart || busy !== null} onClick={() => act('start')}>
          Start
        </button>
        <button className="stop" disabled={!view.canStop || busy !== null} onClick={() => act('stop')}
          title="Kill switch: the TV uncovers within about 2 s, and the detector Chrome closes">
          Stop
        </button>
      </div>

      <div className="chromes">
        <button className="secondary" disabled={busy !== null || !state.chromes.chrome} onClick={() => act('chromes')}>
          {busy === 'chromes' ? 'Opening…' : 'Open the Chromes'}
        </button>
        <ul>
          {chromeLines(state.chromes).map((l) => (
            <li key={l.name}><span className="muted">{l.name}:</span> <span className={`tone-${l.tone}`}>{l.text}</span></li>
          ))}
        </ul>
        {!state.chromes.chrome && <p className="error">Google Chrome was not found. Install it (version 116 or newer).</p>}
      </div>

      {error && <p className="error">{error}</p>}
      {notes.map((n) => <p key={n} className="detail">{n}</p>)}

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
        <button className="secondary" disabled={busy !== null || state.server.state === 'running'}
          title="Only while the server is stopped" onClick={() => act('quit')}>
          Quit the control app
        </button>
      </details>
    </section>
  )
}
