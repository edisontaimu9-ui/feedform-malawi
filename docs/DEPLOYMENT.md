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
| HTTPS + login | Caddy on the VM (443) | `https://feedform.<VM_IP with dashes>.sslip.io` |

Host ports come from the VM's `.env` (`BIND_ADDR=127.0.0.1`, `DB_PORT`, `BACKEND_PORT`, `WEB_PORT`).
The VM's own PostgreSQL uses 5432, so the app's database uses 55432.
The `.env` on the VM holds a generated `POSTGRES_PASSWORD`. It is never committed.

## Update the server after pushing to main

```
ssh -i <KEY> thanzi@<VM_IP> 'cd ~/projects/feedform-malawi && git pull && docker compose up -d --build'
```

Database data survives rebuilds (Docker volume). Migrations run automatically when the backend starts.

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

The e-mail is the Let's Encrypt account address. The app has no login of its own yet, so this Caddy password is the only protection. Do not remove it.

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
| `permission denied` from `docker` | `sudo usermod -aG docker $USER`, then log in again |
| Port already in use on `docker compose up` | Change the port in the VM's `.env`, and update the Caddy `reverse_proxy` port if `WEB_PORT` changed |
| Backend restarting | `docker compose logs backend`; usually a wrong `DATABASE_URL`/password in `.env` |

## Back up the database

```
docker compose exec -T db pg_dump -U feedform feedform > ~/feedform-$(date +%F).sql
```
