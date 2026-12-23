import type { ControlState } from '../api'
import { checklist } from '../logic'

const MARK = { done: '✓', waiting: '…', todo: '' }

export function Checklist({ state }: { state: ControlState | null }) {
  const items = checklist(state)
  const next = items.find((i) => i.state !== 'done')
  return (
    <section className="panel checklist">
      <h2>Getting ready</h2>
      <ol>
        {items.map((i) => (
          <li key={i.id} className={`check-${i.state}${i === next ? ' next' : ''}`}>
            <span className="mark">{MARK[i.state]}</span>
            <span>
              {i.label}
              {i.state !== 'done' && i === next && <span className="hint">{i.hint}</span>}
            </span>
          </li>
        ))}
      </ol>
      {!next && <p className="all-set">All set. Enjoy the game.</p>}
    </section>
  )
}
