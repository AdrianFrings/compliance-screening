import type { ReactNode } from 'react'
import type { Results, Run } from './types'

const percent = (x: number) => `${Math.round(x * 100)}%`
const thousand = (usd: number) => `$${(usd * 1000).toFixed(2)}`
const whole = (x: number) => x.toLocaleString('en-GB')
const p = (x: number) => (x < 0.001 ? 'p < 0.001' : `p = ${x.toFixed(2)}`)
const TICKS = [0.6, 0.8, 1]
/** The scale of both charts runs from 60% to 100%. */
const at = (x: number) => `${((x - 0.6) / 0.4) * 100}%`

function Dots({ before, after }: { before?: Run | null; after: Run }) {
  return (
    <span className="dots" aria-hidden="true">
      {TICKS.map((x) => <i key={x} className="grid" style={{ left: at(x) }} />)}
      {before && <><i className="way" style={{ left: at(before.right), width: `calc(${at(after.right)} - ${at(before.right)})` }} /><i className="dot old" style={{ left: at(before.right) }} /></>}
      <i className="dot" style={{ left: at(after.right) }} />
    </span>
  )
}

const Scale = () => <span className="dots" aria-hidden="true">{TICKS.map((x) => <span key={x} style={{ left: at(x) }}>{percent(x)}</span>)}</span>

/** One entry per run in improvement.json, in the same order. */
const STEPS: { name: string; what: ReactNode }[] = [
  { name: 'Baseline, GPT-6.1 Terra', what: 'Tool-calling loop, five rounds at most. One rewritten query, hybrid search with e5-large vectors and BM25, reciprocal rank fusion (k = 20), top 5 passages.' },
  { name: 'Baseline, GPT-6 Luna', what: 'Same prompts, tools and retrieval. Tokens cost a tenth.' },
  { name: 'Query fusion and LLM reranking', what: 'The original question and the rewritten legal query are searched separately, 20 passages each, and fused by rank. Luna reads the top 16 and keeps up to 4.' },
  { name: 'Multi-entity query planning', what: 'The planning call returns up to three companies instead of one and resolves references such as “their parent” from the last two turns. All records are loaded before the first answer call.' },
  { name: 'Answer prompt', what: 'Requires every ownership link with its share and the conclusion the sources support. The outcome not_found is allowed only if no source answers any part.' },
  { name: 'Entity ranking and name check', what: 'Between entities with the same name, the one with business data wins. The name check accepts plurals and no longer rejects correct drafts.' },
]

/** How the assistant was evaluated, what made it better and what made it cheaper. */
export function Improvement({ r }: { r: Results['improvement'] }) {
  const terra = r.models.find((m) => m.name === 'GPT-6.1 Terra')!
  const luna = r.models.find((m) => m.name === 'GPT-6 Luna')!
  const facts = [
    { name: 'Accuracy', old: percent(r.old.right), now: percent(r.new.right) },
    { name: 'Cost per 1,000 answers', old: thousand(r.old.usd), now: thousand(r.new.usd) },
    { name: 'Latency p50', old: `${r.old.median_s} s`, now: `${r.new.median_s} s` },
    { name: 'Latency p95', old: `${r.old.p95_s} s`, now: `${r.new.p95_s} s` },
  ]
  const costs: [string, string, string][] = [
    ['Query planning', thousand(r.old.plan_usd), thousand(r.new.plan_usd)],
    ['Reranking', 'none', thousand(r.new.rerank_usd)],
    ['Answer calls', thousand(r.old.answer_usd), thousand(r.new.answer_usd)],
    ['Answer calls per question', r.old.calls.toFixed(2), r.new.calls.toFixed(2)],
    ['Input tokens per question', whole(r.old.tokens_in), whole(r.new.tokens_in)],
    ['Output tokens per question', whole(r.old.tokens_out), whole(r.new.tokens_out)],
  ]
  return (
    <>
      <p>{r.locked} held-out questions, {r.new.runs} runs per version. Before: baseline pipeline with GPT-6.1 Terra. Now: current pipeline with GPT-6 Luna. Paired sign test on accuracy: {r.test.better} questions better, {r.test.worse} worse, {p(r.test.p)}.</p>
      <dl className="tiles">{facts.map((f) => <div key={f.name}><dt>{f.name}</dt><dd>{f.now}<span>before {f.old}</span></dd></div>)}</dl>

      <h3>Pipeline changes</h3>
      <p>{r.practice} development questions, two or three runs per row, each row on top of the one before. Hit rate: a reference passage reached the model (13 questions have one). Luna from baseline to last row: {r.together.better} questions better, {r.together.worse} worse, {p(r.together.p)}. No single pipeline change is significant on its own.</p>
      <table className="chart">
        <thead><tr><th scope="col">Configuration</th><th scope="col" className="plot"><Scale /><span className="sr">Chart</span></th><th scope="col" className="num">Accuracy</th><th scope="col" className="num">Hit rate</th><th scope="col" className="num">$ per 1,000</th></tr></thead>
        <tbody>{r.steps.map((s, i) => <tr key={i}><th scope="row">{STEPS[i]!.name}<span>{STEPS[i]!.what}</span></th><td className="plot"><Dots after={s} /></td><td className="num"><b>{percent(s.right)}</b></td><td className="num">{percent(s.hit)}</td><td className="num">{thousand(s.usd)}</td></tr>)}</tbody>
      </table>

      <h3>Cost breakdown</h3>
      <p>Per 1,000 answers on the held-out questions. On the development questions, with Terra still writing the answers, the new pipeline cost {percent(1 - terra.after.usd / terra.before!.usd)} less: planning moved to Luna ({thousand(terra.before!.plan_usd)} to {thousand(terra.after.plan_usd)}), answer calls got fewer and shorter ({thousand(terra.before!.answer_usd)} to {thousand(terra.after.answer_usd)}), reranking added {thousand(terra.after.rerank_usd)}. Luna as answer model ($0.10 in and $0.50 out per million tokens, Terra $1 and $5) cut the remaining cost by {percent(1 - luna.after.usd / terra.after.usd)}.</p>
      <table>
        <thead><tr><th scope="col">Item</th><th scope="col" className="num">Before</th><th scope="col" className="num">Now</th></tr></thead>
        <tbody>{costs.map(([name, old, now]) => <tr key={name}><th scope="row">{name}</th><td className="num">{old}</td><td className="num"><b>{now}</b></td></tr>)}</tbody>
      </table>

      <h3>Answer model</h3>
      <p>Same prompts and tools for every model, reasoning effort low, planning and reranking always with Luna. Models without a baseline value ran only on the new pipeline.</p>
      <p className="legend"><i className="dot old" /> Baseline pipeline <i className="dot" /> New pipeline</p>
      <table className="chart">
        <thead><tr><th scope="col">Model</th><th scope="col" className="plot"><Scale /><span className="sr">Chart</span></th><th scope="col" className="num">Accuracy</th><th scope="col" className="num">p50 / p95</th><th scope="col" className="num">$ per 1,000</th></tr></thead>
        <tbody>{r.models.map((m) => <tr key={m.name}><th scope="row">{m.name}<span>{m.after.runs === 1 ? '1 run' : `${m.after.runs} runs`}</span></th><td className="plot"><Dots before={m.before} after={m.after} /></td><td className="num">{m.before && <span className="was">{percent(m.before.right)} </span>}<b>{percent(m.after.right)}</b></td><td className="num">{m.after.median_s} / {m.after.p95_s} s</td><td className="num">{thousand(m.after.usd)}</td></tr>)}</tbody>
      </table>
      <p>In production: Luna for questions, for its cost and latency. Terra for the case verdicts, 13 of 13 right against 12 of 13 with Luna.</p>

      <h3>Rejected changes</h3>
      <table>
        <thead><tr><th scope="col">Change</th><th scope="col" className="num">Accuracy</th><th scope="col" className="num">$ per 1,000</th></tr></thead>
        <tbody>
          <tr><th scope="row">Embedding timeout<span>2.5 s limit, then keyword search only, tested together with two prompt edits. 2 questions better, 9 worse, p = 0.07.</span></th><td className="num">86%</td><td className="num">$0.46</td></tr>
          <tr><th scope="row">Reasoning effort medium<span>Three times the output tokens, p95 up from 8.8 to 19.2 s.</span></th><td className="num">91%</td><td className="num">$0.71</td></tr>
          <tr><th scope="row">Model cascade<span>Terra retries when Luna returns not_found or fails the check, 14% of the questions. 6 better, 7 worse, p = 1.00.</span></th><td className="num">91%</td><td className="num">$0.62</td></tr>
        </tbody>
      </table>

      <h3>Method</h3>
      <ul>
        <li>Dataset: 120 questions in eight categories: owners 18, sanctions 18, rules 20, follow-ups with chat history 15, adversarial 15, comparisons 13, business facts 12, holdings 9. Part of them in German or with typos.</li>
        <li>References: each question has a written reference answer. Every number in it was matched against the database, every rule against its passage.</li>
        <li>Split: stratified by category and random, {r.practice} for development and {r.locked} held out. Both parts have the same author.</li>
        <li>Held-out runs: the first run of the new pipeline scored 90%. A regression test then showed a German question answered in English, one instruction was added, and the held-out questions ran again. The figures at the top are from that second run.</li>
        <li>Grading: checks on outcome and forbidden patterns, then Claude Haiku 5.5 as a binary judge with the reference answer. Agreement with a second reading by Claude Opus: 25 of 30. All five disagreements were answers the judge rejected.</li>
        <li>Variance: accuracy of the unchanged Luna baseline ranged from 66% to 80% over three runs. Versions are therefore compared question by question.</li>
        <li>Budget: a ledger records the cost of every call and stops at $5.00. All runs, grading included: ${r.spent.toFixed(2)}.</li>
      </ul>
    </>
  )
}
