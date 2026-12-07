import { test, expect } from '@playwright/test'
import {
  installNexusMocks,
  MOCK_CAMPAIGN,
  MOCK_LINKEDIN_QUEUE,
  seedAuthenticatedSession,
} from './fixtures/nexusMockApi.js'
import { cloneQueue } from './helpers/linkedinQueueRoutes.js'

function liTaskCard(page, snippet) {
  return page.locator('article').filter({ hasText: snippet })
}

test.describe('Cola LinkedIn LI-SAFE', () => {
  test('muestra tareas, invitación vs mensaje, expandir, copiar y confirmar envío', async ({
    page,
    context,
  }) => {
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

    await page.goto(`/campanas/${MOCK_CAMPAIGN.id}?focus=linkedin`)

    await expect(page.getByRole('button', { name: 'Contactar' }).first()).toBeVisible()
    await expect(page.getByRole('button', { name: /enviar mensaje/i }).first()).toBeVisible()
    await expect(page.getByText('Hola Ana, ¿coordinamos una llamada corta?')).toBeVisible()
    await expect(
      page.getByText('Primero enviá la solicitud de conexión con Contactar.'),
    ).toBeVisible()
    await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)

    const anaCard = liTaskCard(page, 'Hola Ana, ¿coordinamos una llamada corta?')
    await anaCard.locator('button').first().click()
    await expect(anaCard.locator('p.line-clamp-2')).toHaveCount(0)

    await page.getByRole('button', { name: 'Enviar mensaje' }).first().click()
    await expect
      .poll(async () => page.evaluate(() => navigator.clipboard.readText()))
      .toContain('Hola Ana')

    await page.getByRole('button', { name: 'Marcar como enviado (sale de la cola)' }).first().click()
    await expect(liTaskCard(page, 'Hola Ana, ¿coordinamos una llamada corta?')).toHaveCount(0)
    await expect(liTaskCard(page, 'Bruno Connect')).toBeVisible()
  })

  test('muestra error si mark-sent falla y mantiene la tarea tras recargar cola', async ({ page }) => {
    const linkedinQueueState = {
      queue: cloneQueue(MOCK_LINKEDIN_QUEUE),
      markSentFailOnce: true,
    }

    await seedAuthenticatedSession(page)
    await installNexusMocks(page, { linkedinQueueState })

    await page.goto(`/campanas/${MOCK_CAMPAIGN.id}?focus=linkedin`)
    await page.getByRole('button', { name: 'Marcar como enviado (sale de la cola)' }).first().click()
    await expect(page.getByText(/ya fue confirmado/i)).toBeVisible()
    await expect(liTaskCard(page, 'Hola Ana, ¿coordinamos una llamada corta?')).toBeVisible()
  })
})
