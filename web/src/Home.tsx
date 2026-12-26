import { useEffect, useRef, useState } from 'react'
import { findCompanies } from './api'
import { FinePrint } from './CompanyView'
import { Logo, Up } from './icons'
import type { Hit, World } from './types'
import { countries } from './util'

const EXAMPLES = [
  ['Business', ['What does MTS do, and how much does it earn?', 'How many people work at Volkswagen?']],
  ['Owners', ['Who owns the PCK refinery in Schwedt?', 'What other companies does Sistema own?']],
  ['Sanctions', ['Is Rosneft Deutschland’s money frozen?', 'When does a company count as owned by a listed person?']],
] as const

export function Home({ world, onOpen, onAsk, onCases }: { world: World; onOpen: (id: string) => void; onAsk: (q: string) => void; onCases: () => void }) {
  return (
    <div className="home">
      <div>
        <Logo />
        <h1>Ask about a company</h1>
        <p className="lead">What it does, who owns it, and whether EU sanctions reach it.</p>
        <AskBox onOpen={onOpen} onAsk={onAsk} />
        {!world.live && <p className="notice">The AI is paused at the moment. Company pages and practice cases still work.</p>}
        <div className="examples">
          {EXAMPLES.map(([name, questions]) => (
            <section key={name}><h2>{name}</h2>{questions.map((q) => <button key={q} onClick={() => onAsk(q)}>{q}</button>)}</section>
          ))}
        </div>
        <p className="or">Or decide yourself: <button className="link" onClick={onCases}>{world.cases.length} practice cases</button></p>
      </div>
      <FinePrint />
    </div>
  )
}

/** Takes a question or a name. While a name is typed, matching companies appear below. */
function AskBox({ onOpen, onAsk }: { onOpen: (id: string) => void; onAsk: (q: string) => void }) {
  const [text, setText] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [at, setAt] = useState(-1) // -1: nothing chosen, Enter asks
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { if (matchMedia('(pointer: fine)').matches) input.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    const q = text.trim()
    if (q.length < 2 || q.length > 60 || q.includes('?')) { setHits([]); setAt(-1); return }
    const ctrl = new AbortController()
    const timer = setTimeout(() => {
      findCompanies(q, ctrl.signal).then((h) => {
        const good = h.filter((x) => x.match >= 0.75).slice(0, 6)
        setHits(good)
        setAt(good[0]?.exact ? 0 : -1)
      }, () => { if (!ctrl.signal.aborted) setHits([]) })
    }, 180)
    return () => { clearTimeout(timer); ctrl.abort() }
  }, [text])
  const send = () => {
    const chosen = hits[at]
    if (chosen) onOpen(chosen.id)
    else if (text.trim().length > 1) onAsk(text.trim())
  }
  return (
    <form className="find-box" onSubmit={(e) => { e.preventDefault(); send() }}>
      <div className="find-field">
        <input ref={input} type="text" value={text} maxLength={500} placeholder="A question or a company name" aria-label="A question or a company name" autoComplete="off"
          role="combobox" aria-expanded={hits.length > 0} aria-controls="hits" aria-autocomplete="list" aria-activedescendant={at >= 0 ? `hit-${at}` : undefined}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            const steps = hits.length + 1
            if (e.key === 'ArrowDown' && hits.length) { e.preventDefault(); setAt(((at + 2) % steps) - 1) }
            if (e.key === 'ArrowUp' && hits.length) { e.preventDefault(); setAt(((at + 1 + steps - 1) % steps) - 1) }
            if (e.key === 'Escape') setHits([])
          }} />
        <button type="submit" className="send" aria-label="Ask" disabled={text.trim().length < 2}><Up /></button>
      </div>
      {hits.length > 0 && (
        <ul id="hits" role="listbox" aria-label="Matching companies">
          {hits.map((h, i) => (
            <li key={h.id} id={`hit-${i}`} role="option" aria-selected={i === at} onMouseEnter={() => setAt(i)} onMouseLeave={() => setAt(-1)} onClick={() => onOpen(h.id)}>
              <span><b>{h.label}</b><span>{[countries(h.countries), h.name.toLowerCase() !== h.label.toLowerCase() && h.name].filter(Boolean).join(', ') || 'Country unknown'}</span></span>
              <em>{h.person ? 'Person on the EU list' : h.has_owners ? 'Owners known' : 'No owners in the data'}</em>
            </li>
          ))}
        </ul>
      )}
      <p className="sr" role="status">{hits.length ? `${hits.length} matching companies` : ''}</p>
    </form>
  )
}
