/**
 * Ejecuta e2e/linkedin-queue.spec.js sin @playwright/test CLI (cuelga en Windows/OneDrive).
 * Requiere preview en :5173 o arranca e2e-web-server.mjs.
 */
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { chromium } from 'playwright'
import { expect } from '@playwright/test'
import {
  installNexusMocks,
  MOCK_CAMPAIGN,
  MOCK_LINKEDIN_QUEUE,
  seedAuthenticatedSession,
} from '../e2e/fixtures/nexusMockApi.js'
import { cloneQueue } from '../e2e/helpers/linkedinQueueRoutes.js'

const BASE = process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:5173'
const E2E_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')

function liTaskCard(page, snippet) {
  return page.locator('article').filter({ hasText: snippet })
}

async function sleep(ms) {
  await new Promise((r) => setTimeout(r, ms))
}

async function ensurePreviewServer() {
  try {
    const res = await fetch(BASE, { signal: AbortSignal.timeout(8_000) })
    if (res.ok) return null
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
      const res = await fetch(BASE, { signal: AbortSignal.timeout(8_000) })
      if (res.ok) return child
    } catch {
      // keep waiting
    }
  }
  child.kill('SIGTERM')
  throw new Error('Timeout esperando preview E2E en :5173')
}

async function testColaCompleta(page, context) {
  const linkedinQueueState = {
    queue: cloneQueue({
      ...MOCK_LINKEDIN_QUEUE,
      tasks: [
        ...MOCK_LINKEDIN_QUEUE.tasks,
        {
          prospect_id: 101,
          prospect_name: 'Bruno Connect',
          company_name: 'Andes SaaS',
          action: 'connect',
          message: '',
          linkedin_url: 'https://www.linkedin.com/in/bruno-connect/',
          connection_status: 'none',
          assist_status: 'suggested',
          priority: 'media',
          is_reply: false,
        },
      ],
      total_pending: 2,
    }),
    markSentFailOnce: false,
  }

  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await seedAuthenticatedSession(page)
  await installNexusMocks(page, { linkedinQueueState })
  await page.goto(`${BASE}/campanas/${MOCK_CAMPAIGN.id}?focus=linkedin`)

  await expect(page.getByRole('button', { name: 'Contactar' }).first()).toBeVisible()
  await expect(page.getByRole('button', { name: /enviar mensaje/i }).first()).toBeVisible()
  await expect(page.getByText('Hola Ana, ¿coordinamos una llamada corta?')).toBeVisible()
  await expect(page.getByText('Primero enviá la solicitud de conexión con Contactar.')).toBeVisible()
  await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)

  const anaCard = liTaskCard(page, 'Hola Ana, ¿coordinamos una llamada corta?')
  await anaCard.locator('button').first().click()
  await expect(anaCard.locator('p.line-clamp-2')).toHaveCount(0)

  await page.getByRole('button', { name: 'Enviar mensaje' }).first().click()
  await expect.poll(async () => page.evaluate(() => navigator.clipboard.readText())).toContain('Hola Ana')

  await page.getByRole('button', { name: 'Marcar como enviado (sale de la cola)' }).first().click()
  await expect(liTaskCard(page, 'Hola Ana, ¿coordinamos una llamada corta?')).toHaveCount(0)
  await expect(liTaskCard(page, 'Bruno Connect')).toBeVisible()
}

async function testMarkSentError(page) {
  const linkedinQueueState = {
    queue: cloneQueue(MOCK_LINKEDIN_QUEUE),
    markSentFailOnce: true,
  }
  await seedAuthenticatedSession(page)
  await installNexusMocks(page, { linkedinQueueState })
  await page.goto(`${BASE}/campanas/${MOCK_CAMPAIGN.id}?focus=linkedin`)
  await page.getByRole('button', { name: 'Marcar como enviado (sale de la cola)' }).first().click()
  await expect(page.getByText(/ya fue confirmado/i)).toBeVisible()
  await expect(liTaskCard(page, 'Hola Ana, ¿coordinamos una llamada corta?')).toBeVisible()
}

const SCENARIOS = [
  { name: 'linkedin-queue.spec: cola completa', run: testColaCompleta, needsContext: true },
  { name: 'linkedin-queue.spec: error mark-sent', run: testMarkSentError, needsContext: false },
]

const previewProc = await ensurePreviewServer()
let passed = 0
let failed = 0
const failures = []

try {
  const browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || 'chrome',
    headless: true,
  })
  for (const scenario of SCENARIOS) {
    const context = await browser.newContext({ baseURL: BASE })
    const page = await context.newPage()
    try {
      if (scenario.needsContext) {
        await scenario.run(page, context)
      } else {
        await scenario.run(page)
      }
      passed += 1
      console.log(`ok  ${scenario.name}`)
    } catch (err) {
      failed += 1
      failures.push({ name: scenario.name, msg: err instanceof Error ? err.message : String(err) })
      console.error(`FAIL ${scenario.name}:`, err)
    } finally {
      await context.close()
    }
  }
  await browser.close()
} finally {
  previewProc?.kill('SIGTERM')
}

console.log(`\nlinkedin-queue.spec.js (programmatic): ${passed} passed, ${failed} failed`)
if (failures.length) {
  process.exit(1)
}
