// The detector and TV cards: what each Chrome last told the server.
import type { ReactNode } from 'react'
import type { ServerStatus } from '../api'
import { CONNECTED_S, LOGO_LABEL, type Tone } from '../logic'
import { LogoPicture } from './LogoPicture'

function Row({ label, value, tone }: { label: string; value: ReactNode; tone?: Tone }) {
  return (
    <div className="row">
      <dt>{label}</dt>
      <dd className={tone ? `tone-${tone}` : undefined}>{value}</dd>
    </div>
  )
}

function connection(part: { ok: boolean; age_s: number } | null): { tone: Tone; text: string } {
  if (!part) return { tone: 'off', text: 'Not connected yet' }
  if (part.ok) return { tone: 'good', text: `Connected (${part.age_s.toFixed(0)} s ago)` }
  if (part.age_s <= CONNECTED_S) return { tone: 'warn', text: `Slow (${part.age_s.toFixed(0)} s ago)` }
  return { tone: 'bad', text: `Lost (last heard ${Math.round(part.age_s)} s ago)` }
}

export function DetectorCard({ status }: { status: ServerStatus | null }) {
  const d = status?.detector ?? null
  const c = connection(d)
  return (
    <section className="panel card detector">
      <h2>Detector</h2>
      <dl>
        <Row label="Connection" value={c.text} tone={c.tone} />
        {d && (
          <>
            <Row label="Capture" value={d.capture_ok ? 'Running' : 'Not running: press Start capture'}
              tone={d.capture_ok ? 'good' : 'bad'} />
            <Row label="Channel" value={d.channel || '—'} />
            <Row label="Program" value={d.program || '—'} />
            <Row label="Logo" value={LOGO_LABEL[d.logo ?? ''] ?? d.logo ?? '—'}
              tone={d.logo === 'ok' ? 'good' : d.logo === 'learning' ? 'warn' : 'bad'} />
          </>
        )}
      </dl>
      {d?.program && <LogoPicture program={d.program} logo={d.logo} />}
    </section>
  )
}

export function TvCard({ status }: { status: ServerStatus | null }) {
  const t = status?.tv ?? null
  const c = connection(t)
  return (
    <section className="panel card tv">
      <h2>TV</h2>
      <dl>
        <Row label="Connection" value={c.text} tone={c.tone} />
        {t && (
          <>
            <Row label="Channel" value={t.channel || '—'} tone={status?.channel_mismatch ? 'bad' : undefined} />
            <Row label="Now" value={t.in_break ? 'In a commercial break' : t.paused ? 'Paused' : 'Playing'}
              tone={t.in_break ? 'warn' : undefined} />
          </>
        )}
      </dl>
      {status?.tv_at_live && <p className="warning">TV is at live: no lead</p>}
      {status?.channel_mismatch && <p className="warning">TV and detector are on different channels</p>}
    </section>
  )
}
