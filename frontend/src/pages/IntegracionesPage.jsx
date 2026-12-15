import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AlertBanner } from '../components/AlertBanner.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { useCompany } from '../context/CompanyContext.jsx'
import {
  disconnectUserProvider,
  fetchGoogleIntegrationVerify,
  fetchGoogleOAuthStartUrl,
  fetchMicrosoftIntegrationVerify,
  fetchMicrosoftOAuthStartUrl,
  fetchUserConnections,
} from '../utils/api.js'
import { GoogleConnectPanel } from '../components/integrations/GoogleConnectPanel.jsx'
import { MicrosoftConnectPanel } from '../components/integrations/MicrosoftConnectPanel.jsx'
import { WhatsAppConnectPanel } from '../components/integrations/WhatsAppConnectPanel.jsx'

function resolveEffectiveStatus(cardRow, verifyRow, { verifying = false } = {}) {
  if (verifyRow?.effective_status) return verifyRow.effective_status
  const stored = String(cardRow?.status || 'not_connected').toLowerCase()
  if (stored === 'connected' || (stored === 'error' && verifyRow?.has_refresh_token)) {
    if (!verifyRow) {
      return verifying ? 'pending' : 'functional'
    }
    if (verifyRow?.requires_reconnect) {
      return 'reconnect_required'
    }
    if (verifyRow?.api_reachable) return 'functional'
    if (verifyRow?.has_refresh_token) return verifying ? 'pending' : 'functional'
    return 'reconnect_required'
  }
  if (stored === 'error') return 'reconnect_required'
  return 'not_connected'
}

export default function IntegracionesPage() {
  const { user } = useAuth()
  const { companyId } = useCompany()
  const [searchParams, setSearchParams] = useSearchParams()
  const userId = user?.user_id ?? user?.id ?? null
  const [cards, setCards] = useState([])
  const [verify, setVerify] = useState(null)
  const [msVerify, setMsVerify] = useState(null)
  const [loadingCards, setLoadingCards] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [error, setError] = useState(null)
  const [oauthBanner, setOauthBanner] = useState(null)
  const [runDeepVerifyAfterOAuth, setRunDeepVerifyAfterOAuth] = useState(false)
  const [googleBusy, setGoogleBusy] = useState(false)
  const [microsoftBusy, setMicrosoftBusy] = useState(false)

  useEffect(() => {
    const ok = searchParams.get('google')
    const err = searchParams.get('google_error')
    const msg = searchParams.get('msg') || ''
    if (ok === 'connected') {
      setOauthBanner({
        type: 'ok',
        text: 'Google quedó vinculado correctamente.',
      })
      setRunDeepVerifyAfterOAuth(true)
      const next = new URLSearchParams(searchParams)
      next.delete('google')
      setSearchParams(next, { replace: true })
    } else if (err) {
      const decoded = msg ? decodeURIComponent(msg) : ''
      setOauthBanner({
        type: 'err',
        text: `OAuth Google: ${err}${decoded ? ` — ${decoded}` : ''}`,
      })
      const next = new URLSearchParams(searchParams)
      next.delete('google_error')
      next.delete('msg')
      setSearchParams(next, { replace: true })
    }
    const msOk = searchParams.get('microsoft')
    const msErr = searchParams.get('microsoft_error')
    if (msOk === 'connected') {
      setOauthBanner({
        type: 'ok',
        text: 'Microsoft 365 quedó vinculado correctamente.',
      })
      setRunDeepVerifyAfterOAuth(true)
      const next = new URLSearchParams(searchParams)
      next.delete('microsoft')
      setSearchParams(next, { replace: true })
    } else if (msErr) {
      const decoded = msg ? decodeURIComponent(msg) : ''
      setOauthBanner({
        type: 'err',
        text: `OAuth Microsoft: ${msErr}${decoded ? ` — ${decoded}` : ''}`,
      })
      const next = new URLSearchParams(searchParams)
      next.delete('microsoft_error')
      next.delete('msg')
      setSearchParams(next, { replace: true })
    }
  }, [searchParams, setSearchParams])

  const refreshCards = useCallback(async () => {
    if (!companyId || userId == null) {
      setCards([])
      setVerify(null)
      return
    }
    setLoadingCards(true)
    setError(null)
    try {
      const data = await fetchUserConnections(companyId, userId)
      setCards(Array.isArray(data) ? data : [])
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setCards([])
    } finally {
      setLoadingCards(false)
    }
  }, [companyId, userId])

  const runVerify = useCallback(
    async ({ deep = false } = {}) => {
      if (!companyId || userId == null) {
        setVerify(null)
        return
      }
      setVerifying(true)
      try {
        const [googleRes, microsoftRes] = await Promise.all([
          fetchGoogleIntegrationVerify(companyId, userId, { deep }),
          fetchMicrosoftIntegrationVerify(companyId, userId, { deep }).catch(() => null),
        ])
        setVerify(googleRes)
        setMsVerify(microsoftRes)
        if (deep) await refreshCards()
      } catch (e) {
        setVerify(null)
        setMsVerify(null)
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setVerifying(false)
      }
    },
    [companyId, userId, refreshCards],
  )

  useEffect(() => {
    void refreshCards()
  }, [refreshCards])

  useEffect(() => {
    void runVerify({ deep: true })
  }, [runVerify])

  useEffect(() => {
    if (!runDeepVerifyAfterOAuth || !companyId || userId == null) return
    setRunDeepVerifyAfterOAuth(false)
    void (async () => {
      await refreshCards()
      await runVerify({ deep: true })
    })()
  }, [runDeepVerifyAfterOAuth, companyId, userId, refreshCards, runVerify])

  const byProvider = useMemo(() => {
    const m = new Map()
    for (const c of cards) {
      m.set(String(c.provider).toLowerCase(), c)
    }
    return m
  }, [cards])

  const gmailRow = byProvider.get('gmail')
  const calRow = byProvider.get('google_calendar')
  const gmailVerify = verify?.gmail
  const calVerify = verify?.google_calendar

  const calEffective =
    verifying && !calVerify && String(calRow?.status || '').toLowerCase() === 'connected'
      ? 'pending'
      : resolveEffectiveStatus(calRow, calVerify, { verifying })
  const gmailEffective =
    verifying && !gmailVerify && String(gmailRow?.status || '').toLowerCase() === 'connected'
      ? 'pending'
      : resolveEffectiveStatus(gmailRow, gmailVerify, { verifying })

  const googleNeedsReconnect =
    gmailEffective === 'reconnect_required' ||
    calEffective === 'reconnect_required' ||
    gmailEffective === 'error' ||
    calEffective === 'error' ||
    Boolean(gmailVerify?.requires_reconnect) ||
    Boolean(calVerify?.requires_reconnect)

  const googleConnected =
    !googleNeedsReconnect &&
    gmailEffective !== 'not_connected' &&
    calEffective !== 'not_connected' &&
    gmailEffective !== 'error' &&
    calEffective !== 'error'

  const googleAccount = gmailVerify?.external_email || calVerify?.external_email || gmailRow?.external_email || calRow?.external_email

  const msMailRow = byProvider.get('microsoft_mail')
  const msCalRow = byProvider.get('microsoft_calendar')
  const msMailVerify = msVerify?.microsoft_mail
  const msCalVerify = msVerify?.microsoft_calendar
  const msCalEffective =
    verifying && !msCalVerify && String(msCalRow?.status || '').toLowerCase() === 'connected'
      ? 'pending'
      : resolveEffectiveStatus(msCalRow, msCalVerify, { verifying })
  const msMailEffective =
    verifying && !msMailVerify && String(msMailRow?.status || '').toLowerCase() === 'connected'
      ? 'pending'
      : resolveEffectiveStatus(msMailRow, msMailVerify, { verifying })
  const microsoftNeedsReconnect =
    msMailEffective === 'reconnect_required' ||
    msCalEffective === 'reconnect_required' ||
    msMailEffective === 'error' ||
    msCalEffective === 'error' ||
    Boolean(msMailVerify?.requires_reconnect) ||
    Boolean(msCalVerify?.requires_reconnect)
  const microsoftConnected =
    !microsoftNeedsReconnect &&
    msMailEffective !== 'not_connected' &&
    msCalEffective !== 'not_connected' &&
    msMailEffective !== 'error' &&
    msCalEffective !== 'error'
  const microsoftAccount =
    msMailVerify?.external_email ||
    msCalVerify?.external_email ||
    msMailRow?.external_email ||
    msCalRow?.external_email
  const microsoftOAuthConfigured = msVerify?.oauth_configured !== false

  async function handleReconnectGoogle() {
    if (!companyId || userId == null || googleBusy) return
    setGoogleBusy(true)
    setError(null)
    try {
      const res = await fetchGoogleOAuthStartUrl(companyId, userId)
      const url = res?.authorization_url
      if (!url) throw new Error('No se obtuvo la URL de Google.')
      window.location.assign(url)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setGoogleBusy(false)
    }
  }

  async function handleReconnectMicrosoft() {
    if (!companyId || userId == null || microsoftBusy) return
    setMicrosoftBusy(true)
    setError(null)
    try {
      const res = await fetchMicrosoftOAuthStartUrl(companyId, userId)
      const url = res?.authorization_url
      if (!url) throw new Error('No se obtuvo la URL de Microsoft.')
      window.location.assign(url)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setMicrosoftBusy(false)
    }
  }

  async function handleDisconnectMicrosoft() {
    if (!companyId || userId == null || microsoftBusy) return
    if (!window.confirm('¿Desconectar Microsoft 365 (Outlook y Calendar) de este usuario?')) return
    setMicrosoftBusy(true)
    setError(null)
    try {
      const data = await disconnectUserProvider(companyId, userId, 'microsoft_mail')
      setCards(Array.isArray(data) ? data : [])
      setMsVerify(null)
      setOauthBanner({ type: 'ok', text: 'Microsoft 365 quedó desconectado.' })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setMicrosoftBusy(false)
    }
  }

  async function handleDisconnectGoogle() {
    if (!companyId || userId == null || googleBusy) return
    if (!window.confirm('¿Desconectar Google (Gmail y Calendar) de este usuario?')) return
    setGoogleBusy(true)
    setError(null)
    try {
      const data = await disconnectUserProvider(companyId, userId, 'gmail')
      setCards(Array.isArray(data) ? data : [])
      setVerify(null)
      setOauthBanner({ type: 'ok', text: 'Google quedó desconectado.' })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setGoogleBusy(false)
    }
  }

  return (
    <>
      {oauthBanner?.type === 'ok' ? (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          {oauthBanner.text}
        </div>
      ) : null}
      {oauthBanner?.type === 'err' ? (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-950">
          {oauthBanner.text}
        </div>
      ) : null}

      <AlertBanner message={error} onDismiss={() => setError(null)} />

      {!companyId || userId == null ? (
        <p className="rounded-lg border border-dashed border-nx-border bg-nx-card p-4 text-sm text-nx-muted">
          Iniciá sesión y seleccioná una empresa para ver el estado de los canales.
        </p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <GoogleConnectPanel
            connected={googleConnected}
            needsReconnect={googleNeedsReconnect}
            account={googleAccount}
            busy={googleBusy}
            verifying={verifying}
            onConnect={handleReconnectGoogle}
            onDisconnect={handleDisconnectGoogle}
          />
          <MicrosoftConnectPanel
            connected={microsoftConnected}
            needsReconnect={microsoftNeedsReconnect}
            account={microsoftAccount}
            busy={microsoftBusy}
            verifying={verifying}
            oauthConfigured={microsoftOAuthConfigured}
            onConnect={handleReconnectMicrosoft}
            onDisconnect={handleDisconnectMicrosoft}
          />
          <div className="lg:col-span-2">
            <WhatsAppConnectPanel companyId={companyId} userId={userId} />
          </div>
          {loadingCards ? (
            <p className="text-xs text-nx-muted lg:col-span-2">Actualizando estados…</p>
          ) : null}
        </div>
      )}
    </>
  )
}
