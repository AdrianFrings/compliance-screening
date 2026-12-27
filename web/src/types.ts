export type Verdict = 'blocked' | 'look_closer' | 'no_match'
export type Page = 'home' | 'ask' | 'company' | 'case' | 'cases' | 'about'

export interface Case { n: number; id: string; name: string; label: string; country: string }
export interface World {
  date: string; live: boolean; model: string; cases: Case[]
  counts: { companies: number; links: number; listed: number; documents: number; passages: number }
}
export interface Hit { id: string; label: string; name: string; countries: string[]; person: boolean; exact: boolean; match: number; has_owners: boolean }

export interface GraphNode {
  id: string; level: number; label: string; name: string; kind: 'company' | 'person' | 'unknown'; countries: string[]
  listed: boolean; counts: boolean; since: string | null; others: number; sample: string[]
}
export interface GraphLink {
  owner: string; asset: string; share: string | null; at_least: boolean; since: string | null; counts: boolean
  note: { text: string; source: string } | null
}
export interface Graph { nodes: GraphNode[]; links: GraphLink[]; hidden: number }
export interface Profile {
  about: string | null; summary: string | null; page: string | null; wikidata: string | null
  facts: { name: string; text: string; year: string | null }[]
  holds: { id: string; label: string; share: string | null }[]; holds_total: number
}
export interface Company { id: string; label: string; written: string; countries: string[]; graph: Graph; profile: Profile; steps: Step[] }

export interface Source { n: number; document: string | null; title: string; place: string; detail: string; kind: string; url: string | null; quote: string }
interface Reply { sources: Source[]; seconds: number; cost_usd: number; recorded?: boolean }
export type Answer = Reply & (
  | { outcome: 'findings'; verdict: Verdict; headline: string; points: string[]; next_step: string; text?: undefined }
  | { outcome: 'answer' | 'not_found' | 'refuse' | 'error' | 'unconfirmed' | 'limit'; text: string; verdict?: undefined }
)

interface Data {
  read: { company: string; needs: ('owners' | 'business' | 'sanctions')[]; parts?: string[]; model: string; cost_usd: number; read?: number; written?: number }
  match: { query: string; plain?: string; spellings?: number; hits: { id?: string; name: string; country: string | null; match?: number; listed?: boolean; chosen?: boolean }[] }
  owners: { links: number; owners: number; levels: number; listed: string[] }
  shares: { status: string; share: string; limit: string; text: string; parts: { name: string; share: string | null; listed: boolean }[] }
  facts: { documents: { title: string; publisher: string; date: string }[] }
  search: { query: string; meaning: boolean; candidates: number; hits: { title: string; heading: string; by_meaning: number | null; by_words: number | null }[] }
  ai: { model: string; cost_usd: number; read?: number; written?: number; chose: string[]; why?: string[] }
  check: { passed: boolean; cited: number; problems: string[]; numbers: { value: string; sources: string[] }[] }
}
export type StepKind = keyof Data
export type Step = { [K in StepKind]: { n: number; kind: K; text: string; ms?: number } & ({ done: false } | { done: true; data: Data[K] & { failed?: boolean } }) }[StepKind]

/** The findings (question is empty) or one question. first: asked on the start page. */
export interface Turn { id: number; first?: boolean; question: string; steps: Step[]; state: 'pending' | 'done' | 'stopped' | 'failed'; answer?: Answer; error?: string }

export interface Doc {
  id: string; title: string; kind: string; publisher: string; date: string; version: string | null; url: string | null
  parts: { id: number; place: string; body: string }[]
}
export interface Results {
  date: string; model: string
  summary: { name: string; what: string; basic: string; final: string }[]
  answers: { median_s: number; p95_s: number; mean_usd: number; n: number }
  improvement: { practice: number; locked: number; spent: number; old: Run; new: Run; test: Paired; together: Paired; steps: Run[]; models: { name: string; before: Run | null; after: Run }[]; fresh: { questions: number; old: Speed; new: Speed; test: Paired }; round_two: { before: Speed; after: Speed; test: Paired }; third: Third }
}
export interface Run { right: number; hit: number; usd: number; median_s: number; p95_s: number; runs: number; plan_usd: number; rerank_usd: number; answer_usd: number; calls: number; tokens_in: number; tokens_out: number }
interface Speed { right: number; runs: number; usd: number; median_s: number; p95_s: number; search_s: number }
interface Third { questions: number; old: Speed; new: Speed; test: Paired; used: number; used_old: Speed; used_new: Speed; used_test: Paired; rejected_old: number; rejected_new: number; look: Speed; assumes: Speed; situation: Speed }
interface Paired { better: number; worse: number; p: number }
