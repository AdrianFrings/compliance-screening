import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { place, type Placed } from './layout'
import type { Graph } from './types'
import { count, countries, formatDate, useMedia } from './util'

const BUILDING = 'M-7 9V-9H1.5V9M1.5-3H7V9M-9.5 9H9.5M-3.6-5H-2M-3.6-1H-2M-3.6 3H-2'
const PERSON = 'M0-8.5a4 4 0 1 1 0 8 4 4 0 0 1 0-8ZM-7.5 9C-7 4.6-4 2.6 0 2.6S7 4.6 7.5 9'

/** Small faded dots for the other companies an owner holds. The first few stand for all of them. */
function around(n: Placed, owned: boolean) {
  const many = Math.min(6, n.others)
  const slots = owned ? [-150, -30, -122, -58, -172, -8] : [-90, -140, -40, -115, -65, -165]
  return slots.slice(0, many).map((deg, i) => {
    const a = (deg * Math.PI) / 180, d = n.r + (i % 2 ? 20 : 27)
    return { x: Math.cos(a) * d, y: Math.sin(a) * d, x0: Math.cos(a) * n.r, y0: Math.sin(a) * n.r }
  })
}

export function OwnerGraph({ graph, notes, onOpen }: { graph: Graph; notes: boolean; onOpen?: (id: string) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [picked, setPicked] = useState<string | null>(null)
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    setWidth(el.clientWidth)
    const ro = new ResizeObserver(() => setWidth(el.clientWidth))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const g = useMemo(() => (width ? place(graph, width) : null), [graph, width])
  useLayoutEffect(() => {
    const el = box.current
    if (el && g) el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2
  }, [g])

  const scale = g ? Math.min(1, Math.max(0.88, width / g.width)) : 1
  const node = g?.nodes.find((n) => n.id === picked)
  const touch = useMedia('(pointer: coarse)')
  const canOpen = (n: Placed) => !!onOpen && n.level > 0 && (n.kind === 'company' || n.listed)
  const name = (id: string) => graph.nodes.find((n) => n.id === id)?.label ?? ''
  const hasOwner = new Set(graph.links.map((l) => l.asset))
  const red = graph.links.some((l) => l.counts), other = graph.links.some((l) => !l.counts)

  return (
    <figure className="net">
      <div className="net-box" ref={box}>
        {g && (
          <svg width={g.width * scale} height={g.height * scale} viewBox={`0 0 ${g.width} ${g.height}`} role="group" aria-label={`Owners of ${name(graph.nodes[0]!.id)}`} onMouseLeave={() => { if (!touch) setPicked(null) }}>
            <defs>
              <marker id="tip" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 10 5 0 10z" /></marker>
              <marker id="tip-red" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="13" markerHeight="13" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 10 5 0 10z" /></marker>
            </defs>
            {g.links.map((l) => (
              <path key={`${l.owner}>${l.asset}`} d={l.path} className={`net-line${l.counts ? ' red' : ''}${l.share ? '' : ' unknown'}`} markerEnd={`url(#${l.counts ? 'tip-red' : 'tip'})`} />
            ))}
            {g.nodes.map((n) => (
              <g key={n.id} transform={`translate(${n.x} ${n.y})`} tabIndex={0} role={canOpen(n) ? 'link' : 'img'} onMouseEnter={() => setPicked(n.id)} onFocus={() => setPicked(n.id)} onBlur={() => { if (!touch) setPicked(null) }}
                onClick={() => (canOpen(n) && !touch ? onOpen!(n.id) : setPicked(n.id))} onKeyDown={(e) => { if (e.key === 'Enter' && canOpen(n)) onOpen!(n.id) }}
                aria-label={describe(n)} className={`net-node${canOpen(n) ? ' opens' : ''}${n.level === 0 ? ' root' : ''}${n.listed ? ' listed' : n.counts && n.level > 0 ? ' counts' : ''}`}>
                {n.level > 0 && around(n, hasOwner.has(n.id)).map((d, i) => (
                  <g className="net-dot" key={i}><path d={`M${d.x0} ${d.y0}L${d.x} ${d.y}`} /><circle cx={d.x} cy={d.y} r={i % 2 ? 3.5 : 4.5} /></g>
                ))}
                <circle r={n.r} className="net-disc" />
                <path d={n.kind === 'person' ? PERSON : BUILDING} className="net-icon" transform={n.level === 0 ? 'scale(1.18)' : undefined} />
                <foreignObject x={-65} y={n.r + 4} width={130} height={80}><div className="net-label"><span>{n.label}</span>{n.listed && <em>On the EU list</em>}</div></foreignObject>
              </g>
            ))}
            {g.links.map((l) => {
              const note = notes ? l.note : null
              const text = note?.text ?? (l.share ? `${l.at_least ? 'at least ' : ''}${l.share}` : 'share unknown')
              const w = text.length * 7.3 + 14
              return (
                <g key={`${l.owner}>${l.asset}`} transform={`translate(${l.at.x} ${l.at.y})`} className={`net-share${l.counts ? ' red' : ''}${note ? ' noted' : ''}`}>
                  <rect x={-w / 2} y={-11} width={w} height={22} rx={11} /><text textAnchor="middle" y={4.5}>{text}</text>
                  <title>{note ? `${note.source}. The ownership data says: ${l.share ?? 'share unknown'}.` : l.since ? `Since ${formatDate(l.since)}` : 'No date recorded'}</title>
                </g>
              )
            })}
          </svg>
        )}
      </div>
      <figcaption>
        {node ? <span>{describe(node)}{touch && canOpen(node) && <> <button className="link" onClick={() => onOpen!(node.id)}>Open</button></>}</span> : (
          <>
            {red && <span className="key red"><i />Stake that leads to a listed owner</span>}
            {other && <span className="key"><i />{red ? 'Other stakes' : 'Stakes'}</span>}
            {graph.nodes.some((n) => n.level > 0 && n.others > 0) && <span className="key dots"><i /><i /><i />Other companies they hold</span>}
            {notes && graph.links.some((l) => l.note) && <span className="key noted"><i />From a document</span>}
            {graph.hidden > 0 && <span>{count(graph.hidden, 'more owner')} further up not shown</span>}
          </>
        )}
      </figcaption>
      <ul className="sr">{graph.links.map((l) => <li key={`${l.owner}>${l.asset}`}>{name(l.owner)} holds {l.share ?? 'an unknown share'} of {name(l.asset)}</li>)}</ul>
    </figure>
  )
}

function describe(n: Placed) {
  const parts = [`${n.label}${countries(n.countries) ? `, ${countries(n.countries)}` : ''}.`]
  if (n.name !== n.label && n.kind === 'company' && n.name.length < 90) parts.push(`In the data: ${n.name}.`)
  if (n.listed) parts.push(`On the EU asset-freeze list${n.since ? ` since ${formatDate(n.since)}` : ''}.`)
  else if (n.level > 0) parts.push('Not on the EU asset-freeze list.')
  if (n.others && n.level > 0) parts.push(`Also holds ${count(n.others, 'other company', 'other companies')}, such as ${n.sample.slice(0, 2).join(' and ')}.`)
  return parts.join(' ')
}
