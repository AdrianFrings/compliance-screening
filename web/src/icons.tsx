import type { ReactNode } from 'react'

const icon = (paths: ReactNode) => ({ label }: { label?: string }) => (
  <svg className="i" viewBox="0 0 24 24" {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}>{paths}</svg>
)

export const Plus = icon(<><circle cx="12" cy="12" r="9" /><path d="M12 8v8M8 12h8" /></>)
export const Check = icon(<path d="m5 12.5 4.5 4.5L19 7.5" />)
export const Up = icon(<path d="M12 19V5M6 11l6-6 6 6" />)
export const Stop = icon(<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />)
export const Close = icon(<path d="M6 6l12 12M18 6 6 18" />)
export const Chevron = icon(<path d="m9 6 6 6-6 6" />)
export const Down = icon(<path d="m6 9 6 6 6-6" />)
export const Person = icon(<><circle cx="12" cy="8" r="4" /><path d="M5 20c.6-3.6 3.4-5.5 7-5.5s6.4 1.9 7 5.5" /></>)
export const Message = icon(<path d="M5 5h14a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 19 17h-7l-4.5 3.5V17H5a1.5 1.5 0 0 1-1.5-1.5v-9A1.5 1.5 0 0 1 5 5z" />)
export const Diagram = icon(<><rect x="4" y="4" width="6" height="5" rx="1.5" /><rect x="14" y="15" width="6" height="5" rx="1.5" /><path d="M7 9v5.5a3 3 0 0 0 3 3h4" /></>)
export const List = icon(<><path d="M9 6h11M9 12h11M9 18h11" /><path d="m3.5 6 .9.9L6 5.2M3.5 12l.9.9L6 11.2M3.5 18l.9.9L6 17.2" /></>)
export const Menu = icon(<path d="M4 7h16M4 12h16M4 17h16" />)
const DocIcon = icon(<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5" />)
export const DataIcon = icon(<><ellipse cx="12" cy="6" rx="7" ry="3" /><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3" /></>)
export const Search = icon(<><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" /></>)
export const Law = icon(<path d="M12 4v16M8 20h8M5 7h14M5 7l-2.5 6h5zM19 7l-2.5 6h5zM2.5 13a2.5 2.5 0 0 0 5 0M16.5 13a2.5 2.5 0 0 0 5 0" />)

export const Back = icon(<path d="M19 12H5M11 6l-6 6 6 6" />)
export const Panel = icon(<><rect x="3.5" y="5" width="17" height="14" rx="2.5" /><path d="M9.5 5v14" /></>)
export const RightPanel = icon(<><rect x="3.5" y="5" width="17" height="14" rx="2.5" /><path d="M14.5 5v14" /></>)
export const Chart = icon(<path d="M5 20V11M12 20V4M19 20v-6" />)
export const Building = icon(<><path d="M5 20.5V5a1.5 1.5 0 0 1 1.5-1.5h7A1.5 1.5 0 0 1 15 5v15.5M15 10h2.5A1.5 1.5 0 0 1 19 11.5v9M3.5 20.5h17" /><path d="M8.5 7.5h3M8.5 11.5h3M8.5 15.5h3" /></>)
export const Shield = icon(<path d="M12 3.5 5 6v5.5c0 4.300 2.900 7.300 7 9 4.100-1.700 7-4.700 7-9V6z" />)
export const Spark = icon(<path d="M12 4c.6 4.700 3.300 7.400 8 8-4.700.6-7.400 3.300-8 8-.6-4.700-3.300-7.400-8-8 4.700-.6 7.400-3.300 8-8z" />)
export const Sum = icon(<path d="M17 6V5H6.500l6 7-6 7H17v-1" />)

export const Globe = icon(<><circle cx="12" cy="12" r="8.5" /><path d="M3.5 12h17M12 3.5c5 5.3 5 11.7 0 17M12 3.5c-5 5.3-5 11.7 0 17" /></>)

export function SourceIcon({ kind }: { kind: string }) {
  if (kind === 'web') return <Globe label="Public page" />
  if (kind === 'data' || kind === 'calculation') return <DataIcon label="Data" />
  if (kind === 'law' || kind === 'ruling' || kind === 'guidance' || kind === 'listing') return <Law label="Legal text" />
  return <DocIcon />
}

export const Logo = () => (
  <svg className="logo" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
    <circle cx="6.5" cy="5" r="2.4" /><circle cx="17.5" cy="5" r="2.4" /><circle cx="12" cy="18.5" r="2.9" />
    <path d="M7.6 7.4 10.9 15.6M16.4 7.4 13.1 15.6" />
  </svg>
)

