import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'

const fixture = (name: string) =>
  JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), 'utf8')) as unknown

export const TRIP = fixture('trip.json') as {
  id: string
  recommended_route_id: string
  routes: { id: string; label: string; checkpoints: unknown[] }[]
}
const HEATMAP = fixture('heatmap.json')
const PLACES: Record<string, unknown> = {
  denver: fixture('geocode-denver.json'),
  'salt lake': fixture('geocode-salt-lake.json'),
}

/** A blank basemap: no network tiles, but glyphs for the route/truck labels. */
const BLANK_STYLE = {
  version: 8,
  glyphs: 'https://basemap.test/fonts/{fontstack}/{range}.pbf',
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eef1f4' } }],
}

export interface MockOptions {
  /** Status for POST /api/trips/ (default 201 with the recorded trip). */
  planStatus?: number
}

/** Serve the recorded API and a blank basemap; record what the app sends. */
export async function mockBackend(page: Page, options: MockOptions = {}) {
  const sent: { tripBodies: unknown[] } = { tripBodies: [] }

  await page.route('https://tiles.openfreemap.org/**', (route) =>
    route.fulfill({ json: BLANK_STYLE }),
  )
  await page.route('https://basemap.test/**', (route) => route.fulfill({ body: '' }))

  await page.route('**/api/geocode/**', (route) => {
    const q = new URL(route.request().url()).searchParams.get('q')?.toLowerCase() ?? ''
    const key = Object.keys(PLACES).find((k) => q.startsWith(k.slice(0, 3)))
    return route.fulfill({ json: key ? PLACES[key] : { results: [] } })
  })
  await page.route('**/api/trips/', async (route) => {
    sent.tripBodies.push(route.request().postDataJSON())
    const status = options.planStatus ?? 201
    if (status === 201) return route.fulfill({ status, json: TRIP })
    return route.fulfill({
      status,
      contentType: 'application/problem+json',
      json: {
        type: 'provider-unavailable',
        title: 'A data provider is temporarily unavailable',
        status,
        detail: 'TomTom timed out. Please try again shortly.',
      },
    })
  })
  await page.route(`**/api/trips/${TRIP.id}/`, (route) => route.fulfill({ json: TRIP }))
  await page.route(`**/api/trips/${TRIP.id}/heatmap/`, (route) => route.fulfill({ json: HEATMAP }))
  return sent
}

/** Fail the test on any uncaught page error or console error. */
export function failOnErrors(page: Page) {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text())
  })
  return () => expect(errors, 'browser errors').toEqual([])
}

/** WCAG 2.1 AA scan; the map canvas itself is excluded (not DOM content). */
export async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .exclude('.maplibregl-canvas')
    .analyze()
  const serious = results.violations.filter(
    (v) => v.impact === 'serious' || v.impact === 'critical',
  )
  expect(
    serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`),
  ).toEqual([])
}

export async function choosePlace(page: Page, field: 'From' | 'To', query: string, option: string) {
  await page.getByRole('combobox', { name: field }).fill(query)
  await page.getByRole('option', { name: option, exact: true }).click()
}
