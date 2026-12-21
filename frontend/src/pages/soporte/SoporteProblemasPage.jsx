import { Link } from 'react-router-dom'

const PROBLEMS = [
  {
    id: 'gmail-invalid-grant',
    title: 'Google: «Acceso bloqueado» o invalid_grant',
    symptoms: [
      'Al conectar Gmail/Calendar aparece 403, access_denied o «app en prueba».',
      'Integraciones muestra error o mail deja de enviar/recibir.',
    ],
    steps: [
      'En Google Cloud → Pantalla de consentimiento OAuth → Usuarios de prueba: agregar el mail exacto del SDR (ej. braga.costguard@gmail.com).',
      'En Nexus: Configuración → Integraciones → desconectar Google si hace falta → Conectar de nuevo y aceptar todos los permisos.',
      'Si la app ya está en producción verificada, no hace falta test user; si sigue en Prueba, cada mail nuevo va a la lista.',
    ],
    link: { to: '/configuracion/integraciones', label: 'Ir a Integraciones' },
  },
  {
    id: 'sequence-not-starting',
    title: 'La secuencia no inicia',
    symptoms: [
      'Importaste prospectos pero no salen mails / WhatsApp / LinkedIn.',
      'El prospecto queda en «compatible» sin primer toque.',
    ],
    steps: [
      'Campaña en estado activo y automatización no pausada (detalle de campaña).',
      'Créditos Nexus > 0 para el equipo que importó (Créditos).',
      'Mail o WhatsApp conectado en el SDR dueño del prospecto (Integraciones).',
      'Operational stop global apagado; si hubo kickoff fallido, revisar alertas en Consola.',
      'LinkedIn día 1 es asistido: entra en cola «por enviar», no es envío automático.',
    ],
    link: { to: '/campanas', label: 'Ver campañas' },
  },
  {
    id: 'wa-no-reply',
    title: 'WhatsApp no contesta (inbound)',
    symptoms: [
      'El prospecto escribió por WA pero Nexus no genera respuesta o no envía.',
      'Secuencia WA sí, pero inbound queda colgado.',
    ],
    steps: [
      'Sesión Meow conectada y QR vigente (WhatsApp en Integraciones / motor en servidor).',
      'El prospecto tiene secuencia iniciada o conversación registrada; sin secuencia, inbound auto puede no disparar.',
      'Revisar que no esté en reunión agendada / pausa manual / grupo encajonado.',
      'Si el mensaje llegó fuera de horario o cupo inbound, puede quedar defer — reintentar desde outreach.',
    ],
    link: { to: '/configuracion/integraciones', label: 'Integraciones' },
  },
  {
    id: 'search-empty',
    title: 'Explorar / Search no trae resultados',
    symptoms: [
      'La búsqueda devuelve 0 leads o error de cupo.',
      'Antes funcionaba y ahora no.',
    ],
    steps: [
      'Banner rojo en Explorar: Prospeo sin créditos → avisar a Ops para recarga (mismo día del alta, ver playbook).',
      'Créditos Nexus agotados: importar consume crédito — recargar en Créditos o Cobros Ops.',
      'Aflojá filtros (país, tamaño, rol); probá ICP más amplio.',
      'Si es cuenta nueva, esperá tools cargados el día 1 antes del primer Search serio.',
    ],
    link: { to: '/explorar', label: 'Ir a Explorar' },
  },
]

export default function SoporteProblemasPage() {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto pb-6">
      <p className="text-sm text-nx-muted">
        Los cuatro casos que más llegan a Support. Si no alcanza, escribinos por{' '}
        <Link to="/soporte" className="font-medium text-nx-brand hover:underline">
          chat de Soporte
        </Link>
        .
      </p>
      <ul className="mt-4 space-y-4">
        {PROBLEMS.map((item) => (
          <li key={item.id} className="rounded-xl border border-nx-border bg-nx-card p-4 shadow-nx-sm">
            <h2 className="text-base font-semibold text-nx-ink">{item.title}</h2>
            <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-nx-muted">Síntomas</p>
            <ul className="mt-1 list-inside list-disc text-sm text-nx-muted">
              {item.symptoms.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
            <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-nx-muted">Qué hacer</p>
            <ol className="mt-1 list-decimal space-y-1 pl-4 text-sm text-nx-ink">
              {item.steps.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ol>
            {item.link ? (
              <p className="mt-3">
                <Link to={item.link.to} className="text-sm font-medium text-nx-brand hover:underline">
                  {item.link.label} →
                </Link>
              </p>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  )
}