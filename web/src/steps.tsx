import { useState, type ReactNode } from 'react'
import { Check, Chevron, Close, DataIcon, Diagram, Law, Message, Search, SourceIcon, Spark, Sum } from './icons'
import type { Company, Step, StepKind, Turn } from './types'
import { count, country, formatDate, FROZEN, modelName } from './util'

/** What each step does. */
export const STEPS: Record<StepKind, { title: string; how: string }> = {
  read: {
    title: 'Read the question',
    how: 'An AI model reads the question and names the company, the topic (owners, business or sanctions) and the separate parts of the question.',
  },
  match: {
    title: 'Match the name',
    how: 'Cyrillic letters become Latin ones, and legal forms such as LLC or AO are removed. Postgres then looks for similar names.',
  },
  owners: {
    title: 'Follow the owners',
    how: 'One recursive SQL query walks from the company to its owners and their owners, up to six steps. It stops at owners on the EU list.',
  },
  shares: {
    title: 'Add up the shares',
    how: 'Code adds up the shares of all listed owners. From 50% the company counts as owned, and it passes on its whole share to the next one.',
  },
  facts: {
    title: 'Collect the evidence',
    how: 'Business figures come from Wikidata and Wikipedia, matched by official company number or by hand. Holdings, public documents and the EU’s reasons for a listing are added.',
  },
  search: {
    title: 'Find the rule',
    how: 'The search runs through EU regulations, guidance and court rulings, once with your words and once with legal words. It compares meaning with multilingual-e5-large and pgvector, and keywords with BM25. GPT-6 Luna reads the best 20 passages and keeps up to four.',
  },
  ai: {
    title: 'Ask the AI',
    how: 'GPT-6 Luna gets the question and all sources. For the findings of a case it is GPT-6.1 Terra. The AI can search again, look up another company or write the answer, for five rounds at most.',
  },
  check: {
    title: 'Check every claim',
    how: 'Code looks up every number, name and source of the draft. A draft with a mistake goes back to the AI, twice at most.',
  },
}

const ICONS: Record<StepKind, () => ReactNode> = {
  read: () => <Message />, match: () => <Search />, owners: () => <Diagram />, shares: () => <Sum />, facts: () => <DataIcon />, search: () => <Law />, ai: () => <Spark />, check: () => <Check />,
}
export const StepIcon = ({ kind }: { kind: StepKind }) => ICONS[kind]()

const time = (ms: number) => (ms < 1 ? '<1 ms' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)

const NEEDS = { owners: 'owners', business: 'business facts', sanctions: 'sanctions rules' }

function summary(s: Step) {
  if (!s.done) return 'Working on it'
  if (s.data.failed) return 'No reply'
  switch (s.kind) {
    case 'read': return `${s.data.company || (s.data.needs.length ? 'No company named' : 'Not about companies or sanctions')}${s.data.needs.length ? `. Needs ${s.data.needs.map((n) => NEEDS[n]).join(' and ')}` : ''}${(s.data.parts?.length ?? 0) > 1 ? `. ${s.data.parts!.length} parts` : ''}`
    case 'match': {
      const alike = s.data.hits.filter((h) => !h.chosen).length
      return s.data.spellings ? `${count(s.data.spellings, 'spelling')} known${alike ? `, ${count(alike, 'similar name')}` : ''}` : s.data.hits.length ? `Best match: ${s.data.hits[0]!.name}` : 'No company found'
    }
    case 'owners': return s.data.links ? `${count(s.data.owners, 'owner')} on ${count(s.data.levels, 'level')}, ${s.data.listed.length || 'none'} on the EU list` : 'No owners needed or recorded'
    case 'shares': return s.data.status === 'listed' ? 'Not needed, the company itself is listed' : s.data.status === 'unknown' ? 'Listed owners found, but no percentages' : s.data.status === 'no_owners' ? 'No owners in the data' : `${s.data.share} held by listed owners`
    case 'facts': return s.data.documents.length ? count(s.data.documents.length, 'source') : 'Nothing more on this company'
    case 'search': return `${count(s.data.candidates, 'passage')} found, best ${s.data.hits.length} kept`
    case 'ai': return (s.data.why?.length ? s.data.why : s.data.chose).map((x) => x.replace(/\.$/, '')).join('. ') || 'No decision, asked again'
    case 'check':
      if (!s.data.passed) return `Rejected. ${s.data.problems.join(' ')}`
      return `Passed: ${[s.data.numbers.length && count(s.data.numbers.length, 'number'), s.data.cited && count(s.data.cited, 'source')].filter(Boolean).join(', ') || 'nothing to check'}`
  }
}

function Detail({ s }: { s: Step }) {
  if (!s.done || s.data.failed) return null
  if (s.kind === 'match') return (
    <>
      <p>Searched for “{s.data.query}”{s.data.plain && <>, compared as “{s.data.plain}”</>}</p>
      {s.data.hits.length > 1 && (
        <table>
          <thead><tr><th scope="col">Name</th><th scope="col" className="num">Similarity</th></tr></thead>
          <tbody>{s.data.hits.map((h, i) => (
            <tr key={i}><td>{h.name}<span>{[(h.country ?? '').split(',').slice(0, 2).map(country).filter(Boolean).join(', '), h.chosen ? 'this company' : 'a different entry', h.listed && 'on the EU list'].filter(Boolean).join(', ')}</span></td><td className="num">{h.match === undefined ? '' : `${Math.round(h.match * 100)}%`}</td></tr>
          ))}</tbody>
        </table>
      )}
    </>
  )
  if (s.kind === 'owners' && s.data.listed.length) return <p>On the EU list: {s.data.listed.join(', ')}</p>
  if (s.kind === 'shares') return (
    <>
      {s.data.parts.length > 0 && (
        <table><tbody>
          {s.data.parts.map((p) => <tr key={p.name}><td>{p.name}<span>{p.listed ? 'on the EU list' : 'counts as owned by a listed owner'}</span></td><td className="num">{p.share ?? 'unknown'}</td></tr>)}
          <tr><th scope="row">Together</th><td className="num"><b>{s.data.status === 'unknown' ? 'unknown' : s.data.share}</b></td></tr>
        </tbody></table>
      )}
      <p>{s.data.text}</p>
    </>
  )
  if (s.kind === 'facts' && s.data.documents.length) return (
    <table><tbody>{s.data.documents.map((d) => <tr key={d.title}><td>{d.title}<span>{[d.publisher, d.date && formatDate(d.date)].filter(Boolean).join(', ')}</span></td></tr>)}</tbody></table>
  )
  if (s.kind === 'search') return (
    <>
      <p>Searched for “{s.data.query}”{!s.data.meaning && ', by keywords only'}</p>
      <table>
        <thead><tr><th scope="col">Passage</th><th scope="col" className="num">Meaning</th><th scope="col" className="num">Words</th></tr></thead>
        <tbody>{s.data.hits.map((h, i) => (
          <tr key={i}><td>{h.heading}<span>{h.title}</span></td><td className="num">{h.by_meaning ?? '–'}</td><td className="num">{h.by_words ?? '–'}</td></tr>
        ))}</tbody>
      </table>
      <p className="as">Best passage first. The numbers are the rank in the searches.</p>
    </>
  )
  if (s.kind === 'ai' || s.kind === 'read') return (
    <dl>
      {s.kind === 'ai' && <><dt>Decided</dt><dd>{s.data.chose.join('. ')}</dd></>}
      <dt>Model</dt><dd>{s.data.model}</dd>
      <dt>Read</dt><dd>{count(s.data.read ?? 0, 'token')}</dd>
      <dt>Written</dt><dd>{count(s.data.written ?? 0, 'token')}</dd>
      <dt>Cost</dt><dd>${s.data.cost_usd.toFixed(4)}</dd>
    </dl>
  )
  if (s.kind === 'check' && s.data.numbers.length > 0) return (
    <table>
      <thead><tr><th scope="col">Number</th><th scope="col">Found in</th></tr></thead>
      <tbody>{s.data.numbers.map((n) => <tr key={n.value}><td>{n.value}</td><td>{n.sources.length ? n.sources.map((x) => <span key={x}>{x}</span>) : <span className="bad">No cited source</span>}</td></tr>)}</tbody>
    </table>
  )
  return null
}

const Mark = ({ state }: { state: 'open' | 'running' | 'done' | 'bad' }) => (
  <span className={`mark ${state}`}>{state === 'done' ? <Check /> : state === 'bad' ? <Close /> : null}</span>
)

function StepRow({ s }: { s: Step }) {
  const [open, setOpen] = useState(false)
  const bad = s.done && (s.data.failed || (s.kind === 'check' && !s.data.passed))
  const info = STEPS[s.kind]
  return (
    <li className={bad ? 'bad-step' : undefined}>
      <button aria-expanded={open} onClick={() => setOpen(!open)}>
        <Mark state={bad ? 'bad' : s.done ? 'done' : 'running'} />
        <b>{info.title}</b><span className="ms">{s.done && s.ms !== undefined && time(s.ms)}<Chevron /></span>
        <span className="sum">{summary(s)}</span>
      </button>
      {open && <div className="more"><Detail s={s} /><p>{info.how}</p></div>}
    </li>
  )
}

/** One of the small cards next to the conversation. */
function Fold({ title, value, start = false, children }: { title: string; value: string; start?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(start)
  return (
    <section className="fold">
      <h3><button aria-expanded={open} onClick={() => setOpen(!open)}>{title}<span>{value}</span><Chevron /></button></h3>
      {open && <div>{children}</div>}
    </section>
  )
}

function goToSource(turn: number, n: number) {
  const head = document.querySelector<HTMLElement>(`[data-turn="${turn}"] [data-n="${n}"] .src-head`)
  if (!head) return
  if (head.getAttribute('aria-expanded') === 'false') head.click()
  head.focus({ preventScroll: true })
  head.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
}

/** Steps, sources and usage of one answer. */
export function StepsPanel({ company, turns, date, modal, onClose }: { company?: Company; turns: Turn[]; date: string; modal: boolean; onClose: () => void }) {
  const last = turns.at(-1)
  const [picked, setPicked] = useState<number | null>(null)
  const turn = turns.find((t) => t.id === picked) ?? last
  const steps = turn ? [...(company && !turn.question ? company.steps : []), ...turn.steps] : []
  const a = turn?.answer
  const calls = steps.flatMap((s) => (s.done && !s.data.failed && (s.kind === 'ai' || s.kind === 'read') ? [s.data] : []))
  const sum = (key: 'read' | 'written') => calls.reduce((n, c) => n + (c[key] ?? 0), 0)
  return (
    <aside className="doc steps-panel" id="steps" role={modal ? 'dialog' : undefined} aria-modal={modal || undefined} aria-label="Steps, sources and usage">
      {modal && <header><h2>Behind this answer</h2><button className="icon" aria-label="Close" onClick={onClose}><Close /></button></header>}
      <div className="doc-body">
        {turns.length > 1 && (
          <select aria-label="Question" value={turn?.id} onChange={(e) => setPicked(Number(e.target.value) === last?.id ? null : Number(e.target.value))}>
            {turns.map((t) => <option key={t.id} value={t.id}>{t.question || FROZEN}</option>)}
          </select>
        )}
        <Fold title="Steps" value={String(steps.length)} start>
          <ol className="steps" key={turn?.id ?? 0}>{steps.map((s) => <StepRow key={s.n} s={s} />)}</ol>
        </Fold>
        {!!a?.sources.length && (
          <Fold title="Sources" value={String(a.sources.length)}>
            <ul className="source-list">
              {a.sources.map((s) => <li key={s.n}><button onClick={() => { if (modal) onClose(); requestAnimationFrame(() => goToSource(turn!.id, s.n)) }}><SourceIcon kind={s.kind} />{s.title}</button></li>)}
            </ul>
          </Fold>
        )}
        {!!a?.seconds && (
          <Fold title="Usage" value={`${a.seconds} s`}>
            <dl>
              <dt>Cost</dt><dd>${a.cost_usd.toFixed(4)}</dd>
              <dt>AI calls</dt><dd>{calls.length}</dd>
              <dt>Tokens read</dt><dd>{sum('read').toLocaleString('en-GB')}</dd>
              <dt>Tokens written</dt><dd>{sum('written').toLocaleString('en-GB')}</dd>
              <dt>Models</dt><dd>{[...new Set(calls.map((c) => modelName(c.model)))].join(', ')}</dd>
              {a.recorded && <><dt>Recorded</dt><dd>{formatDate(date)}</dd></>}
            </dl>
          </Fold>
        )}
      </div>
    </aside>
  )
}
