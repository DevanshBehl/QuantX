// End-to-end checks in a real (headless) Chrome, driven through the DevTools Protocol.
//
//   node e2e/browser.mjs            (normally started by scripts/e2e.sh, which provides the servers)
//
// Environment: E2E_BASE_URL (the built frontend), CHROME_PATH (optional), E2E_ARTIFACTS (where
// failure screenshots go). Exits 1 if any check fails. Uses Node's built-in fetch and WebSocket
// only, so it needs no extra dependencies.
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:4174'
const OUT = process.env.E2E_ARTIFACTS ?? join(tmpdir(), 'quantx-e2e')
const CANDIDATES = [
  process.env.CHROME_PATH,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
].filter(Boolean)
const CHROME = CANDIDATES.find((p) => existsSync(p))
if (!CHROME) { console.error('No Chrome found; set CHROME_PATH.'); process.exit(2) }
mkdirSync(OUT, { recursive: true })

const PORT = 9300 + Math.floor(Math.random() * 600)
const profile = mkdtempSync(join(tmpdir(), 'quantx-chrome-'))
const chrome = spawn(CHROME, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, '--window-size=1280,1000', 'about:blank'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

let page
for (let i = 0; i < 100 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()).find((t) => t.type === 'page') } catch { await sleep(150) }
}
if (!page) { console.error('Chrome did not start'); chrome.kill(); process.exit(2) }
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((r) => ws.addEventListener('open', r))
let seq = 0
const pending = new Map()
const errors = [] // uncaught exceptions and console.error calls in the page
ws.addEventListener('message', (e) => {
  const m = JSON.parse(e.data)
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id) }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.exception?.description ?? 'exception')
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map((a) => a.value ?? a.description).join(' '))
})
const send = (method, params = {}) => new Promise((r) => { const i = ++seq; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })) })
const js = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })
  if (r.result?.exceptionDetails) throw new Error(`page script failed: ${expr.slice(0, 90)}`)
  return r.result?.result?.value
}
const waitFor = async (expr, label, ms = 30000) => {
  const t = Date.now()
  while (Date.now() - t < ms) { if (await js(expr).catch(() => false)) return; await sleep(200) }
  throw new Error(`timed out (${ms / 1000}s) waiting for ${label}`)
}
const viewport = (width, height = 1000) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false })
const go = async (path) => { await send('Page.navigate', { url: BASE + path }); await sleep(400) }
const text = (s) => `document.body.innerText.includes(${JSON.stringify(s)})`
const setValue = (selector, value) => js(`(() => {
  const el = document.querySelector(${JSON.stringify(selector)}); if (!el) throw new Error('missing')
  const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(value)})
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); return true })()`)
const click = (tag, label) => js(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(tag)})]
  .find((e) => e.textContent.trim() === ${JSON.stringify(label)}); if (!b) throw new Error('missing'); b.click(); return true })()`)
// the page must not scroll sideways: wide tables scroll inside their own panels instead
const noSideScroll = () => js(`(() => { const m = document.querySelector('main') ?? document.scrollingElement;
  return m.scrollWidth <= m.clientWidth + 1 })()`)

// names the deepest elements that stick out past the right edge, to say what to fix
const widest = () => js(`(() => { const w = (document.querySelector('main') ?? document.documentElement).getBoundingClientRect().right
  const out = [...document.querySelectorAll('main *')].filter((e) => e.getBoundingClientRect().right > w + 1 && ![...e.children].some((c) => c.getBoundingClientRect().right > w + 1))
  return out.slice(0, 3).map((e) => e.tagName.toLowerCase() + '.' + String(e.className).split(' ').slice(0, 4).join('.') + ' "' + e.textContent.slice(0, 30) + '" ' + Math.round(e.getBoundingClientRect().right)).join(' | ') || 'none found' })()`)

const results = []
async function check(name, fn) {
  const before = errors.length
  try {
    await fn()
    if (errors.length > before) throw new Error(`page errors: ${errors.slice(before).join(' | ').slice(0, 300)}`)
    results.push(['PASS', name]); console.log('PASS', name)
  } catch (e) {
    results.push(['FAIL', name, e.message]); console.log('FAIL', name, '-', e.message)
    const r = await send('Page.captureScreenshot', { format: 'png' })
    if (r.result?.data) writeFileSync(join(OUT, `${name.replace(/[^a-z0-9]+/gi, '-')}.png`), Buffer.from(r.result.data, 'base64'))
  }
}

await send('Page.enable'); await send('Runtime.enable')
await viewport(1280)

await check('landing page: CTA opens the research workspace', async () => {
  await go('/')
  await waitFor(text('See the signals'), 'hero')
  await js(`[...document.querySelectorAll('a')].find((a) => a.textContent.trim() === 'Explore the Research Platform').click(), true`)
  await waitFor(`location.pathname === '/app' && ${text('Data health')}`, 'overview after CTA')
})

const WORKSPACES = [
  ['/app', 'Data health'],
  ['/app/scanner', 'Market Scanner'],
  ['/app/indices', 'All indices'],
  ['/app/assets/SPY', 'Price, volume and indicators'],
  ['/app/surveillance', 'Alerts across the universe'],
  ['/app/predictions/SPY', 'Reliability rule'],
  ['/app/diary', 'Record so far'],
  ['/app/decisions/SPY', 'Buy conditions'],
  ['/app/risk/SPY', 'Position sizing'],
  ['/app/backtesting', 'New backtest'],
]
for (const width of [1280, 768]) {
  for (const [path, marker] of WORKSPACES) {
    await check(`${path} renders at ${width} px without sideways scrolling`, async () => {
      await viewport(width)
      await go(path)
      await waitFor(text(marker), `"${marker}"`, 45000)
      await sleep(300)
      if (!(await noSideScroll())) throw new Error(`the page scrolls sideways; widest: ${await widest()}`)
    })
  }
}
await viewport(1280)

await check('indices: unusual moves load and the level filter narrows them', async () => {
  await go('/app/indices')
  const rows = `document.querySelectorAll('table[aria-label="Unusual index moves"] tbody tr').length`
  await waitFor(`${rows} > 0`, 'alert rows')
  await click('button', '5 years')
  await sleep(600)
  const before = await js(rows)
  await setValue('select[aria-label="Level"]', 'extreme')
  await waitFor(`${rows} > 0 && ${rows} < ${before}`, 'fewer rows')
})

await check('indices: funds outside the US show estimates and open in their own currency', async () => {
  await go('/app/indices')
  await waitFor(`document.querySelectorAll('table[aria-label="Index funds outside the US"] tbody [role=img]').length >= 5`, 'fund estimates')
  await go('/app/risk/NIFTYBEES.NS')
  await waitFor(`${text('Equity (INR)')} && ${text('₹')}`, 'rupee amounts')
})

await check('search: Ctrl K finds an asset and opens it', async () => {
  await go('/app/risk')
  await waitFor(text('Position sizing'), 'risk page')
  await js(`window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))`)
  await waitFor(`document.querySelectorAll('[role="option"]').length > 30`, 'workspaces and assets')
  await setValue('input[role="combobox"]', 'gamestop')
  await waitFor(`document.querySelectorAll('[role="option"]').length === 1`, 'one match')
  await js(`document.querySelector('[role="option"]').click()`)
  await waitFor(`location.pathname === '/app/assets/GME'`, 'the asset page')
})

await check('indices: the growth comparison can use one currency', async () => {
  await go('/app/indices')
  await waitFor(`document.querySelectorAll('select[aria-label="Comparison currency"] option').length > 2`, 'currencies')
  await setValue('select[aria-label="Comparison currency"]', 'USD')
  await waitFor(text(', in USD. Now:'), 'converted comparison')
})

await check('risk: volatility is forecast for every asset and fund', async () => {
  await go('/app/risk/NIFTYBEES.NS')
  await waitFor(`document.querySelectorAll('table[aria-label="Volatility forecast for all assets and funds"] tbody tr').length === 33`, 'forecast for 33 assets')
  await waitFor(text('Likely price after 20 sessions (INR)'), 'the selected fund')
})

await check('risk: a portfolio in rupees and dollars is converted', async () => {
  await go('/app/risk/SPY')
  await waitFor(text('Add position'), 'portfolio form')
  for (const [i, s] of ['SPY', 'NIFTYBEES.NS'].entries()) {
    await click('button', 'Add position')
    await setValue(`select[aria-label="Asset ${i + 1}"]`, s)
    await setValue(`input[aria-label="Quantity ${i + 1}"]`, '10')
    await setValue(`input[aria-label="Entry price ${i + 1}"]`, '250')
  }
  await click('button', 'Evaluate portfolio')
  await waitFor(text('Converted at the exchange rates of'), 'converted portfolio')
})

await check('scanner: sorting by a column reorders rows', async () => {
  await go('/app/scanner')
  await waitFor(`document.querySelectorAll('tbody tr').length > 1`, 'scanner rows')
  const first = () => js(`document.querySelector('tbody tr td').innerText`)
  const before = await first()
  await js(`[...document.querySelectorAll('th button')].find((b) => b.textContent.startsWith('Asset')).click(), true`)
  await sleep(200)
  if ((await first()) === before) throw new Error('order did not change')
})

await check('decision intelligence: exploratory thresholds recompute one decision', async () => {
  await go('/app/decisions/SPY')
  await waitFor(text('Buy conditions'), 'decision detail')
  await click('button', 'Thresholds')
  await waitFor(`!!document.querySelector('[role=dialog]')`, 'drawer')
  await setValue('[role=dialog] input', '0.3')
  await click('button', 'Recompute decision')
  await waitFor(text('Exploring thresholds.'), 'exploration banner')
  await click('button', 'Reset to frozen')
  await waitFor(`!${text('Exploring thresholds.')}`, 'banner gone')
})

await check('risk: sizing and a simulated portfolio through the real buttons', async () => {
  await go('/app/risk/SPY')
  await waitFor(text('Amount at risk'), 'sizing result')
  await setValue('form[aria-label="Sizing inputs"] label:nth-of-type(3) input', '4')
  await click('button', 'Calculate')
  await waitFor(`!!document.querySelector('[aria-label^="Target"]')`, 'ladder')
  await click('button', 'Add position')
  await waitFor(`[...document.querySelectorAll('select[aria-label="Asset 1"] option')].length > 1`, 'asset options')
  await setValue('select[aria-label="Asset 1"]', 'SPY')
  await setValue('input[aria-label="Quantity 1"]', '10')
  await setValue('input[aria-label="Entry price 1"]', '500')
  await click('button', 'Evaluate portfolio')
  await waitFor(text('Open positions') + ' && ' + text('Gross exposure'), 'portfolio result')
})

await check('backtesting: simple fund strategies recompute for another fund', async () => {
  await go('/app/backtesting')
  const rows = `document.querySelectorAll('table[aria-label="Fund strategy results"] tbody tr').length === 3`
  await waitFor(`${rows} && ${text('₹')}`, 'rupee results')
  await setValue('select[aria-label="Fund"]', 'ISF.L')
  await waitFor(`${rows} && ${text('£')} && ${text('leave out nearly all dividends')}`, 'pound results')
})

await check('backtesting: submit the form, follow the job, read the results', async () => {
  await go('/app/backtesting')
  await waitFor(`!!document.querySelector('form[aria-label="New backtest"] input[type=checkbox]')`, 'form')
  await click('button', 'None')
  await js(`[...document.querySelectorAll('form[aria-label="New backtest"] label')].find((l) => l.textContent.trim() === 'SPY').querySelector('input').click(), true`)
  await setValue('form[aria-label="New backtest"] input[maxlength="200"]', 'e2e')
  await click('button', 'Run backtest') // a real click: the browser validates and submits the form
  await waitFor(`/\\/app\\/backtesting\\/\\d+$/.test(location.pathname)`, 'navigation to the run', 15000)
  await waitFor(text('COMPLETED') + ' && ' + text('Results by period'), 'completed run', 120000)
})

// Backup screenshots for the demo (plan §26): E2E_SCREENSHOTS=<folder> captures every workspace.
const SHOTS = process.env.E2E_SCREENSHOTS
if (SHOTS) {
  mkdirSync(SHOTS, { recursive: true })
  const pages = [
    ['01-landing', '/', 'See the signals', 3200],
    ['02-overview', '/app', 'Data health', 1900],
    ['03-scanner', '/app/scanner', 'Market Scanner', 1500],
    ['04-asset-research-gme', '/app/assets/GME', 'Price, volume and indicators', 1300],
    ['05-surveillance-gme-2021', '/app/surveillance/GME?date=2021-02-02', 'GME · 2021-02-02', 2400],
    ['06-predictive-research', '/app/predictions/SPY', 'Reliability rule', 3200],
    ['07-decision-intelligence', '/app/decisions/AMC', 'Buy conditions', 1400],
    ['08-risk-exposure', '/app/risk/AAPL', 'Position sizing', 1500],
    ['09-backtesting', '/app/backtesting', 'Each rule is fully in the fund', 1750],
    ['10-indices', '/app/indices', 'Growth compared', 3050],
    ['11-forecast-diary', '/app/diary', 'Newest forecasts', 1900],
  ]
  for (const [name, path, marker, height] of pages) {
    await check(`screenshot ${name}`, async () => {
      await viewport(1440, height)
      await go(path)
      await waitFor(text(marker), `"${marker}"`, 45000)
      await sleep(1500) // charts settle
      const r = await send('Page.captureScreenshot', { format: 'png' })
      writeFileSync(join(SHOTS, `${name}.png`), Buffer.from(r.result.data, 'base64'))
    })
  }
}

ws.close(); chrome.kill()
await sleep(300)
rmSync(profile, { recursive: true, force: true })
const failed = results.filter((r) => r[0] === 'FAIL')
console.log(`\n${results.length - failed.length} passed, ${failed.length} failed${failed.length ? ` (screenshots in ${OUT})` : ''}`)
process.exit(failed.length ? 1 : 0)
