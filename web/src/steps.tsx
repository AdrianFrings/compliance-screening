import { useState } from 'react'
import { Check, Chevron, Close } from './icons'
import type { Company, Step, StepKind, Turn } from './types'
import { count, country, formatDate } from './util'

/** What each step is and how it was built. Shown on the start page and next to the findings. */
export const STEPS: Record<StepKind, { title: string; how: string; file: string; by: string }> = {
  match: {
    title: 'Match the name', by: 'Code',
    how: 'Cyrillic letters are turned into Latin ones, legal forms such as LLC or AO are removed, and spellings that sound alike become equal. Postgres then finds similar names. Look-alikes are shown, so they aren’t mistaken for the company.',
    file: 'server/names.py',
  },
  owners: {
    title: 'Follow the owners', by: 'Database',
    how: 'One recursive SQL query walks from the company to its owners, their owners and so on, up to six steps. It stops at owners on the EU list.',
    file: 'server/graph.py',
  },
  shares: {
    title: 'Add up the shares', by: 'Code',
    how: 'Plain arithmetic. Shares of several listed owners are added together, and 50% or more counts. A company that counts as owned passes on its whole share. The AI never calculates.',
    file: 'server/ownership.py',
  },
  facts: {
    title: 'Collect the evidence', by: 'Database',
    how: 'Notes from public documents about this company, and the EU’s own reasons for listing its owners. Only documents tied to these companies are used.',
    file: 'server/assistant.py',
  },
  search: {
    title: 'Find the rule', by: 'Database and AI',
    how: 'Two searches run through EU regulations, guidance and court rulings. The first compares meaning (multilingual-e5-large embeddings, pgvector), also with everyday questions the AI wrote for each passage beforehand. The second compares keywords (BM25 in SQL), so rare words count more. Their rankings are merged, and laws count more than the background part of a ruling.',
    file: 'server/search.py',
  },
  ai: {
    title: 'Ask the AI', by: 'AI',
    how: 'The model compares the calculation with the documents. It can search again, look up another company or write the result. A plain Python loop runs its choice, five rounds at most. There is no agent framework.',
    file: 'server/assistant.py',
  },
  check: {
    title: 'Check every claim', by: 'Code',
    how: 'Code, not AI: every source must exist, every number and name must appear in one, nobody may be called listed who isn’t, and the conclusion must fit the calculation. A failed draft goes back to the AI with the reason, twice at most.',
    file: 'server/verify.py',
  },
}

const time = (ms: number) => (ms < 1 ? '<1 ms' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)

function summary(s: Step) {
  if (!s.done) return 'Working on it'
  if (s.data.failed) return 'No reply'
  switch (s.kind) {
    case 'match': {
      const alike = s.data.hits.filter((h) => !h.chosen).length
      return s.data.spellings ? `${count(s.data.spellings, 'spelling')} known${alike ? `, ${count(alike, 'similar name')}` : ''}` : s.data.hits.length ? `Best match: ${s.data.hits[0]!.name}` : 'No company found'
    }
    case 'owners': return s.data.links ? `${count(s.data.owners, 'owner')} on ${count(s.data.levels, 'level')}, ${s.data.listed.length || 'none'} on the EU list` : 'No owners needed or recorded'
    case 'shares': return s.data.status === 'listed' ? 'Not needed, the company itself is listed' : s.data.status === 'unknown' ? 'Listed owners found, but no percentages' : s.data.status === 'no_owners' ? 'No owners in the data' : `${s.data.share} held by listed owners`
    case 'facts': return s.data.documents.length ? count(s.data.documents.length, 'document') : 'No documents about this company'
    case 'search': return `${count(s.data.candidates, 'passage')} found, best ${s.data.hits.length} kept`
    case 'ai': return s.data.chose.join('. ') || 'No decision, asked again'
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
    <table><tbody>{s.data.documents.map((d) => <tr key={d.title}><td>{d.title}<span>{d.publisher}, {formatDate(d.date)}</span></td></tr>)}</tbody></table>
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
      <p className="as">Best match first. The numbers are the rank in each search.</p>
    </>
  )
  if (s.kind === 'ai') return (
    <dl>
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
      {open && <div className="more"><Detail s={s} /><p>{info.how}</p><p className="as"><code>{info.file}</code></p></div>}
    </li>
  )
}

/** All steps with their explanation, before anything ran. */
export function StepList({ only }: { only?: StepKind[] }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <ol className="steps card">
      {Object.entries(STEPS).filter(([kind]) => !only || only.includes(kind as StepKind)).map(([kind, info]) => (
        <li key={kind}>
          <button aria-expanded={open === kind} onClick={() => setOpen(open === kind ? null : kind)}>
            <Mark state="open" /><b>{info.title}</b><span className="ms">{info.by}<Chevron /></span>
          </button>
          {open === kind && <div className="more"><p>{info.how}</p><p className="as"><code>{info.file}</code></p></div>}
        </li>
      ))}
    </ol>
  )
}

export function StepsPanel({ company, turns, date, modal, onClose }: { company?: Company; turns: Turn[]; date: string; modal: boolean; onClose: () => void }) {
  const last = turns.at(-1)
  const [picked, setPicked] = useState<number | null>(null)
  const turn = turns.find((t) => t.id === picked) ?? last
  const steps = [...(company && (!turn || !turn.question) ? company.steps : []), ...(turn?.steps ?? [])]
  const a = turn?.answer
  return (
    <aside className="doc steps-panel" id="steps" role={modal ? 'dialog' : undefined} aria-modal={modal || undefined} aria-labelledby="steps-title">
      <header><h2 id="steps-title">Steps</h2><button className="icon" aria-label="Close steps" onClick={onClose}><Close /></button></header>
      <div className="doc-body">
        {turns.length > 1 && (
          <select aria-label="Steps of" value={turn?.id} onChange={(e) => setPicked(Number(e.target.value) === last?.id ? null : Number(e.target.value))}>
            {turns.map((t) => <option key={t.id} value={t.id}>{t.question || 'Findings'}</option>)}
          </select>
        )}
        {steps.length > 0 && <ol className="steps card" key={turn?.id ?? 0}>{steps.map((s) => <StepRow key={s.n} s={s} />)}</ol>}
        {!turn && company && <p className="as total">The other steps run after your decision.</p>}
        {!!a?.seconds && <p className="as total">{a.seconds} seconds and ${a.cost_usd.toFixed(4)}{a.recorded ? `. Recorded on ${formatDate(date)}, so this prepared case costs nothing to view.` : ' in total'}</p>}
      </div>
    </aside>
  )
}
