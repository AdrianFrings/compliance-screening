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
      <h3>Component tests</h3>
      <table>
        <thead><tr><th scope="col">Component</th><th scope="col" className="num">Baseline</th><th scope="col" className="num">Now</th></tr></thead>
        <tbody>{r.summary.map((s) => <tr key={s.name}><th scope="row">{s.name}<span>{s.what}</span></th><td className="num">{s.basic}</td><td className="num"><b>{s.final}</b></td></tr>)}</tbody>
      </table>
      <p className="as">Last run on {formatDate(r.date)}.</p>
    </>
  )
}
