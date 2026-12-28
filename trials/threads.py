"""Reader under load: slow requests must not hold up pages, and many writers must not lose anything.

Usage: threads.py FOLDER READER [one]   (an empty folder, the release binary, whether it gets only one processor)
"""
import concurrent.futures as cf, http.client, os, signal, socket, sqlite3, struct, subprocess, sys, threading, time

folder, reader = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
ONE = sys.argv[3:] == ['one']
PORT, STUCK = (18097, 18098) if ONE else (18087, 18088)
URL = 'https://news.example'
problems = []


def blake3(data):
    """Only for up to 64 bytes. Reader keeps such hashes of passwords and sessions."""
    iv = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
    m = list(struct.unpack('<16I', data.ljust(64, b'\0')))
    v = iv + iv[:4] + [0, 0, len(data), 1 | 2 | 8]
    def g(a, b, c, d, x, y):
        for value, r1, r2 in ((x, 16, 12), (y, 8, 7)):
            v[a] = (v[a] + v[b] + value) & 0xffffffff
            v[d] = ((v[d] ^ v[a]) >> r1 | (v[d] ^ v[a]) << 32 - r1) & 0xffffffff
            v[c] = (v[c] + v[d]) & 0xffffffff
            v[b] = ((v[b] ^ v[c]) >> r2 | (v[b] ^ v[c]) << 32 - r2) & 0xffffffff
    for _ in range(7):
        for i, (a, b, c, d) in enumerate(((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15), (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14))):
            g(a, b, c, d, m[2 * i], m[2 * i + 1])
        m = [m[i] for i in (2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8)]
    return struct.pack('<8I', *(v[i] ^ v[i + 8] for i in range(8))).hex()


assert blake3(b'abc') == '6437b3ac38465133ffb63b75273a8db548c558465d79db03fd359c6cd5bd9d85'


def check(what, fine, more=''):
    print('ok  ' if fine else 'BAD ', what, more, flush=True)
    if not fine:
        problems.append(what)


def ask(method, path, headers=None, body=None, limit=40):
    started = time.monotonic()
    try:
        c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=limit)
        c.request(method, path, body, headers or {})
        r = c.getresponse()
        text = r.read()
        c.close()
        return r.status, time.monotonic() - started, text
    except OSError as e:
        return 0, time.monotonic() - started, str(e).encode()


def worst(times):
    return f'worst {max(times) * 1000:.0f} ms'


# Accepts connections and never says anything.
stuck = socket.create_server(('127.0.0.1', STUCK), backlog=100)
silent = []
threading.Thread(target=lambda: [silent.append(stuck.accept()) for _ in iter(int, 1)], daemon=True).start()

env = {'PATH': os.environ['PATH'], 'READER_DATA': folder, 'READER_URL': URL, 'READER_SECRET_KEY': '00' * 32, 'READER_LISTEN': f'127.0.0.1:{PORT}', 'READER_STATIC': 'static',
       'READER_PRIVATE_HOSTS': '127.0.0.1', 'READER_MAX_FEEDS': '10', 'READER_MAX_STARS': '450', 'READER_OIDC_ISSUER': f'https://127.0.0.1:{STUCK}', 'READER_OIDC_CLIENT_ID': 'reader', 'READER_OIDC_CLIENT_SECRET': 'x'}
log = open(f'{folder}/log', 'w')
server = subprocess.Popen([reader, 'serve'], env=env, stderr=log, stdout=log, preexec_fn=lambda: os.sched_setaffinity(0, {0} if ONE else os.sched_getaffinity(0)))
for _ in range(100):
    if ask('GET', '/healthz')[0]:
        break
    time.sleep(0.05)
db = sqlite3.connect(f'{folder}/reader.db', timeout=10)
db.executescript(f"""
INSERT INTO users(id, name) VALUES(1, 'ann');
INSERT INTO sessions VALUES('{blake3(b'session')}', 1, 0, 9999999999);
INSERT INTO app_passwords(user_id, name, hash, created) VALUES(1, 'Phone', '{blake3(b'phone')}', 0);
INSERT INTO feeds(id, url, title, next_check) VALUES(1, 'https://e.org/1', 'One', 9999999999);
INSERT INTO subscriptions(user_id, feed_id) VALUES(1, 1);
WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 800)
INSERT INTO entries(id, feed_id, key, link, title, author, published, snippet, image, audio, minutes, hash, first_seen, last_seen, revision)
  SELECT i, 1, i, 'https://e.org/' || i, 'T' || i, '', i, '', '', '', 1, i, 1, 1, 1 FROM n;
INSERT INTO unread(user_id, entry_id, feed_id, published) SELECT 1, id, 1, id FROM entries;
""")
db.commit()
cookie = {'Cookie': '__Host-reader=session'}
form = {**cookie, 'Origin': URL, 'Content-Type': 'application/x-www-form-urlencoded'}
phone = {'Authorization': 'GoogleLogin auth=phone', 'Content-Type': 'application/x-www-form-urlencoded'}
pool = cf.ThreadPoolExecutor(64)


def add(n):
    return pool.submit(ask, 'POST', '/reader/api/0/subscription/quickadd', phone, f'quickadd=http://127.0.0.1:{STUCK}/{n}')


check('a page opens', ask('GET', '/all', cookie)[0] == 200)
check('a phone may in', ask('GET', '/reader/api/0/token', phone)[0] == 200)

# 1. Slow and quick requests in the same moment, five times.
slow, together = [], []
for turn in range(5):
    slow.append(add(turn))
    together += [pool.submit(ask, 'GET', '/all', cookie) for _ in range(8)]
    time.sleep(0.1)
together = [f.result() for f in together]
check('pages that come together with slow requests', all(r[0] == 200 for r in together) and max(r[1] for r in together) < 0.5, worst([r[1] for r in together]))

# 2. All places for slow requests are taken.
busy = [ask('GET', '/sign-in'), ask('GET', '/sign-in')] + [add(9).result()]
check('the next slow ones are told at once', all(r[0] == 503 and r[1] < 0.5 for r in busy), str([(r[0], round(r[1], 3)) for r in busy]))
pages = [ask('GET', '/all', cookie) for _ in range(50)]
check('50 pages meanwhile', all(r[0] == 200 for r in pages) and max(r[1] for r in pages) < 0.1, worst([r[1] for r in pages]))
done = [f.result() for f in slow]
check('the phones get an answer in the end', all(r[0] == 200 and b'too long' in r[2] for r in done), str([round(r[1], 1) for r in done]))
asked = pool.submit(ask, 'GET', '/sign-in')

# 3. Eight writers, and somebody whose provider is stuck.
end, counts, bad = time.monotonic() + 8, [0] * 8, []
def write(k):
    while time.monotonic() < end:
        n = counts[k] % 100 + 100 * k + 1
        value = 1 - counts[k] // 100 % 2
        r = ask('POST', '/star' if k % 2 else '/read', form, f'id={n}&value={value}')
        if r[0] != 303:
            bad.append((r[0], r[2][-300:]))
        counts[k] += 1
        if counts[k] >= 5000:
            return
list(pool.map(write, range(8)))
asked = asked.result()
check('a provider that is stuck gives a sentence', asked[0] == 502 and b'does not answer' in asked[2] and asked[1] < 12, f'after {asked[1]:.1f} s')
check('eight writers at once', not bad, f'{sum(counts)} changes, {len(bad)} failed {bad[:1]}')
def on(c):
    """How many of its 100 articles a writer left switched on after c changes."""
    rounds, rest = divmod(c, 100)
    return rest if rounds % 2 == 0 else 100 - rest
stars = db.execute('SELECT count(*) FROM starred').fetchone()[0]
unread = db.execute('SELECT count(*) FROM unread').fetchone()[0]
check('no change was lost', stars == sum(on(counts[k]) for k in (1, 3, 5, 7)) and unread == 800 - sum(on(counts[k]) for k in (0, 2, 4, 6)), f'{stars} stars, {unread} unread')

# 4. Many at once at the limits.
asked = [pool.submit(ask, 'POST', '/subscribe', form, f'url=http://127.0.0.1:{STUCK}/race/{n}') for n in range(40)]
got = sorted(f.result()[0] for f in asked)
feeds = db.execute('SELECT count(*) FROM subscriptions').fetchone()[0]
check('nobody gets past the limit of feeds', feeds == 10 and got == [303] * 9 + [409] * 31, f'{feeds} feeds')
asked = [pool.submit(ask, 'POST', '/star', form, f'id={n}&value=1') for n in range(1, 801)]
got = {f.result()[0] for f in asked}
stars = db.execute('SELECT count(*) FROM starred').fetchone()[0]
check('nobody gets past the limit of stars', stars == 450 and got == {303, 409}, f'{stars} stars')

# 5. Stopping while phones wait.
slow = [add(n) for n in range(20, 25)]
time.sleep(1)
started = time.monotonic()
server.send_signal(signal.SIGTERM)
try:
    code = server.wait(19)
except subprocess.TimeoutExpired:
    code = 'still running'
    server.kill()
check('it stops in time', code == 0, f'{code} after {time.monotonic() - started:.1f} s')
log.close()
said = open(f'{folder}/log').read()
check('the log has no trouble', 'database' not in said and 'thread' not in said, said[-600:])
print('good' if not problems else f'BAD: {problems}')
sys.exit(bool(problems))
