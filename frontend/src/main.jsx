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
