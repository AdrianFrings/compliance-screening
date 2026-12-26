import type { ReactNode } from 'react'
import { useMedia } from './util'

/** The architecture as a picture, in the style of a cloud diagram. Two layouts: wide and phone. */

const ICONS = {
  read: <path d="M5 5h14a1.5 1.5 0 0 1 1.5 1.500v9A1.5 1.5 0 0 1 19 17h-7l-4.5 3.500V17H5a1.5 1.5 0 0 1-1.5-1.500v-9A1.5 1.5 0 0 1 5 5zM8 9.500h8M8 12.700h5" />,
  collect: <><path d="M4 7h9M4 12h5M4 17h5" /><circle cx="15" cy="14" r="4.2" /><path d="m18.2 17.2 2.8 2.8" /></>,
  write: <path d="M4.5 20h15M6 16.2 16.3 5.900a1.9 1.9 0 0 1 2.7 2.700L8.7 18.900H6z" />,
  check: <path d="M12 3.5 19 6v5.500c0 4.3-2.8 7.5-7 9-4.2-1.5-7-4.7-7-9V6zM8.8 12l2.3 2.3 4.2-4.4" />,
  ai: <path d="M11 4.500c.9 4.6 2.4 6.1 7 7-4.6.9-6.1 2.4-7 7-.9-4.6-2.4-6.1-7-7 4.6-.9 6.1-2.4 7-7zM18.5 3.500v4M16.5 5.500h4M18.5 16.500v4M16.5 18.500h4" />,
  vector: <><path d="M5 19V4.500M5 19h14.500M5 19l5.5-5.5" /><circle cx="12" cy="8.5" r="1.2" /><circle cx="16.5" cy="6.5" r="1.2" /><circle cx="16.5" cy="12.5" r="1.2" /></>,
  name: <path d="M4 19 9 5l5 14M5.7 14.500h6.600M16 8.500h4.500M16 12.500h4.500M17 16.500h3.5" />,
  owners: <><circle cx="6" cy="5.5" r="2.2" /><circle cx="18" cy="5.5" r="2.2" /><circle cx="12" cy="18" r="2.7" /><path d="M7 7.600l3.7 7.900M17 7.600l-3.7 7.9" /></>,
  facts: <path d="M4 20h16.500M7 20v-6M12 20V5M17 20V10" />,
  law: <path d="M12 4v16M8 20h8M5 7h14M5 7l-2.5 6h5zM19 7l-2.5 6h5zM2.5 13a2.5 2.5 0 0 0 5 0M16.5 13a2.5 2.5 0 0 0 5 0" />,
  person: <><circle cx="12" cy="8" r="4" /><path d="M5 20c.6-3.6 3.4-5.5 7-5.500s6.4 1.9 7 5.5" /></>,
  answer: <><rect x="3.5" y="4.5" width="17" height="15" rx="1.5" /><path d="M3.5 8.500h17M7 12h6M7 15.500h10" /></>,
  list: <path d="M14 3.500H7a1.5 1.5 0 0 0-1.5 1.500v14A1.5 1.5 0 0 0 7 20.500h10a1.5 1.5 0 0 0 1.5-1.500V8zM14 3.500V8h4.500M9 12.500h6M9 16h6" />,
  globe: <><circle cx="12" cy="12" r="8.5" /><path d="M3.5 12h17M12 3.500c5 5.3 5 11.7 0 17M12 3.500c-5 5.3-5 11.7 0 17" /></>,
} satisfies Record<string, ReactNode>

type Kind = 'code' | 'data' | 'ai' | 'source' | 'person'
interface Node { at: [number, number]; kind: Kind; icon: keyof typeof ICONS; title: string; sub?: string[] }
interface Region { box: [number, number, number, number]; kind: Kind | 'app'; title: string }
interface Line { d: string; label?: string; at?: [number, number]; both?: boolean; side?: boolean }
interface Layout { size: [number, number]; regions: Region[]; nodes: Node[]; lines: Line[] }

const n = (x: number, y: number, kind: Kind, icon: keyof typeof ICONS, title: string, ...sub: string[]): Node => ({ at: [x, y], kind, icon, title, sub })

const WIDE: Layout = {
  size: [1130, 770],
  regions: [
    { box: [205, 8, 605, 146], kind: 'ai', title: 'OpenRouter' },
    { box: [120, 184, 896, 402], kind: 'app', title: 'Compliance screening' },
    { box: [142, 226, 852, 150], kind: 'code', title: 'Python server' },
    { box: [142, 422, 852, 146], kind: 'data', title: 'Postgres' },
    { box: [142, 640, 852, 122], kind: 'source', title: 'Public data' },
  ],
  nodes: [
    n(56, 290, 'person', 'person', 'Visitor'),
    n(310, 64, 'ai', 'ai', 'GPT-6.1 Terra', 'Names company and topic'),
    n(500, 64, 'ai', 'vector', 'multilingual-e5-large', 'Turns text into vectors'),
    n(705, 64, 'ai', 'ai', 'GPT-6.1 Terra', 'Writes from the sources'),
    n(310, 290, 'code', 'read', 'Read the question'),
    n(500, 290, 'code', 'collect', 'Collect the evidence', 'Adds up listed shares'),
    n(705, 290, 'code', 'write', 'Write the answer', 'Five rounds at most'),
    n(910, 290, 'code', 'check', 'Check every claim', 'Numbers, names, sources'),
    n(1074, 290, 'person', 'answer', 'Answer', 'with sources'),
    n(310, 482, 'data', 'name', 'Company names', 'Similar spellings'),
    n(500, 482, 'data', 'owners', 'Owners', 'Recursive SQL'),
    n(705, 482, 'data', 'facts', 'Business facts', 'Revenue, staff, industry'),
    n(910, 482, 'data', 'law', 'Legal texts', 'pgvector and BM25'),
    n(405, 700, 'source', 'list', 'OpenSanctions'),
    n(705, 700, 'source', 'globe', 'Wikidata, Wikipedia'),
    n(910, 700, 'source', 'law', 'EU law and rulings'),
  ],
  lines: [
    { d: 'M88 290H276' }, { d: 'M344 290H466' }, { d: 'M534 280H671' }, { d: 'M671 302H534', label: 'needs more', at: [602, 318] },
    { d: 'M739 280H876', label: 'draft', at: [807, 270] }, { d: 'M876 302H739', label: 'rejected', at: [807, 318] }, { d: 'M944 290H1042' },
    { d: 'M310 256V136', both: true }, { d: 'M500 256V136', both: true }, { d: 'M705 256V136', both: true },
    { d: 'M500 358V448' }, { d: 'M500 400H318Q310 400 310 408V448' }, { d: 'M500 400H697Q705 400 705 408V448' }, { d: 'M500 400H902Q910 400 910 408V448' },
    { d: 'M405 662V612Q405 604 397 604H318Q310 604 310 596V552' }, { d: 'M405 612Q405 604 413 604H492Q500 604 500 596V552', label: 'Names of private people removed', at: [405, 626] },
    { d: 'M705 662V552', label: 'Shortened by AI', at: [705, 608] }, { d: 'M910 662V552', label: 'Split into passages', at: [910, 608] },
  ],
}

const TALL: Layout = {
  size: [360, 1190],
  regions: [
    { box: [218, 96, 138, 482], kind: 'ai', title: 'OpenRouter' },
    { box: [4, 96, 206, 588], kind: 'code', title: 'Python server' },
    { box: [4, 736, 352, 262], kind: 'data', title: 'Postgres' },
    { box: [4, 1056, 352, 124], kind: 'source', title: 'Public data' },
  ],
  nodes: [
    n(128, 34, 'person', 'person', ''),
    n(128, 176, 'code', 'read', 'Read the question'),
    n(128, 320, 'code', 'collect', 'Collect the evidence', 'Adds up listed shares'),
    n(128, 464, 'code', 'write', 'Write the answer', 'Five rounds at most'),
    n(128, 608, 'code', 'check', 'Check every claim'),
    n(286, 176, 'ai', 'ai', 'GPT-6.1 Terra'),
    n(286, 320, 'ai', 'vector', 'multilingual-e5'),
    n(286, 464, 'ai', 'ai', 'GPT-6.1 Terra'),
    n(286, 634, 'person', 'answer', 'Answer'),
    n(100, 806, 'data', 'name', 'Company names', 'Similar spellings'),
    n(264, 806, 'data', 'owners', 'Owners', 'Recursive SQL'),
    n(100, 926, 'data', 'facts', 'Business facts', 'Revenue, staff'),
    n(264, 926, 'data', 'law', 'Legal texts', 'pgvector and BM25'),
    n(66, 1124, 'source', 'list', 'OpenSanctions'),
    n(182, 1124, 'source', 'globe', 'Wikidata'),
    n(294, 1124, 'source', 'law', 'EU law'),
  ],
  lines: [
    { d: 'M128 66V142' }, { d: 'M128 232V286' }, { d: 'M120 390V430' }, { d: 'M136 430V390', label: 'more', at: [162, 414] }, { d: 'M120 534V574' }, { d: 'M136 574V534', label: 'rejected', at: [172, 558] },
    { d: 'M162 176H252', both: true }, { d: 'M162 320H252', both: true }, { d: 'M162 464H252', both: true }, { d: 'M162 616H254' },
    { d: 'M94 320H30Q22 320 22 328V736' }, { d: 'M180 1056V998', label: 'Private names removed', at: [180, 1030] },
  ],
}

export function Diagram() {
  const phone = useMedia('(max-width: 700px)')
  const { size: [w, h], regions, nodes, lines } = phone ? TALL : WIDE
  return (
    <svg className="diagram" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="A question goes to a Python server. It reads the question with an AI model, collects evidence from Postgres, lets the AI model write an answer and checks every claim. Rejected drafts go back. The database is filled from OpenSanctions, Wikidata, Wikipedia and EU law.">
      <defs>
        <marker id="end" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0 1 10 5 0 9z" /></marker>
      </defs>
      {regions.map(({ box: [x, y, rw, rh], kind, title }) => (
        <g key={title} className={`region ${kind}`}>
          <rect x={x} y={y} width={rw} height={rh} rx="5" />
          <rect className="tag" x={x} y={y} width={title.length * 6.7 + 20} height="24" rx="5" />
          <text x={x + 10} y={y + 17}>{title}</text>
        </g>
      ))}
      {lines.map((l) => <path key={l.d} className="line" d={l.d} markerEnd="url(#end)" markerStart={l.both ? 'url(#end)' : undefined} />)}
      {lines.map((l) => l.label && (
        <g key={l.d} className="line-label"><rect x={l.at![0] - l.label.length * 3.4 - 5} y={l.at![1] - 13} width={l.label.length * 6.8 + 10} height="18" /><text x={l.at![0]} y={l.at![1]}>{l.label}</text></g>
      ))}
      {nodes.map(({ at: [x, y], kind, icon, title, sub }) => (
        <g key={`${x} ${y}`} className={`node ${kind}`} transform={`translate(${x} ${y})`}>
          {kind === 'person' ? <circle r="29" /> : <rect x="-29" y="-29" width="58" height="58" rx="3" />}
          <g className="glyph" transform="translate(-18 -18) scale(1.5)">{ICONS[icon]}</g>
          <text className="name" y="47">{title}</text>
          {sub?.map((t, i) => <text key={t} y={63 + i * 15}>{t}</text>)}
        </g>
      ))}
    </svg>
  )
}
