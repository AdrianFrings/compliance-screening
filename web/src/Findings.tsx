import { useRef, useState, type ReactNode } from 'react'
import { SourceIcon } from './icons'
import { inline } from './Markdown'
import type { Answer, Source, Verdict } from './types'
import { formatDate, VERDICTS } from './util'

export type OpenDocument = (id: string, quote: string, opener: HTMLElement) => void

const ANSWERS: Record<Verdict, string> = {
  blocked: 'Treat the funds as frozen.',
  look_closer: 'Something has to be settled first.',
  no_match: 'Nothing found that points to a listed owner. That is not proof.',
}

/** children: what is shown between the answer and its sources. */
export function AnswerView({ answer, decided, onOpen, children }: { answer: Answer; decided?: Verdict; onOpen: OpenDocument; children?: ReactNode }) {
  const { sources } = answer
  const [open, setOpen] = useState<number[]>([])
  const [marked, setMarked] = useState<number | null>(null)
  const list = useRef<HTMLDivElement>(null)

  const show = (n: number) => {
    setOpen((o) => (o.includes(n) ? o : [...o, n]))
    setMarked(n)
    requestAnimationFrame(() => {
      const el = list.current?.querySelector<HTMLElement>(`[data-n="${n}"]`)
      el?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
      el?.querySelector<HTMLElement>('.src-head')?.focus({ preventScroll: true })
    })
  }
  const marker = (n: number, key: string): ReactNode => {
    const s = sources.find((x) => x.n === n)
    return s && <span key={key} className="nb">{'\u00a0'}<button className="ref" onClick={() => show(n)} aria-label={`Source ${n}: ${s.title} ${s.place}`}>[{n}]</button></span>
  }

  return (
    <>
      {answer.outcome === 'findings' ? (
        <div className="find">
          <div className={`verdict ${answer.verdict}`}><b>{VERDICTS[answer.verdict]}</b><span>{ANSWERS[answer.verdict]}</span></div>
          {decided && <p className="as">{decided === answer.verdict ? 'You came to the same conclusion.' : `You decided “${VERDICTS[decided]}”. The findings come to a different conclusion.`}</p>}
          <h2>{answer.headline}</h2>
          <ul>{answer.points.map((p, i) => <li key={i}>{inline(p, marker, `${i}-`)}</li>)}</ul>
          {answer.next_step && <p className="next-step"><b>To settle it</b>{inline(answer.next_step, marker, 'n-')}</p>}
        </div>
      ) : <div className="ans-text">{blocks(answer.text, marker)}</div>}
      {children}
      {sources.length > 0 && (
        <div className="src" ref={list} role="group" aria-label="Sources">
          {sources.map((s) => (
            <SourceRow key={s.n} source={s} open={open.includes(s.n)} marked={marked === s.n} onOpen={onOpen}
              onToggle={() => { setMarked(null); setOpen((o) => (o.includes(s.n) ? o.filter((n) => n !== s.n) : [...o, s.n])) }} />
          ))}
        </div>
      )}
    </>
  )
}

/** Paragraphs and "- " lists. */
function blocks(text: string, marker: (n: number, key: string) => ReactNode) {
  const out: ReactNode[] = []
  let items: string[] = []
  const flush = () => {
    if (items.length) out.push(<ul key={`l${out.length}`}>{items.map((t, i) => <li key={i}>{inline(t, marker, `${out.length}-${i}-`)}</li>)}</ul>)
    items = []
  }
  for (const line of text.split('\n')) {
    const m = /^\s*[-*]\s+(.*)$/.exec(line)
    if (m) items.push(m[1]!)
    else { flush(); if (line.trim()) out.push(<p key={`p${out.length}`}>{inline(line.trim(), marker, `${out.length}-`)}</p>) }
  }
  flush()
  return out
}

function SourceRow({ source: s, open, marked, onToggle, onOpen }: { source: Source; open: boolean; marked: boolean; onToggle: () => void; onOpen: OpenDocument }) {
  const short = s.title.replace(/^Regulation \((EU|EC)\) (?:No )?([\d/]+),.*$/, 'Regulation $2').replace(/^EU Best Practices.*$/, 'EU best practices').replace(/^EU Court of Justice, /, 'EU Court, ')
  const from = s.kind === 'data' ? 'OpenSanctions' : s.kind === 'calculation' ? 'Calculated by code' : s.kind === 'web' ? s.detail.split(',')[0]! : s.detail.split(',')[0]
  // The date is left out where the version already names it.
  const detail = s.detail.replace(/, \d{4}-\d\d-\d\d(?=, consolidated)/, '').replace(/\d{4}-\d\d-\d\d/g, formatDate).replace(/^./, (c) => c.toUpperCase())
  const legal = ['law', 'guidance', 'ruling'].includes(s.kind)
  return (
    <div className={`src-item${marked ? ' marked' : ''}`} data-n={s.n}>
      <button className="src-head" aria-expanded={open} onClick={onToggle}>
        <SourceIcon kind={s.kind} />
        <b>[{s.n}] {short}</b>
        <span>{legal ? s.place : from}</span>
      </button>
      {open && (
        <div className="src-body">
          <blockquote>{s.quote}</blockquote>
          <p className="as">{legal ? `${s.title}. ` : ''}{detail}</p>
          <p className="src-links">
            {s.document && <button className="link" onClick={(e) => onOpen(s.document!, s.quote, e.currentTarget)}>Read in context</button>}
            {s.url && <a className="link" href={s.url} target="_blank" rel="noreferrer">Original source</a>}
          </p>
        </div>
      )}
    </div>
  )
}
