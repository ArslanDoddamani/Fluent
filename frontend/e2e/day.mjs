import { launch, BASE, shot } from './lib.mjs'
const { browser, page, errors } = await launch()
const API = process.env.E2E_API || 'http://localhost:8799'
const j = (u) => fetch(API + u).then(r => r.json())
const btn = (re) => page.getByRole('button', { name: re }).first()
const has = async (re) => (await page.getByRole('button', { name: re }).count()) > 0
const status = async (id) => (await j(`/api/tasks/${id}`)).status
async function record(seconds = 4) {
  if (await has(/Record another attempt/)) { await btn(/Record another attempt/).click(); await page.waitForTimeout(400) }
  await btn(/Start recording|Start \(\d+s/).click(); await page.waitForTimeout(300)
  if (await has(/^Start now$/)) await btn(/^Start now$/).click()
  await page.waitForTimeout(seconds * 1000)
  await btn(/^Stop$/).click()
  await btn(/Use this recording|Submit recording|Send|Analyse|Submit/).waitFor({ timeout: 10000 })
  await btn(/Use this recording|Submit recording|Send|Analyse|Submit/).click()
}
let today = await j('/api/today')
if (today.state === 'ready_to_start') {
  await page.goto(BASE + '/'); await page.waitForTimeout(1500)
  await shot(page, 'ready-to-start')
  await page.getByRole('button', { name: /Start Day 1 today/ }).click(); await page.waitForTimeout(2500)
  today = await j('/api/today')
  console.log('pressed Start →', today.state, 'day', today.lesson?.day)
}
for (let i = 0; i < 60 && today.lesson?.generating; i++) { await page.waitForTimeout(1000); today = await j('/api/today') }
const only = process.argv[2]
for (const t of today.lesson.tasks) {
  if (only && t.type !== only) continue
  if (t.status === 'completed') { console.log(t.type, 'already completed'); continue }
  await page.goto(`${BASE}/task/${t.id}`); await page.waitForTimeout(1500)
  try {
    if (t.type === 'vocabulary') {
      const v = (await j(`/api/tasks/${t.id}`)).view
      const words = Object.fromEntries([...v.new_words, ...v.review_words].map(w => [w.meaning, w.word]))
      if (await has(/quiz/i)) { for (let i = 0; i < 30; i++) await page.keyboard.press('ArrowRight'); await btn(/quiz/i).click() }
      await page.waitForTimeout(500)
      const recall = page.locator('input[placeholder="Type the word"]')
      for (let i = 0; i < await recall.count(); i++) await recall.nth(i).fill(words[v.quiz[i].prompt] || 'x')
      const sent = page.locator('input[placeholder="Write your own sentence"]')
      for (let i = 0; i < await sent.count(); i++) await sent.nth(i).fill('I use this word every day at work.')
      await btn(/Submit answers/).click()
    } else if (t.type === 'spelling') {
      for (let k = 0; k < 80; k++) {
        if ((await status(t.id)) === 'completed') break
        const input = page.locator('main input:visible, main textarea:visible').first()
        if (await input.count()) {
          const body = await page.locator('main').innerText()
          const m = body.match(/correct spelling[^\n]*\n+\s*([A-Za-z]+)/i)
          await input.fill(globalThis.__word || 'zzz'); globalThis.__word = null
          await input.press('Enter'); await page.waitForTimeout(500)
        }
        const txt = await page.locator('main').innerText()
        // learn the correct word from the feedback for the cover/retry step
        const cw = txt.match(/Correct spelling\s*\n+\s*([A-Za-z0-9]+)/i) || txt.match(/The word is\s*“?([A-Za-z]+)/i)
        if (cw) globalThis.__word = cw[1]
        for (const re of [/Show me the correct|Cover it|I.ve studied it|Hide it|Cover and write|Try it from memory/i, /^Next/, /Continue/]) {
          if (await has(re)) { await btn(re).click(); await page.waitForTimeout(300); break }
        }
      }
    } else if (t.type === 'speaking') {
      await record(32)
      await page.waitForTimeout(3000)
    } else if (t.type === 'pronunciation') {
      const n = (await j(`/api/tasks/${t.id}`)).content.targets.length
      for (let i = 0; i < n; i++) {
        if (await has(/^Record this$/)) await btn(/^Record this$/).click()
        await page.waitForTimeout(300)
        await btn(/Start recording/).click(); await page.waitForTimeout(3000)
        await btn(/^Stop$/).click(); await btn(/Analyse|Use this recording|Submit/).waitFor({ timeout: 10000 }); await btn(/Analyse|Use this recording|Submit/).click()
        await page.waitForTimeout(2000)
      }
    } else if (t.type === 'listening') {
      const n = (await j(`/api/tasks/${t.id}`)).content.questions.length
      for (let i = 0; i < n; i++) { const opts = page.locator(`main [data-q="${i}"] button, main fieldset:nth-of-type(${i+1}) button, main [role=radiogroup]:nth-of-type(${i+1}) [role=radio]`); if (await opts.count()) await opts.nth(1).click() }
      if (await btn(/Submit|Check answers/).isEnabled().catch(()=>false)) await btn(/Submit|Check answers/).click()
    } else if (t.type === 'grammar') {
      const inputs = page.locator('main input[type=text]:visible, main textarea:visible, main input:not([type]):visible')
      for (let i = 0; i < await inputs.count(); i++) await inputs.nth(i).fill('Discuss it')
      const radios = page.locator('main [role=radiogroup]')
      for (let i = 0; i < await radios.count(); i++) await radios.nth(i).locator('[role=radio], button').nth(1).click()
      await btn(/Submit|Check/).click()
    } else if (t.type === 'conversation') {
      const min = (await j(`/api/tasks/${t.id}`)).content.min_turns
      if (await has(/Start the conversation|Start conversation|Begin/)) { await btn(/Start the conversation|Start conversation|Begin/).click(); await page.waitForTimeout(800) }
      for (let i = 0; i < min; i++) {
        const box = page.getByPlaceholder(/Type your reply/)
        await box.fill(`I would like one coffee please, number ${i}`); await box.press('Enter'); await page.waitForTimeout(1200)
      }
      await btn(/Finish/).click()
    }
    await page.waitForTimeout(2500)
  } catch (e) { console.log('DRIVER ERROR', t.type, e.message.split('\n')[0]) }
  await shot(page, `day-${t.type}`)
  console.log(t.type, '→', await status(t.id))
}
console.log('lesson', (await j('/api/today')).state, 'ERRORS', errors.slice(0, 5))
await browser.close()
