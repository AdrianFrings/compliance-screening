import { useLayoutEffect, useRef } from 'react'
import { Composer } from './Composer'
import { AnswerView, type OpenDocument } from './Findings'
import { OwnerGraph } from './OwnerGraph'
import type { Company, Turn, Verdict, World } from './types'
import { countries, VERDICTS } from './util'

export const FinePrint = () => <p className="fine">Demo with public data. Not legal advice.</p>

export function CompanyView({ company, turns, decided, world, prepared, next, onDecide, onFindings, onAsk, onStop, onRetry, onNext, onOpen }: {
  company: Company; turns: Turn[]; decided?: Verdict; world: World; prepared: boolean; next?: string
  onDecide: (v: Verdict) => void; onFindings: () => void; onAsk: (q: string) => void; onStop: () => void; onRetry: (t: Turn) => void; onNext: () => void; onOpen: OpenDocument
}) {
  const scroller = useRef<HTMLDivElement>(null)
  const last = turns.at(-1)
  const busy = last?.state === 'pending'
  const findings = turns.find((t) => !t.question)
  const shown = findings?.answer?.outcome === 'findings'

  useLayoutEffect(() => {
    const box = scroller.current
    const el = last && box?.querySelector<HTMLElement>(`[data-turn="${last.id}"]`)
    if (!box || !el) return
    const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top
    // The graph stays in view above the findings if there is room.
    if (last.question || top > box.clientHeight * 0.62) box.scrollTo({ top: box.scrollTop + top - (last.question ? 8 : box.clientHeight * 0.3), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }, [last?.id, last?.state]) // eslint-disable-line

  const spoken = last?.state === 'done' && last.answer
    ? (last.answer.outcome === 'findings' ? `Findings: ${VERDICTS[last.answer.verdict]}. ${last.answer.headline}` : `Answer: ${last.answer.text.replace(/\*\*|\s*\[\d+\]/g, '')}`) : ''
  const root = company.graph.nodes.find((n) => n.level === 0)!
  const place = countries(company.countries)
  const alone = company.graph.nodes.length === 1

  return (
    <>
      <div className="chat" ref={scroller}>
        <div className="ask-line">
          <h2>Are its funds frozen under EU rules?</h2>
          <p className="as">{[company.written !== company.label && company.written, place].filter(Boolean).join(', ')}</p>
        </div>
        <OwnerGraph graph={company.graph} notes={shown} />
        {alone && !root.listed && <p className="as center">The data has no owners for this company. That is not an all-clear.</p>}
        {turns.map((t) => (
          <article key={t.id} data-turn={t.id} aria-label={t.question || 'Findings'}>
            {t.question && <div className="you"><p>{t.question}</p></div>}
            <TurnBody turn={t} decided={t.question ? undefined : decided} onRetry={t === last ? () => onRetry(t) : undefined} onOpen={onOpen} />
          </article>
        ))}
        <p className="sr" role="status">{spoken}</p>
      </div>
      <div className="dock">
        {!findings && (decided ? (
          <div className="yes"><p>You decided “{VERDICTS[decided]}”.</p><button className="next" onClick={onFindings}>Show findings</button></div>
        ) : (
          <div className="dec" role="group" aria-labelledby="decision">
            <h2 id="decision">What do you decide?</h2>
            <div className="opts">
              {(Object.keys(VERDICTS) as Verdict[]).map((v) => <button className="opt" key={v} onClick={() => onDecide(v)}>{VERDICTS[v]}</button>)}
              <button className="link skip" onClick={onFindings}>Show findings</button>
            </div>
          </div>
        ))}
        {shown && prepared && !busy && turns.length === 1 && next && <div className="yes"><p>Next case: {next}</p><button className="next" onClick={onNext}>Open</button></div>}
        {!world.live && <p className="notice">The AI is paused at the moment. The prepared cases, the search and the graphs still work.</p>}
        <Composer key={company.id} busy={busy} placeholder="Ask about this company or the rules" onAsk={onAsk} onStop={onStop} />
        <FinePrint />
      </div>
    </>
  )
}

function TurnBody({ turn, decided, onRetry, onOpen }: { turn: Turn; decided?: Verdict; onRetry?: () => void; onOpen: OpenDocument }) {
  const a = turn.answer
  const retry = onRetry && <button className="link" onClick={onRetry}>Try again</button>
  if (turn.state === 'pending') return <p className="step" role="status">{turn.steps.at(-1)?.text ?? 'Starting'}</p>
  if (turn.state === 'stopped') return <p className="problem">Stopped. {retry}</p>
  if (turn.state === 'failed') return <p className="problem" role="alert">{turn.error} {retry}</p>
  if (!a) return null
  if (a.outcome === 'error') return <p className="problem" role="alert">{a.text} {retry}</p>
  return <div className="ans"><AnswerView answer={a} decided={decided} onOpen={onOpen} /></div>
}
