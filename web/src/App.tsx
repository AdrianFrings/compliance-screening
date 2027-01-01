import { useCallback, useEffect, useRef, useState } from 'react'
import { About } from './About'
import { ask, getCompany, getWorld, HttpError } from './api'
import { Architecture } from './Architecture'
import { CompanyView, FinePrint } from './CompanyView'
import { DocumentPanel } from './DocumentPanel'
import { Home } from './Home'
import { Brand, Diagram, Menu } from './icons'
import { Sidebar } from './Sidebar'
import { StepsPanel } from './steps'
import { TestResults } from './TestResults'
import type { Company, Page, Step, Turn, World } from './types'
import { inert, loadDecisions, saveDecisions, useMedia, type Decisions } from './util'

interface View { page: Page; id?: string }
const viewFromPath = (): View => {
  const p = location.pathname.replace(/\/+$/, '')
  if (p.startsWith('/company/')) return { page: 'company', id: decodeURIComponent(p.slice(9)) }
  return { page: p === '/results' ? 'results' : p === '/about' ? 'about' : 'home' }
}
const pathOf = (v: View) => (v.page === 'company' ? `/company/${encodeURIComponent(v.id!)}` : v.page === 'home' ? '/' : `/${v.page}`)
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

let counter = 0

export function App() {
  const [world, setWorld] = useState<World | null>(null)
  const [worldFailed, setWorldFailed] = useState(false)
  const [view, setView] = useState<View>(viewFromPath)
  const [companies, setCompanies] = useState<Record<string, Company | 'missing' | 'failed'>>({})
  const [turns, setTurns] = useState<Record<string, Turn[]>>({})
  const [recent, setRecent] = useState<{ id: string; label: string }[]>([])
  const [decisions, setDecisions] = useState<Decisions>(loadDecisions)
  const [menu, setMenu] = useState(false)
  const [doc, setDoc] = useState<{ id: string; quote: string } | null>(null)
  const [steps, setSteps] = useState<boolean | null>(null) // null: open if there is room
  const [picture, setPicture] = useState(false)
  const docOpener = useRef<HTMLElement | null>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const running = useRef<{ id: string; turn: number; ctrl: AbortController } | null>(null)
  const phone = useMedia('(max-width: 700px)')
  const wide = useMedia('(min-width: 1100px)')
  const roomy = useMedia('(min-width: 1240px)')

  const loadWorld = useCallback(() => {
    setWorldFailed(false)
    getWorld().then(setWorld, () => setWorldFailed(true))
  }, [])
  useEffect(loadWorld, [loadWorld])

  const patch = (id: string, turn: number, change: (t: Turn) => Turn) =>
    setTurns((all) => ({ ...all, [id]: (all[id] ?? []).map((t) => (t.id === turn ? change(t) : t)) }))

  const stop = useCallback(() => {
    const r = running.current
    if (!r) return
    running.current = null
    r.ctrl.abort()
    patch(r.id, r.turn, (t) => ({ ...t, state: 'stopped' }))
  }, [])

  const show = useCallback((next: View) => {
    if (running.current && next.page === 'company' && next.id !== running.current.id) stop()
    setView(next)
    setMenu(false)
    setDoc(null)
    if (!matchMedia('(min-width: 1100px)').matches) setSteps(null)
  }, [stop])
  const go = useCallback((next: View) => {
    history.pushState(null, '', pathOf(next))
    show(next)
  }, [show])
  useEffect(() => {
    const back = () => show(viewFromPath())
    addEventListener('popstate', back)
    addEventListener('pagehide', stop)
    return () => { removeEventListener('popstate', back); removeEventListener('pagehide', stop) }
  }, [show, stop])

  const id = view.page === 'company' ? view.id : undefined
  const loaded = id ? companies[id] : undefined
  const company = typeof loaded === 'object' ? loaded : undefined
  const mine = (id && turns[id]) || []
  const prepared = world?.cases.find((c) => c.id === id)
  const nextCase = world?.cases.find((c) => !(c.id in decisions) && c.id !== id)

  useEffect(() => {
    if (!id || loaded) return
    const ctrl = new AbortController()
    getCompany(id, ctrl.signal).then(
      (c) => setCompanies((all) => ({ ...all, [id]: c })),
      (e: unknown) => { if (!ctrl.signal.aborted) setCompanies((all) => ({ ...all, [id]: e instanceof HttpError && e.status === 404 ? 'missing' : 'failed' })) },
    )
    return () => ctrl.abort()
  }, [id, loaded])
  // Companies the visitor found themselves are kept in the menu until the page closes.
  useEffect(() => {
    if (company && world && !prepared) setRecent((r) => [{ id: company.id, label: company.label }, ...r.filter((x) => x.id !== company.id)].slice(0, 5))
  }, [company, world, prepared])

  const title = view.page === 'results' ? 'Test results' : view.page === 'about' ? 'Data and privacy' : id ? company?.label ?? prepared?.label ?? '' : ''
  useEffect(() => { document.title = title ? `${title} | Sanctions screening` : 'Sanctions screening' }, [title])

  /** Without a question: the findings. */
  const run = async (on: string, question: string, before: Turn[]) => {
    stop()
    const ctrl = new AbortController()
    const turn: Turn = { id: ++counter, question, steps: [], state: 'pending' }
    const past = before.filter((t) => t.question && t.answer?.text && !['error', 'limit'].includes(t.answer.outcome)).slice(-3).map((t) => ({ question: t.question, answer: t.answer!.text! }))
    running.current = { id: on, turn: turn.id, ctrl }
    setTurns((all) => ({ ...all, [on]: [...before, turn] }))
    const current = () => running.current?.ctrl === ctrl
    // Recorded findings arrive at once. They are shown step by step, so the visitor can follow.
    const queue: Step[] = []
    let shown = Promise.resolve()
    const add = (s: Step) => patch(on, turn.id, (t) => ({ ...t, steps: [...t.steps.filter((x) => x.n !== s.n), s] }))
    try {
      const answer = await ask({ company: on, question: question || undefined, history: past }, (s) => {
        queue.push(s)
        shown = shown.then(async () => {
          if (!current()) return
          add(s)
          if (queue.length > 3 && !question && prepared) await pause(170)
        })
      }, ctrl)
      await shown
      if (!current()) return
      running.current = null
      patch(on, turn.id, (t) => ({ ...t, state: 'done', answer }))
      if (answer.outcome === 'limit') getWorld().then(setWorld, () => undefined)
    } catch {
      if (!current()) return // stopped by the visitor or by leaving
      running.current = null
      patch(on, turn.id, (t) => ({ ...t, state: 'failed', error: navigator.onLine ? 'The answer didn’t arrive.' : 'You seem to be offline.' }))
    }
  }

  const open = (target: string) => go({ page: 'company', id: target })
  const home = () => go({ page: 'home' })

  const closeDoc = useCallback(() => {
    setDoc(null)
    requestAnimationFrame(() => docOpener.current?.focus())
  }, [])
  const closeMenu = useCallback(() => {
    setMenu(false)
    requestAnimationFrame(() => menuButton.current?.focus())
  }, [])
  useEffect(() => {
    const key = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape' || picture) return
      if (doc) closeDoc()
      else if (menu) closeMenu()
      else if (!wide) setSteps(null)
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [doc, menu, wide, picture, closeDoc, closeMenu])
  useEffect(() => {
    if (menu) document.querySelector<HTMLElement>('#side .icon')?.focus()
  }, [menu])

  // Tell keyboard and screen reader users that the page changed, unless a text field took the focus.
  const firstRender = useRef(true)
  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return }
    if (!/TEXTAREA|INPUT/.test(document.activeElement?.tagName ?? '')) heading.current?.focus({ preventScroll: true })
  }, [view])

  const stepsOpen = !!company && !doc && (steps ?? roomy)
  const modal = (!!doc || stepsOpen) && !wide
  const covered = modal || (phone && menu)
  const closeSteps = () => {
    setSteps(false)
    requestAnimationFrame(() => document.getElementById('steps-button')?.focus())
  }

  return (
    <div className="app">
      <div className="side-wrap" {...inert(modal)}>
        <Sidebar world={world} page={view.page} current={id} recent={recent} decisions={decisions} hidden={phone && !menu}
          onClose={closeMenu} onHome={home} onOpen={open} onPage={(p) => go({ page: p })}
          onReset={() => { stop(); setDecisions({}); saveDecisions({}); setTurns({}); home() }} />
      </div>
      {phone && menu && <div className="scrim" onClick={closeMenu} />}
      <div className="stage">
        <header className="bar" {...inert(covered)}>
          <button className="icon only-phone" ref={menuButton} aria-label="Open menu" aria-expanded={menu} aria-controls="side" onClick={() => setMenu(true)}><Menu /></button>
          {title ? <h1 className="title" ref={heading} tabIndex={-1}>{title}</h1> : <div className="bar-brand"><Brand /></div>}
          {company && !stepsOpen && <button className="steps-button" id="steps-button" onClick={() => { setDoc(null); setSteps(true) }}>Show steps</button>}
          <button className="steps-button how" disabled={!world} onClick={() => setPicture(true)}><Diagram /><span>How it works</span></button>
        </header>
        <div className="body">
          <main className="main" {...inert(covered)}>
            {view.page === 'results' ? <TestResults />
              : view.page === 'about' ? <About world={world} />
              : worldFailed || loaded === 'failed' ? (
                <div className="home"><div><p className="center" role="alert">The page didn’t load completely. <button className="link" onClick={() => { if (id) setCompanies(({ [id]: _, ...rest }) => rest); loadWorld() }}>Try again</button></p></div></div>
              ) : loaded === 'missing' ? (
                <div className="home"><div><p className="center">This company is not in the data. <button className="link" onClick={home}>Search again</button></p></div></div>
              ) : !world ? null : id ? company && (
                <CompanyView key={id} company={company} turns={mine} decided={decisions[id]} world={world} prepared={!!prepared} next={nextCase?.label}
                  onDecide={(v) => { setDecisions((d) => { const n = { ...d, [id]: v }; saveDecisions(n); return n }); void run(id, '', mine) }}
                  onFindings={() => void run(id, '', mine)} onAsk={(q) => void run(id, q, mine)} onStop={stop}
                  onRetry={(t) => void run(id, t.question, mine.filter((x) => x.id !== t.id))}
                  onNext={() => nextCase && open(nextCase.id)}
                  onOpen={(d, quote, opener) => { docOpener.current = opener; setDoc({ id: d, quote }) }} />
              ) : <Home world={world} next={nextCase} done={world.cases.filter((c) => c.id in decisions).length} onOpen={open} />}
            {(view.page === 'results' || view.page === 'about') && <div className="foot"><FinePrint /></div>}
          </main>
          {company && world && stepsOpen && (
            <>
              {!wide && <div className="scrim doc-scrim" onClick={closeSteps} />}
              <StepsPanel key={company.id} company={company} turns={mine} date={world.date} modal={!wide} onClose={closeSteps} />
            </>
          )}
          {doc && (
            <>
              {!wide && <div className="scrim doc-scrim" onClick={closeDoc} />}
              <DocumentPanel id={doc.id} quote={doc.quote} modal={modal} onClose={closeDoc} />
            </>
          )}
        </div>
      </div>
      {picture && world && <Architecture world={world} onClose={() => setPicture(false)} onResults={() => { setPicture(false); go({ page: 'results' }) }} />}
    </div>
  )
}
