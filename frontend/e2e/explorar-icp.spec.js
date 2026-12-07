import { test, expect } from '@playwright/test'
import { installNexusMocks, MOCK_CAMPAIGN, seedAuthenticatedSession } from './fixtures/nexusMockApi.js'

test.describe('Explorar — búsqueda e ICP (mock)', () => {
  test('criterios, resultados, estados ICP y sumar a campaña', async ({ page }) => {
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
    await expect(page.getByText(/Software Development · coincide/i)).toBeVisible()
    await expect(page.getByText(/Industria · información incompleta/i)).toBeVisible()

    await page.getByLabel('Seleccionar Mariana Explorar').check()
    await page.locator('select').filter({ hasText: 'Elegí campaña' }).selectOption(String(MOCK_CAMPAIGN.id))
    await page.getByRole('button', { name: 'Sumar a campaña' }).click()
    await expect(page.getByText(/Sumamos 1/i)).toBeVisible()
    await expect(page.getByText(/operación exitosa/i)).toHaveCount(0)
  })
})
