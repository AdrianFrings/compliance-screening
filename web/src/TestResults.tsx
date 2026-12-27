import { useEffect, useState } from 'react'
import { getResults, HttpError } from './api'
import type { Results } from './types'
import { Improvement } from './Improvement'
import { formatDate } from './util'

export function TestResults() {
  const [state, setState] = useState<Results | 'loading' | 'none' | 'failed'>('loading')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let live = true
    setState('loading')
    getResults().then((r) => { if (live) setState(r) }, (e: unknown) => { if (live) setState(e instanceof HttpError && e.status === 404 ? 'none' : 'failed') })
    return () => { live = false }
  }, [attempt])
  return (
    <div className="results">
      {state === 'loading' ? <p className="as" role="status">Loading the results</p>
        : state === 'none' ? <p>Tests haven’t been run yet.</p>
        : state === 'failed' ? <p>The results didn’t load. <button className="link" onClick={() => setAttempt(attempt + 1)}>Try again</button></p>
        : <View r={state} />}
    </div>
  )
}

function View({ r }: { r: Results }) {
  return (
    <>
      <Improvement r={r.improvement} />
      <h3>Tests of the single parts</h3>
      <p>Run with every new version, last on {formatDate(r.date)}. “Simple” is a first basic version of each part. “Final” is the version on this page.</p>
      <table>
        <thead><tr><th scope="col">Part</th><th scope="col" className="num">Simple</th><th scope="col" className="num">Final</th></tr></thead>
        <tbody>{r.summary.map((s) => <tr key={s.name}><th scope="row">{s.name}<span>{s.what}</span></th><td className="num">{s.basic}</td><td className="num"><b>{s.final}</b></td></tr>)}</tbody>
      </table>
      <h3>What the final version got wrong</h3>
      {r.misses.length === 0 ? <p>Nothing in this run.</p> : (
        <ul className="misses">{r.misses.map((m, i) => (
          <li key={i}><b>{m.question}</b><dl><dt>Expected</dt><dd>{m.expected}</dd><dt>Got</dt><dd>{m.got}</dd><dt>Why</dt><dd>{m.why}</dd></dl></li>
        ))}</ul>
      )}
    </>
  )
}
