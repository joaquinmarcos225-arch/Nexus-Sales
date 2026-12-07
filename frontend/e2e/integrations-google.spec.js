import { test, expect } from '@playwright/test'
import { installNexusMocks, seedAuthenticatedSession } from './fixtures/nexusMockApi.js'

test.describe('Integraciones — Google (mock)', () => {
  test('muestra estado desconectado sin banner de éxito', async ({ page }) => {
    await seedAuthenticatedSession(page)
    await installNexusMocks(page)
    await page.goto('/configuracion/integraciones')
    await expect(page.getByText(/gmail|google/i).first()).toBeVisible()
    await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
  })
})
