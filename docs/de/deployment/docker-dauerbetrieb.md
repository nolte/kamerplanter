# Docker Compose Dauerbetrieb

Du hast Kamerplanter im [Schnellstart](docker-quickstart.md) ausprobiert und möchtest es jetzt dauerhaft betreiben? Diese Anleitung zeigt dir, wie du Kamerplanter auf einem eigenen Server einrichtest — zum Beispiel auf einem Raspberry Pi, einem NAS oder einem Heimserver.

---

## Unterschied zum Schnellstart

Im Schnellstart hast du Kamerplanter aus dem Quellcode gebaut (`docker compose up`). Für den Dauerbetrieb nutzt du stattdessen **fertig gebaute Images** — das ist schneller, braucht weniger Speicher und du musst den Quellcode nicht auf dem Server haben.

| | Schnellstart | Dauerbetrieb |
|---|---|---|
| Docker Compose Datei | `docker-compose.yml` | `docker-compose.release.yml` |
| Images | Werden lokal gebaut | Fertig aus der Registry |
| Quellcode nötig? | Ja | Nein |
| Neustart bei Absturz | Manuell | Automatisch |
| Geeignet für | Ausprobieren, Entwicklung | Dauerbetrieb |

---

## Voraussetzungen

- Ein Server mit Docker und Docker Compose (siehe [Installation](docker-installation.md))
- Mindestens 2 GB RAM (4 GB empfohlen)
- Stabile Netzwerkverbindung für den Download der Images

---

## 1. Projektdateien herunterladen

Du brauchst nur zwei Dateien vom Repository — nicht den gesamten Quellcode:

```bash
# Verzeichnis erstellen
mkdir -p ~/kamerplanter && cd ~/kamerplanter

# Die beiden benötigten Dateien herunterladen
curl -O https://raw.githubusercontent.com/nolte/kamerplanter/main/docker-compose.release.yml
curl -O https://raw.githubusercontent.com/nolte/kamerplanter/main/.env.example
```

---

## 2. Konfiguration erstellen

```bash
cp .env.example .env
```

Öffne die `.env`-Datei und setze **sichere Passwörter**:

```ini title=".env"
# Sichere Passwörter generieren: openssl rand -base64 24
ARANGO_ROOT_PASSWORD=hier-sicheres-passwort-einsetzen
ARANGODB_PASSWORD=hier-sicheres-passwort-einsetzen

# Standardwerte — nur bei Bedarf ändern
ARANGODB_DATABASE=kamerplanter
ARANGODB_USERNAME=root
REDIS_URL=redis://valkey:6379/0
DEBUG=false
# Fehlt die Zeile, gilt true; ohne ausgehenden Mailversand ausdrücklich false
REQUIRE_EMAIL_VERIFICATION=false
CORS_ORIGINS=["http://localhost:8080"]
```

!!! warning "Passwörter"
    Verwende **nicht** die Beispielpasswörter aus `.env.example`. Generiere sichere Passwörter, z.B. mit `openssl rand -base64 24`. Beide Passwort-Felder (`ARANGO_ROOT_PASSWORD` und `ARANGODB_PASSWORD`) müssen identisch sein.

### Vier zusätzliche Pflicht-Secrets (sonst startet das Backend nicht)

!!! danger "Ohne diese vier Werte bricht der Backend-Start ab"
    `.env.example` setzt `DEBUG=false` — der für einen Dauerbetrieb richtige Wert. Unabhängig von `DEBUG` prüfen das Backend und der `celery-worker` beim Start `JWT_SECRET_KEY`, `FERNET_KEY`, `ERASURE_TOMBSTONE_SALT` und `LOG_PSEUDONYM_SALT` und brechen mit einer Fehlermeldung ab, die den fehlenden Wert nennt (Fail-Fast-Gate). `docker-compose.release.yml` reicht alle vier aus deiner `.env` an Backend und `celery-worker` durch (`FERNET_KEY` und `ERASURE_TOMBSTONE_SALT` auch an `celery-beat`) — du musst sie nur in der `.env` setzen. Der Worker braucht denselben `JWT_SECRET_KEY` wie das Backend: Er signiert die Garten-Archive mit einem daraus abgeleiteten Schlüssel. Den Entwicklungsschalter `ALLOW_INSECURE_DEFAULTS` reicht `docker-compose.release.yml` bewusst nicht durch.

Erzeuge die vier Werte und trage sie in deine `.env` ein:

```bash
# JWT_SECRET_KEY, ERASURE_TOMBSTONE_SALT und LOG_PSEUDONYM_SALT (je mind. 32 Zeichen)
openssl rand -hex 32

# FERNET_KEY (muss ein gültiger Fernet-Schlüssel sein)
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

```ini title=".env"
JWT_SECRET_KEY=<Ausgabe von openssl rand -hex 32>
FERNET_KEY=<Ausgabe des Fernet-Kommandos>
ERASURE_TOMBSTONE_SALT=<zweite Ausgabe von openssl rand -hex 32>
LOG_PSEUDONYM_SALT=<dritte Ausgabe von openssl rand -hex 32>
```

!!! note "Keine `docker-compose.override.yml` mehr nötig"
    Frühere Fassungen dieser Anleitung ließen dich die Secrets über eine eigene `docker-compose.override.yml` durchreichen. Das übernehmen die Compose-Dateien jetzt selbst. Eine vorhandene Override-Datei kannst du löschen; behältst du sie, müssen ihre Werte mit der `.env` übereinstimmen — und dem `celery-worker` fehlte darin der `JWT_SECRET_KEY`, den er jetzt braucht.

Vollständige Übersicht aller Pflicht-Secrets je Funktion: [Konfigurationsmatrix — Pflicht-Secrets](konfigurationsmatrix.md#pflicht-secrets-je-aktivierter-funktion).

---

## 3. Version festlegen

In der Datei `docker-compose.release.yml` steht als Platzhalter `__VERSION__`. Ersetze ihn durch die gewünschte Version:

```bash
# Beispiel: Version 1.0.0 setzen
sed -i 's/__VERSION__/1.0.0/g' docker-compose.release.yml
```

??? note "Welche Version soll ich nehmen?"
    Verwende die neueste stabile Version. Die verfügbaren Versionen findest du auf der [Releases-Seite](https://github.com/nolte/kamerplanter/releases) des Projekts.

---

## 4. Starten

```bash
docker compose -f docker-compose.release.yml up -d
```

Prüfe den Status:

```bash
docker compose -f docker-compose.release.yml ps
```

Alle Dienste sollten nach 30–60 Sekunden als **running** oder **healthy** angezeigt werden.

---

## 5. Zugriff testen

Öffne im Browser:

- **Kamerplanter:** [http://dein-server:8080](http://localhost:8080)
- **API-Beschreibung (OpenAPI):** [http://dein-server:8080/api/v1/openapi.json](http://localhost:8080/api/v1/openapi.json)

Auf dem Server selbst setzt du `localhost` statt `dein-server` ein. Von jedem anderen Gerät aus antworten diese Adressen erst, wenn du Port 8080 geöffnet hast — siehe [Zugriff von anderen Geräten](#zugriff-von-anderen-geraten); bis dahin ist er an `127.0.0.1` gebunden, und ein anderes Gerät bekommt „Verbindung abgelehnt".

---

## Automatischer Neustart

Die Release-Konfiguration enthält bereits `restart: unless-stopped` für alle Dienste. Das bedeutet:

- Nach einem Serverabsturz oder Neustart startet Docker die Dienste automatisch
- Dienste, die du bewusst mit `docker compose stop` anhältst, bleiben gestoppt

Damit Docker selbst nach einem Neustart automatisch startet:

```bash
sudo systemctl enable docker
```

---

## Updates durchführen

So aktualisierst du Kamerplanter auf eine neue Version:

```bash
cd ~/kamerplanter

# 1. Bisherige Compose-Datei aufheben und die aktuelle herunterladen
cp docker-compose.release.yml docker-compose.release.yml.bak
curl -O https://raw.githubusercontent.com/nolte/kamerplanter/main/docker-compose.release.yml

# 2. Gewünschte Version eintragen
sed -i 's/__VERSION__/neue-version/g' docker-compose.release.yml

# 3. Neue Images herunterladen und Dienste neu starten
docker compose -f docker-compose.release.yml pull
docker compose -f docker-compose.release.yml up -d

# 4. Alte, nicht mehr benötigte Images aufräumen (optional)
docker image prune -f
```

!!! warning "Die Compose-Datei gehört zum Update"
    Ändere nicht nur die Versionsnummer in deiner alten Datei. Ports, neue Variablen und Sicherheitskorrekturen stehen in der Compose-Datei selbst und kommen sonst nicht bei dir an. Hast du die Datei angepasst, übernimm deine Änderungen aus `docker-compose.release.yml.bak`. Deine `.env` bleibt unverändert.

!!! tip "Daten bleiben erhalten"
    Deine Pflanzen, Standorte und alle anderen Daten werden in Docker Volumes gespeichert und überleben Updates problemlos.

---

## Datensicherung

Die Daten von Kamerplanter liegen in diesen Docker Volumes:

- `arangodb_data` — Alle Pflanzen, Standorte, Aufgaben und Konfigurationen
- `attachments_data` — Deine Fotos und andere Anhänge
- `valkey_data` — Cache und Aufgaben-Warteschlange (nicht kritisch, wird automatisch neu aufgebaut)
- `timescaledb_data` — Sensorverlauf, nur wenn du TimescaleDB eingeschaltet hast. Sichere ihn mit `pg_dump`
- `vectordb_data` und `ollama_models` — Wissensindex und Sprachmodelle, nur mit eingeschalteten KI-Funktionen (nicht kritisch, lassen sich neu aufbauen und herunterladen)

### Sicherung erstellen

```bash
# ArangoDB-Daten sichern
docker compose -f docker-compose.release.yml exec arangodb \
  arangodump --server.password "$ARANGO_ROOT_PASSWORD" \
  --output-directory /tmp/backup --overwrite true

# Backup aus dem Container kopieren
docker compose -f docker-compose.release.yml cp \
  arangodb:/tmp/backup ./backup-$(date +%Y%m%d)

# Fotos sichern
docker compose -f docker-compose.release.yml exec -T backend \
  tar -C /data/attachments -cf - . > fotos-$(date +%Y%m%d).tar
```

### Sicherung wiederherstellen

```bash
# Backup in den Container kopieren
docker compose -f docker-compose.release.yml cp \
  ./backup-20260317 arangodb:/tmp/backup

# Daten wiederherstellen
docker compose -f docker-compose.release.yml exec arangodb \
  arangorestore --server.password "$ARANGO_ROOT_PASSWORD" \
  --input-directory /tmp/backup --overwrite true

# Fotos wiederherstellen
docker compose -f docker-compose.release.yml exec -T backend \
  tar -C /data/attachments --no-same-permissions --no-overwrite-dir -xf - < fotos-20260317.tar
```

!!! tip "Regelmäßige Backups"
    Richte einen Cronjob ein, der die Sicherung automatisch durchführt — zum Beispiel täglich um 3:00 Uhr nachts. So verlierst du im schlimmsten Fall maximal einen Tag an Daten.

---

## Zugriff von anderen Geräten

Standardmäßig ist Kamerplanter nur über den Server selbst erreichbar: `docker-compose.release.yml` bindet jeden Port an `127.0.0.1`. Um von Smartphone, Tablet oder anderen Rechnern im Heimnetz zuzugreifen:

1. Öffne die Benutzeroberfläche für dein Netzwerk. Ergänze diese Zeile in der `.env`:

    ```ini title=".env"
    KAMERPLANTER_BIND_ADDRESS=0.0.0.0
    ```

    Damit öffnest du genau einen Port: 8080. Darüber läuft alles, was von anderen Geräten kommt: der Browser, Home Assistant, eigene Skripte und Kiosk-Tablets. Die API erreichst du unter `http://<IP-Adresse>:8080/api/…`. Der Backend-Port 8000, die Datenbanken, Valkey und Ollama bleiben nur vom Server aus erreichbar, egal was du hier einträgst.

    Hat der Server mehr als ein Netzwerk (ein VPN, eine zweite Netzwerkkarte, eine öffentliche Adresse), trag statt `0.0.0.0` die Heimnetz-Adresse des Servers ein — etwa `KAMERPLANTER_BIND_ADDRESS=192.168.1.100` —, dann öffnet sich der Port nur in diesem Netz.

    !!! warning "Danach kann jeder in deinem Netzwerk Kamerplanter benutzen"
        Die Release-Datei läuft im Light-Modus, der keine Anmeldung kennt. Sobald der Port offen ist, kann jedes Gerät in deinem Netzwerk deine Daten lesen und ändern. Mach das nur in einem Heimnetz, dem du vertraust, hinter der Firewall deines Routers — nie mit einer Portweiterleitung ins Internet. Details: [Light-Modus](../user-guide/light-mode.md).

2. Finde die IP-Adresse deines Servers:

    ```bash
    hostname -I
    ```

3. Öffne auf dem anderen Gerät den Browser und gehe zu `http://<IP-Adresse>:8080`

4. Trage die neue Adresse in der `.env` ein, damit die API Anfragen von ihr akzeptiert und QR-Codes auf gedruckten Etiketten dorthin führen:

    ```ini title=".env"
    CORS_ORIGINS=["http://localhost:8080","http://192.168.1.100:8080"]
    APP_BASE_URL=http://192.168.1.100:8080
    ```

    Kalender-Abos (iCal) funktionieren über eine reine `http`-Adresse im Heimnetz nicht: Kamerplanter gibt Abo-Links außerhalb von `localhost` immer mit `https` aus. Dafür brauchst du einen Reverse-Proxy mit HTTPS davor.

5. Starte die Dienste nach der Änderung neu:

    ```bash
    docker compose -f docker-compose.release.yml up -d
    ```

### Port 8000 bleibt geschlossen

Bis Version 0.6.1 öffnete `KAMERPLANTER_BIND_ADDRESS` auch den Backend-Port 8000. Mit der aktuellen Compose-Datei nicht mehr: Ein Gerät, das bisher `http://<IP-Adresse>:8000` benutzt, bekommt nach dem Update „Verbindung abgelehnt". Ersetze dort `8000` durch `8080`, der Rest der Adresse bleibt gleich.

So prüfst du, ob der Port bei dir geschlossen ist. Vor `8000/tcp` muss `127.0.0.1:8000` stehen:

```bash
docker compose -f docker-compose.release.yml ps backend
```

Steht dort eine andere Adresse, hast du den Port selbst geöffnet oder benutzt noch die alte Compose-Datei. Lade die Datei wie unter [Updates durchführen](#updates-durchfuhren) neu herunter.

!!! danger "Port 8000 nur öffnen, wenn du die Folgen kennst"
    `KAMERPLANTER_BACKEND_BIND_ADDRESS=0.0.0.0` öffnet Port 8000 wieder. Auf diesem Weg kann ein Gerät dem Backend eine beliebige Absenderadresse vorgeben. Drei Schutzfunktionen halten es dann nicht mehr auf:

    - **Rate-Limits:** Es kann viele Konten nacheinander durchprobieren, weil jeder Versuch von einer anderen Adresse zu kommen scheint. Nur die Sperre des einzelnen Kontos nach falschen Passwörtern greift noch.
    - **Pairing-Sperre:** Falsche Codes beim Koppeln eines Geräts sperren es nicht mehr aus.
    - **IP-Allowlist von API-Schlüsseln:** Wer einen Schlüssel hat, kann sich als erlaubte Adresse ausgeben.

    Anmeldung und Rechte gelten weiter. Einen Grund, den Port zu öffnen, gibt es im Normalbetrieb nicht: Port 8080 leitet alle API-Aufrufe weiter. <!-- Issue #3425 -->

---

## Nächste Schritte

- [Onboarding-Wizard](../user-guide/onboarding.md) — Deine ersten Pflanzen einrichten
- [Benutzerhandbuch](../user-guide/index.md) — Alle Funktionen im Detail
- [Kubernetes-Deployment](../deployment/kubernetes.md) — Für professionelle Umgebungen mit Hochverfügbarkeit

---

## Fehlerbehebung

??? question "Die Seite lädt nicht (Verbindung abgelehnt)"
    Prüfe, ob alle Dienste laufen: `docker compose -f docker-compose.release.yml ps`. Falls der Frontend-Dienst nicht läuft, prüfe die Logs: `docker compose -f docker-compose.release.yml logs frontend`.

??? question "Backend meldet 'Connection refused' zur Datenbank"
    ArangoDB braucht beim ersten Start etwas länger. Warte 30 Sekunden und prüfe erneut. Falls der Fehler bleibt: Stimmen die Passwörter in `.env` überein? `ARANGO_ROOT_PASSWORD` und `ARANGODB_PASSWORD` müssen identisch sein.

??? question "Zugriff von anderem Gerät funktioniert nicht"
    Prüfe: (1) Steht `KAMERPLANTER_BIND_ADDRESS=0.0.0.0` in der `.env`, und hast du danach neu gestartet? Ohne diese Zeile ist Port 8080 an `127.0.0.1` gebunden und weist jedes andere Gerät ab. (2) Sind beide Geräte im gleichen Netzwerk? (3) Stimmt die IP-Adresse? (4) Ist die CORS-Einstellung in `.env` angepasst? (5) Blockiert eine Firewall Port 8080? Beachte auch die Gegenrichtung: Von Docker veröffentlichte Ports umgehen Host-Firewalls wie ufw oder firewalld. Eine Firewall-Regel schützt also keinen Port, den du mit `KAMERPLANTER_BIND_ADDRESS` geöffnet hast — das tut nur die Bind-Adresse.

??? question "Wie viel Speicherplatz braucht Kamerplanter langfristig?"
    Die Docker-Images belegen ca. 2 GB. Die Datenbank wächst je nach Nutzung — für einen typischen Heimanwender mit bis zu 100 Pflanzen bleiben die Daten unter 100 MB. Sensorik-Daten können bei aktivierter Aufzeichnung schneller wachsen.
