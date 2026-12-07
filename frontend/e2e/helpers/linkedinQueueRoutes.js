/** Rutas LI dinámicas para E2E (cola + mark-sent / assist). */

/**
 * @param {import('@playwright/test').Route} route
 * @param {{ queue: object, markSentFailOnce?: boolean }} state
 */
export async function fulfillLinkedInAssistedRequest(route, state) {
  const url = route.request().url()
  const method = route.request().method()
  if (method !== 'POST') {
    return route.continue()
  }
  if (url.includes('/mark-sent')) {
    if (state.markSentFailOnce) {
      state.markSentFailOnce = false
      return route.fulfill({
        status: 409,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'El envío LinkedIn ya fue confirmado.' }),
      })
    }
    const m = url.match(/\/prospects\/(\d+)\//)
    const pid = Number(m?.[1] || 0)
    state.queue.tasks = (state.queue.tasks || []).filter((t) => Number(t.prospect_id) !== pid)
    state.queue.total_pending = state.queue.tasks.length
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ message: 'Envío confirmado en LinkedIn.' }),
    })
  }
  if (url.includes('/assist')) {
    const m = url.match(/\/prospects\/(\d+)\//)
    const pid = Number(m?.[1] || 0)
    const task = (state.queue.tasks || []).find((t) => Number(t.prospect_id) === pid)
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        message: task?.message || 'Mensaje E2E',
        session_id: 'e2e-li-session',
      }),
    })
  }
  if (url.includes('/abandon')) {
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ ok: true }),
    })
  }
  return route.continue()
}

/**
 * @param {import('@playwright/test').Page} page
 * @param {{ queue: object, markSentFailOnce?: boolean }} state
 */
export async function installLinkedInQueueRoutes(page, state) {
  await page.route(/\/campaigns\/\d+\/linkedin-assisted\/queue(\?|$)/, (route) => {
    if (route.request().method() !== 'GET') {
      return route.continue()
    }
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(state.queue),
    })
  })

  await page.route(/\/prospects\/\d+\/linkedin-assisted\//, (route) =>
    fulfillLinkedInAssistedRequest(route, state),
  )
}

export function cloneQueue(base) {
  return JSON.parse(JSON.stringify(base))
}
