# FeedForm Malawi — Deployment (Thanzi VM)

FeedForm runs on the Thanzi VM as its own Docker Compose project, separate from the Thanzi services.
Folder on the VM: `~/projects/feedform-malawi`. Containers: `feedform-malawi-{db,backend,frontend}-1`.

> Keep real values (server IP, passwords, keys) out of this repository. Placeholders below:
> `<VM_IP>` = the VM's address, `<KEY>` = `~/.ssh/thanzi_key` on the phone.

## Layout

| Part | Where | Port |
|---|---|---|
| Web UI (nginx, proxies `/api`) | container | `127.0.0.1:8081` |
| API | container | `127.0.0.1:8001` |
| PostgreSQL | container, volume `feedform-malawi_pgdata` | `127.0.0.1:55432` |
| HTTPS + Caddy password | Caddy on the VM (443) | `https://feedform.<VM_IP with dashes>.sslip.io` |

Host ports come from the VM's `.env` (`BIND_ADDR=127.0.0.1`, `DB_PORT`, `BACKEND_PORT`, `WEB_PORT`).
The VM's own PostgreSQL uses 5432, so the app's database uses 55432.
The `.env` on the VM holds a generated `POSTGRES_PASSWORD`. It is never committed.

## Update the server after pushing to main

```
ssh -i <KEY> thanzi@<VM_IP> 'cd ~/projects/feedform-malawi && git pull && docker compose up -d --build'
```

Database data survives rebuilds (Docker volume). Migrations run automatically when the backend starts.

## Turn on the app's own login (first time, 10B2f)

Until this is done the deployed copy is the old one. Do it in this order, in one sitting: after the rebuild nobody can sign in until the first administrator exists.

1. Put the three settings in the VM's `.env` (this removes any old lines for them first, so it can be repeated):

```
ssh -i <KEY> thanzi@<VM_IP> "cd ~/projects/feedform-malawi && sed -i '/^\(APP_ENV\|SESSION_COOKIE_SECURE\|CLIENT_IP_HEADER\)=/d' .env && printf '\nAPP_ENV=production\nSESSION_COOKIE_SECURE=true\nCLIENT_IP_HEADER=X-Forwarded-For\n' >> .env"
```

   - `APP_ENV=production` hides `/docs`; `SESSION_COOKIE_SECURE=true` keeps the session cookie on HTTPS only.
   - `CLIENT_IP_HEADER=X-Forwarded-For` makes the sign-in limit and the audit trail see each person's real address. It is right only while Caddy is the sole way in: `BIND_ADDR` stays `127.0.0.1`, and the Caddy site block has no `trusted_proxies` line.

2. Pull and rebuild (the command above). Migration 0007 runs by itself.

3. Create the first administrator. `-t` is needed because the command asks for the password on the screen (12 to 128 characters; it is not shown or stored anywhere else):

```
ssh -t -i <KEY> thanzi@<VM_IP> 'cd ~/projects/feedform-malawi && docker compose exec backend python -m app.cli create-admin'
```

4. Open the site, pass the Caddy password, sign in, create the other accounts in Users (each gets a temporary password and must choose their own at first sign-in).

Keep the Caddy password for now: both layers work together, and the app's own login has not yet been seen on the real server. Remove the `basicauth` block only once sign-in has been checked there (validate and reload Caddy as below).

To go back: `git checkout <previous commit>` in the project folder and rebuild. The three tables from migration 0007 stay in the database and are not used by the older code (its readiness check only reads the revision number).

If every administrator password is lost, run the create-admin command again with a **new** username.

## Adding the first two suppliers

`python -m app.cli seed-suppliers` adds Ziweto Enterprise and Uwiza Feeding, using only what is printed on their price list and receipt. It adds no prices. It is safe to run twice: a supplier that is already there is left exactly as it is. Each addition is written to the audit trail as a change made by `cli`.

```
ssh -i <KEY> thanzi@<VM_IP> 'cd ~/projects/feedform-malawi && docker compose exec -T backend python -m app.cli seed-suppliers'
```

The town on the Uwiza receipt is cut off, so its district is blank: set it in Suppliers once confirmed. The Ziweto price list is for finished feed by the bag, so it is not loaded as ingredient prices.

## Check it

```
ssh -i <KEY> thanzi@<VM_IP> 'curl -s localhost:8001/api/v1/health/ready; docker ps --format "table {{.Names}}\t{{.Status}}"'
```

Expected: `{"status":"ready","database":"ok",...}` and three containers Up (db healthy).
Logs: `docker compose logs --tail 50 backend` (run in the project folder).

## HTTPS and login (Caddy)

The site block is appended to `/etc/caddy/Caddyfile` (backup: `/etc/caddy/Caddyfile.bak`):

```
feedform.<VM_IP with dashes>.sslip.io {
    tls edisontaimu9@gmail.com
    basicauth {
        edison <bcrypt hash>
    }
    reverse_proxy 127.0.0.1:8081
}
```

The e-mail is the Let's Encrypt account address. This password is a second layer in front of the app's own login (see above). Do not remove it until the app's login has been seen working on the server. Do not add `trusted_proxies` to this block: Caddy's default is to replace any `X-Forwarded-For` the visitor sent, and the sign-in limit relies on that.

Change the password (prints the new one on screen only):

```
ssh -t -i <KEY> thanzi@<VM_IP> 'PW=$(openssl rand -hex 8) && H=$(caddy hash-password --plaintext "$PW") && sudo sed -i "s|^\( *edison \).*|\1$H|" /etc/caddy/Caddyfile && sudo caddy validate --config /etc/caddy/Caddyfile 2>&1 | tail -1 && sudo systemctl reload caddy && echo "NEW PASSWORD: $PW"'
```

Always `caddy validate` before `systemctl reload caddy`. To undo a bad edit: `sudo cp /etc/caddy/Caddyfile.bak /etc/caddy/Caddyfile`.

## Reach it without Caddy (SSH tunnel)

```
ssh -N -L 8081:127.0.0.1:8081 -i <KEY> thanzi@<VM_IP>
```

Then open `http://localhost:8081` on the phone.

## Troubleshooting

| Symptom | Check |
|---|---|
| Site times out | Network may block the VM (see the private Thanzi access guide); use the tunnel |
| Certificate error right after a Caddy change | Wait a minute and retry |
| `401` in the browser | Expected until you enter the Caddy login |
| Sign-in page appears again straight after signing in | The cookie is `Secure` and the page was opened over plain `http://` from another machine. Use the `https://` address (the SSH tunnel on `localhost` is fine) |
| "Too many attempts" for everybody, or the audit trail shows one address for everyone | `CLIENT_IP_HEADER` is missing from the VM's `.env`, or the web port is reachable some other way than through Caddy. Check `.env`, then rebuild |
| "This account is locked" | An administrator opens the person in Users and presses Unlock (it also lifts itself after 15 minutes) |
| `/docs` gives 404 | Expected in production |
| `permission denied` from `docker` | `sudo usermod -aG docker $USER`, then log in again |
| Port already in use on `docker compose up` | Change the port in the VM's `.env`, and update the Caddy `reverse_proxy` port if `WEB_PORT` changed |
| Backend restarting | `docker compose logs backend`; usually a wrong `DATABASE_URL`/password in `.env` |

## Back up the database

On the VM, in the project folder:

```
bash scripts/backup.sh
```

It writes `~/backups/feedform/feedform-<date-time>.dump` (readable by you only) and deletes dumps older than 14 days.

Every night at 02:00 (VM clock): run `crontab -e` and add

```
0 2 * * * cd $HOME/projects/feedform-malawi && bash scripts/backup.sh >> $HOME/feedform-backup.log 2>&1
```

These copies are on the same machine as the database. Copy one elsewhere regularly, for example from the phone:

```
scp -i <KEY> "thanzi@<VM_IP>:backups/feedform/<file>.dump" ~/
```

## Restore a backup

This **replaces everything** in the database with the contents of the dump. Run in the project folder on the VM.

```
bash scripts/backup.sh                      # keep a copy of the present state first
docker compose stop frontend backend
docker compose exec -T db dropdb -U feedform feedform
docker compose exec -T db createdb -U feedform feedform
docker compose exec -T db pg_restore -U feedform -d feedform --no-owner --exit-on-error < ~/backups/feedform/<file>.dump
docker compose up -d
```

Then run the checks under "Check it". The backend applies any newer migrations as it starts.

## Roll back a bad update

1. Run `bash scripts/backup.sh`.
2. `git log --oneline` to find the last good commit, then `git checkout <commit>` and `docker compose up -d --build`.
3. If the bad update added a migration, the older code does not know it and the backend will not start. Restore a dump taken **before** the update (above) while on the older commit.
4. When fixed: `git checkout main`, `git pull`, rebuild.

So take a backup before every update.

## Settings on the server (`.env`)

| Setting | Server value |
|---|---|
| `POSTGRES_PASSWORD` | long random value; changing it later does not change the password inside an existing database |
| `APP_ENV` | `production` |
| `SESSION_COOKIE_SECURE` | `true` |
| `CLIENT_IP_HEADER` | `X-Forwarded-For` (only while Caddy is the sole way in) |
| `BIND_ADDR` | `127.0.0.1` |
| `DB_PORT`, `BACKEND_PORT`, `WEB_PORT` | `55432`, `8001`, `8081` |

## Disk space

Check with `df -h` and `docker system df`. `docker image prune` removes images left behind by rebuilds. Never run `docker compose down -v` or `docker volume prune` here: they can delete the database.
