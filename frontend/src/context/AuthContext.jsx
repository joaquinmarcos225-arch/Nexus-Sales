import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import { getStoredToken, setStoredToken } from '../utils/authStorage.js'
import { fetchAuthMe, login as apiLogin, registerWorkspace as apiRegisterWorkspace } from '../utils/api.js'

const AuthContext = createContext(null)

function isAuthExpiredError(err) {
  return Number(err?.status) === 401
}

function isConnectionError(err) {
  if (isAuthExpiredError(err)) return false
  const msg = String(err?.message || err || '').toLowerCase()
  return (
    msg.includes('no se pudo conectar') ||
    msg.includes('failed to fetch') ||
    msg.includes('networkerror') ||
    msg.includes('servidor') ||
    msg.includes('reiniciando') ||
    msg.includes('gateway') ||
    Number(err?.status) >= 502
  )
}

export function AuthProvider({ children }) {
  const [token, setTokenState] = useState(() => getStoredToken())
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [connectionError, setConnectionError] = useState(null)
  const refreshInFlight = useRef(null)

  const setToken = useCallback((value) => {
    setTokenState(value)
    setStoredToken(value)
  }, [])

  const refreshUser = useCallback(async ({ silent = false } = {}) => {
    const currentToken = getStoredToken()
    if (!currentToken) {
      setUser(null)
      setConnectionError(null)
      setLoading(false)
      return null
    }
    if (!silent) setLoading(true)
    setError(null)

    if (refreshInFlight.current) {
      return refreshInFlight.current
    }

    const run = (async () => {
      try {
        const me = await fetchAuthMe()
        setUser(me)
        setConnectionError(null)
        return me
      } catch (e) {
        if (isAuthExpiredError(e)) {
          setUser(null)
          setToken(null)
          setConnectionError(null)
          setError(e instanceof Error ? e.message : String(e))
          return null
        }
        // Blip de red / cold start: no borrar sesión ni echar al login.
        if (isConnectionError(e)) {
          setConnectionError(
            e instanceof Error
              ? e.message
              : 'No se pudo conectar con Nexus. Reintentando…',
          )
          return null
        }
        setError(e instanceof Error ? e.message : String(e))
        return null
      } finally {
        if (!silent) setLoading(false)
        refreshInFlight.current = null
      }
    })()

    refreshInFlight.current = run
    return run
  }, [setToken])

  useEffect(() => {
    void refreshUser()
  }, [refreshUser])

  // Renovar JWT en background (el /auth/me emite access_token fresco).
  useEffect(() => {
    const id = window.setInterval(() => {
      void refreshUser({ silent: true })
    }, 60 * 60 * 1000)
    return () => window.clearInterval(id)
  }, [refreshUser])

  // Al volver a la pestaña / recuperar red: reconectar sin mandar al login.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState !== 'visible') return
      if (!getStoredToken()) return
      void refreshUser({ silent: true })
    }
    const onOnline = () => {
      if (!getStoredToken()) return
      void refreshUser({ silent: true })
    }
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('online', onOnline)
    window.addEventListener('focus', onVisible)
    return () => {
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('online', onOnline)
      window.removeEventListener('focus', onVisible)
    }
  }, [refreshUser])

  // Si hay token pero falló la conexión, reintentar solo hasta recuperar sesión.
  useEffect(() => {
    if (!token || user || !connectionError) return undefined
    const id = window.setInterval(() => {
      void refreshUser({ silent: true })
    }, 4000)
    return () => window.clearInterval(id)
  }, [token, user, connectionError, refreshUser])

  const login = useCallback(
    async (email, password, firstName) => {
      setError(null)
      setConnectionError(null)
      const res = await apiLogin(email, password, firstName)
      setToken(res.access_token)
      setUser(res.user)
      return res.user
    },
    [setToken],
  )

  const registerWorkspace = useCallback(
    async (payload) => {
      setError(null)
      setConnectionError(null)
      const res = await apiRegisterWorkspace(payload)
      setToken(res.access_token)
      const me = await fetchAuthMe()
      setUser(me)
      return me
    },
    [setToken],
  )

  const logout = useCallback(() => {
    setToken(null)
    setUser(null)
    setError(null)
    setConnectionError(null)
  }, [setToken])

  const value = useMemo(
    () => ({
      token,
      user,
      loading,
      error,
      connectionError,
      login,
      registerWorkspace,
      logout,
      refreshUser,
      isAuthenticated: Boolean(token && user),
      hasStoredSession: Boolean(token),
    }),
    [
      token,
      user,
      loading,
      error,
      connectionError,
      login,
      registerWorkspace,
      logout,
      refreshUser,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth debe usarse dentro de AuthProvider')
  }
  return ctx
}

export { getStoredToken } from '../utils/authStorage.js'
