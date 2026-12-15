const MS = {
  blue: '#0078D4',
  ink: '#201F1E',
  muted: '#605E5C',
  border: '#EDEBE9',
}

function OutlookMark({ className = 'h-8 w-8' }) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden>
      <rect width="24" height="24" rx="4" fill="#0078D4" />
      <path
        fill="#fff"
        d="M5.5 7.5h8.2c1.5 0 2.7 1.2 2.7 2.7v3.6c0 1.5-1.2 2.7-2.7 2.7H5.5V7.5zm2 2v5h6.2c.4 0 .7-.3.7-.7v-3.6c0-.4-.3-.7-.7-.7H7.5z"
      />
      <path fill="#28A8EA" d="M18 8.5 21 7v10l-3-1.5V8.5z" />
    </svg>
  )
}

export function MicrosoftConnectPanel({
  connected,
  needsReconnect,
  account,
  busy,
  verifying,
  oauthConfigured,
  onConnect,
  onDisconnect,
}) {
  const pill = connected
    ? { borderColor: '#A7F3D0', backgroundColor: '#ECFDF5', color: '#065F46', label: 'Conectado' }
    : needsReconnect
      ? { borderColor: '#FDE68A', backgroundColor: '#FFFBEB', color: '#92400E', label: 'Reconectar' }
      : { borderColor: '#FDE68A', backgroundColor: '#FFFBEB', color: '#92400E', label: 'No conectado' }

  return (
    <section
      className="rounded-xl border p-5 shadow-sm"
      style={{
        borderColor: MS.border,
        background: 'linear-gradient(165deg, #FFFFFF 0%, #F8FAFC 55%, #EFF6FC 100%)',
      }}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <div
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white shadow-sm"
            style={{ border: `1px solid ${MS.border}` }}
          >
            <OutlookMark />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: MS.blue }}>
              Microsoft 365
            </p>
            <h2 className="mt-1 text-base font-semibold" style={{ color: MS.ink }}>
              Outlook y Calendar
            </h2>
          </div>
        </div>
        <span
          className="rounded-full border px-2.5 py-1 text-[11px] font-semibold"
          style={{
            borderColor: pill.borderColor,
            backgroundColor: pill.backgroundColor,
            color: pill.color,
          }}
        >
          {verifying ? 'Verificando…' : pill.label}
        </span>
      </div>

      {account ? (
        <p className="mt-3 text-sm font-medium" style={{ color: MS.ink }}>
          {account}
        </p>
      ) : (
        <p className="mt-3 text-sm" style={{ color: MS.muted }}>
          Para clientes con buzón Microsoft (ej. F1). Un consentimiento cubre correo y agenda.
        </p>
      )}

      {!oauthConfigured ? (
        <p className="mt-2 text-xs text-amber-800">
          El servidor aún no tiene MICROSOFT_CLIENT_ID / SECRET configurados.
        </p>
      ) : null}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {connected && !needsReconnect ? (
          <button
            type="button"
            disabled={busy || verifying}
            onClick={() => void onDisconnect()}
            className="rounded-lg border bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
            style={{ borderColor: MS.border, color: MS.ink }}
          >
            {busy ? 'Desconectando…' : 'Desconectar'}
          </button>
        ) : (
          <button
            type="button"
            disabled={busy || verifying || !oauthConfigured}
            onClick={() => void onConnect()}
            className="rounded-lg px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            style={{ backgroundColor: MS.blue }}
          >
            {busy ? 'Abriendo Microsoft…' : needsReconnect ? 'Reconectar Microsoft 365' : 'Conectar Microsoft 365'}
          </button>
        )}
      </div>
    </section>
  )
}