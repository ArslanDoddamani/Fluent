import { chromium } from 'playwright'
export async function launch() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] })
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 }, permissions: ['microphone'] })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message))
  page.on('console', (m) => m.type() === 'error' && errors.push('console: ' + m.text()))
  return { browser, page, errors }
}
export const BASE = process.env.E2E_BASE || 'http://localhost:5174'
export async function shot(page, name) { await page.screenshot({ path: `/tmp/f90shots/${name}.png`, fullPage: true }) }
export async function controls(page) {
  return page.evaluate(() => [...document.querySelectorAll('button, input, textarea, select, a')].filter(e => e.offsetParent).map(e => `${e.tagName.toLowerCase()}:${(e.innerText || e.placeholder || e.value || e.getAttribute('aria-label') || '').trim().slice(0,50)}`).slice(0, 80))
}
