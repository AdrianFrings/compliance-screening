import { OwnerGraph } from './OwnerGraph'
import type { Company } from './types'

/** What is known about a company without asking the AI: business, owners, holdings. */
export function Overview({ company, practice, notes, onCompany }: { company: Company; practice: boolean; notes: boolean; onCompany: (id: string) => void }) {
  const { profile: p, graph } = company
  const root = graph.nodes.find((n) => n.level === 0)!
  const text = p.summary ?? (p.about && `${p.about[0]!.toUpperCase()}${p.about.slice(1)}.`)
  // Products are left to the AI's answers. The description covers them here.
  const facts = [...p.facts.filter((f) => !['Industry', 'Products'].includes(f.name)), ...p.facts.filter((f) => f.name === 'Industry')]
  const more = p.holds_total - p.holds.length
  return (
    <div className="overview">
      {!practice && (text || facts.length > 0) && (
        <section className="facts" aria-label="About the company">
          {text && <p>{text}</p>}
          {facts.length > 0 && <dl>{facts.map((f) => <div key={f.name} className={f.name === 'Industry' ? 'wide' : undefined}><dt>{f.name}{f.year && `, ${f.year}`}</dt><dd>{f.text}</dd></div>)}</dl>}
          {(p.page || p.wikidata) && (
            <p className="as">From {p.page && <a href={p.page} target="_blank" rel="noreferrer">Wikipedia</a>}{p.page && p.wikidata && ' and '}{p.wikidata && <a href={p.wikidata} target="_blank" rel="noreferrer">Wikidata</a>}{p.summary && ', shortened by AI'}</p>
          )}
        </section>
      )}
      {!practice && root.kind !== 'person' && <h2>Owners</h2>}
      <OwnerGraph graph={graph} notes={notes} onOpen={practice ? undefined : onCompany} />
      {graph.nodes.length === 1 && root.kind !== 'person' && <p className="as center">{root.listed ? 'It is listed itself, so its owners don’t matter for the 50% rule.' : 'The data has no owners for this company. That is not an all-clear.'}</p>}
      {!practice && p.holds.length > 0 && (
        <section>
          <h2>Holds stakes in</h2>
          <div className="chips">
            {p.holds.map((h) => <button className="chip" key={h.id} onClick={() => onCompany(h.id)}>{h.label}{h.share && <span>{h.share}</span>}</button>)}
            {more > 0 && <span className="as">and {more.toLocaleString('en-GB')} more</span>}
          </div>
        </section>
      )}
    </div>
  )
}
