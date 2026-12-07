import { test, expect } from '@playwright/test'

test.describe('Smoke API simulada (sin sesión)', () => {
  test('login visible con health 503', async ({ page }) => {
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
  })
})
