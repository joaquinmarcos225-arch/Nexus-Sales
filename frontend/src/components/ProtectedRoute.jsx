import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import { useAuthEnterTransition } from '../context/AuthEnterTransition.jsx'

function SessionReconnectScreen({ message, onRetry, onLogout }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-black px-6 text-center">
      <p className="text-sm text-zinc-300">Reconectando con Nexus…</p>
      <p className="max-w-md text-xs text-zinc-500">
        {message ||
          'El servidor puede estar despertando. Tu sesión se mantiene; no hace falta volver a loguearte.'}
      </p>
      <div className="flex flex-wrap items-center justify-center gap-2">
        <button
          type="button"
          onClick={() => void onRetry?.()}
          className="rounded-md border border-zinc-600 px-3 py-1.5 text-xs text-zinc-200 hover:border-zinc-400 hover:text-white"
        >
          Reintentar ahora
        </button>
        {onLogout ? (
          <button
            type="button"
            onClick={() => onLogout()}
            className="rounded-md px-3 py-1.5 text-xs text-zinc-500 hover:text-zinc-300"
          >
            Ir al login
          </button>
        ) : null}
      </div>
    </div>
  )
}

export function ProtectedRoute({ children }) {
  const {
    isAuthenticated,
    loading,
    hasStoredSession,
    connectionError,
    refreshUser,
    logout,
  } = useAuth()
  const { isActive } = useAuthEnterTransition()
  const location = useLocation()

  if (loading && !isActive) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-black text-sm text-zinc-400">
        Cargando sesión…
      </div>
    )
  }

  // Token en storage pero /auth/me aún no OK (red / cold start).
  if (!isAuthenticated && hasStoredSession) {
    return (
      <SessionReconnectScreen
        message={connectionError}
        onRetry={() => refreshUser({ silent: false })}
        onLogout={logout}
      />
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }

  return children
}

export function GuestRoute({ children }) {
  const { isAuthenticated, loading } = useAuth()
  const { isActive } = useAuthEnterTransition()
  const location = useLocation()

  if (loading && !isActive) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-black text-sm text-zinc-400">
        Cargando…
      </div>
    )
  }

  // Siempre mostrar el form de login/registro (no tapar /login con "reconectar").
  if (isAuthenticated && location.pathname !== '/login' && !isActive) {
    return <Navigate to="/dashboard" replace />
  }

  // Si ya hay sesión y estás en /login, ir al dashboard (salvo transición de entrada).
  if (isAuthenticated && location.pathname === '/login' && !isActive) {
    return <Navigate to="/dashboard" replace />
  }

  return children
}
