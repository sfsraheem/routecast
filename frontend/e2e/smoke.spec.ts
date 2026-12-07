import { expect, test } from '@playwright/test'

import { choosePlace, expectAccessible, failOnErrors, mockBackend, TRIP } from './support.ts'

test('empty state is accessible and explains the rules', async ({ page }) => {
  await mockBackend(page)
  const noErrors = failOnErrors(page)
  await page.goto('/')
  await expect(page.getByText('How Routecast picks a route')).toBeVisible()
  await expectAccessible(page)
  noErrors()
})

test('plan a trip, inspect a checkpoint and scrub the forecast', async ({ page }) => {
  const sent = await mockBackend(page)
  const noErrors = failOnErrors(page)
  await page.goto('/')

  await choosePlace(page, 'From', 'Denver', 'Denver, CO')
  await choosePlace(page, 'To', 'Salt Lake', 'Salt Lake City, UT')
  await page.getByLabel('Load weight').fill('44000')
  await page.getByRole('button', { name: 'Find safest route' }).click()

  // The request carries the chosen places and the load.
  await expect.poll(() => sent.tripBodies.length).toBe(1)
  expect(sent.tripBodies[0]).toMatchObject({
    origin: { label: 'Denver, CO' },
    destination: { label: 'Salt Lake City, UT' },
    load_weight_lb: 44000,
    sample_interval_mi: null,
  })

  // Three ranked routes, the recommended one first and selected.
  const cards = page.getByRole('region', { name: 'Route options' }).getByRole('button')
  await expect(cards).toHaveCount(3)
  await expect(cards.first()).toContainText('Route B')
  await expect(cards.first()).toContainText('Recommended')
  await expect(cards.first()).toHaveAttribute('aria-pressed', 'true')
  await expect(page).toHaveURL(new RegExp(`\\?trip=${TRIP.id}`))

  // Checkpoint table -> popup on the map.
  const rows = page.getByRole('table').getByRole('row')
  await expect(rows).toHaveCount(TRIP.routes[0]!.checkpoints.length + 1)
  await rows.nth(3).click()
  await expect(page.locator('.maplibregl-popup')).toContainText('Route B · mile')
  await expect(page.locator('.maplibregl-popup')).toContainText('Wind')

  // Selecting another route swaps the table.
  await cards.filter({ has: page.getByRole('heading', { name: /^Route A/ }) }).click()
  await expect(page.getByRole('heading', { name: 'Checkpoints · Route A' })).toBeVisible()

  // Heatmap loads; scrubbing to T+6 h shows the storm cells in the summary.
  await expect(page.getByText(/No hazardous weather|areas$/)).toBeVisible()
  const slider = page.getByRole('slider', { name: 'Hours after departure' })
  await slider.fill('6')
  await expect(page.getByText('Forecast T+6 h')).toBeVisible()
  await expect(page.getByText(/\d+ No Travel/)).toBeVisible()

  // Playback advances the hour.
  await page.getByRole('button', { name: 'Play forecast' }).click()
  await expect(page.getByText('Forecast T+8 h')).toBeVisible({ timeout: 5_000 })
  await page.getByRole('button', { name: 'Pause forecast playback' }).click()

  await expectAccessible(page)
  noErrors()
})

test('a shared trip link restores the plan and the form', async ({ page }) => {
  await mockBackend(page)
  const noErrors = failOnErrors(page)
  await page.goto(`/?trip=${TRIP.id}`)
  await expect(page.getByRole('combobox', { name: 'From' })).toHaveValue('Denver, CO')
  await expect(page.getByRole('combobox', { name: 'To' })).toHaveValue('Salt Lake City, UT')
  await expect(page.getByRole('region', { name: 'Route options' }).getByRole('button')).toHaveCount(
    3,
  )
  noErrors()
})

test('a provider outage is explained and can be retried', async ({ page }) => {
  const sent = await mockBackend(page, { planStatus: 503 })
  await page.goto('/')
  await choosePlace(page, 'From', 'Denver', 'Denver, CO')
  await choosePlace(page, 'To', 'Salt Lake', 'Salt Lake City, UT')
  await page.getByRole('button', { name: 'Find safest route' }).click()

  const alert = page.getByRole('alert')
  await expect(alert).toContainText('TomTom timed out')
  await alert.getByRole('button', { name: 'Try again' }).click()
  await expect.poll(() => sent.tripBodies.length).toBe(2)
})

test('invalid input is flagged before anything is sent', async ({ page }) => {
  const sent = await mockBackend(page)
  await page.goto('/')
  await page.getByRole('button', { name: 'Find safest route' }).click()
  await expect(page.getByText('Choose a starting point from the list')).toBeVisible()
  await expect(page.getByRole('combobox', { name: 'From' })).toHaveAttribute('aria-invalid', 'true')
  expect(sent.tripBodies).toEqual([])
})

test('the page itself never scrolls; only the panel does', async ({ page }) => {
  await mockBackend(page)
  await page.goto(`/?trip=${TRIP.id}`)
  await expect(page.getByRole('region', { name: 'Route options' })).toBeVisible()
  const { doc, win } = await page.evaluate(() => ({
    doc: document.documentElement.scrollHeight,
    win: window.innerHeight,
  }))
  expect(doc).toBe(win)
  await expect(page.locator('.maplibregl-canvas')).toBeVisible()
})
