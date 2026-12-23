// The dashboard: one screen that says whether covering is working.
import { DetectorCard, TvCard } from './components/Cards'
import { Checklist } from './components/Checklist'
import { LeadPanel } from './components/LeadPanel'
import { LogPanel } from './components/LogPanel'
import { ServerPanel } from './components/ServerPanel'
import { useControl } from './useControl'

export default function App() {
  const { state, reachable, events, lines, refresh } = useControl()
  const dev = state && state.env !== 'prod'
  return (
    <div className="app">
      <header>
        <h1>Kid Ad Shield{dev && <span className="dev-tag">DEV</span>}</h1>
        {!reachable && <p className="error">The control app is not answering. Start it again from its icon.</p>}
      </header>
      {state && (
        <main className="grid">
          <ServerPanel state={state} onChange={refresh} />
          <LeadPanel status={state.status} />
          <DetectorCard status={state.status} />
          <TvCard status={state.status} />
          <Checklist state={state} />
          <LogPanel events={events} lines={lines} />
        </main>
      )}
    </div>
  )
}
