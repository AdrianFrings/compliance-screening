import { useEffect, useRef, type ReactNode } from 'react'
import { Close } from './icons'
import type { World } from './types'

const Box = ({ title, by, children }: { title: string; by?: 'AI' | 'Database' | 'Code'; children: ReactNode }) => (
  <div className={`a-box${by === 'AI' ? ' a-ai' : ''}`}><p><b>{title}</b>{by && <span className="a-by">{by}</span>}</p><p>{children}</p></div>
)
const Arrow = ({ both = false }) => (
  <svg className={`a-arrow${both ? ' both' : ''}`} viewBox="0 0 24 14" aria-hidden="true"><path d={both ? 'M2 7h20M17 2l5 5-5 5M7 2 2 7l5 5' : 'M2 7h20M17 2l5 5-5 5'} /></svg>
)

/** The whole pipeline as one picture. */
export function Architecture({ world, onClose, onResults }: { world: World; onClose: () => void; onResults: () => void }) {
  const box = useRef<HTMLDialogElement>(null)
  useEffect(() => { box.current?.showModal() }, [])
  const n = (x: number) => x.toLocaleString('en-GB')
  return (
    <dialog className="arch" ref={box} aria-labelledby="arch-title" onClose={onClose} onClick={(e) => { if (e.target === box.current) box.current.close() }}>
      <div>
        <header><h2 id="arch-title">How it works</h2><button className="icon" aria-label="Close" onClick={() => box.current?.close()}><Close /></button></header>

        <h3>Once, before launch</h3>
        <div className="a-row">
          <Box title="Public data">{n(world.counts.companies)} companies and {n(world.counts.links)} stakes, business facts, EU lists, legal texts and rulings</Box>
          <Arrow />
          <Box title="Prepare" by="AI">Names of unlisted people removed. The AI shortens company descriptions and writes everyday questions for each legal passage. {n(world.counts.passages)} passages become vectors</Box>
          <Arrow />
          <Box title="Store" by="Database">Postgres holds owners as a graph, company facts, and the texts with pgvector</Box>
        </div>

        <h3>For every question</h3>
        <div className="a-row">
          <Box title="1. Read the question" by="AI">Which company, and does it need owners, business facts or rules?</Box>
          <Arrow />
          <Box title="2. Match the name" by="Code">Cyrillic, legal forms, typos and look-alikes</Box>
          <Arrow />
          <Box title="3. Follow the owners" by="Database">One recursive query, up to six steps up</Box>
        </div>
        <Arrow />
        <div className="a-row">
          <Box title="4. Collect the evidence" by="Database">Business facts, holdings, public documents, the EU’s reasons for a listing</Box>
          <Arrow />
          <Box title="5. Add up the shares" by="Code">The EU’s 50% rule as plain arithmetic, if sanctions matter</Box>
          <Arrow />
          <Box title="6. Find the rule" by="Database">Search by meaning and by keywords in regulations, guidance and rulings, if sanctions matter</Box>
        </div>
        <Arrow />
        <div className="a-loop">
          <Box title="7. Ask the AI" by="AI">GPT-6.1 Terra through OpenRouter answers from these sources, or asks for more</Box>
          <Arrow both />
          <div>
            <Box title="Search again" by="Database">Rules or facts, in other words</Box>
            <Box title="Look up another company" by="Code">Steps 2 to 5 again</Box>
            <Box title="8. Check every claim" by="Code">Sources, numbers, names, and whether the conclusion fits the calculation</Box>
          </div>
          <p>Results and rejected drafts go back to the AI, for five rounds at most. If no draft passes, none is shown.</p>
        </div>
        <p className="a-foot">The steps next to each answer show what really happened. <button className="link" onClick={onResults}>See the test results</button></p>
      </div>
    </dialog>
  )
}
