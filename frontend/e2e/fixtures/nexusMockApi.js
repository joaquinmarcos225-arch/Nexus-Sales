/** Respuestas ficticias para E2E (sin backend real). */

import { fulfillLinkedInAssistedRequest } from '../helpers/linkedinQueueRoutes.js'

export const MOCK_TOKEN = 'e2e-mock-jwt'

export const MOCK_USER = {
  user_id: 1,
  id: 1,
  email: 'sdr.e2e@test.local',
  name: 'SDR E2E',
  first_name: 'SDR',
  last_name: 'E2E',
  role: 'manager',
  company_id: 10,
}

export const MOCK_COMPANY = {
  id: 10,
  name: 'CostGuard E2E',
  plan: 'starter',
  employee_count: 5,
}

export const MOCK_CAMPAIGN = {
  id: 42,
  name: 'Outbound E2E',
  company_id: 10,
  seller_id: 1,
  seller_name: 'SDR E2E',
  product_name: 'Nexus Sales',
  product_id: 1,
  status: 'running',
  prospect_count: 2,
  automation_paused: false,
  outreach_email_mode: 'draft_only',
  allowed_channels: ['email', 'linkedin', 'whatsapp'],
  target_role: 'CEO',
  target_country: 'Argentina',
  calendar_link: '',
  timezone: 'America/Argentina/Buenos_Aires',
}

export const MOCK_PROSPECT_PIPELINE = {
  id: 100,
  name: 'Ana Pipeline',
  company_name: 'Globant',
  email: 'ana@globant.com',
  linkedin_url: 'https://www.linkedin.com/in/ana-pipeline/',
  status: 'contacted',
  commercial_state: 'warm',
  commercial_state_label: 'Tibio',
  compatibility_score: 82,
  icp_fit_score: 78,
  icp_fit_score_displayable: true,
  icp_score_aligned: true,
  icp_checklist: [
    { key: 'role', label: 'Rol', state: 'match', target: 'CEO', actual: 'CEO', reason: '' },
    { key: 'geo', label: 'País', state: 'unknown', target: 'Argentina', actual: '—', reason: 'sin dato' },
    { key: 'industry', label: 'Industria', state: 'mismatch', target: 'SaaS', actual: 'IT', reason: '' },
  ],
}

export const MOCK_LINKEDIN_QUEUE = {
  tasks: [
    {
      prospect_id: 100,
      prospect_name: 'Ana Pipeline',
      company_name: 'Globant',
      action: 'message',
      message: 'Hola Ana, ¿coordinamos una llamada corta?',
      linkedin_url: 'https://www.linkedin.com/in/ana-pipeline/',
      connection_status: 'none',
      assist_status: 'suggested',
      priority: 'media',
      is_reply: false,
    },
  ],
  total_pending: 1,
  pending_verify: 0,
  invites_remaining: 10,
  dms_remaining: 20,
  invites_limit: 10,
  dms_limit: 20,
  days: [],
}

export const TINY_PNG_BASE64 =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAD0lEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=='

export const MOCK_EXPLORAR_USAGE = {
  credits_available: 42,
  pages_per_credit: 10,
  pages_unbilled: 0,
  credits_used: 0,
  credits_limit: 100,
}

export const MOCK_EXPLORAR_CATALOG = {
  industries: [{ value: 'Software Development', label: 'Software' }],
  seniorities: [{ value: 'C-Suite', label: 'C-Level' }],
  departments: [],
  headcounts: [{ value: '51-100', label: '51–100' }],
}

export const MOCK_EXPLORAR_RESULTS = [
  {
    person_id: 'e2e-person-1',
    source_person_id: 'e2e-person-1',
    source_provider: 'prospeo',
    name: 'Mariana Explorar',
    role: 'CEO',
    company_name: 'SaaS Andina',
    country: 'Argentina',
    city: 'Buenos Aires',
    geo_status: 'confirmed',
    industry: 'Software Development',
    industry_status: 'exact',
    industry_status_label: 'coincide',
    company_size: '51-100',
    size_status: 'equivalent',
    size_status_label: 'equivalente',
    has_email: true,
    email_verified: true,
    has_mobile: true,
    mobile_verified: true,
    linkedin_url: 'https://www.linkedin.com/in/mariana-explorar/',
  },
  {
    person_id: 'e2e-person-2',
    source_person_id: 'e2e-person-2',
    source_provider: 'prospeo',
    name: 'Pedro Explorar',
    role: 'Director de Ventas',
    company_name: 'Retail Sur',
    country: 'Chile',
    industry: '',
    industry_status: 'incomplete',
    industry_status_label: 'información incompleta',
    industry_reason: 'sin dato en proveedor (E2E)',
    company_size: '201-500',
    size_status: 'exact',
    size_status_label: 'coincide',
    has_email: true,
    email_verified: false,
    has_mobile: false,
  },
]

export async function seedAuthenticatedSession(page) {
  await page.addInitScript(({ token, companyId }) => {
    localStorage.setItem('nexus_auth_token', token)
    localStorage.setItem('nexus_sales_company_id', String(companyId))
    try {
      localStorage.removeItem(`nx-explorar-search:${companyId}`)
    } catch {
      // ignore
    }
  }, { token: MOCK_TOKEN, companyId: MOCK_COMPANY.id })
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

/**
 * Mock mínimo para navegar la app autenticada.
 * @param {import('@playwright/test').Page} page
 * @param {{ authStatus?: number, analyticsStatus?: number, outreachStartStatus?: number }} opts
 */
export async function installNexusMocks(page, opts = {}) {
  const {
    authStatus = 200,
    analyticsStatus = 200,
    outreachStartStatus = 200,
    campaigns = [MOCK_CAMPAIGN],
    prospects = [MOCK_PROSPECT_PIPELINE],
    linkedinQueue = MOCK_LINKEDIN_QUEUE,
    linkedinQueueState = null,
    whatsappSessions = [],
    whatsappEngineStatus = {
      engine: 'go_simulate',
      go_configured: true,
      go_reachable: true,
      go_simulate: true,
      can_pair_real_qr: false,
      dev_simulate_tools: true,
      user_message: 'Modo desarrollo E2E',
    },
    user = MOCK_USER,
  } = opts

  await page.route('**/auth/me**', (route) => {
    if (authStatus !== 200) {
      return json(route, authStatus, { detail: 'Servicio no disponible (E2E)' })
    }
    return json(route, 200, { ...user, access_token: MOCK_TOKEN })
  })

  await page.route('**/analytics**', (route) => {
    if (route.request().method() !== 'GET') {
      return route.continue()
    }
    if (analyticsStatus !== 200) {
      return json(route, analyticsStatus, { detail: 'Error analítica simulado' })
    }
    return json(route, 200, {
      campaigns: [],
      totals: { messages_sent: 0, prospects_contacted: 0, prospects_responded: 0, meetings: 0 },
      outreach_messages_by_channel: [],
      scatter_response_vs_messages: [],
      intelligence: null,
    })
  })

  await page.route('**/companies**', (route) => {
    const url = route.request().url()
    const method = route.request().method()
    if (method === 'GET' && url.match(/\/companies\/\d+\/campaigns(\?|$)/)) {
      return json(route, 200, campaigns)
    }
    if (method === 'GET' && url.match(/\/companies\/\d+\/outreach-tasks/)) {
      return json(route, 200, [])
    }
    if (method === 'GET' && url.match(/\/companies\/\d+\/meetings/)) {
      return json(route, 200, [])
    }
    if (method === 'GET' && (url.match(/\/companies(\?|$)/) || url.endsWith('/companies'))) {
      return json(route, 200, [MOCK_COMPANY])
    }
    if (method === 'GET' && !url.includes('/users/') && !url.includes('/campaigns')) {
      return json(route, 200, [MOCK_COMPANY])
    }
    return route.continue()
  })

  const campaignPath = /\/campaigns(\/|\?|$)/
  await page.route(campaignPath, (route) => {
    const url = route.request().url()
    const method = route.request().method()
    if (url.includes('/linkedin-assisted/queue')) {
      const body = linkedinQueueState?.queue ?? linkedinQueue
      return json(route, 200, body)
    }
    if (url.match(/\/campaigns\/\d+\/meetings/)) {
      return json(route, 200, [])
    }
    if (url.match(/\/campaigns\/\d+\/mail-queue/)) {
      return json(route, 200, { items: [], total: 0 })
    }
    if (url.includes('/whatsapp-assisted/queue')) {
      return json(route, 200, { tasks: [], total_pending: 0 })
    }
    if (url.match(/\/campaigns\/\d+\/calls\/queue/)) {
      return json(route, 200, { tasks: [], total_pending: 0 })
    }
    if (url.match(/\/campaigns\/\d+\/outreach\/start/) && method === 'POST') {
      if (outreachStartStatus !== 200) {
        return json(route, outreachStartStatus, { detail: 'No se pudo iniciar (simulado)' })
      }
      return json(route, 200, { ok: true, started: 1 })
    }
    if (url.match(/\/campaigns\/\d+\/outreach/)) {
      return json(route, 200, {
        running: true,
        sequence_started: true,
        blocked: null,
        automation_paused: false,
      })
    }
    if (url.match(/\/campaigns\/\d+\/prospects/)) {
      return json(route, 200, prospects)
    }
    if (url.match(/\/campaigns\/\d+$/) && method === 'GET') {
      return json(route, 200, MOCK_CAMPAIGN)
    }
    if (method === 'GET' && url.includes('/campaigns')) {
      if (url.match(/\/companies\/\d+\/campaigns/)) {
        return json(route, 200, campaigns)
      }
      return json(route, 200, campaigns)
    }
    return route.continue()
  })

  await page.route('**/products**', (route) => json(route, 200, []))

  await page.route('**/whatsapp/**', (route) => {
    const url = route.request().url()
    const method = route.request().method()
    if (url.includes('/engine-status') && method === 'GET') {
      return json(route, 200, whatsappEngineStatus)
    }
    if (url.includes('/usage') && method === 'GET') {
      return json(route, 200, { packet_units: 0 })
    }
    if (url.includes('/sessions')) {
      if (method === 'GET') {
        return json(route, 200, whatsappSessions)
      }
      if (method === 'POST') {
        return json(route, 200, {
          session_uuid: 'e2e-wa-session',
          status: 'qr_ready',
          label: 'E2E línea',
          qr_png_base64: TINY_PNG_BASE64,
        })
      }
    }
    return route.continue()
  })

  await page.route('**/users/**', (route) => {
    const url = route.request().url()
    if (url.includes('/integrations/google/verify')) {
      return json(route, 200, {
        gmail: { connected: false, effective_status: 'disconnected' },
        calendar: { connected: false, effective_status: 'disconnected' },
      })
    }
    if (url.includes('/integrations/whatsapp/verify')) {
      return json(route, 200, { connected: false, effective_status: 'disconnected' })
    }
    if (url.includes('/connections')) {
      return json(route, 200, [])
    }
    return route.continue()
  })

  await page.route('**/notifications**', (route) => json(route, 200, []))

  await page.route('**/health**', (route) =>
    json(route, 200, { ok: true, status: 'mock' }),
  )

  await page.route('**/prospects/**', (route) => {
    const url = route.request().url()
    if (route.request().method() === 'POST' && url.includes('/linkedin-assisted/') && linkedinQueueState) {
      return fulfillLinkedInAssistedRequest(route, linkedinQueueState)
    }
    if (route.request().url().includes('conversation-workspace')) {
      return json(route, 200, {
        messages: [],
        meetings: [],
        turns: [],
        conversation_summary: '',
      })
    }
    return route.continue()
  })

  await page.route(/\/explorar\//, (route) => {
    const url = route.request().url()
    const method = route.request().method()
    if (url.includes('filter-catalog') && method === 'GET') {
      return json(route, 200, MOCK_EXPLORAR_CATALOG)
    }
    if (url.includes('/usage') && method === 'GET') {
      return json(route, 200, MOCK_EXPLORAR_USAGE)
    }
    if (url.includes('/search') && method === 'POST') {
      return json(route, 200, {
        results: MOCK_EXPLORAR_RESULTS,
        total_count: MOCK_EXPLORAR_RESULTS.length,
        total_pages: 1,
        page: 1,
        charged_credit: false,
        more_pending: false,
        from_cache: false,
        total_is_estimate: false,
        usage: MOCK_EXPLORAR_USAGE,
      })
    }
    if (url.includes('/add-to-campaign') && method === 'POST') {
      return json(route, 200, {
        added: 1,
        campaign_id: MOCK_CAMPAIGN.id,
        campaign_name: MOCK_CAMPAIGN.name,
        results: [{ ok: true, person_id: 'e2e-person-1', prospect_id: 501, name: 'Mariana Explorar' }],
        usage: MOCK_EXPLORAR_USAGE,
      })
    }
    if (url.includes('/favorites')) {
      return json(route, 200, [])
    }
    if (url.includes('potential-customers') && method === 'POST') {
      return json(route, 200, {
        titles: ['CEO'],
        location: 'Argentina',
        industries: ['Software Development'],
        product_name: 'Nexus Sales',
      })
    }
    return route.continue()
  })
}
