// Makes the pages quicker: articles and lists change in place, keys work, and times are local.
// Everything here also works without it, with links and forms.
(() => {
  const root = document.documentElement, panes = document.querySelector('.panes')
  const one = (s, from = document) => from.querySelector(s), all = (s, from = document) => [...from.querySelectorAll(s)]
  root.classList.add('js')

  const local = (from) => {
    const now = new Date()
    for (const t of all('time:not([title])', from)) {
      const d = new Date(t.dateTime), year = d.getFullYear() === now.getFullYear() ? undefined : 'numeric'
      const clock = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
      t.title = d.toLocaleString('en-GB', { dateStyle: 'full', timeStyle: 'short' })
      t.textContent = d.toDateString() === now.toDateString() ? clock : `${d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year })}, ${clock}`
    }
  }
  local(document)

  // Wide code and tables scroll, also with the keyboard.
  const reach = () => { for (const e of all('.text pre, .text table')) if (e.scrollWidth > e.clientWidth) e.tabIndex = 0 }
  reach()

  // The button next to a folder choice is only needed after a change.
  document.addEventListener('change', (e) => { if (e.target.matches('.move select')) e.target.form.classList.add('changed') })

  // Browsers only let a page copy over https, or on this computer.
  const copy = one('.copy')
  if (copy && navigator.clipboard) {
    copy.hidden = false
    copy.addEventListener('click', () => navigator.clipboard.writeText(one('.fresh code').textContent).then(() => { copy.textContent = 'Copied' }, () => { copy.hidden = true }))
  }

  // One button that opens the file dialog and then sends the file.
  const upload = one('.upload')
  if (upload) {
    const file = one('input', upload)
    one('button', upload).addEventListener('click', (e) => { e.preventDefault(); file.value = ''; file.click() })
    file.addEventListener('change', () => {
      if (!file.files.length) return
      if (file.files[0].size > 1048576) one('button', upload).textContent = 'Larger than 1 MB. Choose another file'
      else upload.submit()
    })
  }

  // A running import, or a check of Karakeep: only its own part of the page changes.
  const progress = one('#import, #keep')
  if (progress?.hasAttribute('data-again')) {
    const heard = document.body.appendChild(Object.assign(document.createElement('p'), { className: 'hidden' }))
    heard.setAttribute('role', 'status')
    const next = () => setTimeout(async () => {
      try {
        const r = await fetch(location.pathname, { redirect: 'manual' })
        // The visit has ended.
        if (r.type === 'opaqueredirect') return location.reload()
        if (r.ok) {
          const now = one('#' + progress.id, new DOMParser().parseFromString(await r.text(), 'text/html'))
          // Somebody may be about to press the button, so it stays while it is the same.
          const focused = progress.contains(document.activeElement), title = one('strong', progress)?.textContent
          progress.innerHTML = now.innerHTML
          if (focused) one('button, a', progress)?.focus({ preventScroll: true })
          const head = one('strong, p', progress)?.textContent
          if (head !== title) heard.textContent = head
          if (!now.hasAttribute('data-again')) return
        }
      } catch { /* Reader may be starting again. */ }
      next()
    }, 2000)
    next()
  }
  if (!panes) return

  const say = document.body.appendChild(document.createElement('div'))
  say.id = 'say'
  say.setAttribute('role', 'status')
  say.setAttribute('aria-live', 'polite')
  let silence
  const tell = (text) => {
    say.textContent = text
    clearTimeout(silence)
    silence = setTimeout(() => { say.textContent = '' }, 8000)
  }

  // Errors carry a sentence for the visitor.
  const ask = async (url, options) => {
    let r
    try { r = await fetch(url, { redirect: 'manual', ...options }) } catch (e) {
      if (e.name === 'AbortError') throw e
      throw Error('Reader does not answer. Try again in a moment.')
    }
    // The visit has ended. The whole page goes to the sign-in and comes back.
    if (r.status === 401) {
      location.assign(options?.method ? location : url)
      throw new DOMException('', 'AbortError')
    }
    if (r.status === 404) throw Error('This is gone. Load the page again.')
    if (r.status === 409) throw Error(await r.text())
    if (!r.ok) throw Error('That did not work. Try again.')
    return r.text()
  }
  const failed = (e) => { if (e.name !== 'AbortError') tell(e.message) }

  // Lists wait for changes that are on their way, so that their numbers are right.
  let sent = Promise.resolve()
  const send = (action, fields) => {
    const work = ask(action, { method: 'POST', headers: { 'X-Pane': 'none' }, body: new URLSearchParams(fields), keepalive: true })
    sent = Promise.allSettled([sent, work])
    return work
  }

  // Read marks and numbers.
  const kept = new Set()
  const add = (place, n) => {
    const row = one(`[data-place="${place}"]`)
    if (!row) return
    const count = one('.count', row) || row.appendChild(Object.assign(document.createElement('span'), { className: 'count' }))
    const next = Math.max(0, Number(count.textContent) + n)
    if (next) { count.textContent = next; row.hidden = false } else count.remove()
    const small = one('#list header small')
    if (small && row.hasAttribute('aria-current')) small.textContent = `${next} unread`
  }
  const mark = (id, read) => {
    const line = document.getElementById('a' + id), article = one(`#article article[data-id="${id}"]`), button = article && one('#article .mark')
    const was = button ? one('[name=value]', button.form).value === '0' : line && !line.classList.contains('unread')
    if (was === read || !line && !button) return false
    if (line) line.classList.toggle('unread', !read)
    if (button) {
      one('[name=value]', button.form).value = read ? '0' : '1'
      button.textContent = read ? 'Keep unread' : 'Mark as read'
    }
    const feed = '/feed/' + (line || article).dataset.feed, row = one(`[data-place="${feed}"]`)
    if (row) for (const place of [feed, row.dataset.folder, '/all']) add(place, read ? -1 : 1)
    return true
  }
  const setRead = (ids, read) => {
    const changed = ids.filter((id) => mark(id, read))
    if (!changed.length) return
    send('/read', [['value', read ? '1' : '0'], ...changed.map((id) => ['id', id])]).catch((e) => {
      for (const id of changed) mark(id, !read)
      failed(e)
    })
  }
  const star = (on) => {
    const button = one('#article .star'), name = on ? 'Remove star' : 'Add star'
    button.classList.toggle('on', on)
    button.title = name
    button.setAttribute('aria-label', name)
    one('[name=value]', button.form).value = on ? '0' : '1'
  }

  // Panes.
  const article = (url) => (url.pathname.match(/\/article\/(\d+)$/) || [])[1]
  // What the list depends on.
  const list = (url) => url.pathname.replace(/\/article\/\d+$/, '') + '?' + ['show', 'q'].map((k) => url.searchParams.get(k) ?? '-').join('&')
  const pane = (name, url, signal) => ask(url, { headers: { 'X-Pane': name }, signal })
  const fill = (name, html) => {
    const place = document.getElementById(name), focused = place.contains(document.activeElement), old = one('.places', place)?.scrollTop
    place.innerHTML = html
    local(place)
    if (old) one('.places', place).scrollTop = old
    if (focused) one('[aria-current]', place)?.focus({ preventScroll: true })
  }
  let shown = new URL(location), going = new AbortController(), again, page, scrolled = 0
  const wait = () => {
    clearTimeout(again)
    if (one('#list [data-again]')) again = setTimeout(() => reload().catch(failed), 2000)
  }
  // The full article, as soon as it is there. The visitor may be reading, so nothing moves.
  const watch = () => {
    clearTimeout(page)
    if (!one('#article [data-wait]')) return
    page = setTimeout(async () => {
      const at = shown
      try {
        const sheet = await pane('article', at)
        if (at !== shown || !one('#article [data-wait]')) return
        const top = one('article').scrollTop
        fill('article', sheet)
        reach()
        one('article').scrollTop = top
        if (!one('#article [data-wait]')) tell(one('#article .problem') ? one('#article .problem').firstChild.textContent : 'This is the full article.')
      } catch (e) { failed(e) }
      watch()
    }, 2000)
  }
  // The way of a link to Karakeep. Only the button and its line change.
  let link
  const follow = async () => {
    clearTimeout(link)
    const at = shown
    try {
      const box = document.createElement('div')
      box.innerHTML = await pane('article', at)
      if (at !== shown) return
      const button = one('#article .save'), now = one('.save', box), line = one('#article .saved')
      if (!button || !now) return
      for (const k of ['class', 'title', 'aria-label']) button.setAttribute(k, now.getAttribute(k))
      const text = one('.saved', box).innerHTML
      if (line.innerHTML !== text) {
        // "Try again" goes away.
        if (line.contains(document.activeElement)) button.focus({ preventScroll: true })
        line.innerHTML = text
      }
    } catch (e) { failed(e) }
    if (at === shown) saving()
  }
  const saving = () => {
    clearTimeout(link)
    if (one('#article [data-saving]')) link = setTimeout(follow, 1000)
  }
  // The list and the feeds as they are now. The article stays.
  const reload = async () => {
    const at = list(shown)
    await sent
    const [lines, feeds] = await Promise.all([pane('list', shown), pane('feeds', shown)])
    if (at !== list(shown)) return
    fill('list', lines)
    fill('feeds', feeds)
    ready()
  }
  const ready = () => {
    const more = one('.more')
    if (more) end.observe(more)
    wait()
  }

  const show = async (url, { push = true, fresh = false } = {}) => {
    going.abort()
    going = new AbortController()
    const { signal } = going, id = article(url), other = fresh || list(url) !== list(shown)
    if (other) await sent
    const [sheet, lines, feeds] = await Promise.all([id && pane('article', url, signal), other && pane('list', url, signal), other && pane('feeds', url, signal)])
    if (signal.aborted) return
    if (push) history.pushState(null, '', url)
    shown = url
    if (other) {
      fill('list', lines)
      fill('feeds', feeds)
      kept.clear()
      scrolled = 0
      one('#list [autofocus]')?.focus()
    }
    // A pane that a phone hides forgets where it was scrolled to.
    if (one('.lines')?.clientHeight) scrolled = one('.lines').scrollTop
    panes.className = 'panes on-' + (id ? 'article' : url.searchParams.get('pane') === 'feeds' ? 'feeds' : 'list')
    if (!other && scrolled) one('.lines').scrollTop = scrolled
    for (const l of all('.line[aria-current]')) l.removeAttribute('aria-current')
    if (id) {
      fill('article', sheet)
      reach()
      watch()
      saving()
      const line = document.getElementById('a' + id)
      line?.setAttribute('aria-current', 'true')
      line?.scrollIntoView({ block: 'nearest' })
      one('#article h2').focus({ preventScroll: true })
    } else {
      one('#article').innerHTML = '<p class="hint">Choose an article to read it here.</p>'
    }
    document.title = one(id ? '#article h2' : '#list h1').textContent
    if (other) ready()
  }
  const open = async (url) => {
    await show(url)
    setRead([article(url)], true)
  }

  // More articles near the end of the list.
  let loading
  const more = async () => {
    const link = one('.more')
    if (!link || loading === link) return
    loading = link
    try {
      const html = await pane('more', link.href, going.signal)
      if (!link.isConnected) return
      const box = document.createElement('div')
      box.innerHTML = html
      local(box)
      link.replaceWith(...box.childNodes)
      ready()
    } finally { if (loading === link) loading = undefined }
  }
  const end = new IntersectionObserver((seen) => { if (seen.some((x) => x.isIntersecting)) more().catch(failed) }, { rootMargin: '600px' })

  // Reading on scroll: once a second, everything that left the top.
  let timer
  const passed = () => {
    clearTimeout(timer)
    timer = undefined
    const lines = one('.lines')
    if (!lines) return
    const top = lines.getBoundingClientRect().top
    // A list that is hidden on a phone has no size.
    if (!lines.clientHeight) return
    setRead(all('.line.unread', lines).filter((l) => l.getBoundingClientRect().bottom <= top).map((l) => l.id.slice(1)).filter((id) => !kept.has(id)), true)
  }
  if (panes.hasAttribute('data-scroll')) {
    document.addEventListener('scroll', (e) => { if (e.target.matches?.('.lines') && !timer) timer = setTimeout(passed, 1000) }, true)
    addEventListener('pagehide', () => { if (timer) passed() })
  }

  document.addEventListener('click', (e) => {
    const link = e.target.closest('a')
    if (!link || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || link.target || !panes.contains(link)) return
    const url = new URL(link.href)
    if (url.origin !== location.origin || !/^\/(all|(folder|feed)\/\d+)(\/article\/\d+)?$/.test(url.pathname)) return
    e.preventDefault()
    if (link.matches('.more')) more().catch(failed)
    else if (link.matches('.other')) show(url).catch(failed)
    else if (article(url)) open(url).catch(failed)
    // Back to the list, or to the feeds, keeps the list where it was.
    else show(url, { fresh: !link.matches('.up, .menu') }).catch(failed)
  })

  document.addEventListener('submit', (e) => {
    const form = e.target, action = new URL(form.action).pathname, fields = new FormData(form)
    if (!panes.contains(form)) return
    e.preventDefault()
    if (form.matches('.search')) {
      const url = new URL(form.action)
      url.searchParams.set('q', fields.get('q'))
      show(url, { fresh: true }).then(() => one('#list [name=q]').focus()).catch(failed)
    } else if (action === '/read') {
      const id = fields.get('id'), read = fields.get('value') === '1'
      if (read) kept.delete(id); else kept.add(id)
      setRead([id], read)
    } else if (action === '/star') {
      const on = fields.get('value') === '1', id = fields.get('id')
      star(on)
      send(action, fields).catch((e) => {
        if (one(`#article article[data-id="${id}"]`)) star(!on)
        failed(e)
      })
    } else if (action === '/save') {
      send(action, fields).then(follow).catch(failed)
    } else if (action === '/full') {
      send(action, fields).then(() => show(new URL(fields.get('back'), location))).catch(failed)
    } else if (fields.get('feed') || action === '/read-all') {
      send(action, fields).then(reload).catch(failed)
    } else {
      send(action, fields).then(() => {
        tell('Reader is looking for new articles.')
        setTimeout(() => pane('feeds', shown).then((html) => fill('feeds', html)).catch(failed), 5000)
      }).catch(failed)
    }
  })

  addEventListener('popstate', () => show(new URL(location), { push: false }).catch((e) => { if (e.name !== 'AbortError') location.reload() }))

  const step = async (by) => {
    const lines = all('.line'), at = lines.findIndex((l) => l.hasAttribute('aria-current'))
    if (at < 0 && article(shown)) return one(by > 0 ? '#article a.next' : '#article a.previous')?.click()
    if (by > 0 && at === lines.length - 1) await more()
    const next = all('.line')[at + by]
    if (next) await open(new URL(next.href))
  }
  const keys = {
    j: () => step(1).catch(failed),
    k: () => step(-1).catch(failed),
    s: () => one('#article .star')?.click(),
    b: () => one('#article .save')?.click(),
    m: () => one('#article .mark')?.click(),
    v: () => one('#article .open')?.click(),
    r: () => one('#feeds form[action="/refresh"] button')?.click(),
    A: () => one('form[action="/read-all"] button')?.click(),
    '/': () => { const field = one('#list [name=q]'); if (field) field.focus(); else one('.glass')?.click() },
    '?': () => { location.href = '/settings#keys' }
  }
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.defaultPrevented || e.isComposing || e.target.matches('input, select, textarea') || !Object.hasOwn(keys, e.key)) return
    e.preventDefault()
    keys[e.key]()
  })

  ready()
  watch()
  saving()
  one('.line[aria-current]')?.scrollIntoView({ block: 'nearest' })
  // Loading the page again, or coming back to it, is not opening the article.
  if (article(shown) && performance.getEntriesByType('navigation')[0]?.type === 'navigate') setRead([article(shown)], true)
})()
