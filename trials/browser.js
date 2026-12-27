// Checks the pages in a real browser, against trials/site.sh. Playwright runs this function with a page.
// It answers with a list of failed checks, so an empty list is good.
async (first) => {
  const B = 'http://localhost:8080'
  const browser = first.context().browser()
  const failed = [], noise = []
  const check = (name, ok, seen) => { if (!ok) failed.push(name + (seen === undefined ? '' : ': ' + JSON.stringify(seen))) }
  const context = await browser.newContext({ timezoneId: 'Asia/Tokyo', viewport: { width: 1360, height: 800 } })
  const page = await context.newPage()
  page.setDefaultTimeout(4000)
  let quiet = false
  page.on('console', (m) => { if (quiet && ['error', 'warning'].includes(m.type())) noise.push(m.text()) })
  page.on('pageerror', (e) => noise.push(String(e)))
  const part = async (name, work) => { try { await work() } catch (e) { failed.push(name + ': ' + String(e).split('\n')[0]) } }
  const count = (place) => page.evaluate((p) => Number(document.querySelector(`[data-place="${p}"] .count`)?.textContent || 0), place)
  const counts = async () => [await count('/feed/1'), await count('/folder/1'), await count('/all')]
  const opened = () => page.evaluate(() => document.querySelector('#article h2')?.textContent)
  const until = (f, arg) => page.waitForFunction(f, arg)
  const lines = page.locator('#list .line')
  const said = () => page.locator('#say').textContent()
  const unread = (n) => page.locator('#list .line').nth(n).evaluate((e) => e.classList.contains('unread'))

  await part('feeds are there', async () => {
    for (let i = 0; i < 40; i++) { await page.goto(B + '/feed/1').catch(() => {}); if (await lines.count() && await count('/feed/2') === 20) break; await page.waitForTimeout(250) }
    check('new feeds have twenty unread', JSON.stringify(await counts()) === '[20,20,40]', await counts())
  })

  quiet = true
  await part('click', async () => {
    const title = await lines.nth(1).locator('.title').textContent()
    await page.evaluate(() => { window.same = true })
    await lines.nth(1).click()
    await until((t) => document.querySelector('#article h2')?.textContent === t, title)
    check('no new page was loaded', await page.evaluate(() => window.same))
    check('the address is that of the article', /\/feed\/1\/article\/\d+$/.test(page.url()), page.url())
    check('the title of the window', await page.title() === title, await page.title())
    check('three counts are lower', JSON.stringify(await counts()) === '[19,19,39]', await counts())
    check('the heading says it too', (await page.textContent('#list header small')).startsWith('19 '))
    check('the article stays in the list', await lines.count() === 20 && !await unread(1))
    check('focus is on the heading', await page.evaluate(() => document.activeElement === document.querySelector('#article h2')))
    check('it is marked as current', await page.locator('#list .line[aria-current]').count() === 1)
    await page.goBack()
    await until(() => !document.querySelector('#article h2'))
    check('back leads to the list', page.url() === B + '/feed/1' && await lines.count() === 20, page.url())
    await page.goForward()
    await until((t) => document.querySelector('#article h2')?.textContent === t, title)
    await page.reload()
    check('the server knows it', await count('/feed/1') === 19, await counts())
  })

  await part('keys', async () => {
    await page.goto(B + '/feed/1')
    const first = await lines.nth(0).locator('.title').textContent(), second = await lines.nth(1).locator('.title').textContent()
    for (const key of ['Control+j', 'Alt+j', 'Meta+j', 'Control+s']) await page.keyboard.press(key)
    await page.waitForTimeout(200)
    check('keys with Ctrl, Alt or Meta do nothing', !await opened())
    await page.keyboard.press('j')
    await until((t) => document.querySelector('#article h2')?.textContent === t, first)
    await page.keyboard.press('j')
    await until((t) => document.querySelector('#article h2')?.textContent === t, second)
    await page.keyboard.press('k')
    await until((t) => document.querySelector('#article h2')?.textContent === t, first)
    await page.keyboard.press('s')
    await page.waitForSelector('#article .star.on')
    check('the star has a new name', await page.getAttribute('#article .star', 'aria-label') === 'Remove star')
    const before = await count('/all')
    await page.keyboard.press('m')
    await until((n) => Number(document.querySelector('[data-place="/all"] .count').textContent) === n, before + 1)
    check('m makes it unread again', await unread(0) && (await page.textContent('#article .mark')) === 'Mark as read')
    await page.keyboard.press('m')
    await until((n) => Number(document.querySelector('[data-place="/all"] .count').textContent) === n, before)
    const other = page.waitForEvent('popup')
    await page.keyboard.press('v')
    await (await other).close()
    const asked = page.waitForRequest((r) => r.url() === B + '/refresh')
    await page.keyboard.press('r')
    await asked
    await page.keyboard.press('/')
    await page.waitForSelector('#list input[name=q]:focus')
    await page.keyboard.type('jk smvr?')
    check('keys are text while typing', await page.inputValue('#list input[name=q]') === 'jk smvr?')
    await page.fill('#list input[name=q]', 'boats 7')
    await page.keyboard.press('Enter')
    await until(() => document.querySelector('.found span')?.textContent.startsWith('No articles in Birds'))
    await page.click('.found a')
    await until(() => document.querySelectorAll('#list .line mark').length > 1)
    check('a search has its own address', page.url() === B + '/all?q=boats%207' || page.url() === B + '/all?q=boats+7', page.url())
    await page.goto(B + '/feed/2')
    await page.keyboard.press('Shift+A')
    await until(() => !document.querySelector('[data-place="/feed/2"] .count'))
    check('only this feed is read', await count('/feed/1') > 0)
    await page.keyboard.press('?')
    await page.waitForURL(B + '/settings#keys')
  })

  await part('places', async () => {
    await page.goto(B + '/all')
    await page.evaluate(() => { window.same = true })
    const boats = page.locator('[data-place="/feed/2"]')
    check('a feed without unread articles is not among the unread', !await boats.isVisible())
    await page.click('.tabs a:has-text("All")')
    await boats.waitFor()
    await boats.click()
    await until(() => document.querySelector('#list h1').textContent === 'Boats')
    check('a place keeps the page', await page.evaluate(() => window.same) && page.url() === B + '/feed/2?show=all', page.url())
    check('the place is current', await page.locator('#feeds [aria-current]').textContent().then((t) => t.includes('Boats')))
    await page.click('.tabs a:has-text("Unread")')
    await until(() => document.querySelectorAll('#list .line').length === 0)
    check('the open feed stays', await boats.isVisible())
    await page.goBack()
    await until(() => document.querySelectorAll('#list .line').length === 50)
    await page.goBack()
    await until(() => document.querySelector('#list h1').textContent === 'All items')
  })

  await part('more', async () => {
    await page.goto(B + '/all?show=all')
    for (const n of [100, 150, 180]) {
      await page.evaluate(() => { const l = document.querySelector('.lines'); l.scrollTop = l.scrollHeight })
      await until((n) => document.querySelectorAll('#list .line').length >= n, n)
    }
    const ids = await page.evaluate(() => [...document.querySelectorAll('#list .line')].map((e) => e.id))
    check('every article comes once', ids.length === 180 && new Set(ids).size === 180, ids.length)
    check('there is no more link at the end', await page.locator('.more').count() === 0)
  })

  await part('reading on scroll', async () => {
    await page.goto(B + '/settings')
    await page.click('.switch')
    await page.waitForSelector('.switch[aria-checked=true]')
    await page.goto(B + '/feed/1')
    const n = await count('/feed/1'), sent = []
    page.on('request', (r) => { if (r.url() === B + '/read') sent.push(r.postData()) })
    for (let i = 0; i < 10; i++) { await page.evaluate(() => { document.querySelector('.lines').scrollTop += 45 }); await page.waitForTimeout(60) }
    const gone = await page.evaluate(() => { const l = document.querySelector('.lines'), top = l.getBoundingClientRect().top; return [...l.querySelectorAll('.line')].filter((e) => e.getBoundingClientRect().bottom <= top).length })
    await until((n) => Number(document.querySelector('[data-place="/feed/1"] .count').textContent) === n, n - gone)
    check('few requests', gone > 2 && sent.length >= 1 && sent.length <= 2, [gone, sent])
    await page.waitForTimeout(200)
    await page.reload()
    check('the server knows them', await count('/feed/1') === n - gone, [n, gone, await counts()])
    await page.goto(B + '/settings')
    await page.click('.switch')
    await page.waitForSelector('.switch[aria-checked=false]')
  })

  await part('failures', async () => {
    quiet = false
    const answers = {
      500: [(r) => r.fulfill({ status: 500, body: '' }), 'That did not work. Try again.'],
      403: [(r) => r.fulfill({ status: 403, body: '' }), 'You are signed out. Load the page again.'],
      redirect: [(r) => r.fulfill({ status: 302, headers: { location: 'https://auth.example/' } }), 'You are signed out. Load the page again.'],
      gone: [(r) => r.abort(), 'Reader does not answer. Try again in a moment.']
    }
    await page.goto(B + '/feed/1')
    await lines.nth(0).click()
    await page.waitForSelector('#article h2')
    for (const [name, [answer, text]] of Object.entries(answers)) {
      const before = JSON.stringify([await counts(), await page.innerHTML('#article .tools')])
      for (const button of ['.star', '.mark']) {
        await page.route('**/{star,read}', answer)
        await page.click('#article ' + button)
        await until((t) => document.querySelector('#say')?.textContent === t, text)
        await page.unroute('**/{star,read}')
        check(name + ' takes ' + button + ' back', JSON.stringify([await counts(), await page.innerHTML('#article .tools')]) === before)
        await page.evaluate(() => { document.querySelector('#say').textContent = '' })
      }
      const title = await opened()
      await page.route('**/article/*', answer)
      await lines.nth(3).click()
      await until((t) => document.querySelector('#say')?.textContent === t, text)
      check(name + ' keeps the article', await opened() === title)
      await page.unroute('**/article/*')
      await page.evaluate(() => { document.querySelector('#say').textContent = '' })
    }
    check('messages are announced', await page.getAttribute('#say', 'aria-live') === 'polite')
    quiet = true
  })

  await part('two fast clicks', async () => {
    await page.goto(B + '/feed/1?show=all')
    const ids = await lines.evaluateAll((all) => all.slice(5, 7).map((e) => e.id.slice(1)))
    const title = await lines.nth(6).locator('.title').textContent()
    await page.route('**/article/' + ids[0] + '*', async (r) => { await new Promise((f) => setTimeout(f, 500)); await r.continue().catch(() => {}) })
    await lines.nth(5).click()
    await lines.nth(6).click()
    await page.waitForTimeout(900)
    check('the second click wins', await opened() === title && page.url().includes('/article/' + ids[1]), [await opened(), title, page.url()])
    await page.unroute('**/article/' + ids[0] + '*')
  })

  await part('times', async () => {
    await page.goto(B + '/feed/1?show=all')
    // 08:10 UTC is 17:10 in Tokyo.
    check('times are local', (await lines.nth(0).locator('time').textContent()).includes('17:10'), await lines.nth(0).locator('time').textContent())
  })

  await part('phone', async () => {
    await page.setViewportSize({ width: 390, height: 800 })
    await page.goto(B + '/feed/1?show=all')
    await page.evaluate(() => { document.querySelector('.lines').scrollTop = 900 })
    // Playwright scrolls to what it clicks.
    await page.evaluate(() => addEventListener('click', () => { window.was ??= document.querySelector('.lines').scrollTop }, true))
    await lines.nth(9).click()
    await page.waitForSelector('#article h2')
    check('the article covers the list', !await page.isVisible('#list') && await page.isVisible('#article'))
    await page.click('.up')
    await page.waitForSelector('#list')
    const tops = await page.evaluate(() => [window.was, document.querySelector('.lines').scrollTop])
    check('the list is where it was', tops[0] > 100 && tops[0] === tops[1], tops)
    await page.click('.menu')
    await page.waitForSelector('#feeds .place')
    check('feeds cover the list', await page.isVisible('#feeds') && !await page.isVisible('#list'))
  })

  await part('full article', async () => {
    await page.goto(B + '/feed/1/article/' + await page.evaluate(async () => {
      const text = await (await fetch('/feed/1?show=all')).text()
      return text.match(/id="a(\d+)"/)[1]
    }) + '?show=all')
    check('the feed has only a part', !(await page.textContent('article .text')).includes('whole story'))
    await page.click('#article button:text-is("Full article")')
    await page.waitForSelector('#article [data-wait]')
    await page.waitForSelector('#article a:has-text("own text")', { timeout: 15000 })
    const text = await page.textContent('article .text')
    check('the whole article comes, without its title again', text.includes('whole story') && !text.includes('Imprint') && !text.includes('birds 0'))
    await page.click('#article a:has-text("own text")')
    await page.waitForSelector('#article a:text-is("Full article")')
    check('and the feed\'s text again', !(await page.textContent('article .text')).includes('whole story'))
    await page.goto(B + '/all?q=%22birds+3%22&show=all')
    await lines.first().click()
    await page.click('#article button:text-is("Full article")')
    await page.waitForSelector('#article .problem', { timeout: 15000 })
    check('a page that is gone says so', (await page.textContent('#article .problem')).includes('does not exist (404)'))
    await page.goto(B + '/settings/feeds')
    await page.locator('#feed1 .switch').click()
    await page.waitForSelector('#feed1 .switch[aria-checked=true]')
    await page.locator('#feed1 .switch').click()
    await page.waitForSelector('#feed1 .switch[aria-checked=false]')
  })

  await part('app passwords', async () => {
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: B })
    await page.goto(B + '/settings')
    const before = await page.locator('.app').count()
    await page.fill('#app', 'My phone')
    await page.click('text=Create password')
    const password = await page.textContent('.fresh code')
    check('an app password looks like one', /^([a-z2-9]{4}-){4}[a-z2-9]{4}$/.test(password), password)
    await page.click('.copy')
    await page.waitForSelector('.copy:text-is("Copied")')
    check('it is copied', await page.evaluate(() => navigator.clipboard.readText()) === password)
    await page.click('.fresh >> text=Done')
    await page.waitForURL(B + '/settings')
    check('it is shown only once', await page.locator('.fresh').count() === 0 && await page.locator('.app').count() === before + 1)
    await page.locator('.app', { hasText: 'My phone' }).locator('summary').click()
    await page.click('.app details[open] button')
    await page.waitForLoadState()
    check('it is revoked', await page.locator('.app').count() === before)
  })

  await part('files of feeds', async () => {
    await page.goto(B + '/settings/import')
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('text=Download my feeds')])
    const text = await (await download.createReadStream()).toArray().then((x) => Buffer.concat(x).toString())
    check('the download has the feeds', download.suggestedFilename() === 'feeds.opml' && text.includes('birds.xml') && text.includes('text="Animals"'), text.slice(0, 400))
    const send = async (content) => {
      const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('text=Upload OPML file')])
      await Promise.all([page.waitForEvent('load'), chooser.setFiles({ name: 'f.opml', mimeType: 'text/xml', buffer: Buffer.from(content) })])
    }
    await send(text)
    check('known feeds stay', (await page.textContent('#opml [role=status]')).includes('You already follow'), await page.textContent('#opml'))
    quiet = false
    await send('hello')
    check('another file is refused', (await page.textContent('#opml [role=alert]')) === 'This is not an OPML file.')
    await page.goto(B + '/settings/import')
    quiet = true
  })

  await part('importing', async () => {
    const start = async (key) => {
      await page.fill('#address', 'http://127.0.0.1:8098')
      await page.fill('#key', key)
      await page.click('text=Check Miniflux')
    }
    await start('wrong')
    await page.waitForSelector('#import [role=alert]', { timeout: 15000 })
    check('a wrong key is told', (await page.textContent('#import [role=alert]')) === 'Miniflux does not know this API key.')
    await start('trialkey')
    await page.waitForSelector('text=Import the other 3 feeds', { timeout: 15000 })
    check('the check tells what it found', (await page.textContent('#import p')) === 'Found 5 feeds in 3 folders, and 1,500 articles.', await page.textContent('#import'))
    await page.click('text=Import the other 3 feeds')
    await page.evaluate(() => { window.same = true })
    await until(() => document.querySelector('#import progress')?.value > 0, undefined, { timeout: 15000 })
    await page.focus('text=Stop import')
    await page.waitForTimeout(2500)
    check('the button keeps the focus', (await page.evaluate(() => document.activeElement.textContent)) === 'Stop import')
    await page.waitForSelector('text=Import finished', { timeout: 30000 })
    check('the page was never loaded again', await page.evaluate(() => window.same))
    check('everything is counted', (await page.textContent('#import .top .soft')) === '902', await page.textContent('#import'))
    await page.goto(B + '/settings/feeds')
    check('the feeds are followed', await page.locator('.feed', { hasText: '/m' }).count() === 3)
    for (const row of ['m1.xml', 'm2.xml', 'm3.xml']) {
      const feed = page.locator('.feed', { hasText: row })
      await feed.locator('summary', { hasText: 'Unsubscribe' }).click()
      await feed.locator('button:has-text("Unsubscribe")').click()
      await page.waitForLoadState()
    }
  })

  check('no errors in the console', noise.length === 0, noise)
  await context.close()

  await part('without JavaScript', async () => {
    const context = await browser.newContext({ javaScriptEnabled: false })
    const page = await context.newPage()
    page.setDefaultTimeout(4000)
    await page.goto(B + '/feed/1')
    const n = Number(await page.textContent('[data-place="/feed/1"] .count'))
    await page.locator('#list .line.unread').first().click()
    await page.click('#article .mark')
    check('marking works', Number(await page.textContent('[data-place="/feed/1"] .count')) === n - 1)
    const star = await page.getAttribute('#article .star', 'aria-label')
    await page.click('#article .star')
    check('starring works', await page.getAttribute('#article .star', 'aria-label') !== star)
    await page.click('.glass')
    await page.fill('input[name=q]', 'birds')
    await page.press('input[name=q]', 'Enter')
    check('searching works', await page.locator('#list mark').count() > 0)
    await page.goto(B + '/add')
    await page.fill('#site', 'http://127.0.0.1:8099/')
    await page.click('text=Find feeds')
    await page.waitForSelector('legend', { timeout: 15000 })
    await page.click('text=Subscribe')
    await page.waitForSelector('#list .line', { timeout: 15000 })
    check('subscribing works', (await page.textContent('#list h1')) === 'Bikes')
    await page.goto(B + '/settings/feeds')
    const row = page.locator('.feed', { hasText: 'bikes.xml' })
    await row.locator('select').selectOption({ label: 'Animals' })
    await row.locator('text=Move').click()
    check('moving works', await page.locator('.group:has(h2:text-is("Animals"))').locator('.feed').count() === 2)
    await row.locator('summary', { hasText: 'Unsubscribe' }).click()
    await row.locator('button:has-text("Unsubscribe")').click()
    check('leaving works', await page.locator('.feed').count() === 2)
    await context.close()
  })
  return failed
}
