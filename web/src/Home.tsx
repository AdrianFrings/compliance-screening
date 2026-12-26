import { useEffect, useRef, useState } from 'react'
import { findCompanies } from './api'
import { FinePrint } from './CompanyView'
import { Logo, Search } from './icons'
import { StepList } from './steps'
import type { Case, Hit, World } from './types'
import { countries } from './util'

export function Home({ world, next, done, onOpen }: { world: World; next?: Case; done: number; onOpen: (id: string, label: string) => void }) {
  return (
    <div className="home">
      <div>
        <Logo />
        <h1>Who is behind this company?</h1>
        <p className="lead">The tool follows real ownership data and applies the EU’s 50% rule. You decide.</p>
        <CompanySearch total={world.counts.companies} onOpen={onOpen} />
        {next && (
          <button className="start" onClick={() => onOpen(next.id, next.label)}>
            <span><b>{done ? 'Next prepared case' : 'New here? Start with a prepared case'}</b><span>{next.label}, {next.country}</span></span><em>Open case</em>
          </button>
        )}
        <section className="card-section">
          <h2>What happens with a company</h2>
          <StepList />
        </section>
      </div>
      <FinePrint />
    </div>
  )
}

function CompanySearch({ total, onOpen }: { total: number; onOpen: (id: string, label: string) => void }) {
  const [text, setText] = useState('')
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [at, setAt] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { if (matchMedia('(pointer: fine)').matches) input.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    const q = text.trim()
    setFailed(false)
    if (q.length < 2) { setHits(null); return }
    const ctrl = new AbortController()
    const timer = setTimeout(() => {
      findCompanies(q, ctrl.signal).then((h) => { setHits(h); setAt(0) }, () => { if (!ctrl.signal.aborted) setFailed(true) })
    }, 180)
    return () => { clearTimeout(timer); ctrl.abort() }
  }, [text])
  const pick = (h?: Hit) => { if (h) onOpen(h.id, h.label) }
  return (
    <div className="find-box" role="search">
      <div className="find-field">
        <Search />
        <input ref={input} type="text" value={text} maxLength={120} placeholder="Company name, in Latin or Cyrillic letters" aria-label="Company name" autoComplete="off" spellCheck={false}
          role="combobox" aria-expanded={!!hits?.length} aria-controls="hits" aria-activedescendant={hits?.length ? `hit-${at}` : undefined}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown' && hits?.length) { e.preventDefault(); setAt((at + 1) % hits.length) }
            if (e.key === 'ArrowUp' && hits?.length) { e.preventDefault(); setAt((at - 1 + hits.length) % hits.length) }
            if (e.key === 'Enter' && !e.nativeEvent.isComposing) pick(hits?.[at])
            if (e.key === 'Escape') setText('')
          }} />
        {!text && <span className="as">{total.toLocaleString('en-GB')} companies</span>}
      </div>
      {hits && hits.length > 0 && (
        <ul id="hits" role="listbox" aria-label="Matching companies">
          {hits.map((h, i) => (
            <li key={h.id} id={`hit-${i}`} role="option" aria-selected={i === at} onMouseEnter={() => setAt(i)} onClick={() => pick(h)}>
              <span><b>{h.label}</b><span>{[countries(h.countries), h.name.toLowerCase() !== h.label.toLowerCase() && h.name].filter(Boolean).join(', ') || 'Country unknown'}</span></span>
              <em>{h.person ? 'Person on the EU list' : h.has_owners ? 'Owners known' : 'No owners in the data'}</em>
            </li>
          ))}
        </ul>
      )}
      <p className="as" role="status">{failed ? 'The search didn’t answer. Please try again.' : hits && !hits.length ? 'No similar name in the data. That is not an all-clear.' : ''}</p>
    </div>
  )
}
