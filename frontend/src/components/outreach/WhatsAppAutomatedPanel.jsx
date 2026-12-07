/**
 * Panel WhatsApp sin cola manual: envío automático vía Meow (Integraciones).
 */
export function WhatsAppAutomatedPanel({ meowConnected = null }) {
  const connected = meowConnected === true
  const unknown = meowConnected === null

  return (
    <div className="rounded-xl border border-[#25D366]/25 bg-gradient-to-b from-[#25D366]/5 to-white px-4 py-5 text-[13px] leading-relaxed text-nx-ink">
      <p className="font-semibold text-[#128C7E]">WhatsApp automático</p>
      <p className="mt-2 text-nx-muted">
        La cola manual (copiar en Web / marcar enviado) está desactivada. Nexus envía y responde por tu
        número conectado en Integraciones (Meow), con allowlist y límites anti-ráfaga.
      </p>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-[12px] text-nx-muted">
        <li>Toques de secuencia → salen solos si Meow está conectado.</li>
        <li>Inbound → borrador + envío según campaña y flags (no bandeja SDR).</li>
        <li>Historial en Pipeline / Actividad, no en «Cola WhatsApp».</li>
      </ul>
      {!unknown && (
        <p
          className={`mt-4 rounded-lg px-3 py-2 text-[12px] font-medium ${
            connected
              ? 'bg-[#25D366]/10 text-[#128C7E]'
              : 'bg-amber-50 text-amber-900 ring-1 ring-amber-200/80'
          }`}
        >
          {connected
            ? 'Meow conectado — listo para enviar automático.'
            : 'Conectá WhatsApp en Integraciones para habilitar envíos.'}
        </p>
      )}
    </div>
  )
}
