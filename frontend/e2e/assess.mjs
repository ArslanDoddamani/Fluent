import { launch, BASE, shot } from './lib.mjs'
const { browser, page, errors } = await launch()
const id = process.argv[2] || '1'
await page.goto(`${BASE}/assessment/${id}`)
await page.waitForTimeout(1200)
let last = '', same = 0
const btn = (re) => page.getByRole('button', { name: re }).first()
const vis = async (re) => (await page.getByRole('button', { name: re }).count()) > 0 && await btn(re).isVisible().catch(() => false)
for (let step = 0; step < 400; step++) {
  if (page.url().includes('/report')) { console.log('REPORT reached at step', step); break }
  const text = (await page.locator('main').innerText()).slice(0, 400).replace(/\s+/g, ' ')
  if (text === last) { same++; if (same > 6) { console.log('STUCK:', text); await shot(page, 'stuck'); break } } else same = 0
  last = text
  let action = ''
  if (await vis(/Save and continue/)) {
    for (const s of await page.locator('main select').all()) await s.selectOption({ index: 1 })
    const ins = await page.locator('main input[type=text], main input:not([type])').all()
    for (const i of ins) if (!(await i.inputValue())) await i.fill('Kannada')
    await btn(/^Meetings$/).click(); await btn(/45 min/).click(); await btn(/Indian/).click()
    await btn(/Save and continue/).click(); action = 'intro'
  } else if (await vis(/^Start now$/)) { await btn(/^Start now$/).click(); action = 'start-now' }
  else if (await vis(/Start recording|Start \(\d+s preparation\)/)) {
    await btn(/Start recording|Start \(\d+s preparation\)/).click(); action = 'record-start'
    await page.waitForTimeout(300); if (await vis(/^Start now$/)) await btn(/^Start now$/).click()
    await page.waitForTimeout(4000)
  } else if (await vis(/^Stop$/)) { await btn(/^Stop$/).click(); action = 'stop'; await page.waitForTimeout(800) }
  else if (await vis(/3 · Okay/) && !(await page.locator('button[aria-pressed=true]').count())) { await btn(/3 · Okay/).click(); action = 'confidence' }
  else if (await vis(/Use this recording|Submit recording|Save recording|Submit/)) { await btn(/Use this recording|Submit recording|Save recording|Submit/).click(); action = 'submit'; await page.waitForTimeout(800) }
  else if (await page.locator('main input[type=text]:visible, main textarea:visible, main input:not([type]):visible').count()) {
    const i = page.locator('main input[type=text]:visible, main textarea:visible, main input:not([type]):visible').first()
    const ta = await i.evaluate(e => e.tagName === 'TEXTAREA')
    await i.fill(ta ? 'I definitely want to improve my English because it is necessary for my work.' : 'necessary')
    await i.press(ta ? 'Control+Enter' : 'Enter'); action = 'text'
    await page.waitForTimeout(300)
    const nb = page.getByRole('button', { name: /^(Next|Save|Save answer|Continue|Check)/ }).first()
    if (await nb.isVisible().catch(() => false) && await nb.isEnabled()) { await nb.click(); action += '+next' }
  } else if (await vis(/Play|Listen/) && !(await vis(/^(A|1)[\s.)]/))) {
    await btn(/Play|Listen/).click(); action = 'play'; await page.waitForTimeout(2500)
  } else {
    // multiple-choice: press 1 then a Next/Continue button
    const opts = page.locator('main [role=radio], main button[data-option], main button:has-text("1")')
    await page.keyboard.press('1'); action = 'key1'
    await page.waitForTimeout(250)
    for (const re of [/^Next/, /^Continue/, /Complete section/, /Finish section/, /Start section/, /^Begin/, /Finish & get my results/, /Save answer/]) {
      if (await vis(re)) { const b = btn(re); if (await b.isEnabled()) { await b.click(); action += ' ' + re; break } }
    }
  }
  console.log(step, action, '|', text.slice(0, 110))
  await page.waitForTimeout(350)
}
await shot(page, 'assess-end')
console.log('URL', page.url()); console.log('ERRORS', errors.slice(0, 5))
await browser.close()
