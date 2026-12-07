/**
 * Regenerates the screenshots in docs/images from a running stack.
 *
 *   docker compose up -d            # or run Django + Vite natively
 *   npm run docs:screenshots -- <trip-id> [base-url]
 *
 * Uses the real API and basemap, so pick a trip whose weather is interesting.
 */
import { chromium, devices, type Page } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const [tripId, baseUrl = 'http://localhost:5173'] = process.argv.slice(2)
if (!tripId) {
  console.error('Usage: npm run docs:screenshots -- <trip-id> [base-url]')
  process.exit(1)
}
const out = fileURLToPath(new URL('../../docs/images/', import.meta.url))
mkdirSync(out, { recursive: true })

async function ready(page: Page) {
  await page.goto(`${baseUrl}/?trip=${tripId}`)
  await page.getByRole('region', { name: 'Route options' }).waitFor()
  await page.getByText(/areas$|No hazardous weather/).waitFor({ timeout: 30_000 })
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(1500) // let the map finish fitting and fading in
}

async function scrub(page: Page, hour: number) {
  await page.getByRole('slider', { name: 'Hours after departure' }).fill(String(hour))
  await page.getByText(`Forecast T+${hour} h`).waitFor()
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) // no focus ring
  await page.waitForTimeout(600)
}

const shot = (page: Page, name: string) =>
  page.screenshot({ path: `${out}${name}.jpg`, type: 'jpeg', quality: 82 })

const browser = await chromium.launch({
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
})
try {
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  await ready(desktop)
  await shot(desktop, 'overview')

  await scrub(desktop, 6)
  await shot(desktop, 'heatmap')

  // Inspect the riskiest checkpoint on the fastest route.
  await desktop
    .getByRole('region', { name: 'Route options' })
    .getByRole('button')
    .filter({ has: desktop.getByRole('heading', { name: /^Route A/ }) })
    .click()
  await desktop.getByRole('row').filter({ hasText: 'Moderate' }).first().click()
  await desktop.locator('.maplibregl-popup').waitFor()
  await desktop.waitForTimeout(1200)
  await shot(desktop, 'checkpoint')

  const mobile = await browser.newPage({ ...devices['Pixel 7'] })
  await ready(mobile)
  await scrub(mobile, 6)
  await shot(mobile, 'mobile')
  console.log(`Screenshots written to ${out}`)
} finally {
  await browser.close()
}
