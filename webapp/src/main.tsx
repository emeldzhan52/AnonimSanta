import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Шрифты с кириллицей: Pacifico — заголовки, Manrope — текст.
import '@fontsource/pacifico/cyrillic-400.css'
import '@fontsource/pacifico/latin-400.css'
import '@fontsource/manrope/cyrillic-400.css'
import '@fontsource/manrope/latin-400.css'
import '@fontsource/manrope/cyrillic-600.css'
import '@fontsource/manrope/latin-600.css'
import '@fontsource/manrope/cyrillic-800.css'
import '@fontsource/manrope/latin-800.css'
import './index.css'
import App from './App.tsx'
import { initTelegram } from './telegram'

initTelegram()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
