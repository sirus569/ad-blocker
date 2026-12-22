// The learned logo for the detector's program: where it sits in the picture and
// the pixels the detector watches, drawn from the saved template.
import { useEffect, useState } from 'react'
import { getTemplate, type LogoTemplate } from '../api'
import { CORNER_NAMES, cornerRect, maskPath } from '../logic'

type Loaded = { name: string; template: LogoTemplate | null } | null

export function LogoPicture({ program, logo }: { program: string; logo: string | null }) {
  const [got, setGot] = useState<Loaded>(null)

  // Fetch again when the program changes or the logo state does (a logo just learned or forgotten).
  useEffect(() => {
    let live = true
    getTemplate(program)
      .then((r) => { if (live && r.ok) setGot({ name: program, template: r.template ?? null }) })
      .catch(() => {})
    return () => { live = false }
  }, [program, logo])

  if (!got || got.name !== program) return null
  const t = got.template
  if (!t) return <p className="detail">No logo learned yet for {program}.</p>

  const c = cornerRect(t)
  const path = maskPath(t)
  return (
    <figure className="logo-picture">
      <svg className="logo-frame" viewBox={`0 0 ${t.cropW} ${t.cropH}`} role="img"
        aria-label={`The logo sits in the ${CORNER_NAMES[t.corner]} corner`}>
        <rect className="frame" x={0} y={0} width={t.cropW} height={t.cropH} />
        <rect className="corner" x={c.x} y={c.y} width={c.w} height={c.h} />
        <path className="mask" d={path} transform={`translate(${c.x} ${c.y})`} />
      </svg>
      <svg className="logo-zoom" viewBox={`0 0 ${t.w} ${t.h}`} role="img" aria-label="The learned logo pixels, enlarged">
        <rect className="corner" x={0} y={0} width={t.w} height={t.h} />
        <path className="mask" d={path} />
      </svg>
      <figcaption className="detail">
        Learned logo: {CORNER_NAMES[t.corner]} corner, {t.mask.length} pixels.
      </figcaption>
    </figure>
  )
}
