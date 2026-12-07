export default function TermsPage() {
  return (
    <main className="min-h-dvh bg-slate-50 px-4 py-10 text-slate-800">
      <article className="mx-auto max-w-3xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-red-600">
          CostGuard · Nexus Sales
        </p>
        <h1 className="mt-2 text-3xl font-bold text-slate-950">Condiciones del servicio</h1>
        <p className="mt-2 text-sm text-slate-500">Última actualización: 4 de noviembre de 2026</p>

        <div className="mt-8 space-y-7 text-sm leading-relaxed">
          <section>
            <h2 className="text-lg font-semibold text-slate-950">Servicio</h2>
            <p className="mt-2">
              Nexus Sales es un software de outreach comercial operado por CostGuard. El uso del
              producto implica aceptar estas condiciones y la{' '}
              <a className="font-semibold text-red-700 underline" href="/privacidad">
                política de privacidad
              </a>
              .
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-slate-950">Cuenta y uso permitido</h2>
            <p className="mt-2">
              La cuenta es personal o de la empresa cliente. Debe usarse para prospección y
              seguimiento comercial legítimos. Está prohibido el spam, el abuso de APIs de
              terceros, suplantar identidades o vulnerar leyes de protección de datos o de
              comunicaciones comerciales.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-slate-950">Google (Gmail y Calendar)</h2>
            <p className="mt-2">
              Si conectás Google, autorizás a Nexus a enviar o crear borradores de correo,
              leer respuestas de prospectos contactados y gestionar reuniones en tu Calendar,
              solo para las funciones del producto. Podés revocar el acceso en cualquier momento
              desde Configuración → Integraciones o desde tu cuenta de Google.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-slate-950">Datos y confidencialidad</h2>
            <p className="mt-2">
              Los datos de prospectos, campañas y mensajes pertenecen a la empresa cliente.
              CostGuard los trata para prestar el servicio, según la política de privacidad.
              No vendemos esos datos.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-slate-950">Disponibilidad y cambios</h2>
            <p className="mt-2">
              El servicio se ofrece “tal cual”, con esfuerzo razonable de disponibilidad. Podemos
              actualizar funciones o estas condiciones; el aviso vigente queda publicado en esta
              página.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-slate-950">Contacto</h2>
            <p className="mt-2">
              Consultas:{' '}
              <a className="font-semibold text-red-700 underline" href="mailto:joaquin@costguard.com.ar">
                joaquin@costguard.com.ar
              </a>
              . Sitio:{' '}
              <a className="font-semibold text-red-700 underline" href="https://nexus.costguard.com.ar/inicio">
                https://nexus.costguard.com.ar/inicio
              </a>
              .
            </p>
          </section>
        </div>
      </article>
    </main>
  )
}
