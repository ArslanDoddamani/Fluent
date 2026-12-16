import { launch, BASE, shot } from './lib.mjs'
const { browser, page, errors } = await launch()
for (const [p, n] of (process.argv[2] || '').split(',').map(x => x.split('='))) {
  await page.goto(BASE + p); await page.waitForTimeout(2500); await shot(page, n)
}
console.log('ERRORS', errors.slice(0, 5)); await browser.close()
