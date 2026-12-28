# Sign-in through OpenID Connect

Replaces "Sign-in", "Proof of proxy" and the second port in `2026-12-27-reader-design.md`. Lines with **(call)** are proposals the owner has not discussed.

## Why

Today a proxy asks Authelia about every request and tells Reader who it is. That needs careful proxy rules, and a mistake in them lets anybody be anybody.
People without Authelia cannot use Reader at all. With OpenID Connect the provider keeps passwords, second factors and passkeys, and Reader asks it directly.

**It works when** the owner signs in through their Authelia behind Nginx Proxy Manager without any text under "Advanced", somebody else signs in with Google, and with closed registration a stranger with a Google account does not get in.

**Not wanted:** passwords, second factors or passkeys in Reader; several providers at once; GitHub (it has no OpenID Connect for signing in); refresh tokens; sign-out at the provider.

## Approaches

- **A. A second way beside the proxy headers.** Nothing changes for today's setup, but there are two ways to keep safe.
- **B. Instead of the proxy headers.** Chosen by the owner. One way, a simple proxy, and no header is trusted. Everybody needs a provider.
- **C. oauth2-proxy in front.** No change in Reader, one more container, and the proxy rules stay.

## What a person sees

1. Opening any page without a session leads straight to the provider, and after signing in back to that page.
2. "Sign out" ends the session in Reader and shows a page with a "Sign in" button, so that nobody is signed in again at once. With `READER_LOGOUT_URL` it leads there instead.
3. With closed registration, somebody new who is not on the list reads: "Registration is closed. Ask the admin to add ann@example.com." No account is made.
4. Phones work as today, with app passwords.

## Settings

| Setting | Meaning |
|---|---|
| `READER_OIDC_ISSUER` | Address of the provider, `https` only, such as `https://auth.example.com` or `https://accounts.google.com` |
| `READER_OIDC_CLIENT_ID`, `READER_OIDC_CLIENT_SECRET` | From the provider. The address to return to is `READER_URL` + `/signed-in` |
| `READER_REGISTRATION` | `closed`, the default, or `open` |
| `READER_ALLOWED` | With closed registration: email addresses that may create an account, separated by commas |
| `READER_ADMINS` | Email addresses or `group:admins`. They may always create an account. Empty: nobody is an admin |
| `READER_MAX_FEEDS` | Most feeds for each person who is not an admin. Empty: no limit |
| `READER_MAX_STARS` | Most starred articles for each person who is not an admin. Empty: no limit |

The issuer and the two from the provider are required.
Gone: `READER_PROXY_SECRET`, `READER_ADMIN_GROUP`, `READER_SYNC_LISTEN`. `READER_DEV_USER` stays, only on `127.0.0.1`.

**Registration** is only about new accounts. Open: whoever can sign in at the provider gets one, with Google anybody in the world, with one's own Authelia its users.
Closed: only the addresses on the list. Who has an account already keeps it, also after `open` becomes `closed` or an address leaves the list. **(call)** To shut somebody out, an admin removes
the account under "People"; with closed registration it does not come back unless the address is on the list. The switch is in `.env`, not on a page. **(call)**

An email address counts only if the provider says `email_verified`. Microsoft never does, so it only works with open registration and an admin group, or without an admin.
If registration is closed and both lists are empty, Reader starts and says in the log that nobody new can come in.

## Signing in

1. Reader reads the provider's description, `/.well-known/openid-configuration`, when it is first needed, and keeps it for an hour. The provider may be down when Reader starts.
2. It sends the browser to the provider with `openid profile email`, and `groups` if the provider offers it, a random `state` and `nonce`, and PKCE (S256).
   Those three and the page to return to go into a cookie, encrypted with `READER_SECRET_KEY` and good for ten minutes. So strangers cannot fill the database.
3. Back at `/signed-in`, Reader first compares `state` with the cookie, and `iss` if it is there. Only then does it swap the code for tokens, once.
4. It checks `iss`, `aud`, `azp`, `exp` and `nonce` of the ID token. It does not check the signature: the token comes straight from the provider over HTTPS, and the standard allows that
   (OpenID Connect Core, 3.1.3.7). So Reader needs no RSA. A token never comes from the browser.
5. Name, email and groups come from the provider's userinfo address, because Authelia sends them only there. Its `sub` must be that of the ID token.

All calls go through curl as for Karakeep: certificates checked, no redirects, secrets through stdin, at most 10 seconds each, and limits of size. The provider is the administrator's choice,
so it may have a private address without being in `READER_PRIVATE_HOSTS`. **(call)**

## Accounts

- People are recognised by the provider's fixed id (`sub`), a new column in `users`. The name in Reader, also for phones, is `preferred_username`, or else the email address, and stays as it was at the first visit.
- If the name belongs to somebody else already, signing in is refused with a sentence.
- An account of version 0.1 has no `sub`. The first person who signs in with exactly its name gets it, so nothing has to be moved. **(call)** They must be allowed to
  have an account, as for a new one, because some providers let people choose their names. (Changed after the review.)

## Limits

Feeds and stars are what grows without end: other articles are deleted after 90 or 180 days. The limits are the same for everybody but admins, who have none. **(call)**

- They hold wherever a feed or star is added: on the page, from an OPML file and on a phone.
- At the limit a page says so: "You follow 100 feeds, the most that this Reader allows. Unsubscribe from one first." An OPML file adds as many as fit, and says how many were left out.
- A phone gets a refusal for a feed. A star too many is not kept, and the next sync takes it away on the phone, because an error there could make the app try again for ever. **(call)**
- Who has more already, as after a lower limit, keeps them and cannot add any.
- Settings shows people how much they have used, such as "12 of 100 feeds". The People page shows feeds and stars of everybody.
- An app password does not say who is an admin, so `users` remembers it from the last sign-in. It counts for limits only: a phone still cannot do anything as an admin.

## Sessions

- A random token of 256 bits in the cookie `__Host-reader`: `Secure`, `HttpOnly`, `SameSite=Lax`. The database keeps only its hash.
- It ends seven days after signing in, however much it is used. Then the browser goes through the provider again, which nobody notices who is still signed in there.
  So somebody removed at the provider is out of the website after seven days at most, and at once when an admin removes the account. **(call)**
- Who is an admin is decided when signing in. After a change of the issuer or `READER_ADMINS` all sessions end.
- App passwords work until an admin removes the account, as today.
- Changing requests still need the right `Origin`. The page to return to is only ever a path of this site. Without a session a form answers 401 with a link, and does nothing.

## One port

Reader needed a second port because the proxy had to let phones past Authelia. Now Reader decides itself, so phone sync moves to the port of the website, and the process `reader sync` goes. **(call)**
Phone addresses accept only app passwords, never the cookie, and all other pages only the cookie. The proxy needs no rules: one host, one port.

Blood's web server answers one request after the other. A phone that adds a feed waits up to 20 seconds, and a provider can be slow, so nobody else would get a page meanwhile.
So one thread takes connections and eight others answer them, each request with its own connection to the database. At most three may wait for the provider and two for a new feed, so that phones keep nobody from signing in; the next one reads "Reader is busy. Try again in a moment."
Tried on 2026-12-28 with five slow requests under way: pages come in under 30 ms, also with one processor. Eight threads that each take connections themselves were tried first: a page waited 20 s there, because a thread takes several connections at once and answers them in order.

## What gets riskier

Strangers reach Reader itself: the redirect, `/signed-in`, `/healthz`, the styles and the phone addresses. Before, only the phone addresses. Every page answers with the redirect before it reads the database for more than the session, and unknown addresses are answered without the database.
Bodies are at most 1.2 MB and connections at most 256, so that strangers cannot fill the memory of the container.
Blood's cryptography is unaudited. Here it makes random tokens, hashes and the encrypted cookie; HTTPS stays with curl and the proxy.

With open registration every stranger can make the server fetch and keep feeds. So set both limits then; Reader starts without them, but says so in the log. The number of accounts is not limited, nor how often somebody looks for feeds. **(call)**

## Checks

- Tests with a made-up provider: wrong or missing `state`, `nonce`, `iss`, `aud`, `exp`, `sub`; a code used twice; an unverified email; open and closed registration, with and without an account, on and off the list; one feed and one star too many on the page, from OPML and on a phone; a foreign return page; a name that is taken; headers such as `Remote-User`, which must do nothing.
- A trial with the real Authelia behind the real Nginx Proxy Manager and behind openresty, in place of `trials/proxy`, and a person in a browser.
- The owner tries Google, because that needs their account there.

## Release and documents

Version 0.2.0. `docs/running.md` and `docs/going-live.md` get the setup of Authelia's provider, Google, and a plain proxy host. `deploy/npm.conf`, `reader.conf` and `reader-sync.conf` go.
`deploy/compose.override.yaml` stays.
