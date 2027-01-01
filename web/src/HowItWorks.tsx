import { useEffect, useRef } from 'react'
import { Diagram } from './Diagram'
import { Close } from './icons'

/** The architecture, on top of the page the visitor is on. */
export function HowItWorks({ onClose }: { onClose: () => void }) {
  const box = useRef<HTMLDialogElement>(null)
  useEffect(() => { box.current?.showModal() }, [])
  return (
    <dialog className="how-box" ref={box} aria-labelledby="how-title" onClose={onClose} onClick={(e) => { if (e.target === box.current) box.current.close() }}>
      <div>
        <header><h2 id="how-title" tabIndex={-1} autoFocus>How it works</h2><button className="icon" aria-label="Close" onClick={() => box.current?.close()}><Close /></button></header>
        <Diagram />
      </div>
    </dialog>
  )
}
