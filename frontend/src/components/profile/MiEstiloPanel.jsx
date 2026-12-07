import { useEffect, useRef, useState } from 'react'
import { extractOutreachStyleExample } from '../../utils/api.js'

const MAX_EXAMPLES = 10

const EXAMPLE_FILE_ACCEPT =
  '.pdf,.docx,.txt,.md,.markdown,.csv,.html,.htm,.json,.jpg,.jpeg,.png,.webp,.gif,application/pdf,image/jpeg,image/png,image/webp'

const COUNTRY_OPTIONS = [
  '',
  'Argentina',
  'México',
  'Chile',
  'Colombia',
  'Perú',
  'Uruguay',
  'España',
  'Estados Unidos',
  'Otro',
]

/** @typedef {'linkedin' | 'email' | 'whatsapp'} StyleChannel */

/** @type {Record<StyleChannel, { label: string, hint: string, dot: string, section: string, title: string, empty: string, textarea: string, addBtn: string, focus: string }>} */
const CHANNEL_THEMES = {
  linkedin: {
    label: 'LinkedIn',
    hint: 'Primer contacto, follow-ups o respuestas — como los mandás vos.',
    dot: 'bg-[#0A66C2]',
    section: 'border-[#0A66C2]/25 bg-[#0A66C2]/[0.035] ring-[#0A66C2]/12',
    title: 'text-[#0A66C2]',
    empty: 'border-[#0A66C2]/30 bg-white/80 text-nx-muted',
    textarea: 'border-[#0A66C2]/20 focus:border-[#0A66C2]/45 focus:ring-[#0A66C2]/15',
    addBtn: 'border-[#0A66C2]/30 text-[#0A66C2] hover:bg-[#0A66C2]/5',
    focus: 'focus:border-[#0A66C2]/45 focus:ring-[#0A66C2]/15',
  },
  email: {
    label: 'Email',
    hint: 'Incluí asunto si lo usás. Pegá el cuerpo completo.',
    dot: 'bg-red-500',
    section: 'border-red-200/80 bg-red-50/40 ring-red-100/80',
    title: 'text-red-800',
    empty: 'border-red-200/70 bg-white/80 text-nx-muted',
    textarea: 'border-red-200/70 focus:border-red-400/50 focus:ring-red-200/60',
    addBtn: 'border-red-200/80 text-red-800 hover:bg-red-50',
    focus: 'focus:border-red-400/50 focus:ring-red-200/60',
  },
  whatsapp: {
    label: 'WhatsApp',
    hint: 'Mensajes cortos, tono directo.',
    dot: 'bg-[#25D366]',
    section: 'border-[#25D366]/30 bg-[#25D366]/[0.06] ring-[#25D366]/15',
    title: 'text-[#075E54]',
    empty: 'border-[#25D366]/35 bg-white/80 text-nx-muted',
    textarea: 'border-[#25D366]/25 focus:border-[#25D366]/45 focus:ring-[#25D366]/15',
    addBtn: 'border-[#25D366]/35 text-[#075E54] hover:bg-[#25D366]/5',
    focus: 'focus:border-[#25D366]/45 focus:ring-[#25D366]/15',
  },
}

function ExampleList({ channel, values, onChange, disabled }) {
  const theme = CHANNEL_THEMES[channel]
  const canAdd = values.length < MAX_EXAMPLES && !disabled
  const fileInputRef = useRef(null)
  const [uploadTargetIndex, setUploadTargetIndex] = useState(null)
  const [extractingIndex, setExtractingIndex] = useState(null)
  const [fileLabels, setFileLabels] = useState({})
  const [uploadError, setUploadError] = useState(null)

  function updateAt(index, text) {
    const next = [...values]
    next[index] = text
    onChange(next)
  }

  function removeAt(index) {
    onChange(values.filter((_, i) => i !== index))
    setFileLabels((prev) => {
      const next = { ...prev }
      delete next[index]
      return next
    })
  }

  function addExample() {
    if (!canAdd) return
    onChange([...values, ''])
  }

  function openFilePicker(index) {
    if (disabled || extractingIndex !== null) return
    setUploadTargetIndex(index)
    setUploadError(null)
    fileInputRef.current?.click()
  }

  async function handleFileSelected(ev) {
    const file = ev.target.files?.[0]
    ev.target.value = ''
    const index = uploadTargetIndex
    setUploadTargetIndex(null)
    if (!file || index === null || index < 0) return

    setExtractingIndex(index)
    setUploadError(null)
    try {
      const extracted = await extractOutreachStyleExample(file)
      updateAt(index, extracted.text || '')
      setFileLabels((prev) => ({
        ...prev,
        [index]: `${extracted.filename} · ${Number(extracted.chars || 0).toLocaleString('es-AR')} caracteres`,
      }))
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : String(e))
    } finally {
      setExtractingIndex(null)
    }
  }

  return (
    <section
      className={[
        'space-y-3 rounded-xl border p-4 ring-1',
        theme.section,
      ].join(' ')}
    >
      <input
        ref={fileInputRef}
        type="file"
        accept={EXAMPLE_FILE_ACCEPT}
        className="hidden"
        onChange={(e) => void handleFileSelected(e)}
      />

      <div className="flex items-start gap-2.5">
        <span
          className={['mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full', theme.dot].join(' ')}
          aria-hidden
        />
        <div className="min-w-0 flex-1">
          <h3 className={['text-sm font-semibold', theme.title].join(' ')}>{theme.label}</h3>
          <p className="mt-1 text-[11px] leading-relaxed text-nx-muted">{theme.hint}</p>
        </div>
      </div>

      {values.length === 0 ? (
        <p
          className={[
            'rounded-lg border border-dashed px-3 py-2.5 text-[12px]',
            theme.empty,
          ].join(' ')}
        >
          Sin ejemplos todavía. Pegá un mensaje real o subí una captura / documento.
        </p>
      ) : null}

      {uploadError ? (
        <p className="text-[11px] text-red-700">{uploadError}</p>
      ) : null}

      {values.map((value, index) => (
        <div key={`${channel}-${index}`} className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-nx-muted">Ejemplo {index + 1}</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={disabled || extractingIndex !== null}
                className={[
                  'rounded-md border px-2 py-0.5 text-[10px] font-semibold disabled:opacity-40',
                  theme.addBtn,
                ].join(' ')}
                onClick={() => openFilePicker(index)}
              >
                {extractingIndex === index ? 'Leyendo…' : 'Subir archivo'}
              </button>
              <button
                type="button"
                disabled={disabled}
                className="text-[11px] font-semibold text-red-700 hover:underline disabled:opacity-40"
                onClick={() => removeAt(index)}
              >
                Quitar
              </button>
            </div>
          </div>
          {fileLabels[index] ? (
            <p className="text-[10px] font-medium text-nx-brand">{fileLabels[index]}</p>
          ) : null}
          <textarea
            value={value}
            disabled={disabled || extractingIndex === index}
            rows={6}
            placeholder="Pegá acá el mensaje completo, o usá Subir archivo (PDF, DOCX, captura JPG/PNG…)"
            className={[
              'w-full rounded-lg border bg-white px-3 py-2 text-[12px] leading-relaxed text-nx-ink',
              'placeholder:text-nx-muted/60 focus:outline-none focus:ring-2 disabled:opacity-50',
              theme.textarea,
            ].join(' ')}
            onChange={(e) => updateAt(index, e.target.value)}
          />
        </div>
      ))}

      <button
        type="button"
        disabled={!canAdd}
        className={[
          'rounded-lg border border-dashed px-3 py-2 text-[12px] font-semibold disabled:opacity-40',
          theme.addBtn,
        ].join(' ')}
        onClick={addExample}
      >
        + Agregar ejemplo ({values.length}/{MAX_EXAMPLES})
      </button>
    </section>
  )
}

/**
 * @param {{
 *   style: import('../utils/api.js').UserOutreachStyle | null,
 *   busy: boolean,
 *   saved: boolean,
 *   error: string | null,
 *   onSave: (payload: import('../utils/api.js').UserOutreachStyleUpdate) => void | Promise<void>,
 * }} props
 */
export function MiEstiloPanel({ style, busy, saved, error, onSave }) {
  const [country, setCountry] = useState(style?.country || '')
  const [linkedin, setLinkedin] = useState(style?.examples_linkedin || [])
  const [email, setEmail] = useState(style?.examples_email || [])
  const [whatsapp, setWhatsapp] = useState(style?.examples_whatsapp || [])

  useEffect(() => {
    setCountry(style?.country || '')
    setLinkedin(style?.examples_linkedin || [])
    setEmail(style?.examples_email || [])
    setWhatsapp(style?.examples_whatsapp || [])
  }, [style])

  function handleSave() {
    void onSave({
      country: country || null,
      examples_linkedin: linkedin,
      examples_email: email,
      examples_whatsapp: whatsapp,
    })
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[#0A66C2]/20 bg-[#0A66C2]/5 px-4 py-3 text-[12px] leading-relaxed text-nx-ink">
        Nexus usa <strong>tus ejemplos</strong> para imitar tu tono, saludo, largo y cierre.
        En campañas grandes, <strong>cada prospecto recibe un mensaje un poco distinto</strong>{' '}
        (mismo estilo, distinta redacción). Solo aplica a <strong>tus campañas</strong>.
        <p className="mt-2">
          Con ejemplos cargados, <strong>9 de cada 10 mensajes</strong> de ese canal salen con tu estructura
          tal cual, y el restante con una variante muy parecida (una o dos frases cambiadas), para que no
          sean todos idénticos. Primer contacto y seguimientos van por separado. Podés pegar un mensaje real: Nexus cambia solo
          el nombre, la empresa y el rol del prospecto. Si nombra otro producto que no es el de la campaña,
          no se usa. También podés marcar los datos vos:{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[Nombre]</code>{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[Empresa]</code>{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[Rol]</code>{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[SDR]</code>{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[Tuempresa]</code>{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[Producto]</code>{' '}
          <code className="rounded bg-white/80 px-1 text-[11px]">[Valor]</code>.
        </p>
      </div>

      <div className="rounded-xl border border-nx-border bg-nx-card-muted/30 px-4 py-4">
        <label htmlFor="style-country" className="flex flex-col gap-2.5">
          <span className="block text-sm font-semibold text-nx-ink">País / región</span>
          <span className="text-[11px] font-normal leading-relaxed text-nx-muted">
            Si no es Argentina, Nexus habla como ahí: en España tuteo (tú / tienes) en vez de vos; en EE.UU., inglés.
          </span>
          <select
            id="style-country"
            value={country}
            disabled={busy}
            className="block w-full max-w-sm rounded-lg border border-nx-border bg-white px-3 py-2.5 text-[13px] text-nx-ink focus:border-[#0A66C2]/45 focus:outline-none focus:ring-2 focus:ring-[#0A66C2]/15 disabled:opacity-50"
            onChange={(e) => setCountry(e.target.value)}
          >
            <option value="">Seleccionar…</option>
            {COUNTRY_OPTIONS.filter(Boolean).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
      </div>

      <ExampleList channel="linkedin" values={linkedin} disabled={busy} onChange={setLinkedin} />
      <ExampleList channel="email" values={email} disabled={busy} onChange={setEmail} />
      <ExampleList channel="whatsapp" values={whatsapp} disabled={busy} onChange={setWhatsapp} />

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <button
          type="button"
          disabled={busy}
          className="rounded-lg bg-nx-ink px-4 py-2 text-sm font-semibold text-white hover:bg-zinc-800 disabled:opacity-40"
          onClick={handleSave}
        >
          {busy ? 'Guardando…' : 'Guardar mi estilo'}
        </button>
        {saved ? (
          <span className="text-[12px] font-medium text-emerald-700">Guardado</span>
        ) : null}
        {error ? <span className="text-[12px] text-red-700">{error}</span> : null}
      </div>
    </div>
  )
}
