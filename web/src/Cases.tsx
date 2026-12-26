import { FinePrint } from './CompanyView'
import type { World } from './types'
import { VERDICTS, type Decisions } from './util'

/** The prepared cases: look at the owners, decide, then compare with the findings. */
export function Cases({ world, decisions, onOpen }: { world: World; decisions: Decisions; onOpen: (n: number) => void }) {
  return (
    <div className="page"><div>
      <h2>Are this company’s funds frozen?</h2>
      <p>{world.cases.length} real companies. Look at the owners, decide yourself, then compare with what the tool found.</p>
      <ul className="cases">
        {world.cases.map((c) => (
          <li key={c.id}><button onClick={() => onOpen(c.n)}><b>{c.label}</b><span>{c.country}{c.id in decisions && <em>You: {VERDICTS[decisions[c.id]!]}</em>}</span></button></li>
        ))}
      </ul>
      <FinePrint />
    </div></div>
  )
}
