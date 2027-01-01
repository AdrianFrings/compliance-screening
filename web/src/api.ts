import type { Answer, Company, Doc, Hit, Results, Step, World } from './types'

export class HttpError extends Error {
  constructor(public status: number) { super(`HTTP ${status}`) }
}

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) throw new HttpError(res.status)
  return (await res.json()) as T
}

const post = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const getWorld = () => getJson<World>('/api/world')
export const getResults = () => getJson<Results>('/api/results')
export const getCompany = (id: string, signal: AbortSignal) => getJson<Company>(`/api/company?id=${encodeURIComponent(id)}`, { signal })
export const getDocument = (id: string, signal: AbortSignal) => getJson<Doc>(`/api/document?id=${encodeURIComponent(id)}`, { signal })
export const findCompanies = (q: string, signal: AbortSignal) => getJson<Hit[]>(`/api/search?q=${encodeURIComponent(q)}`, { signal })

export interface PastTurn { question: string; answer: string }

const SILENCE_MS = 60_000

/** Asks for the findings (no question) or an answer, and reads the event stream until its single `answer` event. */
export async function ask(
  body: { company?: string; question?: string; history: PastTurn[] },
  onStep: (step: Step) => void,
  onCompany: (id: string) => void,
  ctrl: AbortController,
): Promise<Answer> {
  let timedOut = false
  let timer = 0
  const wait = () => {
    clearTimeout(timer)
    timer = window.setTimeout(() => { timedOut = true; ctrl.abort() }, SILENCE_MS)
  }
  wait()
  try {
    const res = await fetch('/api/ask', { ...post(body), signal: ctrl.signal })
    if (!res.ok || !res.body) throw new HttpError(res.status)
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    for (;;) {
      const { done, value } = await reader.read()
      wait()
      buffer = (buffer + (value ?? '')).replace(/\r\n/g, '\n')
      if (done) buffer += '\n\n'
      for (let end = buffer.indexOf('\n\n'); end >= 0; end = buffer.indexOf('\n\n')) {
        const { event, data } = parseEvent(buffer.slice(0, end))
        buffer = buffer.slice(end + 2)
        if (!data) continue
        if (event === 'step') onStep(JSON.parse(data) as Step)
        if (event === 'company') onCompany(JSON.parse(data) as string)
        if (event === 'answer') {
          void reader.cancel().catch(() => undefined)
          return JSON.parse(data) as Answer
        }
      }
      if (done) throw new Error('The stream ended without an answer')
    }
  } catch (e) {
    if (timedOut) throw new Error('No reply for a minute')
    throw e
  } finally {
    clearTimeout(timer)
  }
}

function parseEvent(block: string) {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
  }
  return { event, data: data.join('\n') }
}
