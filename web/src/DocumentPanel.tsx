import { useEffect, useRef, useState } from 'react'
import { getDocument } from './api'
import { Close } from './icons'
import type { Doc } from './types'
import { formatDate } from './util'

const plain = (s: string) => s.replace(/\s+/g, ' ').trim().toLowerCase()

export function DocumentPanel({ id, quote, modal, onClose }: { id: string; quote: string; modal: boolean; onClose: () => void }) {
  const [doc, setDoc] = useState<Doc | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const title = useRef<HTMLHeadingElement>(null)
  const body = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    setDoc(null)
    setFailed(false)
    title.current?.focus({ preventScroll: true })
    getDocument(id, ctrl.signal).then(setDoc, () => { if (!ctrl.signal.aborted) setFailed(true) })
    return () => ctrl.abort()
  }, [id, attempt])

  useEffect(() => {
    const box = body.current
    if (!doc || !box) return
    box.scrollTop = 0
    const pieces = quote.split(/(?<=[.!?;])\s+|\n|…/).map(plain).filter((p) => p.length > 14)
    let first: HTMLElement | undefined
    box.querySelectorAll<HTMLElement>('p[data-p]').forEach((el) => {
      const text = plain(el.textContent ?? '')
      if (pieces.some((p) => text.includes(p))) { el.classList.add('quoted'); first ??= el }
    })
    if (first) box.scrollTop = Math.max(0, first.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientHeight / 3)
  }, [doc, quote])

  // Long passages were cut for the search. Here they are put together again.
  const sections: { place: string; body: string }[] = []
  for (const p of doc?.parts ?? []) {
    const last = sections.at(-1)
    if (last && last.place === p.place) last.body += `\n${p.body}`
    else sections.push({ place: p.place, body: p.body })
  }
  return (
    <aside className="doc" role="dialog" aria-modal={modal || undefined} aria-labelledby="doc-title">
      <header>
        <div>
          <h2 id="doc-title" ref={title} tabIndex={-1}>{doc?.title ?? (failed ? 'Document' : 'Opening document')}</h2>
          {doc && <p className="as">{doc.publisher}, {formatDate(doc.date)}{doc.version && `. ${doc.version[0]!.toUpperCase()}${doc.version.slice(1)}`}</p>}
          {doc?.url && <a className="link" href={doc.url} target="_blank" rel="noreferrer">Original source</a>}
        </div>
        <button className="icon" aria-label="Close document" onClick={onClose}><Close /></button>
      </header>
      <div className="doc-body" ref={body} tabIndex={0} role="region" aria-label="Document text" lang={doc?.id === 'awg' ? 'de' : undefined}>
        {doc?.kind === 'note' && <p className="as">Our summary of the source, not its wording.</p>}
        {sections.map((s, i) => (
          <section key={i}>
            {sections.length > 1 && <h3>{s.place}</h3>}
            {s.body.split('\n').map((t, j) => <p data-p key={j}>{t}</p>)}
          </section>
        ))}
        {failed && <p>The document didn’t load. <button className="link" onClick={() => setAttempt(attempt + 1)}>Try again</button></p>}
      </div>
    </aside>
  )
}
