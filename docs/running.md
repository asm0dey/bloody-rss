# Running Reader

`mise run build` makes `build/reader`. `reader serve` runs the website and starts the two helpers it needs: `work`, which
checks feeds, and `find`, which looks for the feeds of a new address. SIGTERM stops all three, with exit code 0. Any other end has exit code 1.

On your own computer `mise run dev` is enough: everybody is the user `dev`, without a sign-in.

## Settings

All settings are environment variables. A wrong one stops the start with a message.

| Name | Needed | Meaning |
|---|---|---|
| `READER_URL` | yes | Address of the site as browsers see it, such as `https://news.example`, without a path. Changes sent from any other site are refused. |
| `READER_DATA` | yes | Folder for the databases `reader.db` and `search.db`. |
| `READER_PROXY_SECRET` | yes | At least 32 characters, known only to Reader and the proxy. `openssl rand -hex 32` makes one. |
| `READER_LISTEN` | no, `127.0.0.1:8080` | IPv4 address and port. |
| `READER_STATIC` | no, `static` | Folder with the styles, script, font and icon. |
| `READER_LOGOUT_URL` | no | Where "Sign out" leads, such as `https://auth.example/logout`. Without it there is no such link. |
| `READER_ADMIN_GROUP` | no, `admins` | People in this Authelia group see the "People" page. |
| `READER_PRIVATE_HOSTS` | no | Hosts inside your own network that may be read as feeds, separated by commas. All other private addresses are refused. |
| `READER_DEV_USER` | no | Signs everybody in as this user. Only for development, and only on `127.0.0.1`. |

## Behind openresty and Authelia

Reader has no passwords for the website. It believes these headers, but only when `X-Reader-Proxy` holds the secret:

| Header | Meaning |
|---|---|
| `Remote-User` | Who it is. The first visit creates the account. |
| `Remote-Name` | Name shown in Settings. |
| `Remote-Groups` | Groups, separated by commas. |
| `X-Reader-Proxy` | The secret. |

**The proxy must set all four itself on every request**, so that nothing a visitor sends in them gets through. `proxy_set_header`
does that: it replaces the visitor's header, and leaves it out when the new value is empty.

`authelia-location.conf` is the file from [Authelia's nginx guide](https://www.authelia.com/integration/proxies/nginx/).

```nginx
server {
    listen 443 ssl;
    server_name news.example;
    include snippets/ssl.conf;
    include snippets/authelia-location.conf;

    location / {
        auth_request /internal/authelia/authz;
        auth_request_set $user $upstream_http_remote_user;
        auth_request_set $name $upstream_http_remote_name;
        auth_request_set $groups $upstream_http_remote_groups;
        auth_request_set $redirection_url $upstream_http_location;
        error_page 401 =302 $redirection_url;

        proxy_set_header Host $host;
        proxy_set_header Remote-User $user;
        proxy_set_header Remote-Name $name;
        proxy_set_header Remote-Groups $groups;
        proxy_set_header X-Reader-Proxy "the value of READER_PROXY_SECRET";
        proxy_pass http://127.0.0.1:8080;
    }
}
```

- Keep all `proxy_set_header` lines in this one block. nginx ignores those of the outer block as soon as an inner one has its own.
- The file now holds a secret, so only root should be able to read it.
- Do not add an Authelia rule with `bypass` for this site. Reader would answer "You are not signed in."

## Is it well?

`http://127.0.0.1:8080/healthz` needs no sign-in. It answers 200 with the state of the database and the seconds since the feed
checker last reported, or 503 if the database does not answer or the checker is more than 30 minutes late.
