# Bilderkennung in Betrieb nehmen (Inferenz-Service)

Diese Seite beschreibt die Inbetriebnahme des `inference-service` für die selbst gehostete Pflanzen-Bilderkennung (interne Anforderungsreferenz REQ-029-A). Der Inferenz-Service ist eine optionale Komponente — Kamerplanter funktioniert vollständig ohne sie; die Bilderkennung ist dann nicht verfügbar.

---

## Überblick: Was wird installiert?

Der Inferenz-Service (`src/inference-service/`) ist ein eigenständiger FastAPI-Microservice, der:

- das DINOv2-Modell (ViT-S/14, Apache-2.0, ~21 M Parameter) als ONNX-Artefakt (Open Neural Network Exchange) lädt,
- Bilder vorverarbeitet und in Embedding-Vektoren (384 Dimensionen) umrechnet,
- diese Vektoren gegen einen **Referenz-Index** in pgvector abgleicht und die ähnlichsten Pflanzenarten zurückgibt.

Der Service ist ein **optionales, eigenständiges** Modul. Es gibt zwei Deployment-Topologien:

- **Entwicklung (Skaffold):** Der Service läuft im eigenen Helm-Release `kamerplanter-recognition` (Skaffold-Profil `recognition`) und teilt sich den pgvector-Speicher mit dem Knowledge-Service (`kamerplanter-ki`-Release, Datenbank `kamerplanter_vectors`, eigene Tabelle `species_embeddings`). Die `kamerplanter-ki`-vectordb muss laufen, wenn das `recognition`-Profil startet.
- **Produktion (ArgoCD, Single-Release):** Der Inference-Service und eine **dedizierte** pgvector-Instanz laufen im selben Helm-Release wie Backend und Frontend (`kamerplanter`). Kein separates Release, kein geteilter pgvector-Speicher mit dem Knowledge-Service. Verfügbar ab Image-Tag **v0.0.17** (ab diesem Release publiziert CI das `kamerplanter-inference-service`-Image auf GHCR).

Der Service ist in beiden Topologien nur clusterintern erreichbar (Kubernetes `ClusterIP`).

---

## Aktivierungsreihenfolge

!!! warning "Reihenfolge einhalten"
    Die drei Schritte müssen in der angegebenen Reihenfolge ausgeführt werden. Wird `INFERENCE_SERVICE_ENABLED=true` gesetzt, bevor der Referenz-Index befüllt ist, ist die lokale Erkennung nicht verfügbar — das Backend fällt dann direkt auf Pl@ntNet zurück (sofern konfiguriert).

### Schritt 1: Inferenz-Service starten — Entwicklung (Skaffold)

```bash
# Im Projektverzeichnis (Entwicklung):
# Das recognition-Profil teilt sich die pgvector-DB mit dem ki-Stack,
# daher beide Module zusammen starten:
skaffold dev -m ki -m recognition
```

Das `recognition`-Profil startet ausschließlich den `inference-service` (eigenes Release `kamerplanter-recognition`); das `ki`-Profil stellt die gemeinsam genutzte pgvector-DB bereit. Beim ersten Start wird das ONNX-Modell im Build-Schritt exportiert — das dauert je nach Hardware 5–15 Minuten.

!!! tip "Modell-Export wird gecacht"
    Nach dem ersten Build liegt das Modell im Layer-Cache. Folgestarts sind in wenigen Sekunden abgeschlossen.

**Prüfen, ob der Service läuft:**

```bash
# Port-Forward (lokale Entwicklung):
kubectl port-forward svc/kamerplanter-recognition 8090:8000 -n default

# Readiness prüfen (ist das Modell geladen?):
curl http://localhost:8090/ready
# Erwartete Antwort: {"status": "ok"}

# Modellinformationen abrufen:
curl http://localhost:8090/modelinfo
# Antwort enthält: model, dim, input_size, license, checksum
```

### Schritt 2: Referenz-Index befüllen

Der Referenz-Index enthält Embedding-Vektoren für die mitgelieferten Pflanzenarten. Arten, die Nutzer angelegt haben, nimmt der Lauf für alle Arten nicht auf: Der Index ist für alle Gärten derselbe, und ein Treffer nennt nur Arten, die der anfragende Garten sehen darf. Er wird durch einen Celery-Task befüllt, der Referenzbilder von GBIF (Global Biodiversity Information Facility) und Wikimedia Commons abruft (nur CC0/CC-BY-Lizenzen), einbettet und die Vektoren in pgvector speichert. **Originalbilder werden dabei nicht persistiert.**

!!! info "Dieser Schritt befüllt auch die UI-Bilder in der Artenansicht"
    Nach Abschluss dieses Tasks erscheinen in der **Artenliste** Thumbnails und auf der **Artdetailseite** eine vollständige Referenzbild-Galerie. Beide Ansichten zeigen vor dem ersten Beschaffungslauf einen Platzhalter-Hinweis. Lizenz-Attribution (CC-BY) wird automatisch in den Metadaten mitgeführt und im UI angezeigt. Weitere Informationen: [Referenzbilder in der Artenansicht](../user-guide/plant-management.md#referenzbilder-in-der-artenansicht).

```bash
# Celery-Task für alle mitgelieferten Arten starten (einmalig, dauert je nach Artenzahl mehrere Stunden):
kubectl exec -it deploy/kamerplanter-backend -n default -- \
  celery -A app.tasks call \
  app.tasks.reference_image_tasks.acquire_all_reference_images_task

# Alternativ: über die Backend-API (Admin-Endpoint):
curl -X POST http://localhost:8000/api/v1/admin/reference-images/acquire \
  -H "Authorization: Bearer <admin-token>"
```

**Fortschritt verfolgen:**

```bash
# Abdeckungs-Report abfragen (wie viele Arten sind erkennbar?):
curl http://localhost:8000/api/v1/admin/reference-images/coverage \
  -H "Authorization: Bearer <admin-token>"
```

Die Antwort zeigt pro Art, wie viele Referenzbilder akzeptiert wurden und ob die Art als "erkennbar" gilt (`usable_for_recognition`, mindestens 5 akzeptierte Referenzen):

```json
{
  "total_species": 66,
  "usable_species": 48,
  "entries": [
    {
      "species_key": "species_alocasia_zebrina",
      "scientific_name": "Alocasia zebrina",
      "accepted": 2,
      "candidates_found": 7,
      "usable_for_recognition": false,
      "license_breakdown": {"CC0": 1, "CC_BY": 1}
    }
  ]
}
```

!!! note "Abdeckungslücken"
    Arten mit weniger als 5 akzeptierten Referenzbildern erscheinen nicht in Erkennungsergebnissen. Das System kommuniziert dies ehrlich im UI. Häufige Ursachen für Lücken: seltene Arten, exotische Zimmerpflanzen oder Arten ohne CC0/CC-BY-Fotos in GBIF.

**Admin-API-Endpunkte für die Referenzbild-Beschaffung (Übersicht):**

| Methode | Endpunkt | Beschreibung |
|---------|----------|-------------|
| `POST` | `/api/v1/admin/reference-images/acquire` | Beschaffungslauf für alle mitgelieferten Arten starten |
| `POST` | `/api/v1/admin/reference-images/acquire/{species_key}` | Beschaffungslauf für eine einzelne globale Art starten oder wiederholen (Art eines Gartens: `404`) |
| `GET` | `/api/v1/admin/reference-images/coverage` | Abdeckungs-Report: erkennbare Arten, Arten unter Schwellenwert |

Alle drei Endpunkte erfordern einen gültigen Admin-Token (`Authorization: Bearer <admin-token>`). Die Endpunkte sind über den regulären Backend-Ingress erreichbar — es ist kein separater Port-Forward nötig.

!!! warning "Nach einem PostgreSQL-Hauptversionswechsel der vectordb"
    Wechselt die `vectordb` die PostgreSQL-Hauptversion (zuletzt auf 19), wird der Vektorspeicher verworfen. Dann ist dieser Schritt erneut nötig, und beigetragene Referenzfotos sowie die Kuratierung der Plattform-Administration sind verloren. Ablauf und Folgen: [VectorDB beim Upgrade](helm.md#vectordb).

### Schritt 3: Lokalen Pfad aktivieren

Setze die Umgebungsvariable **auf dem Backend UND auf dem Celery-Worker**:

```bash
# Backend-Env UND Celery-Worker-Env (values-dev.yaml) oder Umgebungsvariable:
INFERENCE_SERVICE_ENABLED=true
INFERENCE_SERVICE_URL=http://kamerplanter-recognition:8000
```

!!! danger "Nur aktivieren wenn Index befüllt ist"
    Wenn `INFERENCE_SERVICE_ENABLED=true` gesetzt ist und der Referenz-Index leer ist, fällt das System auf Pl@ntNet zurück — aber **nur, wenn ein Pl@ntNet-Key konfiguriert und die Einwilligung erteilt ist**. Ist beides nicht der Fall, liefert die Erkennung keine Ergebnisse.

!!! warning "Beide Prozesse brauchen dieselbe Konfiguration (DSGVO-Löschung, interne Referenz: Issue #1753)"
    Nutzer können eigene Fotos als Referenzbild zur Erkennungsbasis beitragen (siehe [Foto der neuen Pflanze zuordnen](../user-guide/plant-identification.md#foto-der-neuen-pflanze-zuordnen)). Die planmäßige Art.-17-Löschung dieser beigetragenen Referenzvektoren läuft **im Celery-Worker**, nicht im Backend. Ist `INFERENCE_SERVICE_ENABLED`/`INFERENCE_SERVICE_URL` nur auf dem Backend gesetzt, hält der Worker fällige Löschungen als Konfigurationsfehler zurück (`partially_completed`, kein Löschversuch wird verbraucht), und eine Mandantenlöschung antwortet mit HTTP 503. Ein einmal geschriebener Beitrag wird dauerhaft vermerkt — das Deaktivieren der Variable nach dem ersten Beitrag hält also alle künftigen Löschungen an, bis sie auf beiden Prozessen wieder gesetzt ist.

    Dasselbe gilt für beigetragene Schädlingsbild-Vektoren (Issue #1759): Sobald ein Platform-Admin ein Nutzer-Schädlingsfoto zur Erkennungsbasis freigegeben hat, benötigt der Celery-Worker `PEST_DETECTION_ENABLED` **oder** `INFERENCE_SERVICE_ENABLED` zusammen mit `INFERENCE_SERVICE_URL`, um die planmäßige Löschung auszuführen — unabhängig davon, ob die Freigabe noch aktiv ist. Fehlt beides auf dem Worker, gilt dieselbe Zurückhaltung; das Löschen eines einzelnen eigenen Schädlingsfotos schlägt zusätzlich mit HTTP 502 fehl und das Foto bleibt bestehen, solange der Inferenz-Service nicht erreichbar ist.

---

## Helm-Konfiguration

### Entwicklung (Skaffold)

Im Entwicklungs-Workflow wird der Inferenz-Service über das Skaffold-Profil `recognition` als separates Helm-Release `kamerplanter-recognition` gestartet. Konfiguration in `helm/kamerplanter/values-dev-recognition.yaml` — der pgvector-Speicher wird mit dem `kamerplanter-ki`-Release geteilt (siehe Überblick oben).

### Produktion (ArgoCD — Single-Release)

!!! warning "Mindest-Image-Tag: v0.0.17"
    Das CI-Image `ghcr.io/nolte/kamerplanter-inference-service` wird erst ab Release **v0.0.17** publiziert (ab diesem Release enthält der Workflow den `build-inference-service`-Job). ArgoCD-Applications müssen auf `v0.0.17` oder höher pinnen — ältere Tags enthalten das Image nicht.

In Produktion laufen der Inferenz-Service und eine **dedizierte** pgvector-Instanz (`vectordb`) im **selben** Helm-Release wie Backend und Frontend (Release-Name `kamerplanter`). Das Chart `helm/kamerplanter/values.yaml` enthält dafür zwei zusätzliche Controller, die standardmäßig deaktiviert sind: `vectordb` und `inference-service`. Der Operator aktiviert sie über `valuesObject` in der ArgoCD-Application.

!!! warning "Ein Secret-Schlüssel: `POSTGRES_PASSWORD`"
    Der Operator setzt **vor** dem ersten Deploy genau **einen** Schlüssel in `kamerplanter-secrets`: `POSTGRES_PASSWORD`. Den verlangt der `vectordb`-Container (PostgreSQL 19) zwingend unter diesem Namen; der `inference-service` leitet sein eigenes `VECTORDB_PASSWORD` per `secretKeyRef` aus **demselben** Schlüssel ab (das Chart verdrahtet das). Kein Passwort landet im Chart oder in Git, und beide Container ziehen gezielt nur diesen einen Schlüssel — nicht das ganze Secret per `envFrom`.

    Schlüssel generieren und setzen (bestehende Secret-Schlüssel bleiben erhalten):

    ```bash
    PW=$(openssl rand -base64 24)
    kubectl patch secret kamerplanter-secrets -n kamerplanter --type merge \
      -p "{\"stringData\":{\"POSTGRES_PASSWORD\":\"$PW\"}}"
    ```

    Falls `kamerplanter-secrets` noch nicht existiert:

    ```bash
    kubectl create secret generic kamerplanter-secrets -n kamerplanter \
      --from-literal=POSTGRES_PASSWORD="$(openssl rand -base64 24)"
    ```

    Wird `kamerplanter-secrets` über ESO / Sealed Secrets / Vault gespeist, trage `POSTGRES_PASSWORD` stattdessen an der Quelle ein.

**ArgoCD Application — `spec.sources[].helm.valuesObject`:**

```yaml
controllers:
  vectordb:
    enabled: true
  inference-service:
    enabled: true
  backend:
    containers:
      main:
        env:
          INFERENCE_SERVICE_ENABLED: "true"
          INFERENCE_SERVICE_URL: "http://kamerplanter-inference-service:8000"
  celery-worker:
    containers:
      main:
        env:
          INFERENCE_SERVICE_ENABLED: "true"
          INFERENCE_SERVICE_URL: "http://kamerplanter-inference-service:8000"
service:
  vectordb:
    enabled: true
  inference-service:
    enabled: true
persistence:
  inference-service-tmp:
    enabled: true
networkpolicies:
  vectordb:
    enabled: true
  inference-service:
    enabled: true
```

!!! warning "`INFERENCE_SERVICE_ENABLED`/`-URL` gehört auf BEIDE Controller"
    Das Backend schreibt Nutzerbeiträge in den Referenz-Index, der Celery-Worker führt die planmäßige Art.-17-Löschung dieser Beiträge aus (Issue #1753) — beide Controller brauchen deshalb denselben Wert. Fehlt die Konfiguration auf dem `celery-worker`, hält der Worker fällige Löschungen als Konfigurationsfehler zurück und eine Mandantenlöschung antwortet mit HTTP 503, solange bereits Beiträge auf dem Index liegen. Dasselbe gilt für beigetragene, freigegebene Schädlingsbild-Vektoren (Issue #1759) — hier genügt alternativ `PEST_DETECTION_ENABLED` auf beiden Controllern.

Ressourcen und Sicherheitskontext (Chart-Defaults, nicht überschreiben sofern nicht nötig):

| Komponente | CPU request/limit | RAM request/limit | Besonderheit |
|-----------|-------------------|-------------------|-------------|
| `vectordb` | 50m / 500m | 128Mi / 512Mi | StatefulSet, 5Gi PVC (`/var/lib/postgresql/data`, `PGDATA` = `.../pgdata`), uid/gid/fsGroup 999 (postgres), `helm.sh/resource-policy: keep` |
| `inference-service` | 250m / 2 | 512Mi / 2Gi | `readOnlyRootFilesystem: true`, memory-backed `/tmp` emptyDir |

Service-Hostnamen im Cluster (Release-Name `kamerplanter`):

- Backend → Inferenz-Service: `http://kamerplanter-inference-service:8000`
- Inferenz-Service → pgvector: `kamerplanter-vectordb:5432` (Chart-Default für `VECTORDB_HOST`)

### Aktivierungsreihenfolge in Produktion

!!! warning "Reihenfolge einhalten (Produktion)"
    Den Stack (vectordb + inference-service) deployen und den Referenz-Index befüllen, **bevor** `INFERENCE_SERVICE_ENABLED=true` gesetzt wird. Andernfalls findet die Erkennung keinen Referenz-Index und gibt keine Ergebnisse zurück.

1. ArgoCD-Application mit den oben gezeigten `valuesObject`-Feldern (ohne `INFERENCE_SERVICE_ENABLED: "true"`) deployen. Warten, bis `kamerplanter-vectordb` und `kamerplanter-inference-service` `Ready` sind.
2. Referenz-Index befüllen (identisch mit Schritt 2 im Entwicklungs-Pfad oben — das `kubectl exec`-Ziel ist `deploy/kamerplanter-backend`).
3. `INFERENCE_SERVICE_ENABLED: "true"` (und `INFERENCE_SERVICE_URL`) **sowohl unter `controllers.backend` als auch unter `controllers.celery-worker`** in das `valuesObject` eintragen und die Application synchronisieren.

### Ressourcenbedarf

| Szenario | RAM | CPU | Latenz/Anfrage |
|----------|-----|-----|---------------|
| DINOv2 ViT-S/14 | 512 MB – 1 GB | 0,5–2 Kerne | 500ms–2s (CPU) |

!!! tip "Raspberry Pi / ARM"
    DINOv2 ViT-S/14 läuft auf ARM64 (Raspberry Pi 4/5, Apple Silicon). Die Latenz ist höher (~3–8s), aber für Batch-Indexierung und interaktive Erkennung ausreichend.

---

## Umgebungsvariablen

| Variable | Pflicht | Standard | Beschreibung |
|----------|:-------:|----------|-------------|
| `VECTORDB_HOST` | Nein | `localhost` | Hostname der pgvector-Datenbank. Im Cluster abhängig von der Topologie: DEV/Separate-Release → `kamerplanter-ki-vectordb` (geteilter KI-Stack); Produktion/Single-Release → `kamerplanter-vectordb` (dediziert, Chart-Default) |
| `VECTORDB_PORT` | Nein | `5432` | Port der pgvector-Datenbank |
| `VECTORDB_DATABASE` | Nein | `kamerplanter_vectors` | Datenbankname |
| `VECTORDB_USERNAME` | Nein | `postgres` | Datenbankbenutzer |
| `VECTORDB_PASSWORD` | Nein | `changeme` | Datenbankpasswort. In Produktion (Single-Release) per `secretKeyRef` aus dem **einen** Secret-Schlüssel `POSTGRES_PASSWORD` abgeleitet — nicht separat setzen |
| `MODEL_NAME` | Nein | `dinov2_vits14` | ONNX-Modellname |
| `MODEL_PATH` | Nein | `/app/models/dinov2` | Verzeichnis mit dem ONNX-Modellartefakt (`model.onnx`) |
| `CONFIDENCE_AUTO_ACCEPT` | Nein | `0.85` | Konfidenz-Schwelle für direkte Übernahme |
| `CONFIDENCE_SHOW_RESULTS` | Nein | `0.10` | Minimale Konfidenz für Anzeige in der Liste |

| Variable (Backend UND Celery-Worker) | Pflicht | Standard | Beschreibung |
|--------------------|:-------:|----------|-------------|
| `INFERENCE_SERVICE_ENABLED` | Nein | `false` | Lokalen Inferenz-Pfad aktivieren. **Muss auf Backend und Celery-Worker identisch gesetzt sein** — der Worker führt die planmäßige DSGVO-Löschung beigetragener Referenzvektoren (Issue #1753) und beigetragener Schädlingsbild-Vektoren (Issue #1759, alternativ über `PEST_DETECTION_ENABLED`) aus und braucht denselben Zugang wie das Backend, das sie schreibt. |
| `INFERENCE_SERVICE_URL` | Nein | `http://kamerplanter-recognition:8000` | Interne URL des Inferenz-Service. Ebenfalls auf beiden Prozessen identisch setzen. |
| `PLANTNET_API_KEY` | Nein | — | Pl@ntNet API-Key für Fallback (optional, nur Backend) |

---

## Endpunkte des Inferenz-Service (intern)

Die Endpunkte sind nur clusterintern erreichbar und nicht über den Ingress exponiert.

| Methode | Pfad | Beschreibung |
|---------|------|-------------|
| `POST` | `/embed` | Einzelbild → Embedding-Vektor |
| `POST` | `/embed/batch` | Mehrere Bilder → Embedding-Vektoren (Beschaffung) |
| `POST` | `/match` | Bild → Top-k ähnlichste Arten mit Konfidenz (Query-Param `k`, Standard `5`, max. `50`) |
| `POST` | `/reference` | Embedding + Provenienz in pgvector speichern |
| `GET` | `/reference/{species_key}` | Indexierte Referenzen einer Art abrufen |
| `DELETE` | `/reference/{species_key}` | Referenzen einer Art löschen (Re-Index) |
| `POST` | `/reference/contributions/erase-by-contributor` | DSGVO-Löschung (Art. 17): entfernt alle vom angegebenen Nutzer beigetragenen Referenzvektoren (`source = user_contributed`), optional auf einen Mandanten eingeschränkt. Kuratierte Referenzen bleiben unberührt. Vom Celery-Worker aufgerufen. |
| `POST` | `/reference/contributions/erase-by-tenant` | Mandantenlöschung: entfernt alle von einem Mandanten beigetragenen Referenzvektoren (`source = user_contributed`). Vom Backend bei der Mandantenlöschung aufgerufen. |
| `POST` | `/pest/reference/contributions/erase` | DSGVO-Löschung (Art. 17, Issue #1759): entfernt die angegebenen beigetragenen Schädlingsbild-Vektoren (`source = user_contributed`) anhand ihrer Beitrags-Schlüssel — unabhängig davon, ob der Beitrag freigegeben oder zurückgenommen war. Vom Celery-Worker sowie beim Löschen eines einzelnen eigenen Schädlingsfotos aufgerufen. |
| `POST` | `/pest/reference/contributions/erase-by-tenant` | Mandantenlöschung (Issue #1759): entfernt alle von einem Mandanten beigetragenen Schädlingsbild-Vektoren (`source = user_contributed`). Vom Backend bei der Mandantenlöschung aufgerufen. |
| `POST` | `/pest/reference/contributions/keys` | Aufräumlauf für verwaiste Prototypen (Issue #1771): liefert eine Seite der Beitrags-Schlüssel im Index (`source = user_contributed`), aufsteigend sortiert, Cursor im Body (`after`, `limit` 1–1000, Standard 1000) statt in der URL. Vom Celery-Worker aufgerufen, um Schlüssel ohne zugehöriges `pest_image_contributions`-Dokument zu finden — siehe [Aufräumlauf: verwaiste Schädlingsbild-Prototypen](../guides/data-retention.md). |
| `GET` | `/health` | Liveness-Probe |
| `GET` | `/ready` | Readiness-Probe (Modell geladen?) |
| `GET` | `/modelinfo` | Modellname, Dimension, Eingabegröße, Lizenz, Prüfsumme |

Wie alle nicht-Probe-Endpunkte erfordern auch die vier Lösch-Endpunkte den gemeinsamen `INTERNAL_SERVICE_TOKEN` (`Authorization: Bearer <token>`) — ohne gültiges Token antworten sie mit `401`. Ein leerer bzw. blanker Schlüssel im Request-Body wird mit `422` abgelehnt (die Antwort nennt nur das betroffene Feld, nie den Wert).

---

## Lizenzen und Rechtliches

| Komponente | Lizenz | Hinweis |
|------------|--------|---------|
| DINOv2 Basis-Backbone (Meta) | Apache-2.0 | Vor Produktivnahme LICENSE im offiziellen Repo verifizieren |
| ONNX Runtime (Microsoft) | MIT | — |
| Referenzbilder (GBIF) | CC0 / CC-BY | Nur diese Lizenzen werden indexiert |
| PlantCLEF Fine-tune-Gewichte | CC-BY-NC | **Werden nicht verwendet** (nicht-kommerzielle Einschränkung) |
| Pl@ntNet API (Fallback) | ToS, frei ≤500/Tag | Nur mit Nutzer-Consent, nur als Fallback |

!!! danger "PlantCLEF-Gewichte nicht verwenden"
    Die auf dem PlantCLEF-2024-Datensatz fein abgestimmten DINOv2-Gewichte stehen unter CC-BY-NC-Lizenz (nicht-kommerziell). Diese Gewichte werden **nicht** verwendet. Kamerplanter nutzt ausschließlich das Apache-2.0-lizenzierte Basis-Backbone von `facebookresearch/dinov2`.

---

## Fehlerbehebung

??? question "Der Inferenz-Service startet nicht — Fehler: Modell nicht gefunden"
    Das ONNX-Artefakt wurde möglicherweise nicht exportiert. Prüfe den Build-Log des `inference-service`-Images auf den Schritt `export_dinov2_onnx.py`. Führe `skaffold build -m recognition` erneut aus.

??? question "Erkennung liefert immer 'keine Ergebnisse' obwohl der Service läuft"
    Prüfe, ob der Referenz-Index befüllt ist (`/api/v1/admin/reference-images/coverage`). Ein leerer Index liefert keine Treffer. Führe `acquire_all_reference_images_task` aus (Schritt 2).

??? question "Die Celery-Task läuft sehr lange — ist das normal?"
    Ja. Der GBIF-Abruf für alle mitgelieferten Arten — mit je bis zu 40 Bild-Kandidaten, anschließender Embedding-Berechnung und Indexierung — kann je nach Artenzahl, Hardware und Netzwerkgeschwindigkeit mehrere Stunden dauern. Der Task ist idempotent — bei Abbruch lässt er sich erneut starten.

??? question "Wie aktualisiere ich den Referenz-Index für eine einzelne Art?"
    Nutze den Admin-Endpoint `POST /api/v1/admin/reference-images/acquire/{species_key}` — er löst intern den Celery-Task `acquire_reference_images_task` für die Art aus.

??? question "Eine Konto- oder Mandantenlöschung bleibt hängen, obwohl `INFERENCE_SERVICE_ENABLED` gesetzt ist"
    Prüfe, ob die Variable auf **beiden** Prozessen identisch gesetzt ist: Backend UND Celery-Worker. Eine Löschung, die von beigetragenen Referenzvektoren betroffen ist, bleibt als Konfigurationsfehler (`partially_completed`) offen bzw. eine Mandantenlöschung antwortet mit HTTP 503, solange der Celery-Worker die Variable nicht hat (Issue #1753). Dasselbe gilt für beigetragene Schädlingsbild-Vektoren, wenn dem Celery-Worker sowohl `PEST_DETECTION_ENABLED` als auch `INFERENCE_SERVICE_ENABLED` fehlen (Issue #1759). Nach dem Nachtragen läuft die Löschung beim nächsten täglichen Lauf automatisch nach.

??? question "Ein vor Issue #1766 gelöschter Schädlingsfoto-Beitrag hat noch einen Prototyp im Index — wie wird der entfernt?"
    Ein täglicher Aufräumlauf (`pest_image.sweep_orphaned_prototypes`, 04:30 UTC) findet und löscht solche verwaisten Prototypen automatisch. Details, Log-Ereignisse und der manuelle Trigger-Befehl: [Aufräumlauf: verwaiste Schädlingsbild-Prototypen](../guides/data-retention.md).

---

## Siehe auch

- [Pflanzen-Bilderkennung verwenden](../user-guide/plant-identification.md)
- [Architektur der Bilderkennung](../architecture/ai-architecture.md#bilderkennung-dinov2)
- [Betriebsprofile](betriebsprofile.md) — Welche KI-Komponenten sind in welchem Profil enthalten?
- [ArgoCD-Deployment](argocd.md) — Produktiv-Deployment mit ArgoCD (Application-Konfiguration, Sync-Strategien)
- [Helm Charts](helm.md) — Allgemeine Helm-Konfiguration
- [Umgebungsvariablen](../reference/environment-variables.md)
