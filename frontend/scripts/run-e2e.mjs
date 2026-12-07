/**
 * Runner E2E sin @playwright/test CLI (evita cuelgues en Windows/OneDrive).
 * Si no hay preview en :5173, arranca `node scripts/e2e-web-server.mjs` (build --mode e2e).
 */
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { chromium } from 'playwright'
import { expect } from '@playwright/test'
import {
  installNexusMocks,
  MOCK_CAMPAIGN,
  seedAuthenticatedSession,
  TINY_PNG_BASE64,
} from '../e2e/fixtures/nexusMockApi.js'

const BASE = process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:5173'
const E2E_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')

async function sleep(ms) {
  await new Promise((r) => setTimeout(r, ms))
}

async function checkServerUp() {
  const res = await fetch(BASE, { signal: AbortSignal.timeout(8_000) }).catch(() => null)
  if (!res?.ok) {
    throw new Error(`Preview no responde en ${BASE}`)
  }
}

async function ensurePreviewServer() {
  try {
    await checkServerUp()
    return null
  } catch {
    // fallthrough
  }
  const child = spawn('node', ['scripts/e2e-web-server.mjs'], {
    cwd: E2E_ROOT,
    stdio: 'inherit',
    shell: true,
  })
  for (let i = 0; i < 90; i += 1) {
    await sleep(1000)
    try {
      await checkServerUp()
      return child
    } catch {
      // keep waiting
    }
  }
  child.kill('SIGTERM')
  throw new Error('Timeout esperando preview E2E en :5173')
}

/** @param {import('playwright').Page} page */
async function smokeLoginHealth503(page) {
  await page.route('**/health**', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ ok: false, detail: 'simulated outage' }),
    }),
  )
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: /iniciar sesión/i })).toBeVisible()
  await expect(page.getByText(/operación exitosa|todo listo/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function authPublicLogin(page) {
  await page.route('**/health**', (route) =>
    route.fulfill({ status: 503, body: JSON.stringify({ ok: false }) }),
  )
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: /iniciar sesión/i })).toBeVisible()
  await expect(page.getByText(/operación exitosa|todo listo/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function authMe503Reconnect(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page, { authStatus: 503 })
  await page.goto('/dashboard')
  await expect(page.getByText(/reconectando con nexus/i)).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function analytics500Outreach(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page, { analyticsStatus: 500 })
  await page.goto('/dashboard/outreach')
  await expect(page.getByText(/error analítica simulado|no se pudo/i)).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function pipelineIcpPanel(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page)
  await page.goto('/explorar/pipeline')
  await expect(page.getByText('Ana Pipeline')).toBeVisible({ timeout: 20_000 })
  await page.getByText('Ana Pipeline').click()
  await expect(page.getByText('Empresa e ICP')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByLabel('Coincidencia con el ICP')).toBeVisible()
  await expect(page.getByText(/Rol: cumple/i)).toBeVisible()
  await expect(page.getByText(/País: sin dato suficiente/i)).toBeVisible()
  await expect(page.getByText(/Industria: no cumple/i)).toBeVisible()
}

/** @param {import('playwright').Page} page */
async function linkedinQueueLiSafe(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page)
  await page.goto(`/campanas/${MOCK_CAMPAIGN.id}?focus=linkedin`)
  await expect(page.getByRole('button', { name: 'Contactar' }).first()).toBeVisible({
    timeout: 25_000,
  })
  await expect(page.getByRole('button', { name: /enviar mensaje/i }).first()).toBeVisible()
  await expect(page.getByText('Hola Ana, ¿coordinamos una llamada corta?')).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function googleIntegrationsDisconnected(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page)
  await page.goto('/configuracion/integraciones')
  await expect(page.getByText(/gmail|google/i).first()).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function whatsappQrMock(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page, {
    whatsappSessions: [
      {
        session_uuid: 'e2e-wa-1',
        status: 'qr_ready',
        label: 'Línea E2E',
        qr_png_base64: TINY_PNG_BASE64,
        simulate: true,
      },
    ],
  })
  await page.goto('/configuracion/integraciones')
  await expect(page.getByText(/Escaneá el QR/i)).toBeVisible()
  await expect(page.getByAltText('Código QR WhatsApp')).toBeVisible()
  await expect(page.getByText('Conectado', { exact: true })).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function whatsappList502(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page)
  await page.route('**/whatsapp/sessions**', (route) =>
    route.fulfill({
      status: 502,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'WhatsApp API caída (E2E)' }),
    }),
  )
  await page.goto('/configuracion/integraciones')
  await expect(page.getByText(/whatsapp api caída|nexus no responde/i)).toBeVisible()
}

/** @param {import('playwright').Page} page */
async function explorarSearchIcpAndSelect(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page)
  await page.goto('/explorar')
  await expect(page.getByRole('heading', { name: 'Explorar' })).toBeVisible()
  await page.getByLabel('Cargo').fill('CEO')
  await page.getByLabel('Región').fill('Argentina')
  await page.getByRole('button', { name: 'Software', exact: true }).click()
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await expect(page.getByText(/personas encontradas/i)).toBeVisible({ timeout: 20_000 })
  await expect(page.getByText('Mariana Explorar')).toBeVisible()
  await expect(page.getByText('Pedro Explorar')).toBeVisible()
  await expect(page.getByText(/Software Development · coincide/i)).toBeVisible()
  await expect(page.getByText(/Industria · información incompleta/i)).toBeVisible()
  await page.getByLabel('Seleccionar Mariana Explorar').check()
  await page.locator('select').selectOption(String(MOCK_CAMPAIGN.id))
  await page.getByRole('button', { name: 'Sumar a campaña' }).click()
  await expect(page.getByText(/Sumamos 1/i)).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
}

/** @param {import('playwright').Page} page */
async function explorarSearch500(page) {
  await seedAuthenticatedSession(page)
  await installNexusMocks(page)
  await page.route(/\/explorar\/search/, (route) =>
    route.fulfill({
      status: 500,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Búsqueda simulada no disponible (E2E)' }),
    }),
  )
  await page.goto('/explorar')
  await page.getByLabel('Cargo').fill('CEO')
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await expect(page.getByText(/búsqueda simulada no disponible|no se pudo buscar/i)).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
}

const SCENARIOS = [
  { name: 'smoke: login visible con health 503', run: smokeLoginHealth503 },
  { name: 'auth: login público sin éxito falso', run: authPublicLogin },
  { name: 'auth: /auth/me 503 → reconectar', run: authMe503Reconnect },
  { name: 'errors: analytics 500 en outreach', run: analytics500Outreach },
  { name: 'explorar: búsqueda ICP + selección + campaña', run: explorarSearchIcpAndSelect },
  { name: 'explorar: error 500 en búsqueda', run: explorarSearch500 },
  { name: 'pipeline: fila + checklist ICP', run: pipelineIcpPanel },
  { name: 'linkedin: cola LI-SAFE (Contactar / Enviar)', run: linkedinQueueLiSafe },
  { name: 'integraciones: Google desconectado', run: googleIntegrationsDisconnected },
  { name: 'whatsapp: QR simulado qr_ready', run: whatsappQrMock },
  { name: 'whatsapp: 502 al listar sesiones', run: whatsappList502 },
]

await ensurePreviewServer().then(async (previewProc) => {
  try {
    await runScenarios()
  } finally {
    previewProc?.kill('SIGTERM')
  }
})

async function runScenarios() {
  const browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || 'chrome',
    headless: true,
  })

  let passed = 0
  let failed = 0
  const failures = []

  for (const scenario of SCENARIOS) {
    const context = await browser.newContext({ baseURL: BASE })
    const page = await context.newPage()
    try {
      await scenario.run(page)
      passed += 1
      console.log(`ok  ${scenario.name}`)
    } catch (err) {
      failed += 1
      const msg = err instanceof Error ? err.message : String(err)
      failures.push({ name: scenario.name, msg })
      console.error(`FAIL ${scenario.name}: ${msg}`)
    } finally {
      await context.close()
    }
  }

  await browser.close()

  console.log(`\nE2E: ${passed} passed, ${failed} failed (${SCENARIOS.length} total)`)
  if (failures.length) {
    for (const f of failures) {
      console.error(`  - ${f.name}: ${f.msg}`)
    }
    process.exit(1)
  }
}
