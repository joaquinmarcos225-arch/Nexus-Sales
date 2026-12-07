/**
 * Panel Mail sin cola manual: envío automático vía Gmail conectado.
 */
export function MailAutomatedPanel({ gmailConnected = null }) {
  const connected = gmailConnected === true
  const unknown = gmailConnected === null

  return (
    <div className="rounded-xl border border-orange-200/60 bg-gradient-to-b from-orange-50/70 to-white px-4 py-5 text-[13px] leading-relaxed text-nx-ink">
      <p className="font-semibold text-orange-900">Mail automático</p>
      <p className="mt-2 text-nx-muted">
        No hay cola manual de mails. Nexus escribe y responde desde tu Gmail conectado en
        Integraciones, con el plan de la secuencia y los límites diarios.
      </p>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-[12px] text-nx-muted">
        <li>Toques de secuencia → salen solos si Gmail está conectado.</li>
        <li>Respuestas → Nexus sigue el hilo (Calendar incluido si pide reunión).</li>
        <li>Historial en Base / Actividad, no en una cola de envío.</li>
      </ul>
      {!unknown && (
        <p
          className={`mt-4 rounded-lg px-3 py-2 text-[12px] font-medium ${
            connected
              ? 'bg-orange-50 text-orange-900 ring-1 ring-orange-200/80'
              : 'bg-amber-50 text-amber-900 ring-1 ring-amber-200/80'
          }`}
        >
          {connected
            ? 'Gmail conectado — listo para enviar automático.'
            : 'Conectá Gmail en Integraciones para habilitar envíos.'}
        </p>
      )}
    </div>
  )
}
