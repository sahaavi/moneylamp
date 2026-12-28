# Running Moneylamp

- [On your phone and other devices](#on-your-phone-and-other-devices)
- [Backups](#backups)
- [Update](#update)
- [Settings](#settings)
- [A second copy on one computer](#a-second-copy-on-one-computer)
- [When something is wrong](#when-something-is-wrong)

## On your phone and other devices

Out of the box only your own computer can open Moneylamp. Do not open its port to your network or the internet:
your password would travel unprotected. Put one of these in front. Both give you a secure `https` address.

**A private network (easiest).** [Tailscale](https://tailscale.com) connects your own devices and nobody else.
Install it on the computer that runs Moneylamp and on your phone. Then, on the computer:

```bash
tailscale serve --bg 8080
```

It prints an address such as `https://desk.example.ts.net`.

**Your own domain.** On a server, [Caddy](https://caddyserver.com) gets the certificate by itself. The whole
`Caddyfile`:

```
money.example.com {
	reverse_proxy 127.0.0.1:8080
}
```

**Then tell Moneylamp its address.** Make a file named `compose.override.yaml` next to `compose.yaml`:

```yaml
services:
  app:
    environment:
      APP_URL: https://desk.example.ts.net
      TRUSTED_PROXY_COUNT: 1
```

```bash
docker compose up -d
```

If nobody has an account yet, the first person now needs a link that only you can see:

```bash
docker compose logs app
```

Then connect your agents again, so they use the new address.

On the phone, open the address and choose "Add to home screen". There you look, and add things by hand. Logging by talking
still happens on a computer, with an agent such as Claude Code.

## Backups

Every day Moneylamp saves everything in one file. It keeps 14 days, the first of each month, and those from before the
last three updates. **Settings** shows the day of the last one.

They are on the same disk as the app, so take a copy now and then. This puts them in the folder `backups`:

```bash
docker compose cp app:/data/backups .
```

Anyone who has such a file can read your finances. Keep it where only you can get to it.

**Put one back.** On a new computer, install Moneylamp, then copy the file in and restore it:

```bash
docker compose cp ./backups/backup-2026-12-26.zip app:/data/backups/
```
```bash
docker compose exec app python manage.py restore backup-2026-12-26.zip
```

Everybody signs in again, and connects their agents again. If the app is already in use, add `--replace`. It saves
what is there first. A backup from an older version fits every newer one.

Save one right now with `docker compose exec app python manage.py backup`.

## Update

```bash
git pull && docker compose up -d --build
```

It saves everything before it changes the database. To go back, install the older version again and restore the file
that starts with `before-update`.

You get finished versions, because the README takes the branch `release`. `main` is where the next one is made. On `main` by
accident? Run `git fetch && git switch release` once. What is new: [Releases](https://github.com/sahaavi/moneylamp/releases).

## Settings

All are optional. They go under `environment` in `compose.override.yaml`, as above. Only `PORT` goes in a file named `.env`
next to `compose.yaml`.

| Name | What it is | Without it |
|---|---|---|
| `APP_URL` | The address people open | `http://localhost:8080` |
| `TRUSTED_PROXY_COUNT` | How many proxies of yours stand in front | `0` |
| `HSTS_SECONDS` | With an `https` address: how long browsers refuse to open it without `https` | `0` |
| `PORT` | The port on your computer | `8080` |

Another port for the only copy? Put this in `.env`:

```
PORT=8090
APP_URL=http://localhost:8090
```

## A second copy on one computer

For example one that you use, and one to try things or to work on the code. Docker tells copies apart by their name, not
by their folder, and every copy is named `moneylamp`. **Two copies with the same name share their data, and
`docker compose down -v` in one folder deletes the data of both.**

So before you start the second one, put this in a `compose.override.yaml` in its folder:

```yaml
name: moneylamp-second
services:
  app:
    image: moneylamp-second:local
    environment:
      APP_URL: http://localhost:8090
    ports: !override ["127.0.0.1:8090:8000"]
```

Look before you start it. The first line of this must be `name: moneylamp-second`:

```bash
docker compose config
```

## When something is wrong

| What you see | What to do |
|---|---|
| The page does not open | `docker compose ps`, then `docker compose logs app` |
| "port is already allocated" | Use another port, as above |
| "Bad Request" at your own address | `APP_URL` must be exactly what the browser shows, without a `/` at the end |
| You forgot your password, or lost your phone | `docker compose exec app python manage.py new_password you@example.com` |
| The agent cannot connect | It must run on a computer that can open Moneylamp. The Claude and ChatGPT chat apps cannot. Open a new chat. If that does not help, connect it again in Settings |
