/** Prospecciones y precios por plan comercial (alineado a backend credit_plans). */
export const CONTACT_PLAN_CREDITS = {
  starter: 600,
  growth: 1_000,
  scaler: 2_000,
  elite: 3_000,
  custom: 0,
}

export const CONTACT_PLAN_PRICE_USD = {
  starter: 300,
  growth: 500,
  scaler: 700,
  elite: 900,
  custom: 0,
}

/** Lista Custom (<600): USD por secuencia mail+WA+LI. */
export const CUSTOM_PRICE_PER_CREDIT_USD = 0.5

export function planContactCredits(planKey, apiValue) {
  const fromApi = Number(apiValue)
  if (Number.isFinite(fromApi) && fromApi > 0) {
    return fromApi
  }
  const key = String(planKey || 'starter').trim().toLowerCase()
  return CONTACT_PLAN_CREDITS[key] ?? CONTACT_PLAN_CREDITS.starter
}
