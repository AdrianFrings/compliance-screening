import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { Stop, Up } from './icons'

const MAX = 500

export function Composer({ initial = '', placeholder, busy = false, onAsk, onStop, autoFocus, children }: {
  initial?: string; placeholder: string; children?: ReactNode; busy?: boolean
  onAsk: (q: string) => void; onStop?: () => void; autoFocus?: boolean
}) {
  const [text, setText] = useState(initial)
  const box = useRef<HTMLTextAreaElement>(null)

  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const fit = () => {
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 150)}px`
    }
    fit()
    let width = el.clientWidth
    const ro = new ResizeObserver(() => { if (el.clientWidth !== width) { width = el.clientWidth; fit() } })
    ro.observe(el)
    return () => ro.disconnect()
  }, [text])

  useLayoutEffect(() => {
    // On touch screens focus would open the keyboard over the answer.
    if (autoFocus && matchMedia('(pointer: fine)').matches) {
      box.current?.focus({ preventScroll: true })
      box.current?.setSelectionRange(initial.length, initial.length)
    }
  }, []) // eslint-disable-line

  const send = () => {
    const q = text.trim()
    if (!q || busy) return
    setText('')
    if (!matchMedia('(pointer: fine)').matches) box.current?.blur()
    onAsk(q)
  }
  const left = MAX - text.length

  return (
    <form className="comp" onSubmit={(e) => { e.preventDefault(); send() }}>
      <textarea
        ref={box} rows={1} aria-label="Your question" placeholder={placeholder} value={text} maxLength={MAX}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() }
        }}
      />
      <div>
        <span className="tools">{children}</span>
        <span className="as left">{left <= 80 && `${left} characters left`}</span>
        {busy
          ? <button type="button" key="stop" className="send" aria-label="Stop" onClick={onStop}><Stop /></button>
          : <button type="submit" key="send" className="send" aria-label="Send" disabled={!text.trim()}><Up /></button>}
      </div>
    </form>
  )
}
