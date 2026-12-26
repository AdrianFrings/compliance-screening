import { useState, type ReactNode } from 'react'
import { Bars, Brand, Close, Search } from './icons'
import type { Case, Page, World } from './types'
import { formatDate, VERDICTS, type Decisions } from './util'

export function Sidebar({ world, page, current, recent, decisions, hidden, onClose, onHome, onOpen, onPage, onReset }: {
  world: World | null; page: Page; current?: string; recent: { id: string; label: string }[]; decisions: Decisions; hidden: boolean
  onClose: () => void; onHome: () => void; onOpen: (id: string, label: string) => void; onPage: (p: Page) => void; onReset: () => void
}) {
  const cases = world?.cases ?? []
  const done = cases.filter((c) => c.id in decisions).length
  const row = (c: Pick<Case, 'id' | 'label'>, small: string, dot: boolean) => (
    <button className="row item" key={c.id} aria-current={c.id === current ? 'true' : undefined} onClick={() => onOpen(c.id, c.label)}>
      <span>{c.label}{c.id in decisions ? <span className="ok">You: {VERDICTS[decisions[c.id]!]}</span> : <span>{small}</span>}</span>
      {dot && <i className="dot" />}
    </button>
  )
  return (
    <nav className="side" id="side" aria-label="Cases" style={hidden ? { visibility: 'hidden' } : undefined}>
      <div className="side-top">
        <a href="/" className="home-link" onClick={(e) => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); onHome() }}><Brand /></a>
        <button className="icon only-phone" aria-label="Close menu" onClick={onClose}><Close /></button>
      </div>
      <button className="row" aria-current={page === 'home' ? 'true' : undefined} onClick={onHome}><Search />Screen a company</button>
      <PageLink className="row" page="results" current={page} onPage={onPage}><Bars />Test results</PageLink>
      <div className="tree">
        {recent.length > 0 && <><h2 className="lab">Your searches</h2>{recent.map((c) => row(c, 'Not decided', false))}</>}
        {world && (
          <>
            <h2 className="lab">Cases<span>{done} of {cases.length}<i><i style={{ width: `${(done / cases.length) * 100}%` }} /></i></span></h2>
            {cases.map((c) => row(c, c.country, !(c.id in decisions)))}
          </>
        )}
      </div>
      <div className="small">
        {world && <p>Data from {formatDate(world.date)}</p>}
        <PageLink page="about" current={page} onPage={onPage}>Data and privacy</PageLink>
        <a href="https://adrianfrings.com">Imprint</a>
        {Object.keys(decisions).length > 0 && <Reset onReset={onReset} />}
      </div>
    </nav>
  )
}

function PageLink({ page, current, onPage, className, children }: { page: Page; current: Page; onPage: (p: Page) => void; className?: string; children: ReactNode }) {
  return (
    <a className={className} href={`/${page}`} aria-current={current === page ? 'page' : undefined}
      onClick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); onPage(page) }}>{children}</a>
  )
}

function Reset({ onReset }: { onReset: () => void }) {
  const [sure, setSure] = useState(false)
  return sure
    ? <span className="sure" role="group" aria-label="Delete your decisions?">Delete your decisions? <button autoFocus onClick={onReset}>Yes</button> <button onClick={() => setSure(false)}>No</button></span>
    : <button onClick={() => setSure(true)}>Start over</button>
}
