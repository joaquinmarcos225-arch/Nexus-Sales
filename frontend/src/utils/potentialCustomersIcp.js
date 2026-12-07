/** Mapea la respuesta de Explorar «Posibles clientes» → campos ICP de campaña. */

const HEADCOUNT_TO_ICP = {
  '1-10': '1–10 empleados',
  '11-20': '11–50',
  '21-50': '11–50',
  '51-100': '51–200',
  '101-200': '51–200',
  '201-500': '201–1000',
  '501-1000': '201–1000',
  '1001-2000': '1000+',
  '2001-5000': '1000+',
  '5001-10000': '1000+',
  '10000+': '1000+',
}

const DEFAULT_REGION = 'LATAM (sin Brasil)'
const DEFAULT_LANGUAGE = 'Español'

function joinUnique(values, limit = 8) {
  const out = []
  const seen = new Set()
  for (const raw of Array.isArray(values) ? values : []) {
    const t = String(raw || '')
      .trim()
      .replace(/\s+/g, ' ')
    if (!t) continue
    const key = t.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    out.push(t)
    if (out.length >= limit) break
  }
  return out.join(', ')
}

function mapHeadcounts(headcounts) {
  const mapped = []
  const seen = new Set()
  for (const h of Array.isArray(headcounts) ? headcounts : []) {
    const label = HEADCOUNT_TO_ICP[String(h || '').trim()] || String(h || '').trim()
    if (!label) continue
    const key = label.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    mapped.push(label)
  }
  return mapped.join(', ')
}

/**
 * @param {Record<string, unknown>} filters — respuesta de explorarPotentialCustomers
 * @param {{ isB2c?: boolean }} [opts]
 * @returns {Record<string, string>}
 */
export function mapPotentialFiltersToIcp(filters, { isB2c = false } = {}) {
  const titles = joinUnique(filters?.titles)
  const industries = joinUnique(filters?.industries)
  const departments = joinUnique(filters?.departments)
  const companySize = mapHeadcounts(filters?.headcounts)
  const region = String(filters?.location || '').trim() || DEFAULT_REGION

  if (isB2c) {
    return {
      target_role: titles,
      target_area: departments,
      target_interests: titles,
      target_industry: '',
      target_company_size: '',
      target_country: region,
      target_language: DEFAULT_LANGUAGE,
    }
  }

  return {
    target_role: titles,
    target_area: departments,
    target_industry: industries,
    target_company_size: companySize,
    target_interests: '',
    target_country: region,
    target_language: DEFAULT_LANGUAGE,
  }
}
