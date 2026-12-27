import '@fontsource/geist-sans/latin-300.css'
import '@fontsource/geist-sans/latin-400.css'
import '@fontsource/geist-sans/latin-600.css'
import '@fontsource/source-serif-4/latin-400.css'
import '@fontsource/source-serif-4/latin-600.css'
import './styles.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'

// The graph measures its labels, so the font has to be there first. Without it the page still starts.
const fonts = Promise.all(['400 13px "Geist Sans"', '600 13px "Geist Sans"'].map((f) => document.fonts.load(f)))
await Promise.race([fonts.catch(() => undefined), new Promise((r) => setTimeout(r, 800))])

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
