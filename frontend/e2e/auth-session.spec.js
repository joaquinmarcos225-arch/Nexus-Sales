import { test, expect } from '@playwright/test'
import { installNexusMocks, seedAuthenticatedSession } from './fixtures/nexusMockApi.js'

test.describe('Sesión y errores de API', () => {
  test('login público sin token falso de éxito', async ({ page }) => {
    await page.route('**/health**', (route) =>
      route.fulfill({ status: 503, body: JSON.stringify({ ok: false }) }),
    )
    await page.goto('/login')
    await expect(page.getByRole('heading', { name: /iniciar sesión/i })).toBeVisible()
    await expect(page.getByText(/operación exitosa|todo listo/i)).toHaveCount(0)
  })

  test('token guardado + /auth/me 503 muestra reconectar, no dashboard', async ({ page }) => {
    await seedAuthenticatedSession(page)
    await installNexusMocks(page, { authStatus: 503 })
    await page.goto('/dashboard')
    await expect(page.getByText(/reconectando con nexus/i)).toBeVisible()
    await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
  })

  test('analytics 500 en outreach muestra error, no métricas inventadas', async ({ page }) => {
    await seedAuthenticatedSession(page)
    await installNexusMocks(page, { analyticsStatus: 500 })
    await page.goto('/dashboard/outreach')
    await expect(page.getByText(/error analítica simulado|no se pudo/i)).toBeVisible()
    await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
  })
})
