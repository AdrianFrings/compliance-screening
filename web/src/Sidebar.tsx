import { useState, type ReactNode } from 'react'
import { Close, List, Logo, Panel, Plus, Shield } from './icons'
import type { Page, World } from './types'
import { formatDate, type Decisions } from './util'

export function Sidebar({ world, narrow, onNarrow, page, current, recent, decisions, hidden, onClose, onHome, onOpen, onPage, onReset }: {
  world: World | null; narrow: boolean; onNarrow: () => void; page: Page; current?: string; recent: { id: string; label: string }[]; decisions: Decisions; hidden: boolean
  onClose: () => void; onHome: () => void; onOpen: (id: string) => void; onPage: (p: Page) => void; onReset: () => void
}) {
  const cases = world?.cases ?? []
  const done = cases.filter((c) => c.id in decisions).length
  return (
    <nav className={`side${narrow ? ' narrow' : ''}`} id="side" aria-label="Menu" style={hidden ? { visibility: 'hidden' } : undefined}>
      <div className="side-top">
        <a href="/" className="home-link" aria-label="Compliance screening, start page" onClick={(e) => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); onHome() }}><Logo /><span>Compliance screening</span></a>
        <button className="icon only-wide" aria-label={narrow ? 'Widen the menu' : 'Narrow the menu'} aria-expanded={!narrow} onClick={onNarrow}><Panel /></button>
        <button className="icon only-phone" aria-label="Close menu" onClick={onClose}><Close /></button>
      </div>
      <button className="row" aria-current={page === 'home' ? 'true' : undefined} onClick={onHome}><Plus /><span>New question</span></button>
      <PageLink className="row" page="cases" current={page === 'case' ? 'cases' : page} onPage={onPage}><List /><span>Example cases</span>{done > 0 && <span className="tally">{done} of {cases.length}</span>}</PageLink>
      <PageLink className="row" page="about" current={page} onPage={onPage}><Shield /><span>Data and privacy</span></PageLink>
      <div className="tree">
        {recent.length > 0 && (
          <>
            <h2 className="lab">Recent</h2>
            {recent.map((c) => (
              <button className="row item" key={c.id} aria-current={page === 'company' && c.id === current ? 'true' : undefined} onClick={() => onOpen(c.id)}><span>{c.label}</span></button>
            ))}
          </>
        )}
      </div>
      <div className="small">
        {world && <p>Data from {formatDate(world.date)}</p>}
        <a href="https://adrianfrings.com">Imprint</a>
        {done > 0 && <Reset onReset={onReset} />}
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
