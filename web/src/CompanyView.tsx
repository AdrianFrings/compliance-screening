import { useLayoutEffect, useRef, type ReactNode } from 'react'
import { Composer } from './Composer'
import { AnswerView, type OpenDocument } from './Findings'
import { Overview } from './Overview'
import { Building, Chevron } from './icons'
import { StepIcon } from './steps'
import type { Company, Step, Turn, Verdict, World } from './types'
import { count, countries, FROZEN, modelName, VERDICTS } from './util'

export const FinePrint = () => <p className="fine">Demo with public data. Not legal advice.</p>

/** One conversation: about a company, about the rules only, or an example case, where the visitor decides first. */
export function CompanyView({ company, turns, practice, decided, world, next, onDecide, onFindings, onAsk, onStop, onSteps, onRetry, onNext, onCompany, onOpen }: {
  company?: Company; turns: Turn[]; practice: boolean; decided?: Verdict; world: World; next?: string
  onDecide: (v: Verdict) => void; onFindings: () => void; onAsk: (q: string) => void; onStop: () => void; onSteps: () => void; onRetry: (t: Turn) => void
  onNext: () => void; onCompany: (id: string) => void; onOpen: OpenDocument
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
    // The graph stays in view above the findings of an example case if there is room.
    if (!practice || last.question || top > box.clientHeight * 0.62) box.scrollTo({ top: box.scrollTop + top - (practice && !last.question ? box.clientHeight * 0.3 : 8), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }, [last?.id, last?.state]) // eslint-disable-line

  const spoken = last?.state === 'done' && last.answer
    ? (last.answer.outcome === 'findings' ? `Findings: ${VERDICTS[last.answer.verdict]}. ${last.answer.headline}` : `Answer: ${last.answer.text.replace(/\*\*|\s*\[\d+\]/g, '')}`) : ''
  const overview = company && <Overview key={company.id} company={company} practice={practice} notes={shown} onCompany={onCompany} />
  // A question asked on the start page is answered first. What is known about the company follows.
  const answerFirst = !!turns[0]?.first

  return (
    <>
      <div className="chat" ref={scroller}>
        {practice && company && (
          <div className="ask-line">
            <h2>{FROZEN}</h2>
            <p className="as">{[company.written !== company.label && company.written, countries(company.countries)].filter(Boolean).join(', ')}</p>
          </div>
        )}
        {!answerFirst && overview}
        {turns.map((t, i) => (
            <article key={t.id} data-turn={t.id} aria-label={t.question || 'Findings'}>
              {(t.question || !practice) && <div className="you"><p>{t.question || FROZEN}</p></div>}
              <TurnBody turn={t} decided={t.question ? undefined : decided} onRetry={t === last ? () => onRetry(t) : undefined} onOpen={onOpen} onSteps={onSteps} earlier={t.question ? 0 : company?.steps.length} current={company?.id} onCompany={onCompany}>
                {i === 0 && answerFirst && overview}
              </TurnBody>
            </article>
        ))}
        <p className="sr" role="status">{spoken}</p>
      </div>
      <div className="dock">
        {practice && company && !findings && (decided ? (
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
        {practice && shown && !busy && turns.length === 1 && next && <div className="yes"><p>Next case: {next}</p><button className="next" onClick={onNext}>Open</button></div>}
        {!practice && company && !turns.length && (
          <div className="chips" role="group" aria-label="Suggested questions">
            {suggestions(company).map((q) => <button className="chip" key={q} onClick={() => (q === FROZEN ? onFindings() : onAsk(q))}>{q}</button>)}
          </div>
        )}
        {!world.live && <p className="notice">The AI is paused at the moment. Company pages and example cases still work.</p>}
        <Composer key={company?.id ?? 'ask'} busy={busy} placeholder={company ? 'Ask about this company, its owners or the rules' : 'Ask another question'} onAsk={onAsk} onStop={onStop}>
          {company && <span className="about"><Building /><span>{company.label}</span></span>}
          <span className="model">{modelName(world.model)}</span>
        </Composer>
        <FinePrint />
      </div>
    </>
  )
}

/** Only questions the data can answer. */
function suggestions({ graph, profile, label }: Company) {
  const name = label.length <= 34 ? label : 'this company'
  const above = graph.nodes.find((n) => n.level === 1 && n.others > 0 && (n.kind === 'company' || n.listed) && n.label.length <= 40)
  const has = (x: string) => profile.facts.some((f) => f.name === x)
  return [
    FROZEN,
    above && `What else does ${above.label} own?`,
    has('Revenue') ? `How much does ${name} earn?` : graph.nodes.some((n) => n.level > 1) && `Who is behind ${name} in the end?`,
    !above && !graph.nodes[0]!.listed && 'When would its funds be frozen?',
  ].filter((q): q is string => !!q)
}

/** The other company an answer looked up, if there was one. */
function otherCompany(steps: Step[], current?: string) {
  for (const s of steps) if (s.kind === 'match' && s.done && !s.data.failed) {
    const hit = s.data.hits.find((h) => h.chosen && h.id && h.id !== current)
    if (hit) return hit
  }
}

function TurnBody({ turn, earlier = 0, decided, current, onRetry, onCompany, onOpen, onSteps, children }: { children?: ReactNode; turn: Turn; earlier?: number; decided?: Verdict; current?: string; onRetry?: () => void; onCompany: (id: string) => void; onOpen: OpenDocument; onSteps: () => void }) {
  const a = turn.answer
  const retry = onRetry && <button className="link" onClick={onRetry}>Try again</button>
  if (turn.state === 'pending') return (
    <div className="ran-list" role="status">
      {turn.steps.length ? turn.steps.map((s) => <p key={s.n} className={s.done ? undefined : 'now'}><StepIcon kind={s.kind} />{s.text}</p>) : <p className="now"><StepIcon kind="read" />Starting</p>}
    </div>
  )
  if (turn.state === 'stopped') return <><p className="problem">Stopped. {retry}</p>{children}</>
  if (turn.state === 'failed') return <><p className="problem" role="alert">{turn.error} {retry}</p>{children}</>
  if (!a) return null
  if (a.outcome === 'error') return <><p className="problem" role="alert">{a.text} {retry}</p>{children}</>
  const other = a.outcome === 'answer' && otherCompany(turn.steps, current)
  return (
    <div className="ans">
      {turn.steps.length > 0 && <button className="ran" onClick={onSteps}><StepIcon kind="check" />{count(earlier + turn.steps.length, 'step')}{!!a.seconds && ` in ${a.seconds} seconds`}<Chevron /></button>}
      <AnswerView answer={a} decided={decided} onOpen={onOpen}>
        {other && <button className="link other" onClick={() => onCompany(other.id!)}>Open {other.name}</button>}
        {children}
      </AnswerView>
    </div>
  )
}
