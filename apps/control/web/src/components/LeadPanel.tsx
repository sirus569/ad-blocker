import type { ServerStatus } from '../api'
import { leadView } from '../logic'

export function LeadPanel({ status }: { status: ServerStatus | null }) {
  const view = leadView(status)
  return (
    <section className={`panel lead tone-${view.tone}`}>
      <h2>Lead</h2>
      <p className="lead-big">{view.big}</p>
      {view.note && <p className="detail">{view.note}</p>}
    </section>
  )
}
