import type { Graph, GraphLink, GraphNode } from './types'

export interface Placed extends GraphNode { x: number; y: number; r: number; lines: number }
export interface Line extends GraphLink { path: string; at: { x: number; y: number } }

const GAP = 134
const SIDE = 74

/** Lines the label needs in its 126 px box. Words can break after a hyphen. */
let pen: CanvasRenderingContext2D | null = null
const lines = (label: string) => {
  pen ??= document.createElement('canvas').getContext('2d')
  if (pen) pen.font = `600 13px ${getComputedStyle(document.body).fontFamily}`
  const wide = (t: string) => pen?.measureText(t).width ?? t.length * 7.2
  let rows = 1, line = ''
  for (const word of label.split(/(?<=[\s-])/)) {
    if (line && wide((line + word).trimEnd()) > 125) { rows++; line = word } else line += word
    rows += Math.max(1, Math.ceil(wide(word.trimEnd()) / 126)) - 1
  }
  return Math.min(rows, 3)
}

/** Tidy rows: the company at the bottom, every owner at least one row above what it owns. */
export function place(graph: Graph, width: number) {
  const root = graph.nodes.find((n) => n.level === 0)!
  const ownersOf = new Map<string, string[]>()
  for (const l of graph.links) ownersOf.set(l.asset, [...(ownersOf.get(l.asset) ?? []), l.owner])

  // Longest way down to the company. A company that indirectly owns itself doesn't push itself up.
  const level = new Map<string, number>()
  const climb = (id: string, n: number, below: string[]) => {
    if (n <= (level.get(id) ?? -1)) return
    level.set(id, n)
    for (const o of ownersOf.get(id) ?? []) if (!below.includes(o) && o !== id) climb(o, n + 1, [...below, id])
  }
  climb(root.id, 0, [])

  const top = Math.max(...level.values())
  const rows = Array.from({ length: top + 1 }, (_, n) => graph.nodes.filter((x) => level.get(x.id) === n))
  // Room at the edge for an arc that comes back up, less room between the rows of a deep graph.
  const arcs = graph.links.some((l) => level.has(l.owner) && level.has(l.asset) && level.get(l.owner)! <= level.get(l.asset)! && l.owner !== l.asset)
  const edge = arcs ? SIDE + 22 : SIDE, free = top > 2 ? 56 : 74
  const skips = graph.links.some((l) => (level.get(l.owner) ?? 0) - (level.get(l.asset) ?? 0) > 1)
  const w = Math.max(width, skips ? 500 : 0, ...rows.map((r) => (r.length - 1) * GAP + 2 * edge))
  const x = new Map<string, number>([[root.id, w / 2]])
  for (const row of rows.slice(1)) {
    const wish = (n: GraphNode) => {
      const below = graph.links.filter((l) => l.owner === n.id && x.has(l.asset) && l.asset !== n.id)
      const near = below.filter((l) => level.get(l.asset) === level.get(n.id)! - 1)
      const use = near.length ? near : below
      return use.length ? use.reduce((s, l) => s + x.get(l.asset)!, 0) / use.length : w / 2
    }
    const wished = new Map(row.map((n) => [n.id, wish(n)]))
    const order = [...row].sort((a, b) => wished.get(a.id)! - wished.get(b.id)!)
    // Owners of the same company share the space around it, then everyone moves apart as far as needed.
    const gap = Math.min(190, order.length > 1 ? (w - 2 * edge) / (order.length - 1) : 190)
    const pos: number[] = []
    for (let i = 0; i < order.length;) {
      let j = i
      while (j < order.length && Math.abs(wished.get(order[j]!.id)! - wished.get(order[i]!.id)!) < 1) j++
      for (let k = i; k < j; k++) pos.push(wished.get(order[i]!.id)! + (k - i - (j - i - 1) / 2) * gap)
      i = j
    }
    for (let i = 1; i < pos.length; i++) pos[i] = Math.max(pos[i]!, pos[i - 1]! + Math.min(gap, GAP + 10))
    const over = (pos.at(-1) ?? 0) - (w - edge)
    if (over > 0) for (let i = pos.length - 1, limit = w - edge; i >= 0; i--, limit -= Math.min(gap, GAP)) pos[i] = Math.min(pos[i]!, limit)
    if ((pos[0] ?? edge) < edge) for (let i = 0, limit = edge; i < pos.length; i++, limit += Math.min(gap, GAP)) pos[i] = Math.max(pos[i]!, limit)
    order.forEach((n, i) => x.set(n.id, pos[i]!))
  }

  // Each row is as high as its longest label, plus room for the arrows below it.
  const under = (n: GraphNode) => 7 + lines(n.label) * 17 + (n.listed ? 16 : 0) + 3
  const y = new Map<number, number>()
  for (let n = top, at = 62; n >= 0; n--) {
    y.set(n, at)
    at += 25 + Math.max(...(rows[n]!.length ? rows[n]!.map(under) : [0])) + free + (n === 1 ? 29 : 25)
  }
  const nodes = new Map<string, Placed>(graph.nodes.map((n) => {
    const at = level.get(n.id) ?? n.level
    return [n.id, { ...n, level: at, x: x.get(n.id)!, y: y.get(at)!, r: n.id === root.id ? 29 : 25, lines: lines(n.label) }]
  }))
  const foot = (n: Placed) => n.y + n.r + under(n)

  const links: Line[] = graph.links.flatMap((l) => {
    const o = nodes.get(l.owner), a = nodes.get(l.asset)
    if (!o || !a || o === a) return []
    if (o.level > a.level) {
      const p = (t: number, a0: number, b0: number, c0: number, d0: number) => (1 - t) ** 3 * a0 + 3 * (1 - t) ** 2 * t * b0 + 3 * (1 - t) * t ** 2 * c0 + t ** 3 * d0
      if (o.level - a.level > 1) {
        // Past the rows in between, around their labels.
        const side = o.x < a.x || (o.x === a.x && o.x > w / 2) ? -1 : 1
        const x0 = o.x + side * (o.r + 3), mid = Math.max(50, Math.min(w - 50, o.x + side * 124))
        const y1 = a.y - a.r * 0.55, x1 = a.x + Math.sign(mid - a.x) * (a.r * 0.84 + 7), far = (8 * mid - x0 - x1) / 6
        const c = [o.y + (y1 - o.y) * 0.15, y1 - (y1 - o.y) * 0.18] as const
        return [{ ...l, path: `M${x0} ${o.y}C${far} ${c[0]} ${far} ${c[1]} ${x1} ${y1}`, at: { x: mid, y: p(0.5, o.y, c[0], c[1], y1) } }]
      }
      const y0 = foot(o)
      // The arrow points at the middle of the circle, from the side its owner stands on.
      const lean = Math.max(-1.05, Math.min(1.05, Math.atan2(o.x - a.x, a.y - y0) * 0.92))
      const out = (d: number) => [a.x + Math.sin(lean) * d, a.y - Math.cos(lean) * d] as const
      const [x1, y1] = out(a.r + 7), pull = Math.min(70, (y1 - y0) * 0.5)
      const [cx, cy] = out(a.r + 7 + pull)
      const c = [o.x, y0 + pull * 0.8, cx, cy] as const, t = 0.42
      return [{ ...l, path: `M${o.x} ${y0}C${c[0]} ${c[1]} ${c[2]} ${c[3]} ${x1} ${y1}`, at: { x: p(t, o.x, c[0], c[2], x1), y: p(t, y0, c[1], c[3], y1) } }]
    }
    // Cross-holdings: an arc that comes back up.
    const dir = a.x >= o.x ? 1 : -1
    const x0 = o.x + dir * (o.r + 3), x1 = a.x - dir * (a.r + 9), mid = (x0 + x1) / 2
    if (o.y === a.y) return [{ ...l, path: `M${x0} ${o.y}L${x1} ${a.y}`, at: { x: mid, y: o.y } }]
    const out = Math.max(o.x, a.x) + 100
    return [{ ...l, path: `M${o.x + o.r + 3} ${o.y}C${out} ${o.y} ${out} ${a.y} ${a.x + a.r + 9} ${a.y}`, at: { x: (o.x + o.r + 3 + 6 * out + a.x + a.r + 9) / 8, y: (o.y + a.y) / 2 } }]
  })
  const last = nodes.get(root.id)!
  return { nodes: [...nodes.values()], links, width: w, height: foot(last) + 8 }
}
