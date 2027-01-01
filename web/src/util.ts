import { useSyncExternalStore } from 'react'
import type { Verdict } from './types'

/** Also takes "2026-09" and "2020", when that is all the source says. */
export function formatDate(iso: string) {
  if (/^\d{4}$/.test(iso)) return iso
  if (/^\d{4}-\d{2}$/.test(iso)) return new Date(`${iso}-01T00:00:00Z`).toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' })
  const d = new Date(`${iso}T00:00:00Z`)
  return Number.isNaN(d.getTime()) ? iso
    : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
}

export function useMedia(query: string) {
  return useSyncExternalStore(
    (cb) => {
      const m = matchMedia(query)
      m.addEventListener('change', cb)
      return () => m.removeEventListener('change', cb)
    },
    () => matchMedia(query).matches,
  )
}

/** Takes an area out of reach while a panel lies on top of it. React 18 has no `inert` prop. */
export const inert = (on: boolean) => (on ? ({ inert: '' } as Record<string, string>) : {})

const regions = new Intl.DisplayNames(['en'], { type: 'region' })
export function country(code: string) {
  try { return code.length === 2 ? regions.of(code.toUpperCase()) ?? code : code === 'eu' ? 'EU' : '' } catch { return '' }
}
/** "Germany", or "Russia and 4 more". */
export function countries(codes: string[]) {
  const names = codes.map(country).filter(Boolean)
  return names.length > 2 ? `${names[0]} and ${names.length - 1} more` : names.join(', ')
}

export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-GB')} ${n === 1 ? one : many}`

/** openai/gpt-6-luna -> GPT-6 Luna */
export const modelName = (id: string) => id.split('/').pop()!.replace(/^gpt-([\d.]+)-(.)/, (_, n: string, c: string) => `GPT-${n} ${c.toUpperCase()}`)

export const FROZEN = 'Are its funds frozen under EU rules?'
export const VERDICTS: Record<Verdict, string> = { blocked: 'Blocked', look_closer: 'Look closer', no_match: 'No match found' }

// The visitor's decisions, kept only in this browser: company id -> verdict.
const KEY = 'screening-decisions'
export type Decisions = Record<string, Verdict>
export function loadDecisions(): Decisions {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    if (!value || typeof value !== 'object') return {}
    return Object.fromEntries(Object.entries(value).filter((e): e is [string, Verdict] => typeof e[1] === 'string' && e[1] in VERDICTS))
  } catch { return {} }
}
export function saveDecisions(d: Decisions) {
  try {
    if (Object.keys(d).length) localStorage.setItem(KEY, JSON.stringify(d))
    else localStorage.removeItem(KEY)
  } catch { /* private mode: decisions last until the page closes */ }
}
