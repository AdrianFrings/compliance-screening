import type { ReactNode } from 'react'

/** Bold, italics, code and links as plain text. `[n]` goes to `marker` when given. Never raw HTML. */
export function inline(text: string, marker?: (n: number, key: string) => ReactNode, prefix = ''): ReactNode[] {
  const out: ReactNode[] = []
  const pattern = /\*\*(.+?)\*\*|(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])|`([^`]+)`|!?\[([^\]]+)\]\([^)\s]*\)|(\s*)\[(\d+)\]/g
  let last = 0
  for (const m of text.matchAll(pattern)) {
    const key = `${prefix}${m.index}`
    if (m[6] !== undefined && !marker) continue
    out.push(text.slice(last, m.index))
    last = m.index + m[0].length
    if (m[1] !== undefined) out.push(<strong key={key}>{inline(m[1], marker, `${key}-`)}</strong>)
    else if (m[2] !== undefined) out.push(<em key={key}>{m[2]}</em>)
    else if (m[3] !== undefined) out.push(<code key={key}>{m[3]}</code>)
    else if (m[4] !== undefined) out.push(m[4])
    else if (m[6] !== undefined && marker) out.push(marker(Number(m[6]), key))
  }
  out.push(text.slice(last))
  return out
}
