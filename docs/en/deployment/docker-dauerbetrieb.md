# Docker Compose Permanent Operation

You've tried Kamerplanter in the [Quick Start](docker-quickstart.md) and now want to run it permanently? This guide shows you how to set up Kamerplanter on your own server — for example on a Raspberry Pi, NAS, or home server.

---

## Difference from Quick Start

In the Quick Start, you built Kamerplanter from source code (`docker compose up`). For permanent operation, you use **pre-built images** instead — this is faster, uses less storage, and you don't need the source code on the server.

| | Quick Start | Permanent deployment |
|---|---|---|
| Docker Compose file | `docker-compose.yml` | `docker-compose.release.yml` |
| Images | Built locally | Pre-built from registry |
| Source code needed? | Yes | No |
| Restart on crash | Manual | Automatic |
| Suitable for | Trying out, development | Permanent operation |

---

## Prerequisites

- A server with Docker and Docker Compose (see [Installation](docker-installation.md))
- At least 2 GB RAM (4 GB recommended)
- Stable network connection for downloading images

---

## 1. Download project files

You only need two files from the repository — not the entire source code:

```bash
# Create directory
mkdir -p ~/kamerplanter && cd ~/kamerplanter

# Download the two required files
curl -O https://raw.githubusercontent.com/nolte/kamerplanter/main/docker-compose.release.yml
curl -O https://raw.githubusercontent.com/nolte/kamerplanter/main/.env.example
```

---

## 2. Create configuration

```bash
cp .env.example .env
```

Open the `.env` file and set **secure passwords**:

```ini title=".env"
# Generate secure passwords: openssl rand -base64 24
ARANGO_ROOT_PASSWORD=insert-secure-password-here
ARANGODB_PASSWORD=insert-secure-password-here

# Defaults — change only if needed
ARANGODB_DATABASE=kamerplanter
ARANGODB_USERNAME=root
REDIS_URL=redis://valkey:6379/0
DEBUG=false
# Without this line true applies; without outbound mail set false explicitly
REQUIRE_EMAIL_VERIFICATION=false
CORS_ORIGINS=["http://localhost:8080"]
```

!!! warning "Passwords"
    Do **not** use the example passwords from `.env.example`. Generate secure passwords, e.g. with `openssl rand -base64 24`. Both password fields (`ARANGO_ROOT_PASSWORD` and `ARANGODB_PASSWORD`) must be identical.

### Four additional mandatory secrets (otherwise the backend won't start)

!!! danger "Without these four values the backend start-up aborts"
    `.env.example` sets `DEBUG=false` — the correct value for permanent operation. Whatever `DEBUG` says, the backend and the `celery-worker` check `JWT_SECRET_KEY`, `FERNET_KEY`, `ERASURE_TOMBSTONE_SALT` and `LOG_PSEUDONYM_SALT` at start-up and abort with an error naming the missing value (fail-fast gate). `docker-compose.release.yml` passes all four from your `.env` to the backend and the `celery-worker` (`FERNET_KEY` and `ERASURE_TOMBSTONE_SALT` to `celery-beat` too) — you only have to set them in `.env`. The worker needs the same `JWT_SECRET_KEY` as the backend: it signs garden archives with a key derived from it. `docker-compose.release.yml` deliberately does not pass the development switch `ALLOW_INSECURE_DEFAULTS`.

Generate the four values and add them to your `.env`:

```bash
# JWT_SECRET_KEY, ERASURE_TOMBSTONE_SALT and LOG_PSEUDONYM_SALT (at least 32 characters each)
openssl rand -hex 32

# FERNET_KEY (must be a valid Fernet key)
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

```ini title=".env"
JWT_SECRET_KEY=<output of openssl rand -hex 32>
FERNET_KEY=<output of the Fernet command>
ERASURE_TOMBSTONE_SALT=<second output of openssl rand -hex 32>
LOG_PSEUDONYM_SALT=<third output of openssl rand -hex 32>
```

!!! note "No `docker-compose.override.yml` needed any more"
    Earlier versions of this guide had you pass the secrets through a `docker-compose.override.yml` of your own. The Compose files do that themselves now. You can delete an existing override file; if you keep it, its values must match `.env` — and it gave the `celery-worker` no `JWT_SECRET_KEY`, which the worker now needs.

Full overview of every mandatory secret per feature: [Configuration Matrix — Mandatory secrets](konfigurationsmatrix.md#pflicht-secrets-je-aktivierter-funktion).

---

## 3. Set the version

The file `docker-compose.release.yml` contains `__VERSION__` as a placeholder. Replace it with the desired version:

```bash
# Example: set version 1.0.0
sed -i 's/__VERSION__/1.0.0/g' docker-compose.release.yml
```

??? note "Which version should I use?"
    Use the latest stable version. You can find available versions on the project's [Releases page](https://github.com/nolte/kamerplanter/releases).

---

## 4. Start

```bash
docker compose -f docker-compose.release.yml up -d
```

Check the status:

```bash
docker compose -f docker-compose.release.yml ps
```

All services should show as **running** or **healthy** after 30–60 seconds.

---

## 5. Test access

Open in your browser:

- **Kamerplanter:** [http://your-server:8080](http://localhost:8080)
- **API description (OpenAPI):** [http://your-server:8080/api/v1/openapi.json](http://localhost:8080/api/v1/openapi.json)

On the server itself, use `localhost` in place of `your-server`. From any other device these addresses answer only after you have opened port 8080 — see [Accessing from other devices](#accessing-from-other-devices); until then it is bound to `127.0.0.1` and another device gets "connection refused".

---

## Automatic restart

The release configuration already includes `restart: unless-stopped` for all services. This means:

- After a server crash or reboot, Docker restarts the services automatically
- Services you deliberately stop with `docker compose stop` stay stopped

To ensure Docker itself starts after a reboot:

```bash
sudo systemctl enable docker
```

---

## Performing updates

To update Kamerplanter to a new version:

```bash
cd ~/kamerplanter

# 1. Keep the previous Compose file and download the current one
cp docker-compose.release.yml docker-compose.release.yml.bak
curl -O https://raw.githubusercontent.com/nolte/kamerplanter/main/docker-compose.release.yml

# 2. Enter the version you want
sed -i 's/__VERSION__/new-version/g' docker-compose.release.yml

# 3. Pull new images and restart services
docker compose -f docker-compose.release.yml pull
docker compose -f docker-compose.release.yml up -d

# 4. Clean up old, unused images (optional)
docker image prune -f
```

!!! warning "The Compose file is part of the update"
    Don't just change the version number in your old file. Ports, new variables and security fixes live in the Compose file itself and otherwise never reach you. If you customised the file, carry your changes over from `docker-compose.release.yml.bak`. Your `.env` stays as it is.

!!! tip "Data is preserved"
    Your plants, locations, and all other data are stored in Docker volumes and survive updates without issues.

---

## Backups

Kamerplanter's data lives in these Docker volumes:

- `arangodb_data` — All plants, locations, tasks, and configurations
- `attachments_data` — Your photos and other attachments
- `valkey_data` — Cache and task queue (not critical, rebuilt automatically)
- `timescaledb_data` — Sensor history, only if you switched TimescaleDB on. Back it up with `pg_dump`
- `vectordb_data` and `ollama_models` — Knowledge index and language models, only with AI functions switched on (not critical, can be rebuilt and downloaded again)

### Create a backup

```bash
# Back up ArangoDB data
docker compose -f docker-compose.release.yml exec arangodb \
  arangodump --server.password "$ARANGO_ROOT_PASSWORD" \
  --output-directory /tmp/backup --overwrite true

# Copy backup from the container
docker compose -f docker-compose.release.yml cp \
  arangodb:/tmp/backup ./backup-$(date +%Y%m%d)

# Back up photos
docker compose -f docker-compose.release.yml exec -T backend \
  tar -C /data/attachments -cf - . > photos-$(date +%Y%m%d).tar
```

### Restore a backup

```bash
# Copy backup into the container
docker compose -f docker-compose.release.yml cp \
  ./backup-20260317 arangodb:/tmp/backup

# Restore data
docker compose -f docker-compose.release.yml exec arangodb \
  arangorestore --server.password "$ARANGO_ROOT_PASSWORD" \
  --input-directory /tmp/backup --overwrite true

# Restore photos
docker compose -f docker-compose.release.yml exec -T backend \
  tar -C /data/attachments --no-same-permissions --no-overwrite-dir -xf - < photos-20260317.tar
```

!!! tip "Regular backups"
    Set up a cron job to run backups automatically — for example daily at 3:00 AM. That way you'll lose at most one day of data in the worst case.

---

## Accessing from other devices

By default, Kamerplanter is only accessible from the server itself: `docker-compose.release.yml` binds every port to `127.0.0.1`. To access it from your smartphone, tablet, or other computers on your home network:

1. Open the user interface to your network. Add this line to `.env`:

    ```ini title=".env"
    KAMERPLANTER_BIND_ADDRESS=0.0.0.0
    ```

    This opens exactly one port: 8080. Everything that comes from other devices uses it: the browser, Home Assistant, your own scripts and kiosk tablets. You reach the API at `http://<IP-address>:8080/api/…`. The backend port 8000, the databases, Valkey and Ollama stay reachable from the server only, whatever you set here.

    If the server has more than one network (a VPN, a second interface, a public address), set the server's home-network address instead of `0.0.0.0` — for example `KAMERPLANTER_BIND_ADDRESS=192.168.1.100` — so the port opens on that network only.

    !!! warning "Anyone on your network can then use Kamerplanter"
        The release file runs in Light mode, which has no login. Once the port is open, every device on your network can read and change your data. Only do this on a home network you trust, behind your router's firewall — never with port forwarding to the internet. Details: [Light Mode](../user-guide/light-mode.md).

2. Find your server's IP address:

    ```bash
    hostname -I
    ```

3. On the other device, open a browser and go to `http://<IP-address>:8080`

4. Enter the new address in `.env` so the API accepts requests from it and QR codes on printed labels lead there:

    ```ini title=".env"
    CORS_ORIGINS=["http://localhost:8080","http://192.168.1.100:8080"]
    APP_BASE_URL=http://192.168.1.100:8080
    ```

    Calendar subscriptions (iCal) do not work over a plain `http` address on your home network: outside `localhost`, Kamerplanter always issues subscription links with `https`. You need a reverse proxy with HTTPS in front for that.

5. Restart the services after the change:

    ```bash
    docker compose -f docker-compose.release.yml up -d
    ```

### Port 8000 stays closed

Up to version 0.6.1, `KAMERPLANTER_BIND_ADDRESS` also opened the backend port 8000. With the current Compose file it no longer does: a device that has been using `http://<IP-address>:8000` gets "connection refused" after the update. Replace `8000` with `8080` there; the rest of the address stays the same.

To check whether the port is closed on your server, look for `127.0.0.1:8000` in front of `8000/tcp`:

```bash
docker compose -f docker-compose.release.yml ps backend
```

If you see any other address, you either opened the port yourself or are still using the old Compose file. Download the file again as described under [Performing updates](#performing-updates).

!!! danger "Open port 8000 only if you know the consequences"
    `KAMERPLANTER_BACKEND_BIND_ADDRESS=0.0.0.0` opens port 8000 again. On this path a device can tell the backend any sender address it likes. Three protections then no longer stop it:

    - **Rate limits:** It can try one account after another, because every attempt seems to come from a different address. Only the lockout of a single account after wrong passwords still applies.
    - **Pairing lockout:** Wrong codes when pairing a device no longer lock it out.
    - **IP allowlist of API keys:** Whoever has a key can pose as an allowed address.

    Login and permissions still apply. In normal operation there is no reason to open the port: port 8080 passes all API calls on. <!-- Issue #3425 -->

---

## Next steps

- [Onboarding Wizard](../user-guide/onboarding.md) — Set up your first plants
- [User Guide](../user-guide/index.md) — All features in detail
- [Kubernetes Deployment](../deployment/kubernetes.md) — For professional environments with high availability

---

## Troubleshooting

??? question "Page won't load (connection refused)"
    Check if all services are running: `docker compose -f docker-compose.release.yml ps`. If the frontend service isn't running, check the logs: `docker compose -f docker-compose.release.yml logs frontend`.

??? question "Backend reports 'Connection refused' to the database"
    ArangoDB takes a bit longer on first start. Wait 30 seconds and check again. If the error persists: Do the passwords in `.env` match? `ARANGO_ROOT_PASSWORD` and `ARANGODB_PASSWORD` must be identical.

??? question "Can't access from another device"
    Check: (1) Is `KAMERPLANTER_BIND_ADDRESS=0.0.0.0` set in `.env`, and did you restart afterwards? Without it, port 8080 is bound to `127.0.0.1` and refuses every other device. (2) Are both devices on the same network? (3) Is the IP address correct? (4) Is the CORS setting in `.env` updated? (5) Is a firewall blocking port 8080? Note the reverse, too: ports Docker publishes bypass host firewalls such as ufw or firewalld, so a firewall rule does not protect a port you opened with `KAMERPLANTER_BIND_ADDRESS` — the bind address is what does.

??? question "How much disk space does Kamerplanter need long-term?"
    The Docker images take about 2 GB. The database grows depending on usage — for a typical home user with up to 100 plants, data stays under 100 MB. Sensor data can grow faster when recording is enabled.
