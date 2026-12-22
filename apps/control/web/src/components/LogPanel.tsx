// Two views of what happened: Pretty (the server's events, in plain words)
// and Raw (every line the server printed).
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { ServerEvent } from '../api'
import { isStatusLine, timeOfDay } from '../logic'
import type { ConsoleLine } from '../useControl'

/** Keeps a scrolling box pinned to the bottom while the user hasn't scrolled up. */
function useStickToBottom(dep: unknown) {
  const ref = useRef<HTMLDivElement>(null)
  const stuck = useRef(true)
  useLayoutEffect(() => {
    const el = ref.current
    if (el && stuck.current) el.scrollTop = el.scrollHeight
  }, [dep])
  const onScroll = () => {
    const el = ref.current
    if (el) stuck.current = el.scrollHeight - el.scrollTop - el.clientHeight < 30
  }
  return { ref, onScroll }
}

function Pretty({ events }: { events: ServerEvent[] }) {
  const box = useStickToBottom(events.length)
  return (
    <div className="log-box" ref={box.ref} onScroll={box.onScroll}>
      {events.length === 0 && <p className="detail">Nothing yet. Commercials, learned logos and errors show here.</p>}
      {events.map((e) => (
        <div key={e.seq} className={`event level-${e.level}`}>
          <time>{timeOfDay(e.at)}</time>
          <span>{e.text}</span>
        </div>
      ))}
    </div>
  )
}

function Raw({ lines }: { lines: ConsoleLine[] }) {
  const [hideStatus, setHideStatus] = useState(true)
  const shown = useMemo(() => (hideStatus ? lines.filter((l) => !isStatusLine(l.text)) : lines), [lines, hideStatus])
  const box = useStickToBottom(shown.length)
  return (
    <>
      <label className="raw-toggle">
        <input type="checkbox" checked={hideStatus} onChange={(e) => setHideStatus(e.target.checked)} />
        Hide the 5 s status line
      </label>
      <div className="log-box raw" ref={box.ref} onScroll={box.onScroll}>
        {shown.length === 0 && <p className="detail">The server's output shows here once it starts.</p>}
        {shown.map((l) => <div key={l.seq}>{l.text || '\u00a0'}</div>)}
      </div>
    </>
  )
}

export function LogPanel({ events, lines }: { events: ServerEvent[]; lines: ConsoleLine[] }) {
  const [tab, setTab] = useState<'pretty' | 'raw'>('pretty')
  return (
    <section className="panel log">
      <div className="tabs" role="tablist">
        <h2>Log</h2>
        <button role="tab" aria-selected={tab === 'pretty'} onClick={() => setTab('pretty')}>Pretty</button>
        <button role="tab" aria-selected={tab === 'raw'} onClick={() => setTab('raw')}>Raw</button>
      </div>
      {tab === 'pretty' ? <Pretty events={events} /> : <Raw lines={lines} />}
    </section>
  )
}
