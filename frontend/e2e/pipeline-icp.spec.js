import { test, expect } from '@playwright/test'
import { installNexusMocks, seedAuthenticatedSession } from './fixtures/nexusMockApi.js'

test.describe('Pipeline e ICP', () => {
  test.beforeEach(async ({ page }) => {
    await seedAuthenticatedSession(page)
    await installNexusMocks(page)
  })

  test('pipeline lista prospecto y panel ICP al abrir fila', async ({ page }) => {
    await page.goto('/explorar/pipeline')
    await expect(page.getByText('Ana Pipeline')).toBeVisible({ timeout: 20_000 })
    await page.getByText('Ana Pipeline').click()
    await expect(page.getByLabel('Coincidencia con el ICP')).toBeVisible()
    await expect(page.getByText(/Rol: cumple/i)).toBeVisible()
    await expect(page.getByText(/País: sin dato suficiente/i)).toBeVisible()
    await expect(page.getByText(/Industria: no cumple/i)).toBeVisible()
  })
})
