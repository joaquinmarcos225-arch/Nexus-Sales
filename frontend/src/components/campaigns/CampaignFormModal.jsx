import { useEffect, useMemo, useRef, useState } from 'react'
import { Modal } from '../Modal.jsx'
import { AlertBanner } from '../AlertBanner.jsx'
import {
  createCampaign,
  updateCampaign,
  fetchCampaignPresets,
  createCampaignPreset,
  explorarPotentialCustomers,
} from '../../utils/api.js'
import { useAuth } from '../../context/AuthContext.jsx'
import {
  SUGGEST_AVAILABLE_HOURS,
  SUGGEST_AREA,
  SUGGEST_B2C_PROFILE,
  SUGGEST_B2C_SITUATION,
  SUGGEST_COMPANY_SIZE,
  SUGGEST_REGION,
  SUGGEST_INDUSTRY,
  SUGGEST_INTERESTS,
  SUGGEST_ROLE,
} from '../../data/campaignFormSuggestions.js'
import {
  ICP_MISSING_MESSAGE,
  icpHasMinimumSignal,
  icpLooksEmpty,
} from '../../utils/icp.js'
import { CHANNEL_ORDER, DEFAULT_ALLOWED_CHANNELS } from '../../utils/campaignChannels.js'
import { campaignSequenceChannels } from '../../utils/sequenceUi.js'
import { mapPotentialFiltersToIcp } from '../../utils/potentialCustomersIcp.js'
import { isCampaignAssignableUser } from '../../utils/campaignUsers.js'
import { ROLES, normalizeRole } from '../../data/navigation.js'
import { SequenceTemplatePicker } from './SequenceTemplatePicker.jsx'
import { TimezoneSelect } from './TimezoneSelect.jsx'
import { SuggestSelect } from './SuggestSelect.jsx'
import { resolveTimezoneQuery, buildTimezoneOptions, canonicalizeTimezoneId } from '../../utils/timezones.js'
import { formatContactCredits } from '../../utils/format.js'
import { notifyCreditsChanged, useMyCredits } from '../../hooks/useMyCredits.js'

const DEFAULT_TONE = 'Profesional'

const inputClass =
  'mt-1 w-full rounded-md border border-nx-border bg-white px-2.5 py-1.5 text-sm text-nx-ink shadow-none placeholder:text-nx-subtle focus:border-nx-brand/50 focus:outline-none focus:ring-1 focus:ring-nx-brand/20'

const inputClassError =
  'mt-1 w-full rounded-md border border-red-300 bg-white px-2.5 py-1.5 text-sm text-nx-ink shadow-none placeholder:text-nx-subtle focus:border-red-400 focus:outline-none focus:ring-1 focus:ring-red-400/20'

const sectionTitle =
  'text-xs font-bold uppercase tracking-[0.1em] text-nx-ink'

const sectionBox =
  'rounded-xl border-2 border-nx-brand/55 bg-nx-card-muted/90 p-4 shadow-sm space-y-3'

function currentUserId(user) {
  const raw = user?.user_id ?? user?.id
  const n = Number(raw)
  return Number.isFinite(n) && n > 0 ? n : null
}

function toApiIcp(value) {
  const v = String(value ?? '').trim()
  if (icpLooksEmpty(v)) {
    return null
  }
  return v
}

function channelsFromPlan(plan) {
  const derived = campaignSequenceChannels({ sequence_plan: plan })
  return derived.length ? derived : [...DEFAULT_ALLOWED_CHANNELS]
}

const defaultForm = () => ({
  name: '',
  productQuery: '',
  seller_id: '',
  outreach_mode: 'b2b',
  target_company_size: '',
  target_industry: '',
  target_country: '',
  target_company_hq: '',
  target_role: '',
  target_area: '',
  target_interests: '',
  prospect_count: '30',
  timezone: '',
  available_hours: '',
  sequence_plan: null,
  autopilot_status: 'off',
})

function formFromCampaign(c) {
  return {
    name: c.name ?? '',
    productQuery: c.product_name ?? '',
    seller_id: c.seller_id != null ? String(c.seller_id) : '',
    outreach_mode: c.outreach_mode === 'b2c' ? 'b2c' : 'b2b',
    target_company_size: c.target_company_size ?? '',
    target_industry: c.target_industry ?? '',
    target_country: c.target_country ?? '',
    target_company_hq: c.target_company_hq ?? '',
    target_role: c.target_role ?? '',
    target_area: c.target_area ?? '',
    target_interests: c.target_interests ?? '',
    prospect_count: String(c.prospect_count ?? 120),
    timezone: c.timezone ?? '',
    available_hours: c.available_hours ?? '',
    autopilot_status: c.autopilot_status ?? 'off',
    sequence_plan: c.sequence_plan ?? null,
  }
}

function formFromPresetConfig(config, { keepName = false } = {}) {
  const base = defaultForm()
  if (!config || typeof config !== 'object') return base
  return {
    ...base,
    name: keepName ? base.name : '',
    productQuery: config.product_name ?? '',
    outreach_mode: config.outreach_mode === 'b2c' ? 'b2c' : 'b2b',
    target_company_size: config.target_company_size ?? '',
    target_industry: config.target_industry ?? '',
    target_country: config.target_country ?? '',
    target_company_hq: config.target_company_hq ?? '',
    target_role: config.target_role ?? '',
    target_area: config.target_area ?? '',
    target_interests: config.target_interests ?? '',
    prospect_count: String(config.prospect_count ?? 30),
    timezone: config.timezone ?? '',
    available_hours: config.available_hours ?? '',
    sequence_plan: config.sequence_plan ?? null,
    autopilot_status: 'off',
  }
}

function icpFilled(form, isB2c) {
  if (isB2c) {
    return (
      !icpLooksEmpty(form.target_country) &&
      (!icpLooksEmpty(form.target_role) || !icpLooksEmpty(form.target_interests))
    )
  }
  return icpHasMinimumSignal({
    target_company_size: form.target_company_size,
    target_industry: form.target_industry,
    target_country: form.target_country,
    target_language: form.target_language,
    target_role: form.target_role,
    target_area: form.target_area,
  })
}

/**
 * La campaña se asigna al usuario logueado (SDR/Manager). Créditos de equipo se gestionan en /creditos.
 */
export function CampaignFormModal({
  open,
  onClose,
  companyId,
  products,
  onCreated,
  mode = 'create',
  campaignId = null,
  initialCampaign = null,
  initialPreset = null,
  onSaved,
  sellerCreditAvailable = null,
  prospectsImported = 0,
}) {
  const isEdit = mode === 'edit'
  const { user } = useAuth()
  const isSdrUser = normalizeRole(user?.role) === ROLES.sdr
  const { available: myCreditsAvailable } = useMyCredits()
  const [form, setForm] = useState(defaultForm())
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [presets, setPresets] = useState([])
  const [presetId, setPresetId] = useState('')
  const [savingPreset, setSavingPreset] = useState(false)
  const [presetMsg, setPresetMsg] = useState(null)
  const [potentialLoading, setPotentialLoading] = useState(false)
  const [potentialInfo, setPotentialInfo] = useState(null)
  const [manualIcpOpen, setManualIcpOpen] = useState(false)
  const errorRef = useRef(null)

  useEffect(() => {
    if (error && errorRef.current) {
      errorRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }, [error])

  const currentSellerId = useMemo(() => {
    if (isEdit && initialCampaign?.seller_id) {
      return Number(initialCampaign.seller_id)
    }
    if (user && isCampaignAssignableUser(user)) {
      return currentUserId(user)
    }
    return null
  }, [isEdit, initialCampaign?.seller_id, user])

  useEffect(() => {
    if (!open) {
      return
    }
    setError(null)
    setPresetMsg(null)
    setPresetId('')
    setPotentialInfo(null)
    setPotentialLoading(false)
    if (isEdit && initialCampaign) {
      setForm(formFromCampaign(initialCampaign))
      setManualIcpOpen(true)
    } else if (initialPreset?.config) {
      setForm(formFromPresetConfig(initialPreset.config))
      setPresetId(initialPreset.id != null ? String(initialPreset.id) : '')
      setManualIcpOpen(icpFilled(formFromPresetConfig(initialPreset.config), initialPreset.config?.outreach_mode === 'b2c'))
    } else {
      setForm(defaultForm())
      setManualIcpOpen(false)
    }
  }, [open, isEdit, initialCampaign, initialPreset])

  useEffect(() => {
    if (!open || !companyId || isEdit) return
    let cancelled = false
    ;(async () => {
      try {
        const rows = await fetchCampaignPresets(companyId)
        if (!cancelled) setPresets(Array.isArray(rows) ? rows : [])
      } catch {
        if (!cancelled) setPresets([])
      }
    })()
    return () => {
      cancelled = true
    }
  }, [open, companyId, isEdit])

  const productDatalistId = 'dl-campaign-products'
  const prospectParsed = Number(form.prospect_count)

  const creditCap = useMemo(() => {
    const base =
      sellerCreditAvailable != null ? Number(sellerCreditAvailable) : Number(myCreditsAvailable) || 0
    const reserved =
      isEdit && initialCampaign?.prospect_count
        ? Number(initialCampaign.prospect_count) || 0
        : 0
    return Math.max(0, base + reserved)
  }, [sellerCreditAvailable, myCreditsAvailable, isEdit, initialCampaign?.prospect_count])

  const prospectExceedsCredits = useMemo(() => {
    if (!Number.isFinite(prospectParsed) || prospectParsed < 1) return false
    return prospectParsed > creditCap
  }, [creditCap, prospectParsed])

  const minProspections = useMemo(() => {
    if (!isEdit) return 1
    return Math.max(1, Number(prospectsImported) || 0)
  }, [isEdit, prospectsImported])

  function resolveProductId() {
    const q = form.productQuery.trim().toLowerCase()
    if (!q) {
      return null
    }
    const exact = products.find((p) => p.name.trim().toLowerCase() === q)
    if (exact) {
      return exact.id
    }
    const partial = products.find((p) => p.name.toLowerCase().includes(q))
    return partial?.id ?? null
  }

  const selectedProduct = useMemo(() => {
    const q = form.productQuery.trim().toLowerCase()
    if (!q) return null
    const exact = products.find((p) => p.name.trim().toLowerCase() === q)
    if (exact) return exact
    return products.find((p) => p.name.toLowerCase().includes(q)) ?? null
  }, [form.productQuery, products])

  const productScope = selectedProduct?.market_scope || 'b2b'
  const productAllowsBoth = productScope === 'both'
  const effectiveOutreachMode = useMemo(() => {
    if (productScope === 'b2c') return 'b2c'
    if (productScope === 'b2b') return 'b2b'
    return form.outreach_mode === 'b2c' ? 'b2c' : 'b2b'
  }, [productScope, form.outreach_mode])

  const isB2cCampaign = effectiveOutreachMode === 'b2c'
  const hasIcp = icpFilled(form, isB2cCampaign)

  useEffect(() => {
    if (!open || !selectedProduct) return
    if (productScope === 'b2c' && form.outreach_mode !== 'b2c') {
      setForm((f) => ({ ...f, outreach_mode: 'b2c' }))
    } else if (productScope === 'b2b' && form.outreach_mode !== 'b2b') {
      setForm((f) => ({ ...f, outreach_mode: 'b2b' }))
    }
  }, [open, selectedProduct, productScope, form.outreach_mode])

  function applyPresetById(id) {
    setPresetId(id)
    if (!id) return
    const row = presets.find((p) => String(p.id) === String(id))
    if (!row?.config) return
    const next = formFromPresetConfig(row.config)
    setForm(next)
    setPotentialInfo(null)
    setManualIcpOpen(icpFilled(next, next.outreach_mode === 'b2c'))
    setPresetMsg(`Config cargada desde «${row.name}». Revisá el nombre y los créditos.`)
  }

  async function handlePotentialCustomers() {
    setError(null)
    if (!companyId) {
      setError('No hay empresa seleccionada.')
      return
    }
    if (products.length === 0) {
      setError('Primero cargá un producto o servicio en Productos.')
      return
    }
    const product = selectedProduct
    if (!product?.id) {
      setError('Elegí un producto/servicio de la lista antes de buscar posibles clientes.')
      return
    }
    setPotentialLoading(true)
    try {
      const filters = await explorarPotentialCustomers(companyId, product.id)
      const patch = mapPotentialFiltersToIcp(filters, { isB2c: isB2cCampaign })
      setForm((f) => ({ ...f, ...patch }))
      setPotentialInfo({
        name: filters?.product_name || product.name,
        summary: filters?.summary || '',
      })
      setManualIcpOpen(false)
      setPresetMsg(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No pudimos armar posibles clientes.')
    } finally {
      setPotentialLoading(false)
    }
  }

  function buildPresetConfigFromForm() {
    const productId = resolveProductId()
    const allowed = channelsFromPlan(form.sequence_plan)
    return {
      product_id: productId,
      product_name: form.productQuery.trim() || null,
      outreach_mode: effectiveOutreachMode,
      target_company_size: isB2cCampaign ? null : toApiIcp(form.target_company_size),
      target_industry: isB2cCampaign ? null : toApiIcp(form.target_industry),
      target_country: toApiIcp(form.target_country),
      target_company_hq: toApiIcp(form.target_company_hq),
      target_language: toApiIcp(form.target_language),
      target_role: toApiIcp(form.target_role),
      target_area: toApiIcp(form.target_area),
      target_interests: toApiIcp(form.target_interests),
      prospect_count: Number.isFinite(prospectParsed) && prospectParsed > 0 ? prospectParsed : 30,
      timezone: canonicalizeTimezoneId(form.timezone.trim()) || form.timezone.trim(),
      available_hours: form.available_hours.trim(),
      tone: DEFAULT_TONE,
      allowed_channels: allowed,
      sequence_plan: form.sequence_plan,
      calendar_link: '',
      post_sequence_followup_enabled: false,
      outreach_email_mode: 'auto_send',
      inbound_reply_mode: 'auto_send',
      inbound_reply_delay_minutes: 0,
    }
  }

  async function handleSavePreset() {
    if (!companyId) {
      setError('No hay empresa seleccionada.')
      return
    }
    const suggested = form.name.trim() || 'Preset de campaña'
    const name = window.prompt('Nombre del preset', `Preset · ${suggested}`)
    if (name == null) return
    const trimmed = name.trim()
    if (!trimmed) {
      setError('Indicá un nombre para el preset.')
      return
    }
    setSavingPreset(true)
    setError(null)
    try {
      const created = await createCampaignPreset(companyId, {
        name: trimmed,
        config: buildPresetConfigFromForm(),
        source_campaign_id: isEdit && campaignId ? campaignId : null,
      })
      setPresets((prev) => [created, ...prev.filter((p) => p.id !== created.id)])
      setPresetMsg(`Preset «${created.name}» guardado.`)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSavingPreset(false)
    }
  }

  async function handleSubmit(ev) {
    ev.preventDefault()
    if (!companyId) {
      setError('No hay empresa seleccionada.')
      return
    }
    if (isEdit && (!campaignId || campaignId < 1)) {
      setError('Campaña inválida para editar.')
      return
    }

    if (!form.name.trim()) {
      setError('Indicá un nombre para la campaña.')
      return
    }

    let timezone = canonicalizeTimezoneId(form.timezone.trim())
    if (!timezone) {
      timezone = resolveTimezoneQuery(
        document.getElementById('camp-tz')?.value,
        buildTimezoneOptions(),
      )
    }
    if (!timezone) {
      setError('Elegí una región de la lista (ej. LATAM, Brasil, Argentina).')
      return
    }

    if (!form.available_hours.trim()) {
      setError('Indicá los horarios disponibles.')
      return
    }

    if (!hasIcp) {
      setError(
        isB2cCampaign
          ? 'ICP B2C: usá «Posibles clientes» o completá ubicación del contacto y quién buscamos a mano.'
          : `Usá «Posibles clientes» o definí el ICP a mano. ${ICP_MISSING_MESSAGE}`,
      )
      setManualIcpOpen(true)
      return
    }

    if (!currentSellerId || !Number.isFinite(currentSellerId) || currentSellerId < 1) {
      setError(
        'No se pudo identificar tu usuario para crear la campaña. Cerrá sesión y volvé a entrar, o pedí créditos en Créditos.',
      )
      return
    }

    const productId = resolveProductId()
    if (!productId) {
      setError(
        'Seleccioná o escribí el nombre exacto de un producto activo de la lista sugerida.',
      )
      return
    }

    if (!Number.isFinite(prospectParsed) || prospectParsed < minProspections) {
      setError(
        minProspections > 1
          ? `Indicá al menos ${minProspections} prospecciones (contactos ya importados en esta campaña).`
          : 'Indicá una cantidad válida de prospecciones (mínimo 1).',
      )
      return
    }

    if (prospectExceedsCredits) {
      setError(
        `Solo tenés ${formatContactCredits(creditCap)} disponibles. No podés planificar ${prospectParsed} prospecciones.`,
      )
      return
    }

    if (!form.sequence_plan) {
      setError('Elegí una secuencia de contacto.')
      return
    }

    const sequencePlan = {
      ...form.sequence_plan,
      follow_up: {
        enabled: false,
        channel: form.sequence_plan.follow_up?.channel || 'auto',
      },
    }
    const allowedChannels = channelsFromPlan(sequencePlan)

    const common = {
      name: form.name.trim(),
      outreach_mode: effectiveOutreachMode,
      target_company_size: isB2cCampaign ? null : toApiIcp(form.target_company_size),
      target_industry: isB2cCampaign ? null : toApiIcp(form.target_industry),
      target_country: toApiIcp(form.target_country),
      target_company_hq: toApiIcp(form.target_company_hq),
      target_language: toApiIcp(form.target_language),
      target_role: toApiIcp(form.target_role),
      target_area: toApiIcp(form.target_area),
      target_interests: toApiIcp(form.target_interests),
      prospect_count: prospectParsed,
      timezone,
      available_hours: form.available_hours.trim(),
      allowed_channels: allowedChannels,
      post_sequence_followup_enabled: false,
      followup_delay_days: null,
      max_auto_followups: null,
      outreach_email_mode: 'auto_send',
      inbound_reply_mode: 'auto_send',
      sequence_plan: sequencePlan,
    }

    setSaving(true)
    setError(null)
    try {
      if (isEdit) {
        await updateCampaign(campaignId, {
          ...common,
          seller_id: currentSellerId,
          product_id: productId,
          autopilot_status: form.autopilot_status,
        })
        onSaved?.()
      } else {
        await createCampaign(companyId, {
          ...common,
          tone: DEFAULT_TONE,
          calendar_link: '',
          seller_id: currentSellerId,
          product_id: productId,
        })
        onCreated?.()
      }
      notifyCreditsChanged()
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSaving(false)
    }
  }

  if (!open) {
    return null
  }

  const btnPrimary = 'nx-btn nx-btn-primary px-4 py-2.5 text-sm'
  const btnGhost =
    'rounded-lg border border-nx-border bg-white px-4 py-2.5 text-sm font-medium text-nx-ink hover:bg-nx-card-muted'

  const icpSummaryBits = [
    form.target_role && `Roles: ${form.target_role}`,
    !isB2cCampaign && form.target_industry && `Industria: ${form.target_industry}`,
    !isB2cCampaign && form.target_company_size && `Tamaño: ${form.target_company_size}`,
    form.target_country && `Contacto: ${form.target_country}`,
    form.target_company_hq && `Sede/HQ: ${form.target_company_hq}`,
    form.target_area && `${isB2cCampaign ? 'Situación' : 'Área'}: ${form.target_area}`,
    isB2cCampaign && form.target_interests && `Keywords: ${form.target_interests}`,
  ].filter(Boolean)

  return (
    <Modal
      title={isEdit ? 'Editar campaña' : 'Nueva campaña'}
      onClose={onClose}
      footer={
        <div className="flex w-full flex-col gap-3">
          {error ? (
            <AlertBanner message={error} onDismiss={() => setError(null)} />
          ) : null}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" className={btnGhost} onClick={onClose}>
              Cancelar
            </button>
            <button
              type="button"
              className={btnGhost}
              disabled={saving || savingPreset || !companyId}
              onClick={() => void handleSavePreset()}
            >
              {savingPreset ? 'Guardando…' : 'Guardar preset'}
            </button>
            <button
              type="button"
              disabled={
                saving ||
                savingPreset ||
                !companyId ||
                prospectExceedsCredits ||
                (isEdit && (!campaignId || !initialCampaign))
              }
              className={btnPrimary}
              onClick={(e) => handleSubmit(e)}
            >
              {saving ? 'Guardando…' : isEdit ? 'Guardar cambios' : 'Guardar campaña'}
            </button>
          </div>
        </div>
      }
    >
      <form id="campaign-form" noValidate onSubmit={handleSubmit} className="flex min-h-0 flex-col">
        <div className="space-y-6 pr-1">
          <div ref={errorRef}>
            <AlertBanner message={error} onDismiss={() => setError(null)} />
          </div>
          {presetMsg ? (
            <p className="rounded-lg border border-nx-brand/25 bg-nx-brand/5 px-3 py-2 text-[11px] text-nx-ink">
              {presetMsg}
            </p>
          ) : null}

          {!isEdit ? (
            <section className={sectionBox}>
              <h3 className={sectionTitle}>Usar preset</h3>
              <p className="text-[11px] leading-relaxed text-nx-subtle">
                Reutilizá una config ganadora (ICP + secuencia). No copia prospectos.
              </p>
              <div>
                <label htmlFor="camp-preset" className="text-xs font-medium text-nx-ink">
                  Preset guardado
                </label>
                <select
                  id="camp-preset"
                  className={inputClass}
                  value={presetId}
                  onChange={(e) => applyPresetById(e.target.value)}
                >
                  <option value="">Empezar en blanco</option>
                  {presets.map((p) => (
                    <option key={p.id} value={String(p.id)}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
            </section>
          ) : null}

          <section className={sectionBox}>
            <h3 className={sectionTitle}>Datos de campaña</h3>
            {isSdrUser && !isEdit ? (
              <p className="rounded-lg border border-nx-brand/25 bg-nx-brand/5 px-3 py-2 text-[11px] leading-relaxed text-nx-ink">
                Elegí producto → <strong>Posibles clientes</strong> → secuencia. Los canales los
                define la secuencia.
              </p>
            ) : null}
            <div>
              <label htmlFor="camp-name" className="text-xs font-medium text-nx-ink">
                Nombre de campaña
              </label>
              <input
                id="camp-name"
                required
                className={inputClass}
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                placeholder="Ej. Outbound LATAM Q2"
              />
            </div>
            <div>
              <label htmlFor="camp-product" className="text-xs font-medium text-nx-ink">
                Producto/servicio a vender
              </label>
              <input
                id="camp-product"
                required
                className={inputClass}
                value={form.productQuery}
                onChange={(e) => {
                  setPotentialInfo(null)
                  setForm((f) => ({ ...f, productQuery: e.target.value }))
                }}
                list={productDatalistId}
                placeholder="Escribí o elegí de sugerencias"
                autoComplete="off"
              />
              <datalist id={productDatalistId}>
                {products.map((p) => (
                  <option key={p.id} value={p.name} />
                ))}
              </datalist>
            </div>
            {selectedProduct ? (
              <div>
                <p className="text-xs font-medium text-nx-ink">Tipo de campaña</p>
                {productAllowsBoth ? (
                  <>
                    <p className="mt-0.5 text-[11px] text-nx-subtle">
                      Este producto admite B2B y B2C. Elegí el modo de esta campaña.
                    </p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {[
                        { value: 'b2b', label: 'B2B', hint: 'Empresas → contactos' },
                        { value: 'b2c', label: 'B2C', hint: 'Personas directas' },
                      ].map((opt) => {
                        const active = effectiveOutreachMode === opt.value
                        return (
                          <button
                            key={opt.value}
                            type="button"
                            className={[
                              'rounded-lg border px-3 py-2 text-left transition',
                              active
                                ? 'border-nx-brand bg-nx-brand/10 text-nx-ink ring-1 ring-nx-brand/30'
                                : 'border-nx-border bg-white text-nx-muted hover:bg-nx-card-muted',
                            ].join(' ')}
                            onClick={() => setForm((f) => ({ ...f, outreach_mode: opt.value }))}
                          >
                            <span className="block text-sm font-semibold">{opt.label}</span>
                            <span className="block text-[10px] opacity-80">{opt.hint}</span>
                          </button>
                        )
                      })}
                    </div>
                  </>
                ) : (
                  <p className="mt-1 text-[11px] text-nx-subtle">
                    Modo fijo del producto:{' '}
                    <strong className="text-nx-ink">
                      {effectiveOutreachMode === 'b2c' ? 'B2C' : 'B2B'}
                    </strong>
                    .
                  </p>
                )}
              </div>
            ) : null}
            <div>
              <label htmlFor="camp-prospects" className="text-xs font-medium text-nx-ink">
                Prospecciones (créditos)
              </label>
              <input
                id="camp-prospects"
                required
                inputMode="numeric"
                min={minProspections}
                max={creditCap > 0 ? creditCap : undefined}
                aria-invalid={prospectExceedsCredits}
                aria-describedby={prospectExceedsCredits ? 'camp-prospects-error' : undefined}
                className={prospectExceedsCredits ? inputClassError : inputClass}
                value={form.prospect_count}
                onChange={(e) => setForm((f) => ({ ...f, prospect_count: e.target.value }))}
              />
              {prospectExceedsCredits ? (
                <p id="camp-prospects-error" className="mt-1 text-xs font-medium text-red-600">
                  Superás tu saldo: tenés {formatContactCredits(creditCap)} disponibles.
                </p>
              ) : (
                <p className="mt-1 text-[11px] text-nx-subtle">
                  1 crédito = 1 persona en secuencia completa. Máximo según tu saldo:{' '}
                  {formatContactCredits(creditCap)}.
                  {isEdit && minProspections > 1
                    ? ` Mínimo ${minProspections} (ya importados).`
                    : ''}
                </p>
              )}
            </div>
          </section>

          <section className="rounded-xl border-2 border-violet-300 bg-gradient-to-r from-violet-50 via-white to-sky-50 p-4 shadow-sm space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h3 className="text-sm font-semibold text-nx-ink">Posibles clientes</h3>
                <p className="mt-0.5 text-xs text-nx-muted">
                  Primera opción: Nexus arma el ICP según tu producto (quién te compraría).
                </p>
              </div>
              <button
                type="button"
                disabled={potentialLoading || !selectedProduct}
                onClick={() => void handlePotentialCustomers()}
                className="nx-btn nx-btn-primary h-9 shrink-0 px-4 text-sm disabled:opacity-50"
              >
                {potentialLoading ? 'Buscando…' : 'Buscar posibles clientes'}
              </button>
            </div>
            {!selectedProduct ? (
              <p className="text-[11px] text-amber-800">
                Elegí un producto arriba para habilitar el botón.
              </p>
            ) : null}
            {potentialInfo ? (
              <div className="rounded-lg bg-violet-50/80 px-3 py-2.5 text-sm text-violet-950 ring-1 ring-violet-200">
                <p className="font-semibold">ICP sugerido para «{potentialInfo.name}»</p>
                {potentialInfo.summary ? (
                  <p className="mt-0.5 text-violet-900/80">{potentialInfo.summary}</p>
                ) : null}
                {icpSummaryBits.length ? (
                  <ul className="mt-2 space-y-0.5 text-xs text-violet-900/75">
                    {icpSummaryBits.map((line) => (
                      <li key={line}>· {line}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : hasIcp && !manualIcpOpen ? (
              <div className="rounded-lg bg-white/70 px-3 py-2 text-xs text-nx-ink ring-1 ring-nx-border">
                <p className="font-medium">ICP listo</p>
                <ul className="mt-1 space-y-0.5 text-nx-muted">
                  {icpSummaryBits.map((line) => (
                    <li key={line}>· {line}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            <button
              type="button"
              className="text-xs font-semibold text-nx-ink/80 hover:text-nx-ink"
              onClick={() => setManualIcpOpen((v) => !v)}
            >
              {manualIcpOpen ? 'Ocultar ICP manual ▴' : 'Definir ICP a mano ▾'}
            </button>
            {manualIcpOpen ? (
              <div className="space-y-3 border-t border-violet-200/80 pt-3">
                <p className="text-[11px] text-nx-subtle">
                  Opción secundaria. Completá al menos un criterio de búsqueda. Rol, industria y
                  ubicación del contacto sí filtran; sede/HQ filtra la empresa; el área no. En rol
                  e industria podés poner varios valores separados por coma. El tamaño solo se usa
                  si Nexus trae headcount.
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <SuggestSelect
                    id="icp-role"
                    label={isB2cCampaign ? 'Quién buscamos' : 'Rol objetivo'}
                    value={form.target_role}
                    onChange={(v) => setForm((f) => ({ ...f, target_role: v }))}
                    suggestions={isB2cCampaign ? SUGGEST_B2C_PROFILE : SUGGEST_ROLE}
                    placeholder="Ej. CEO, CTO, Gerente Comercial…"
                    multi
                  />
                  <SuggestSelect
                    id="icp-area"
                    label={
                      isB2cCampaign
                        ? 'Situación / momento (no filtra la búsqueda)'
                        : 'Área objetivo (no filtra la búsqueda)'
                    }
                    value={form.target_area}
                    onChange={(v) => setForm((f) => ({ ...f, target_area: v }))}
                    suggestions={isB2cCampaign ? SUGGEST_B2C_SITUATION : SUGGEST_AREA}
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {isB2cCampaign ? (
                    <>
                      <SuggestSelect
                        id="icp-interests"
                        label="Señales / keywords (LinkedIn)"
                        value={form.target_interests}
                        onChange={(v) => setForm((f) => ({ ...f, target_interests: v }))}
                        suggestions={SUGGEST_INTERESTS}
                        multi
                      />
                      <SuggestSelect
                        id="icp-region"
                        label="Ubicación del contacto"
                        value={form.target_country}
                        onChange={(v) => setForm((f) => ({ ...f, target_country: v }))}
                        suggestions={SUGGEST_REGION}
                        hint="País o ciudad donde está la persona (no la sede de la empresa)."
                      />
                      <SuggestSelect
                        id="icp-company-hq"
                        label="Sede / HQ de la empresa"
                        value={form.target_company_hq}
                        onChange={(v) => setForm((f) => ({ ...f, target_company_hq: v }))}
                        suggestions={SUGGEST_REGION}
                        hint="Filtra por la sede de la empresa, no por dónde vive el contacto."
                      />
                    </>
                  ) : (
                    <>
                      <SuggestSelect
                        id="icp-size"
                        label="Tamaño de empresa (si Nexus trae headcount)"
                        value={form.target_company_size}
                        onChange={(v) => setForm((f) => ({ ...f, target_company_size: v }))}
                        suggestions={SUGGEST_COMPANY_SIZE}
                      />
                      <SuggestSelect
                        id="icp-industry"
                        label="Industria / sector"
                        value={form.target_industry}
                        onChange={(v) => setForm((f) => ({ ...f, target_industry: v }))}
                        suggestions={SUGGEST_INDUSTRY}
                        placeholder="Ej. Software / SaaS, Fintech…"
                        multi
                      />
                      <SuggestSelect
                        id="icp-region"
                        label="Ubicación del contacto"
                        value={form.target_country}
                        onChange={(v) => setForm((f) => ({ ...f, target_country: v }))}
                        suggestions={SUGGEST_REGION}
                        hint="País o ciudad donde está la persona (no la sede de la empresa)."
                      />
                      <SuggestSelect
                        id="icp-company-hq"
                        label="Sede / HQ de la empresa"
                        value={form.target_company_hq}
                        onChange={(v) => setForm((f) => ({ ...f, target_company_hq: v }))}
                        suggestions={SUGGEST_REGION}
                        hint="Filtra por la sede de la empresa, no por dónde vive el contacto."
                      />
                    </>
                  )}
                </div>
              </div>
            ) : null}
          </section>

          <section className={sectionBox}>
            <h3 className={sectionTitle}>Configuración de contacto</h3>
            <p className="text-[11px] text-nx-subtle">
              Los canales los define la secuencia (no hay selector aparte).
            </p>
            <TimezoneSelect
              id="camp-tz"
              value={form.timezone}
              onChange={(v) => setForm((f) => ({ ...f, timezone: canonicalizeTimezoneId(v) }))}
              required
            />
            <SuggestSelect
              id="camp-hours"
              label="Horarios disponibles"
              value={form.available_hours}
              onChange={(v) => setForm((f) => ({ ...f, available_hours: v }))}
              suggestions={SUGGEST_AVAILABLE_HOURS}
              required
            />
            <SequenceTemplatePicker
              companyId={companyId}
              value={form.sequence_plan}
              onChange={(plan) => setForm((f) => ({ ...f, sequence_plan: plan }))}
              allowedChannels={CHANNEL_ORDER}
            />
          </section>

          {isEdit ? (
            <section className={sectionBox}>
              <h3 className={sectionTitle}>Autopilot</h3>
              <div>
                <label htmlFor="camp-autopilot" className="text-xs font-medium text-nx-ink">
                  Modo autopilot (simulado)
                </label>
                <select
                  id="camp-autopilot"
                  className={inputClass}
                  value={form.autopilot_status}
                  onChange={(e) => setForm((f) => ({ ...f, autopilot_status: e.target.value }))}
                >
                  <option value="off">Manual — autopilot apagado</option>
                  <option value="running">Automático activo</option>
                  <option value="paused">Automático en pausa</option>
                  <option value="completed">Ciclo autopilot completado</option>
                </select>
              </div>
            </section>
          ) : null}
        </div>
      </form>
    </Modal>
  )
}
