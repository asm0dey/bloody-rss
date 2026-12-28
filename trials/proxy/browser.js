// A person with a browser who signs in at the real Authelia: "bash trials/proxy/run.sh keep" first. Playwright runs this function with a page.
// Its pictures go to build/proxy of the folder where Playwright was started. It answers with a list of failed checks, so an empty list is good.
async (first) => {
  const picture = (page, name) => page.screenshot({ path: `build/proxy/${name}.png` })
  const B = 'https://news.trial.localhost', failed = []
  const check = (name, ok, seen) => { if (!ok) failed.push(name + (seen === undefined ? '' : ': ' + JSON.stringify(seen))) }
  // Without a window, so that nobody closes it by accident.
  const browser = await first.context().browser().browserType().launch({ channel: 'chrome', headless: true })
  for (const [width, feed, count] of [[1360, 'boats', 20], [390, 'birds', 5]]) {
    const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width, height: 800 } })
    const page = await context.newPage()
    page.setDefaultTimeout(8000)
    let bytes = 0, ours = false
    page.on('console', (m) => { if (ours && ['error', 'warning'].includes(m.type())) failed.push(`${width} console: ${m.text()}`) })
    page.on('pageerror', (e) => failed.push(`${width} error: ${e}`))
    page.on('response', async (r) => { if (r.url().startsWith(B)) bytes += (await r.request().sizes().catch(() => ({ responseBodySize: 0 }))).responseBodySize })
    try {
      await page.goto(B + '/all')
      await page.locator('#username-textfield').fill(width === 390 ? 'bob' : 'ann')
      await page.locator('#password-textfield').fill('trial')
      await page.locator('#sign-in-button').click()
      await page.waitForURL(B + '/all')
      ours = true
      await page.waitForLoadState('networkidle')
      check(`${width} the first page is under 100 kB`, bytes > 5000 && bytes < 100000, bytes)
      await page.goto(B + '/add')
      await page.locator('#site').fill(`http://feeds:8099/${feed}.xml`)
      await page.keyboard.press('Enter')
      await page.locator('form[action="/subscribe"] button.main').click()
      await page.waitForURL(/\/feed\/\d+/)
      const lines = page.locator('#list .line')
      for (let i = 0; i < 40 && await lines.count() < count; i++) { await page.waitForTimeout(500); await page.reload() }
      check(`${width} the articles of a new feed come`, await lines.count() === count, await lines.count())
      await lines.nth(2).click()
      await page.waitForURL(/\/article\/\d+/)
      const title = await page.textContent('#article h2')
      check(`${width} an article opens`, title.startsWith(feed), title)
      await page.locator('form[action="/star"] button').first().click()
      await page.waitForTimeout(500)
      await page.goto(B + '/all?show=starred')
      check(`${width} the star is kept`, await lines.count() === 1 && (await lines.first().textContent()).includes(title), await lines.count())
      for (let i = 0; i < 20; i++) { await page.goto(`${B}/all?q=${feed}`); if (await page.locator('#list mark').count()) break; await page.waitForTimeout(500) }
      check(`${width} search finds it`, (await page.locator('#list').textContent()).includes(title))
      check(`${width} no sideways scrolling`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      if (width === 1360) { await page.goto(B + '/settings/people'); await picture(page, 'people-1360') }
      await page.goto(B + '/settings')
      check(`${width} limits are only for others`, (await page.textContent('main')).includes('of 2 feeds') === (width === 390))
      await page.getByText('of 2 feeds').scrollIntoViewIfNeeded().catch(() => {})
      await picture(page, `settings-${width}`)
      await page.goto(B + '/settings/import')
      await page.locator('.upload input').setInputFiles({ name: 'a.opml', mimeType: 'text/xml', buffer: Buffer.alloc(1100000, 32) })
      check(`${width} a file that is too large is not sent`, (await page.locator('.upload button').textContent()).startsWith('Larger than 1 MB') && page.url() === B + '/settings/import')
      await picture(page, `large-${width}`)
      await page.goto(B + '/signed-in')
      await page.waitForURL(B + '/all')
      await page.goto(B + '/settings')
      ours = false
      await page.locator('form[action="/sign-out"] button').first().click()
      await page.waitForURL(B + '/signed-out')
      await page.waitForURL(/auth\.trial\.localhost\/(\?|$)/)
      await page.goto(B + '/signed-in')
      await picture(page, `again-${width}`)
      await page.goto(B + '/all')
      check(`${width} after signing out Authelia asks again`, page.url().startsWith('https://auth.'), page.url())
    } catch (e) { failed.push(`${width} ${page.url()}: ${String(e).slice(0, 300)}`) }
    await context.close()
  }
  await browser.close()
  return failed
}
