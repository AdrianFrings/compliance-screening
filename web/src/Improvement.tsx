import type { Results, Run } from './types'

const percent = (x: number) => `${Math.round(x * 100)}%`
const thousand = (r: Run) => `$${(r.usd * 1000).toFixed(2)}`
/** The scale of both charts runs from 60% to 100%. */
const at = (x: number) => `${((x - 0.6) / 0.4) * 100}%`

function Dots({ before, after }: { before?: Run | null; after: Run }) {
  return (
    <span className="dots" aria-hidden="true">
      {[0.6, 0.7, 0.8, 0.9, 1].map((x) => <i key={x} className="grid" style={{ left: at(x) }} />)}
      {before && <><i className="way" style={{ left: at(before.right), width: `calc(${at(after.right)} - ${at(before.right)})` }} /><i className="dot old" style={{ left: at(before.right) }} /></>}
      <i className="dot" style={{ left: at(after.right) }} />
    </span>
  )
}

const Scale = () => <span className="dots scale" aria-hidden="true">{[0.6, 0.7, 0.8, 0.9, 1].map((x) => <span key={x} style={{ left: at(x) }}>{percent(x)}</span>)}</span>

/** How the assistant was evaluated, what made it better and what made it cheaper. */
export function Improvement({ r }: { r: Results['improvement'] }) {
  const facts = [
    { name: 'Right answers', old: percent(r.old.right), now: percent(r.new.right) },
    { name: 'Cost of 1,000 answers', old: thousand(r.old), now: thousand(r.new) },
    { name: 'Typical time', old: `${r.old.median_s} s`, now: `${r.new.median_s} s` },
    { name: 'Slowest 5% take over', old: `${r.old.p95_s} s`, now: `${r.new.p95_s} s` },
  ]
  return (
    <>
      <p>Same quality, about a tenth of the cost. Measured on {r.locked} questions that stayed locked while the assistant was improved, asked twice in the old and the new version.</p>
      <dl className="tiles">{facts.map((f) => <div key={f.name}><dt>{f.name}</dt><dd>{f.now}<span>before {f.old}</span></dd></div>)}</dl>

      <h3>What each change brought</h3>
      <p>Right answers to {r.practice} practice questions. The first version needed a strong model. A cheap one caught up after three changes.</p>
      <table className="chart">
        <thead><tr><th scope="col">Version</th><th scope="col"><Scale /><span className="sr">Chart</span></th><th scope="col" className="num">Right</th><th scope="col" className="num">Cost of 1,000</th></tr></thead>
        <tbody>{r.steps.map((s) => <tr key={s.name}><th scope="row">{s.name}</th><td><Dots after={s} /></td><td className="num"><b>{percent(s.right)}</b></td><td className="num">{thousand(s)}</td></tr>)}</tbody>
      </table>

      <h3>The same changes with other models</h3>
      <p>With the improved assistant the choice of model matters little for quality, but a lot for cost.</p>
      <p className="legend"><i className="dot old" /> First version <i className="dot" /> Improved version</p>
      <table className="chart">
        <thead><tr><th scope="col">Model</th><th scope="col"><Scale /><span className="sr">Chart</span></th><th scope="col" className="num">Right</th><th scope="col" className="num">Cost of 1,000</th></tr></thead>
        <tbody>{r.models.map((m) => <tr key={m.name}><th scope="row">{m.name}</th><td><Dots before={m.before} after={m.after} /></td><td className="num">{m.before && <span className="was">{percent(m.before.right)} </span>}<b>{percent(m.after.right)}</b></td><td className="num">{thousand(m.after)}</td></tr>)}</tbody>
      </table>
      <p>GPT-6 Luna answers questions because it is the cheapest and fastest. GPT-6.1 Terra writes the findings of the cases, where Luna got one of 13 wrong.</p>

      <h3>Tried and left out</h3>
      <ul>
        <li>Shorter waiting times for the search, together with small wording changes: 86% right instead of 91%.</li>
        <li>More thinking time for the cheap model: no better, almost twice the cost.</li>
        <li>A second try by the strong model when the cheap one finds nothing: no clear gain, 40% more cost.</li>
      </ul>

      <h3>How it was measured</h3>
      <ul>
        <li>120 questions about owners, sanctions, business figures, rules and follow-ups, with false claims and tricks among them. Every expected answer was checked against the database or the legal text.</li>
        <li>80 questions were for practice. 40 were drawn at random and used only to compare the first and the final version.</li>
        <li>Changes were added step by step. Most versions ran two or three times, because the score of the same version can move by ten points from run to run.</li>
        <li>Claude Haiku 5.5 grades the answers. In a sample of 30, a second reading by Claude Opus agreed 25 times. The other five times the grader was too strict.</li>
        <li>Every AI call counts towards a fixed budget. All of this cost ${r.spent.toFixed(2)}.</li>
      </ul>
    </>
  )
}
