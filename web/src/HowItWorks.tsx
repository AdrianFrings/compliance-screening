import { useEffect, useRef } from 'react'
import { Diagram } from './Diagram'
import { Close } from './icons'
import { TestResults } from './TestResults'

/** The architecture and the test results, on top of the page the visitor is on. */
export function HowItWorks({ onClose }: { onClose: () => void }) {
  const box = useRef<HTMLDialogElement>(null)
  const tests = useRef<HTMLHeadingElement>(null)
  useEffect(() => { box.current?.showModal() }, [])
  return (
    <dialog className="how-box" ref={box} aria-labelledby="how-title" onClose={onClose} onClick={(e) => { if (e.target === box.current) box.current.close() }}>
      <div>
        <header><h2 id="how-title" tabIndex={-1} autoFocus>How it works</h2><button className="link" onClick={() => tests.current?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })}>Test results</button><button className="icon" aria-label="Close" onClick={() => box.current?.close()}><Close /></button></header>
        <Diagram />
        <h2 className="tests" ref={tests}>Test results</h2>
        <TestResults />
      </div>
    </dialog>
  )
}
