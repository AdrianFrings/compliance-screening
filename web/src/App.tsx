import { useCallback, useEffect, useRef, useState } from 'react'
import { About } from './About'
import { ask as askServer, getCompany, getWorld, HttpError } from './api'
import { Cases } from './Cases'
import { CompanyView, FinePrint } from './CompanyView'
import { DocumentPanel } from './DocumentPanel'
import { Home } from './Home'
import { HowItWorks } from './HowItWorks'
import { Back, Diagram, Logo, Menu, RightPanel } from './icons'
import { Sidebar } from './Sidebar'
import { StepsPanel } from './steps'
import type { Company, Page, Step, Turn, World } from './types'
import { inert, loadDecisions, saveDecisions, useMedia, type Decisions } from './util'

/** id: the company. For an example case its number, until the cases are loaded. */
interface View { page: Page; id?: string }
const viewFromPath = (): View => {
  const p = location.pathname.replace(/\/+$/, '')
  if (p.startsWith('/company/')) return { page: 'company', id: decodeURIComponent(p.slice(9)) }
  if (/^\/case\/\d+$/.test(p)) return { page: 'case', id: p.slice(6) }
  const page = p.slice(1) as Page
  return { page: ['ask', 'cases', 'about'].includes(page) ? page : 'home' }
}
const pathOf = (v: View) => (v.page === 'home' ? '/' : `/${v.page}${v.id ? `/${encodeURIComponent(v.id)}` : ''}`)
/** The conversation a page shows. Questions that name no company are kept under "ask". */
const talkOf = (v: View) => (v.page === 'company' ? v.id! : v.page === 'case' ? `case ${v.id}` : v.page === 'ask' ? 'ask' : undefined)
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

let counter = 0

export function App() {
  const [world, setWorld] = useState<World | null>(null)
  const [worldFailed, setWorldFailed] = useState(false)
  const [at, setView] = useState<View>(viewFromPath)
  const [companies, setCompanies] = useState<Record<string, Company | 'missing' | 'failed'>>({})
  const [turns, setTurns] = useState<Record<string, Turn[]>>({})
  const [recent, setRecent] = useState<{ id: string; label: string }[]>([])
  const [decisions, setDecisions] = useState<Decisions>(loadDecisions)
  const [menu, setMenu] = useState(false)
  const [narrow, setNarrow] = useState(false)
  const [doc, setDoc] = useState<{ id: string; quote: string } | null>(null)
  const [steps, setSteps] = useState<boolean | null>(null) // null: open if there is room
  const [picture, setPicture] = useState(false)
  const docOpener = useRef<HTMLElement | null>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const running = useRef<{ talk: string; turn: number; ctrl: AbortController } | null>(null)
  const phone = useMedia('(max-width: 700px)')
  const wide = useMedia('(min-width: 1100px)')
  const roomy = useMedia('(min-width: 1240px)')

  const loadWorld = useCallback(() => {
    setWorldFailed(false)
    getWorld().then(setWorld, () => setWorldFailed(true))
  }, [])
  useEffect(loadWorld, [loadWorld])

  const patch = (talk: string, turn: number, change: (t: Turn) => Turn) =>
    setTurns((all) => ({ ...all, [talk]: (all[talk] ?? []).map((t) => (t.id === turn ? change(t) : t)) }))

  const stop = useCallback(() => {
    const r = running.current
    if (!r) return
    running.current = null
    r.ctrl.abort()
    patch(r.talk, r.turn, (t) => ({ ...t, state: 'stopped' }))
  }, [])

  const show = useCallback((next: View) => {
    const talk = talkOf(next)
    if (running.current && talk !== running.current.talk && (talk || running.current.talk === 'ask')) stop()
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

  // After a reload the conversation is gone, so its page is the start page again.
  const view: View = at.page === 'ask' && !turns['ask']?.length ? { page: 'home' } : at
  const talk = talkOf(view)
  const prepared = view.page === 'case' ? world?.cases.find((c) => String(c.n) === view.id) : undefined
  const id = view.page === 'company' ? view.id : prepared?.id
  const loaded = id ? companies[id] : undefined
  const company = typeof loaded === 'object' ? loaded : undefined
  const mine = (talk && turns[talk]) || []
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
  useEffect(() => {
    if (company && view.page === 'company') setRecent((r) => [{ id: company.id, label: company.label }, ...r.filter((x) => x.id !== company.id)].slice(0, 5))
  }, [company, view.page])

  const title = view.page === 'about' ? 'Data and privacy' : view.page === 'cases' ? 'Example cases' : view.page === 'ask' ? 'Your question' : id ? company?.label ?? prepared?.label ?? '' : ''
  useEffect(() => { document.title = title ? `${title} | Compliance screening` : 'Compliance screening' }, [title])

  /** Without a question: the findings. Without a company: the question names one, or it is about the rules. */
  const run = async (on: string, about: string | undefined, question: string, before: Turn[], first = false) => {
    stop()
    const ctrl = new AbortController()
    const turn: Turn = { id: ++counter, first, question, steps: [], state: 'pending' }
    const past = before.filter((t) => t.question && t.answer?.text && !['error', 'limit'].includes(t.answer.outcome)).slice(-3).map((t) => ({ question: t.question, answer: t.answer!.text! }))
    running.current = { talk: on, turn: turn.id, ctrl }
    setTurns((all) => ({ ...all, [on]: [...before, turn] }))
    const current = () => running.current?.ctrl === ctrl
    // Recorded findings arrive at once. They are shown step by step, so the visitor can follow.
    const queue: Step[] = []
    let shown = Promise.resolve()
    const add = (s: Step) => patch(on, turn.id, (t) => ({ ...t, steps: [...t.steps.filter((x) => x.n !== s.n), s] }))
    try {
      const answer = await askServer({ company: about, question: question || undefined, history: past }, (s) => {
        queue.push(s)
        shown = shown.then(async () => {
          if (!current()) return
          add(s)
          if (queue.length > 3 && !question) await pause(170)
        })
      }, (found) => {
        // The question named a company: the conversation moves to its page.
        if (!current() || on !== 'ask') return
        on = found
        running.current!.talk = found
        setTurns(({ ask = [], ...all }) => ({ ...all, [found]: [...(all[found] ?? []), ...ask] }))
        const next: View = { page: 'company', id: found }
        history.replaceState(null, '', pathOf(next))
        setView(next)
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
  const openCase = (n: number) => go({ page: 'case', id: String(n) })
  const askFirst = (q: string) => {
    go({ page: 'ask' })
    void run('ask', undefined, q, [], true)
  }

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
  }, [at])

  const stepsOpen = mine.length > 0 && !doc && (steps ?? roomy)
  const modal = (!!doc || stepsOpen) && !wide
  const covered = modal || (phone && menu)
  const openSteps = () => { setDoc(null); setSteps(true) }
  const closeSteps = () => {
    setSteps(false)
    requestAnimationFrame(() => document.getElementById('steps-button')?.focus())
  }

  return (
    <div className="app">
      <div className="side-wrap" {...inert(modal)}>
        <Sidebar world={world} narrow={narrow && !phone} onNarrow={() => setNarrow(!narrow)} page={view.page} current={view.id} recent={recent} decisions={decisions} hidden={phone && !menu}
          onClose={closeMenu} onHome={home} onOpen={open} onPage={(p) => go({ page: p })}
          onReset={() => { stop(); setDecisions({}); saveDecisions({}); setTurns({}); home() }} />
      </div>
      {phone && menu && <div className="scrim" onClick={closeMenu} />}
      <div className="stage">
        <header className="bar" {...inert(covered)}>
          <button className="icon only-phone" ref={menuButton} aria-label="Open menu" aria-expanded={menu} aria-controls="side" onClick={() => setMenu(true)}><Menu /></button>
          {view.page !== 'home' && !phone && <button className="icon" aria-label="Back to the start page" onClick={home}><Back /></button>}
          {title ? <h1 className="title" ref={heading} tabIndex={-1}>{title}</h1> : <div className="bar-brand"><Logo /></div>}
          {mine.length > 0 && <button className="icon framed" id="steps-button" aria-label={stepsOpen ? 'Hide the steps' : 'Show the steps'} aria-expanded={stepsOpen} onClick={() => (stepsOpen ? setSteps(false) : openSteps())}><RightPanel /></button>}
          <button className="how" onClick={() => setPicture(true)}><Diagram /><span>How it works</span></button>
        </header>
        <div className="body">
          <main className="main" {...inert(covered)}>
            {view.page === 'about' ? <About world={world} />
              : worldFailed || loaded === 'failed' ? (
                <div className="home"><div><p className="center" role="alert">The page didn’t load completely. <button className="link" onClick={() => { if (id) setCompanies(({ [id]: _, ...rest }) => rest); loadWorld() }}>Try again</button></p></div></div>
              ) : loaded === 'missing' ? (
                <div className="home"><div><p className="center">This company is not in the data. <button className="link" onClick={home}>Search again</button></p></div></div>
              ) : !world ? null : view.page === 'cases' ? <Cases world={world} decisions={decisions} onOpen={openCase} />
              : talk ? (company || mine.length > 0) && (
                <CompanyView key={talk} company={company} turns={mine} practice={!!prepared} decided={prepared && decisions[prepared.id]} world={world} next={nextCase?.label}
                  onDecide={(v) => { setDecisions((d) => { const n = { ...d, [id!]: v }; saveDecisions(n); return n }); void run(talk, id, '', mine) }}
                  onFindings={() => void run(talk, id, '', mine)} onAsk={(q) => void run(talk, id, q, mine)} onStop={stop} onSteps={openSteps}
                  onRetry={(t) => void run(talk, id, t.question, mine.filter((x) => x.id !== t.id), t.first)}
                  onNext={() => nextCase && openCase(nextCase.n)} onCompany={open}
                  onOpen={(d, quote, opener) => { docOpener.current = opener; setDoc({ id: d, quote }) }} />
              ) : <Home world={world} onOpen={open} onAsk={askFirst} onCases={() => go({ page: 'cases' })} />}
            {view.page === 'about' && <div className="foot"><FinePrint /></div>}
          </main>
          {world && stepsOpen && (
            <>
              {!wide && <div className="scrim doc-scrim" onClick={closeSteps} />}
              <StepsPanel key={talk} company={company} turns={mine} date={world.date} modal={!wide} onClose={closeSteps} />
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
      {picture && <HowItWorks onClose={() => setPicture(false)} />}
    </div>
  )
}
