import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { SnackbarProvider } from './contexts/SnackbarContext.tsx'
import './index.css'
import App from './App.tsx'

// Sync "dark" class with system/Chrome theme so .dark CSS and Tailwind dark: work
function initTheme() {
  const dark = window.matchMedia('(prefers-color-scheme: dark)').matches
  if (dark) {
    document.documentElement.classList.add('dark')
  } else {
    document.documentElement.classList.remove('dark')
  }
}
initTheme()
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', initTheme)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <SnackbarProvider>
        <App />
      </SnackbarProvider>
    </BrowserRouter>
  </StrictMode>,
)
