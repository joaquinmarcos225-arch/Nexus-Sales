import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import { applyAppViewportSize } from './hooks/useAppViewportSize.js'
import { applyDocumentLocale } from './utils/locale.js'
import { registerSalesServiceWorker } from './utils/pwaNotifications.js'

applyDocumentLocale()
applyAppViewportSize()
void registerSalesServiceWorker()

/** Estética v2 (tokens en ui-v2.css). Opt-out: localStorage nexus_ui_v2 = '0' */
if (localStorage.getItem('nexus_ui_v2') !== '0') {
  document.documentElement.classList.add('nx-ui-v2')
}

try {
  document.getElementById('nx-boot-fail')?.remove()
} catch {
  /* ignore */
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
