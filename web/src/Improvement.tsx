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

const RERANKERS: [string, number, string][] = [['None, order of the retrieval', 73, '0 s'], ['mMiniLMv2-L12 (mMARCO)', 77, '1.1 s'], ['bge-reranker-v2-m3', 77, '9.5 s'], ['gte-multilingual-reranker-base', 80, '4.0 s'], ['GPT-6 Luna, three runs', 85, 'API']]

/** How the assistant was evaluated, what made it better and what made it cheaper. */
export function Improvement({ r }: { r: Results['improvement'] }) {
  const terra = r.models.find((m) => m.name === 'GPT-6.1 Terra')!
  const luna = r.models.find((m) => m.name === 'GPT-6 Luna')!
  const f = r.fresh
  const t = r.third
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
      <p>{r.locked} held-out questions, {r.new.runs} runs per version. Before: baseline pipeline with GPT-6.1 Terra. Now: the pipeline after the first round with GPT-6 Luna. Paired sign test on accuracy: {r.test.better} questions better, {r.test.worse} worse, {p(r.test.p)}.</p>
      <dl className="tiles">{facts.map((x) => <div key={x.name}><dt>{x.name}</dt><dd>{x.now}<span>before {x.old}</span></dd></div>)}</dl>

      <h3>First round: pipeline changes</h3>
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
          <tr><th scope="row">Notes before the answer<span>The model writes down the deciding facts first, then the answer. Without them: 6 better, 3 worse, p = 0.51.</span></th><td className="num">92%</td><td className="num">$0.54</td></tr>
          <tr><th scope="row">Second legal query<span>One for the general rule, one for the exact situation. 124 instead of 125 of 129 reference passages among the candidates.</span></th><td className="num">not run</td><td className="num">not run</td></tr>
        </tbody>
      </table>

      <h3>Second round: retrieval and verdicts</h3>
      <p>{f.questions} new held-out questions, written before the changes, {f.new.runs} runs per version. Accuracy {percent(f.old.right)} before and {percent(f.new.right)} after: {f.test.better} questions better, {f.test.worse} worse, {p(f.test.p)}. The {r.practice} development questions went from {percent(r.round_two.before.right)} to {percent(r.round_two.after.right)} ({p(r.round_two.test.p)}). The round removed single failures. It did not raise the average.</p>
      <table className="effect">
        <thead><tr><th scope="col">Change</th><th scope="col">Effect</th></tr></thead>
        <tbody>
          <tr><th scope="row">Verdict check<span>A draft whose first word contradicts the 50% calculation goes back to the model with the calculation. Added after the held-out runs.</span></th><td>Replayed on 2,018 recorded answers: 9 flagged, all with a wrong first word. Live on two critical questions: 10 of 32 drafts caught, no wrong verdict left.</td></tr>
          <tr><th scope="row">Local embeddings<span>multilingual-e5-large as 8-bit ONNX on two server cores, searching in the vectors of the full model (cosine above 0.99).</span></th><td>68 ms per query. Search step p50 from {f.old.search_s.toFixed(1)} to {f.new.search_s.toFixed(1)} s. Total p50 unchanged at {f.new.median_s} s, p95 from {f.old.p95_s} to {f.new.p95_s} s.</td></tr>
          <tr><th scope="row">20 candidates for the reranker<span>Instead of 16. The wording of the legal query varies between runs and moved passages out of the list.</span></th><td>Reference passage among the candidates: 125 instead of 122 of 129.</td></tr>
          <tr><th scope="row">Richer context<span>Country of every owner, regulation and date of its listing, industry of holdings. Legal queries always in English.</span></th><td>Development hit rate from 92% to 100%. Cost per 1,000 answers from {thousand(f.old.usd)} to {thousand(f.new.usd)}.</td></tr>
        </tbody>
      </table>

      <h3>Third round: code check and entity choice</h3>
      <p>{t.questions} new held-out questions, written before the changes, with more two-part questions and false premises than before. {t.new.runs} runs per version. Accuracy {(t.old.right * 100).toFixed(1)}% before and {(t.new.right * 100).toFixed(1)}% after: {t.test.better} questions better, {t.test.worse} worse, {p(t.test.p)}. On the {t.used} questions of the earlier rounds: {(t.used_old.right * 100).toFixed(1)}% and {(t.used_new.right * 100).toFixed(1)}%, {p(t.used_test.p)}. Cost per 1,000 answers {thousand(t.old.usd)} and {thousand(t.new.usd)}.</p>
      <table className="effect">
        <thead><tr><th scope="col">Change</th><th scope="col">Effect</th></tr></thead>
        <tbody>
          <tr><th scope="row">Fewer false alarms in the code check<span>Names are compared without accents, German nouns no longer count as names, and a sum or difference is allowed if both figures stand in the same sentence.</span></th><td>Answers with a rejected draft: {percent(t.rejected_old)} before, {percent(t.rejected_new)} after. In 1,040 earlier answers almost all rejected names were correct.</td></tr>
          <tr><th scope="row">Entity choice by intent<span>For business questions the well-known company with the exact name wins. For sanctions questions a listed company with this name comes first.</span></th><td>“Sberbank” no longer leads to its Czech subsidiary, “Siemens” no longer to Siemens Energy.</td></tr>
          <tr><th scope="row">Question parts and language from the planning call<span>Both are repeated after the sources, directly before the answer.</span></th><td>Fixed single failures, such as a missing head office in a two-part question. A German company name in an English question no longer leads to a German answer.</td></tr>
          <tr><th scope="row">Same name, listed owner<span>Of several companies with one name, the one with a listed owner is screened. Added after the held-out runs, which had missed it in 4 of 4 runs.</span></th><td>Tried on the missed question: right.</td></tr>
        </tbody>
      </table>
      <p>Tested and rejected in this round:</p>
      <table>
        <thead><tr><th scope="col">Change</th><th scope="col" className="num">Accuracy</th><th scope="col" className="num">$ per 1,000</th></tr></thead>
        <tbody>
          <tr><th scope="row">Second model call that reviews the draft<span>Sees question and draft, looks for contradictions and missing parts. p50 up from {t.used_new.median_s} to {t.look.median_s} s, no significant gain.</span></th><td className="num">{(t.look.right * 100).toFixed(1)}%</td><td className="num">{thousand(t.look.usd)}</td></tr>
          <tr><th scope="row">Premise extraction in the planning call<span>The model then doubted what users said about their own case. Rule questions fell from 91% to 80%.</span></th><td className="num">{(t.assumes.right * 100).toFixed(1)}%</td><td className="num">{thousand(t.assumes.usd)}</td></tr>
          <tr><th scope="row">Instruction to accept the user’s situation as given</th><td className="num">{(t.situation.right * 100).toFixed(1)}%</td><td className="num">{thousand(t.situation.usd)}</td></tr>
        </tbody>
      </table>

      <h3>Rerankers</h3>
      <p>89 rule questions, top 4 of 16 candidates. The candidates contain a reference passage for 85, so 85 is the maximum. Local models as 8-bit ONNX, their rank fused with the retrieval rank, latency on two server cores.</p>
      <table>
        <thead><tr><th scope="col">Reranker</th><th scope="col" className="num">Hits</th><th scope="col" className="num">Latency</th></tr></thead>
        <tbody>{RERANKERS.map(([name, hits, time]) => <tr key={name}><th scope="row">{name}</th><td className="num"><b>{hits}</b></td><td className="num">{time}</td></tr>)}</tbody>
      </table>

      <h3>Method</h3>
      <ul>
        <li>Dataset: 220 questions in eight categories: rules 37, sanctions 33, owners 32, follow-ups with chat history 26, adversarial 26, comparisons 24, business facts 24, holdings 18. Part of them in German or with typos.</li>
        <li>References: each question has a written reference answer. Every number in it was matched against the database, every rule against its passage.</li>
        <li>Split: first round stratified by category and random, {r.practice} for development and {r.locked} held out. Second round with {f.questions} and third round with {t.questions} fresh ones. All parts have the same author.</li>
        <li>Held-out runs: the first run of the new pipeline scored 90%. A regression test then showed a German question answered in English, one instruction was added, and the held-out questions ran again. The figures at the top are from that second run.</li>
        <li>Corrected reference: one expected answer paired a profit from 2022 with a revenue from 2025. It was fixed in the third round and graded again for all versions.</li>
        <li>Grading: checks on outcome and forbidden patterns, then Claude Haiku 5.5 as a binary judge with the reference answer. Agreement with a second reading by Claude Opus: 25 of 30. All five disagreements were answers the judge rejected.</li>
        <li>Variance: accuracy of the unchanged Luna baseline ranged from 66% to 80% over three runs. Versions are therefore compared question by question.</li>
        <li>Budget: a ledger records the cost of every call and stops at a fixed limit. All runs, grading included: ${r.spent.toFixed(2)}.</li>
      </ul>
    </>
  )
}
