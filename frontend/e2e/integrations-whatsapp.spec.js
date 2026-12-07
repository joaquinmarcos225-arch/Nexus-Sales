import { test, expect } from '@playwright/test'
import { installNexusMocks, seedAuthenticatedSession, TINY_PNG_BASE64 } from './fixtures/nexusMockApi.js'

test.describe('Integraciones — WhatsApp simulado', () => {
  test('modo dev muestra banner y no botón simular si motor real', async ({ page }) => {
    await seedAuthenticatedSession(page)
    await installNexusMocks(page, {
      whatsappEngineStatus: {
        engine: 'go_meow',
        go_configured: true,
        go_reachable: true,
        go_simulate: false,
        can_pair_real_qr: true,
        dev_simulate_tools: false,
        user_message: 'Motor whatsmeow listo',
      },
      whatsappSessions: [
        {
          session_uuid: 'e2e-wa-real',
          status: 'qr_ready',
          qr_png_base64: TINY_PNG_BASE64,
        },
      ],
    })
    await page.goto('/configuracion/integraciones')
    await expect(page.getByText(/Modo real \(whatsmeow\)/i)).toBeVisible()
    await expect(page.getByText(/Simular escaneo/i)).toHaveCount(0)
  })

  test('muestra QR mock y estado qr_ready sin éxito falso', async ({ page }) => {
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
  })

  test('fallo al listar sesiones muestra error visible', async ({ page }) => {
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
  })
})
