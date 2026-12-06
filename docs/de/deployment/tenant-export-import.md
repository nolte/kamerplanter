# Mandanten exportieren und importieren (Runbook)

Mit dem Mandanten-Export sicherst du **einen** Garten (Mandanten) als Archiv, ohne die ganze Datenbank anzufassen. Mit dem Import spielst du so ein Archiv als **neuen** Mandanten ein — in dieselbe oder in eine andere Kamerplanter-Installation. Damit kannst du einen einzelnen Garten wiederherstellen, ihn von einer geteilten in eine eigene Installation umziehen oder ihn vor der endgültigen Löschung noch sichern.

Diese Seite richtet sich an Betreiber und Plattform-Admins. Die Datenbank-Sicherung der ganzen Installation beschreibt [Backup & Wiederherstellung](backup-restore.md).

!!! warning "Noch nicht implementiert"
    Den Export startest du in den Garten-Einstellungen (Tab **Export**), den Import als Plattform-Admin in der **Plattform-Verwaltung** über **Import öffnen** (Karte „Garten importieren“) (interne Referenz: REQ-056 §15). Die Mitglieder-Zuordnung trägst du dort von Hand ein: Die Schlüssel stehen in `members.jsonl` im Archiv, die Seite liest das Archiv nicht aus. Eine Liste früherer Importe gibt es noch nicht, die Import-Kennung steht in der Adresse der Seite. Sensor-Messwerte aus TimescaleDB stehen im Archiv, der Import spielt sie aber noch nicht ein. <!-- REQ-056 / Issue #2138 -->

---

## Was im Archiv steckt — und was nicht

Das Archiv ist eine ZIP-Datei im Format `kamerplanter-tenant-export/1`. Es enthält alles, was beim Löschen des Mandanten entfernt würde — abzüglich einer festen Liste von Ausnahmen, die mit Begründung im Archiv selbst steht (`manifest.json`, Feld `excluded`).

| Teil | Inhalt |
|---|---|
| `manifest.json` | Format, Migrationsstand der Quelle, Erstellzeit, eine zufällige Kennung der Quelle, je Datei Anzahl und SHA-256-Prüfsumme, die Liste der Ausnahmen |
| `tenant.json` | Name, Kurzname, Beschreibung und Einstellungen des Gartens |
| `collections/<name>.jsonl` | jeder Datensatz des Gartens: Standorte, Pflanzen, Durchläufe, Tagebuch, Aufgaben, Tanks, Sensoren, Ernte- und Behandlungsdokumentation, eigene Arten, Sorten, Dünger, Substrate und alles Weitere |
| `edges/<name>.jsonl` | die Verbindungen zwischen diesen Datensätzen und zu globalen Katalogeinträgen (Arten, Familien, Schädlinge …) |
| `members.jsonl` | je Mitglied: interne Kontokennung, Anzeigename, Rolle, Zusatzberechtigungen, Beitrittsdatum — **keine** E-Mail-Adresse |
| `objects/…` | die Originale der Fotos und Anhänge; Vorschaubilder entstehen nach dem Import beim ersten Aufruf neu |
| `timeseries/readings.csv` | nur mit TimescaleDB und nur, wenn der Garten Messwerte hat: die Sensor-Messwerte des Gartens — Rohwerte der letzten 90 Tage und die Stunden- und Tageswerte, soweit sie noch aufbewahrt werden (Spalte `series`: `raw`, `hourly`, `daily`) |

**Messwerte im Archiv:** `timeseries/readings.csv` ist eine CSV-Datei mit Kopfzeile, eine Zeile je Messwert bzw. je Stunden- oder Tageswert. Die Spalten stehen in `manifest.json` unter `timeseries.readings.columns`; leere Zellen heißen „kein Wert“. Beginnt ein Text mit `=`, `+`, `-` oder `@`, steht ein `'` davor, damit eine Tabellenkalkulation ihn nicht als Formel ausführt. Die Datei zählt zum Archiv wie jeder andere Teil: Sie hat ihre Prüfsumme im Manifest, die Signatur deckt sie ab, und sie zählt gegen die Größengrenze des Exports. Der Import liest sie **nicht** ein — er prüft nur, dass sie im Manifest steht, und meldet im Bericht, wie viele Zeilen er übergangen hat (`not_imported:timeseries/readings.csv`). Ohne TimescaleDB (`TIMESCALEDB_ENABLED=false`) fehlt die Datei; das Archiv ist trotzdem vollständig.

**Nicht** im Archiv: Konten und Anmeldedaten, Sitzungen, API-Schlüssel, Einladungen, verschlüsselte Zugangsdaten von Integrationen (KI-Anbieter, InvenTree), die Freigaben der Home-Assistant-Entitäten, das Sicherheitsprotokoll und die anderen Audit-Protokolle, Benachrichtigungen, iCal-Abonnements, KI-Gespräche und Caches, Parzellen-Zuordnungen, Export-Anträge und Erkennungsvektoren.

!!! info "Das Archiv enthält personenbezogene Daten"
    Standortkoordinaten, Tagebuchtexte und Fotos der Mitglieder gehören dazu. Bewahre das Archiv entsprechend auf und lösche es, sobald du es nicht mehr brauchst. In Kamerplanter selbst ist es 72 Stunden ladbar (`RETENTION_EXPORT_FILE_RETENTION_HOURS`), danach löscht die Installation es.

---

## Garten exportieren

### Wer darf exportieren

- Ein Mitglied mit der Rolle **Leitung** und der Zusatzberechtigung **Verwaltung**, solange der Garten aktiv oder zur Löschung vorgemerkt ist.
- Ein **Plattform-Admin** in jedem Zustand außer gelöscht — auch für einen gesperrten oder verwaisten Garten.

Beide bestätigen mit dem eigenen Passwort (oder, ohne lokales Passwort, mit einer frischen Anmeldung bzw. einem E-Mail-Code). Ein API-Schlüssel oder ein Service Account kann weder exportieren noch ein Archiv auflisten oder herunterladen. Je Garten läuft höchstens ein Export gleichzeitig, und höchstens `TENANT_EXPORTS_PER_DAY` Exporte (Standard `3`) dürfen innerhalb von 24 Stunden angefordert werden — fehlgeschlagene zählen mit. Bei jedem Export bekommen alle Mitglieder mit Verwaltung eine E-Mail, und das Sicherheitsprotokoll vermerkt `tenant_export_requested`.

### Ablauf

1. Export anfordern:

    ```bash
    curl -X POST https://<deine-instanz>/api/v1/tenants/<slug>/exports \
      -H "Authorization: Bearer <access-token>" \
      -H "Content-Type: application/json" \
      -d '{"current_password": "<dein Passwort>"}'
    ```

    Als Plattform-Admin: `POST /api/v1/admin/platform/tenants/<tenant-key>/exports`. Die Antwort ist `202` mit dem Schlüssel des Exports (`key`) und `status: pending`.

2. Warten, bis `status` auf `completed` steht:

    ```bash
    curl https://<deine-instanz>/api/v1/tenants/<slug>/exports \
      -H "Authorization: Bearer <access-token>"
    ```

    Der Export läuft im Hintergrund auf der Warteschlange `bulk`. Bei großen Gärten dauert das einige Minuten. `failed` heißt, der Export hat kein Archiv geschrieben. `failure_reason` nennt den Grund:

    - `too_large`: Das Archiv wäre größer als die Exportgrenze — das Speicherkontingent des Gartens plus 10 %, höchstens aber die Importgrenze dieser Installation (`TENANT_IMPORT_MAX_UPLOAD_MB`, mit den Helm-Werten 512 MiB). So bleibt jedes Archiv importierbar, auch bei unbegrenztem Speicherkontingent. Auch ein volles `/tmp` des Workers endet so.
    - `not_importable`: Das Archiv hätte die Größe eingehalten, aber der Import würde es ablehnen — zum Beispiel weil `manifest.json` bei sehr vielen Dateien über 1 MiB wüchse oder eine Datei mehr Zeilen hätte, als der Import liest. `failure_detail` nennt die verletzte Grenze, `failure_entries` die betroffenen Dateien. Siehe [Archivgröße und /tmp](#archivgrosse-und-tmp).

3. Archiv herunterladen (nur die Person, die den Export angefordert hat):

    ```bash
    curl -o garden.zip https://<deine-instanz>/api/v1/tenants/<slug>/exports/<export-key>/download \
      -H "Authorization: Bearer <access-token>"
    ```

    Das Sicherheitsprotokoll vermerkt jeden Download (`tenant_export_downloaded`).

### Signatur

Deine Installation signiert jedes Archiv, das sie schreibt (`manifest.json`, Feld `signature`). Beim Import in **dieselbe** Installation meldet der Import `verified: true`: Das Archiv ist genau das hier geschriebene. Ein Archiv aus einer anderen Installation, ein unsigniertes oder ein nach dem Export verändertes wird mit `verified: false` importiert — sein Inhalt ist dann nur so vertrauenswürdig wie die Person, die es dir gegeben hat. Der Signaturschlüssel kommt aus `TENANT_EXPORT_SIGNING_SECRET`; ist das leer, wird er wie bisher aus `JWT_SECRET_KEY` abgeleitet (siehe [Signaturschlüssel](#signaturschlussel)).

!!! warning "Nicht im Archiv"
    Die Schlüssel von Integrationen (zum Beispiel der OpenWeatherMap-Schlüssel einer Wetterquelle) werden aus dem Archiv entfernt. Richte sie in der Zielinstallation neu ein.

---

## Archiv importieren (Plattform-Admin)

Ein Import legt **immer einen neuen Garten** an. Er führt nie in einen bestehenden Garten zusammen, und jeder Datensatz bekommt eine neue interne Kennung — so kann ein Archiv keinen Datensatz eines anderen Gartens überschreiben.

### Vorbereiten

- **Mitglieder zuordnen:** Das Archiv kennt die Mitglieder nur über ihre alte interne Kennung (`user_key` in `members.jsonl`). Für jedes Mitglied, das im neuen Garten wieder dabei sein soll, nennst du die E-Mail-Adresse eines **bestehenden** Kontos in der Zielinstallation (es muss **aktiv** sein — ein deaktiviertes Konto lehnt der Import ab) **und die Rolle und Zusatzberechtigungen**, die diese Person bekommt. Die Rollen im Archiv sind nur ein Hinweis; der Import übernimmt deine Angabe. Nicht zugeordnete Mitglieder entfallen; Einträge, die sie verfasst haben, tragen danach das Pseudonym `_anonymized`.
- **Eigentümer:** Der neue Garten gehört dem dienstältesten zugeordneten Mitglied, dem du Leitung und Verwaltung gibst — mit genau den Zusatzberechtigungen, die du ihm gibst (gibst du nur `management`, bekommt es nicht zusätzlich `technical`). Ordnest du keines zu, gehört er dir mit beiden Zusatzberechtigungen, bis du ihn übergibst; so hat jeder importierte Garten jemanden, der ihn verwalten kann. Im Sicherheitsprotokoll stehst in beiden Fällen du als Handelnde:r jeder angelegten Mitgliedschaft.
- **Katalog:** Die Zielinstallation braucht alle globalen Katalogeinträge, auf die das Archiv verweist (Arten, Familien, Schädlinge …). Fehlt einer, endet der Import mit `failed` und der Liste, und nichts wird geschrieben. Ausnahme: Die Beetvorlage oder das Substrat eines Beets, die weder im Archiv noch im Katalog stehen, lassen den Import nicht scheitern — der Import entfernt diesen Verweis am Beet und importiert das Beet ohne Vorlage bzw. Substrat.

### Ablauf

```bash
curl -X POST https://<deine-instanz>/api/v1/admin/platform/tenant-imports \
  -H "Authorization: Bearer <access-token>" \
  -F "archive=@garden.zip" \
  -F 'member_mapping={"<alter user_key>": {"email": "anna@example.com", "role": "lead", "admin_scopes": ["management"]}}' \
  -F "current_password=<dein Passwort>"
```

Optional wählst du mit `-F "plan_key=<plan>"` den Plan des neuen Gartens; sonst bekommt er den Standardplan. Deine Bestätigung ist an diese Datei gebunden: Bestätigst du statt mit dem Passwort mit einem Token einer frischen Anmeldung, forderst du es für das Ziel `archive:<die ersten 32 Hex-Zeichen des SHA-256 der Datei>` an (`sha256sum garden.zip | cut -c1-32`). Die Antwort ist `202` mit dem Schlüssel des Imports. Geprüft ist zu diesem Zeitpunkt nur, was ohne Öffnen des Archivs feststeht (siehe [Wenn der Import ablehnt](#wenn-der-import-ablehnt)); das Archiv selbst prüft der Hintergrundprozess. Darum steht `verified` (siehe [Signatur](#signatur)) erst nach dieser Prüfung fest und ist bis dahin `null`.

Solange der Import schreibt, hat der neue Garten den Zustand **Wird importiert**: Niemand kann ihn öffnen, und die Mitgliedschaften werden erst am Ende aktiv. Den Stand und am Ende den Bericht (Anzahl je Datenart, keine Inhalte; über null auch `nulled_references`, die Zahl der Verweise, die der Import entfernen musste) liest du so:

```bash
curl https://<deine-instanz>/api/v1/admin/platform/tenant-imports/<import-key> \
  -H "Authorization: Bearer <access-token>"
```

Den Stand liest du wie den Import selbst nur angemeldet als Person, nicht mit einem API-Schlüssel (`403`).

`completed` nennt in `target_tenant_key` den neuen Garten. Das Sicherheitsprotokoll vermerkt `tenant_import_requested` und `tenant_imported` sowie jede angelegte Mitgliedschaft. Auch ein abgelehnter oder gescheiterter Import steht dort als `tenant_import_requested` — mit dem Ergebnis (`refused:<Code>`, `failed:<Code>`, `cleanup_pending:<Code>`) und dem SHA-256 des Archivs, sodass du nachvollziehen kannst, wer welches Archiv versucht hat. Das gilt auch für früh abgelehnte Uploads: fehlende Plattform-Admin-Rolle (`refused:FORBIDDEN`), ein zu großes Archiv (`refused:PAYLOAD_TOO_LARGE`) und eine fehlende, falsche oder gesperrte Bestätigung (zum Beispiel `refused:UNAUTHORIZED`, `refused:STEP_UP_LOCKED`) stehen mit deinem Konto im Protokoll. `refused:FORBIDDEN` wird je Konto höchstens so oft vermerkt, wie `RATE_LIMIT_TENANT_IMPORT` Importe zulässt (Standard 10 je Stunde); weitere Versuche im selben Zeitfenster werden weiter abgelehnt, aber nicht mehr protokolliert. Keinen Eintrag hinterlassen Anfragen ohne Anmeldung und Uploads, die schon Proxy oder Backend wegen ihrer Größe mit `413` abweisen, bevor ein Konto feststeht.

### Wenn der Import ablehnt

Der Import prüft in zwei Stufen. **Beim Hochladen** prüft das Backend nur, was ohne Öffnen des Archivs feststeht: Lehnt es ab, speichert es weder das Archiv noch einen Import-Datensatz, und du bekommst die Antwort sofort.

| Antwort beim Hochladen | Bedeutung | Was du tust |
|---|---|---|
| `401` / `429 STEP_UP_LOCKED` | die Bestätigung fehlt, ist falsch oder nach zu vielen Fehlversuchen gesperrt | mit dem eigenen Passwort (oder Token bzw. Code für genau diese Datei) bestätigen; nach einer Sperre warten |
| `403` | du bist keine Plattform-Admin, oder die Anfrage kommt mit einem API-Schlüssel | als Plattform-Admin angemeldet hochladen |
| `413` | größer als die Upload-Grenze des Imports — `TENANT_IMPORT_MAX_UPLOAD_MB`, höchstens aber `UPLOAD_SPOOL_BUDGET_MB` (siehe [Archivgröße und /tmp](#archivgrosse-und-tmp)) | beide Grenzen gemeinsam anheben oder Garten verkleinern |
| `422 IMPORT_MEMBER_NOT_FOUND` | eine Zuordnung nennt kein bestehendes, aktives Konto, ein Konto doppelt oder eine ungültige Rolle; `details` nennt die betroffenen Zeilen (alte Kennung) | Zuordnung korrigieren |
| `422 VALIDATION_ERROR` | der gewählte Plan existiert nicht, oder die Installation hat keinen Dateispeicher | `plan_key` korrigieren; Speicher einrichten |
| `429` | mehr als `RATE_LIMIT_TENANT_IMPORT` Import-Anfragen | später erneut |

Jedes andere Archiv nimmt das Backend mit `202` an — auch ein beschädigtes. **Im Hintergrund** prüft der Worker dann das Archiv. Findet er einen Fehler, endet der Import mit `failed`, ohne dass ein Garten entsteht, und das hochgeladene Archiv wird gelöscht. Die Statusabfrage (und die Statuskarte auf der Import-Seite) nennt in `failure_reason` den Code und in `failure_entries` bis zu 200 betroffene Einträge — Bezeichner aus dem Archiv wie Katalog- und Mitgliedsschlüssel, Dateipfade mit ihrem angegebenen Typ oder Datensatz und Feld, nie den Inhalt eines Datensatzes oder einer Datei.

Zu dieser Prüfung gehört die **Dokumentprüfung**: Der Worker hält jeden Datensatz des Archivs gegen das Datenmodell dieser Installation, bevor er den Garten anlegt — und zwar so, wie der Import ihn schreiben würde: mit neuen Schlüsseln und umgeschriebenen Verweisen. Ein Verweis auf einen Datensatz, der im Archiv fehlt, würde dabei geleert; ist das Feld Pflicht (etwa die Pflanze eines Düngevorgangs), lehnt der Worker ab, statt einen Datensatz zu schreiben, den die Anwendung später nicht öffnen kann. Nimmt eines der Datenmodelle einer Datenart einen Datensatz nicht an — ein Wert außerhalb der erlaubten Liste (etwa eine Ausfallursache oder die Bodengefahr eines Beets), ein fehlendes Pflichtfeld oder ein falscher Typ —, lehnt er das ganze Archiv ab. Dasselbe gilt für die Angaben zum Garten selbst in `tenant.json`: Fehlen Name, Kurzname oder Einstellungen oder haben sie (oder die Beschreibung) den falschen Typ, setzt der Import keinen Ersatzwert mehr ein, sondern lehnt ab. Ein Archiv, das diese Installation unverändert exportiert hat, besteht die Prüfung, auch wenn seinen Datensätzen später eingeführte Felder fehlen. Ausgenommen sind **Kanten** (Verbindungen zwischen Datensätzen): Sie haben kein Datenmodell und unterliegen weiter nur den Regeln für importierbare Kanten und ihre Enden. Felder, die ein Datenmodell nicht kennt, prüft der Import nicht. Bei einem großen Archiv verlängert die Prüfung die Hintergrundprüfung; der Import meldet dabei weiter seinen Fortschritt, damit ihn der Aufbewahrungsjob nicht als abgebrochen beendet.

| `failure_reason` | Bedeutung | Was du tust |
|---|---|---|
| `IMPORT_FORMAT_UNSUPPORTED` | keine ZIP-Datei, unbekanntes Format, zu viele oder zu große Dateien, ein Archiv, das entpackt zu groß würde (eine Datei mehr als 100-fach komprimiert, mehr als 250 000 Datensätze in einer Datei oder 1 000 000 insgesamt, mehr als 128 MiB Datensätze oder 1 GiB insgesamt, eine Zeile über 1 MiB oder mehr als 5 000 000 JSON-Werte insgesamt), ein `manifest.json` über 1 MiB, ein Datensatz, der nicht zum archivierten Garten gehört, eine Datei eines Typs, den diese Installation nicht annimmt (zum Beispiel SVG), oder das Archiv stammt aus einer neueren Installation | ein von Kamerplanter geschriebenes Archiv verwenden; Zielinstallation aktualisieren |
| `IMPORT_CHECKSUM_MISMATCH` | eine Datei im Archiv passt nicht zur Prüfsumme in `manifest.json` oder fehlt — das Archiv ist beschädigt | eine unbeschädigte Kopie verwenden |
| `IMPORT_UNDECLARED_REFERENCE` | das Archiv enthält ein Verweisfeld, das diese Installation nicht kennt | beide Installationen auf denselben Stand bringen |
| `IMPORT_MISSING_CATALOG_ENTRIES` | Katalogeinträge fehlen (ausgenommen Beetvorlage und Substrat eines Beets, deren Verweis der Import entfernt); die Liste steht in `failure_entries` | Katalog der Zielinstallation ergänzen (Seed-Stand prüfen) |
| `IMPORT_MEMBER_NOT_FOUND` | eine Zuordnung nennt eine alte Kennung, die kein Mitglied des Archivs ist | Zuordnung korrigieren, Import neu starten |
| `IMPORT_DOCUMENT_INVALID` | ein Datensatz passt nicht zum Datenmodell dieser Installation, oder `tenant.json` hat keinen Namen, keinen Kurznamen, keine Einstellungen oder einen Wert falschen Typs; `failure_entries` nennt je Fund `<Datenart>/<Schlüssel>: <Feld>` (zum Beispiel `locations/l1: soil_hazards[0].hazard`) bzw. `tenant.json: <Feld>` — den abgelehnten Wert nennt der Import nirgends | den Garten in der Quellinstallation neu exportieren und das unveränderte Archiv importieren; ein von Hand verändertes Archiv repariert der Import nicht. Stammt das Archiv aus einer älteren Installation, deren Werte es heute nicht mehr gibt, lässt es sich derzeit nicht importieren |
| `MEMBER_LIMIT_REACHED` | der Zielplan lässt weniger Mitglieder zu, als der neue Garten hätte — gezählt werden alle zugeordneten Konten und der Eigentümer (bestätigst du kein Mitglied als Leitung mit Verwaltung, bist das du) | weniger Mitglieder zuordnen oder einen Plan mit mehr Mitgliedern wählen (`plan_key`) |
| `STORAGE_QUOTA_EXCEEDED` | die Dateien des Archivs sind größer als das Speicherkontingent des Zielplans (gezählt wie im laufenden Garten: jede Datei einmal) | einen Plan mit mehr Speicher wählen |
| `PHOTO_QUOTA_EXCEEDED` | eine Pflanze im Archiv hat mehr Galeriefotos, als der Zielplan je Pflanze zulässt; `failure_entries` nennt sie | einen Plan mit mehr Fotos je Pflanze wählen |

Scheitert der Import erst während des Schreibens, entfernt er alles, was er bis dahin angelegt hat — zuerst die Datensätze, die er kennt, dann über die reguläre Gartenlöschung alles, was dem neuen Garten gehört (auch einen Schreibvorgang, dessen Ausgang unklar war), samt aller Dateien unter seinem Speicherpfad — und meldet `failed`. Die Kontingente des Zielplans prüft der Import im Lauf, bevor er den Garten anlegt: Fasst der Plan das Archiv nicht (auch wenn jemand ihn nach dem Hochladen verkleinert hat), endet er mit `failed` und dem Code der Dimension (zum Beispiel `MEMBER_LIMIT_REACHED`), ohne etwas geschrieben zu haben. Gelingt das Entfernen nicht vollständig (zum Beispiel weil die Datenbank gerade nicht erreichbar ist), meldet er `cleanup_pending`: Der halbe Garten bleibt im Zustand **Wird importiert** und damit unerreichbar, `target_tenant_key` nennt ihn, und der nächste stündliche Aufbewahrungsjob löscht ihn über die reguläre Gartenlöschung; danach steht der Import auf `failed`. Bricht sein Lauf ab (zum Beispiel bei einem Neustart des Workers), löscht der stündliche Aufbewahrungsjob den halben Garten nach sechs Stunden ohne Fortschritt über die reguläre Gartenlöschung und meldet `failed` mit `IMPORT_ABANDONED`. Ein halber Garten bleibt nicht stehen; nur die Protokolleinträge der angelegten Mitgliedschaften bleiben als Nachweis.

!!! info "Die Prüfsummen sind kein Herkunftsnachweis"
    Die Prüfsummen in `manifest.json` zeigen nur ein beschädigtes Archiv an: Wer eine Datei ändert, kann sie neu berechnen. Ob ein Archiv unverändert aus deiner Installation stammt, sagt allein `verified`.

!!! warning "Wiederherstellen neben dem noch bestehenden Original"
    Spielst du ein Archiv in **dieselbe** Installation ein, während der ursprüngliche Garten noch existiert, scheitert der Import an eigenen Arten mit demselben wissenschaftlichen Namen (die Datenbank erlaubt jeden Namen nur einmal) und wird vollständig zurückgerollt. Für eine Einzel-Wiederherstellung ist der ursprüngliche Garten in der Regel ohnehin verloren; sonst lösche ihn vorher oder importiere in eine andere Installation.

---

## Einstellungen

| Variable | Standard | Wirkung |
|---|---|---|
| `TENANT_EXPORTS_PER_DAY` | `3` | Exporte je Garten in 24 Stunden |
| `TENANT_IMPORT_MAX_UPLOAD_MB` | `512` | größtes Archiv in MiB, das ein Import annimmt — gilt nur für die Import-Route, höchstens bis `UPLOAD_SPOOL_BUDGET_MB` − 1; entpackt darf es unabhängig davon höchstens 1 GiB groß werden (die Messwerte nicht mitgezählt). Zugleich die Obergrenze jedes Exports: Backend **und** Worker brauchen denselben Wert |
| `UPLOAD_SPOOL_BUDGET_MB` | `52` (Helm-Chart: `565`) | Budget, das alle gleichzeitigen Uploads in `/tmp` des Backends teilen; das Chart rechnet `importMaxUploadMb` + 1 + `max(52, maxFileSizeMb + 1)` |
| `TENANT_EXPORT_SIGNING_SECRET` | leer | Geheimnis, mit dem die Archive signiert und geprüft werden (mindestens 32 Zeichen); leer = aus `JWT_SECRET_KEY` abgeleitet |
| `RATE_LIMIT_TENANT_IMPORT` | `10/hour` | Import-Anfragen je Konto |
| `RETENTION_EXPORT_FILE_RETENTION_HOURS` | `72` | wie lange ein Archiv ladbar bleibt (gilt auch für den persönlichen Datenexport) |

### Archivgröße und /tmp { #archivgrosse-und-tmp }

Mit den mitgelieferten Helm-Werten kommen Archive bis **512 MiB** durch, Export wie Import. Zwei Grenzen wirken dabei:

- **Die Größe:** Die Import-Route hat ihre **eigene** Upload-Grenze, `TENANT_IMPORT_MAX_UPLOAD_MB` plus 1 MiB für die Formular-Daten; jeder andere Upload bleibt bei `STORAGE_MAX_FILE_SIZE_MB` plus 1 MiB. Ein Export bricht spätestens an derselben Grenze mit `too_large` ab (bei kleinerem Speicherkontingent schon bei Kontingent plus 10 %), damit jedes Archiv wieder importierbar ist.
- **Die Zahl der Dateien:** `manifest.json` führt je Datei des Archivs einen Eintrag und darf höchstens 1 MiB groß sein. Das reicht geschätzt für einige Tausend Dateien (gemessen ist es noch nicht; der Handlauf unten hält die Manifestgröße fest). Ein Garten mit sehr vielen kleinen Dateien lässt sich deshalb schon unter 512 MiB nicht exportieren: Der Export endet mit `not_importable`, und `failure_detail` nennt die Grenze. Dasselbe gilt für die anderen Lesegrenzen des Imports (Zeilen je Datei, entpackte Größe, Kompressionsrate …, siehe [Wenn der Import ablehnt](#wenn-der-import-ablehnt)) — ein Export meldet nur dann `completed`, wenn der Archivleser und die Dateiprüfung des Imports dieser Installation das Archiv annehmen würden.

!!! warning "Was die Rückleseprüfung des Exports nicht abdeckt"
    Der Export liest sein fertiges Archiv mit dem Archivleser des Imports zurück (Größen, Zahl der Dateien, Prüfsummen, Zeilen, Verschachtelung) und prüft jede Datei wie der Import (gehört zu einem Anhang, erlaubter Dateityp, Größe je Datei). **Nicht** geprüft werden die Struktur- und Inhaltsprüfung der Datensätze (auch nicht die Dokumentprüfung gegen das Datenmodell) und das Dekodieren der Bilder: Beim Import wird jedes JPEG, PNG und WEBP streng dekodiert, ohne Metadaten neu geschrieben und gegen die Pixelgrenze geprüft. Ein Export mit `completed` kann deshalb beim Import trotzdem scheitern — zum Beispiel an einem beschädigten älteren Foto (`IMPORT_FORMAT_UNSUPPORTED`, „not a readable image of its stated type“) an einem Datensatz, den das Datenmodell der Zielinstallation nicht annimmt (`IMPORT_DOCUMENT_INVALID`), oder an fehlenden Katalogeinträgen der Zielinstallation.

Das Backend schreibt den Upload in sein `/tmp`, bevor es prüft, wer anfragt; darum begrenzt es die Import-Grenze zusätzlich auf `UPLOAD_SPOOL_BUDGET_MB` (das Budget, das alle gleichzeitigen Uploads in `/tmp` teilen) und schreibt beim Start `upload_route_ceiling_lowered_to_spool_budget` ins Log, wenn es das tut. Das Chart setzt das Budget auf Importgrenze + 1 MiB + das Budget der übrigen Uploads (mit den Standardwerten 565 MiB), sodass es die Grenze nicht senkt. Der Worker schreibt das Archiv beim Export und liest es beim Import über eine temporäre Datei (ab 32 MiB in `/tmp`). Im Chart liegen beide `/tmp` **auf der Platte des Knotens**, nicht im Arbeitsspeicher:

| Ressource | Chart-Wert | Bemessung |
|---|---|---|
| `persistence.backend-tmp.sizeLimit` | `1Gi` | größer als `UPLOAD_SPOOL_BUDGET_MB` |
| `persistence.celery-worker-tmp.sizeLimit` | `1536Mi` | zwei gleichzeitige Läufe (`--concurrency=2`) je an der Importgrenze plus ein Objekt (`maxFileSizeMb`) Überhang |
| Speicherlimit Backend | `2Gi` | unverändert |
| Speicherlimit Worker | `3Gi` | zwei gleichzeitige Importe an der Importgrenze, siehe unten; mit `celeryWorkers.dedicatedQueues` erben die Worker-Kopien den Wert |

**Arbeitsspeicher des Workers.** Der Export schreibt die Dateien Stück für Stück ins Archiv und prüft sie beim Zurücklesen in Blöcken, ohne sie zu behalten (gemessen: +4 MiB für 200 MiB Fotos). Der **Import** hält die Dateien des Archivs einmal im Arbeitsspeicher (gemessen: +203 MiB für 200 MiB Fotos; das Entfernen der Metadaten ersetzt sie einzeln, ohne zweite Kopie), dazu die eingelesenen Datensätze — rund das 5,4-Fache ihrer Bytes (gemessen: +316 MiB für 59 MiB JSONL), an der Lesegrenze von 128 MiB also rund 700 MiB; das Zurücklesen des Exports liest die Datensätze genauso ein. Ein Lauf an der Grenze braucht damit bis zu Importgrenze + 700 MiB. Der Worker führt zwei Aufgaben gleichzeitig aus (`--concurrency=2`), die beide Importe sein können: 2 × (512 + 700) + 512 MiB für die Worker-Prozesse = 2936 MiB, daher das Limit von `3Gi`. Die Anforderung (`requests`) bleibt bei 512 MiB — die Datensätze eines Gartens sind normalerweise wenige MiB groß. Reicht das Limit nicht, beendet Kubernetes den Worker wegen Speichermangels; die Aufgabe geht verloren, und der stündliche Aufbewahrungsjob beendet den Import erst nach sechs Stunden mit `IMPORT_ABANDONED`.

Der Knoten braucht dafür freien Plattenplatz. Überschreitet ein `emptyDir` seinen `sizeLimit`, räumt Kubernetes den Pod, statt dem Prozess „kein Platz“ zu melden; der Lauf endet dann erst nach sechs Stunden über den stündlichen Aufbewahrungsjob. Darum ist `/tmp` größer bemessen als die Grenze, an der der Export vorher mit `too_large` abbricht. Meldet das Dateisystem dennoch „kein Platz“ (eine volle Platte, Docker Compose), endet der Export ebenfalls mit `too_large`.

Für Archive bis N MiB hebst du **gemeinsam** an:

1. `tenantExport.importMaxUploadMb: N` (setzt `TENANT_IMPORT_MAX_UPLOAD_MB` an Backend und Worker sowie die Grenzen von Frontend-nginx und Ingress für genau diesen Pfad; das Spool-Budget wächst mit).
2. `persistence.backend-tmp.sizeLimit` über das neue Budget (das Chart kann `sizeLimit` nicht aus Werten berechnen).
3. `persistence.celery-worker-tmp.sizeLimit` auf mindestens 2 × (N + `maxFileSizeMb` + 1) MiB.
4. Das Speicherlimit des Workers (`controllers.celery-worker.containers.main.resources.limits.memory`, mit `celeryWorkers.dedicatedQueues` das des `celery-worker-bulk`) auf mindestens 2 × (N + 700) + 512 MiB (siehe „Arbeitsspeicher des Workers“). Über 1 GiB entpackt nimmt der Import ohnehin nichts an.

Solange ein großer Import hochlädt, belegt er das gemeinsame Budget; das übrige Budget (52 MiB) bleibt für andere Uploads. Werden auch diese knapp, warten sie bis zu `UPLOAD_SPOOL_WAIT_SECONDS` und bekommen danach `503`. Plane große Importe deshalb außerhalb der Hauptnutzungszeit. Plattform-Admin-Recht und Bestätigung prüft das Backend erst nach dem Hochladen. Die große Grenze des Import-Pfads bekommt vorher nur eine Anfrage, deren Zugriffstoken von dieser Installation signiert ist und Plattform-Admin-Rechte angibt; jede andere Anfrage — ohne Anmeldung, mit einem Mitgliedstoken oder einem API-Schlüssel — hat dort nur die allgemeine Upload-Grenze (`STORAGE_MAX_FILE_SIZE_MB` + 1 MiB). Ein gerade abgelaufenes Admin-Token reicht für die Grenze; die Route antwortet dann mit `401`, und die Oberfläche erneuert die Anmeldung.

!!! note "Warum ein abgelaufenes Admin-Token die große Grenze bekommt"
    Die Grenze wird entschieden, bevor das Backend den Upload liest — also bevor es die Anmeldung prüfen kann. Die Oberfläche erneuert das Zugriffstoken (15 Minuten) erst, wenn eine Anfrage mit `401` scheitert. Läuft das Token ab, während der Browser den SHA-256 eines großen Archivs berechnet, bekäme der Upload sonst `413` mit einer Größe, die das Archiv gar nicht hat, und würde nicht wiederholt. Darum zählt hier nur, dass diese Installation das Token signiert hat, dass es Plattform-Admin-Rechte angibt und dass es höchstens so alt ist wie ein Refresh-Token (`refresh_token_expire_days`, 30 Tage). Ein solches Token öffnet nur die Größengrenze, nie die Route: Plattform-Admin-Recht und Bestätigung prüft das Backend danach wie immer. Fremd signierte, Mitglieds- und ältere Tokens behalten die allgemeine Grenze. Betreiberentscheidung vom 2026-12-05. Die Import-Seite berechnet den SHA-256 des Archivs im Browser über die ganze Datei; bei rund 500 MiB braucht das Gerät entsprechend Arbeitsspeicher.

Docker Compose: Das nginx des Frontend-Images lässt auf dem Import-Pfad 513 MiB durch; die wirksame Grenze setzen dort `TENANT_IMPORT_MAX_UPLOAD_MB` und `UPLOAD_SPOOL_BUDGET_MB` des Backends (Standard 52, also rund 51 MiB). Setze beide an Backend **und** Worker, sonst bricht der Export an einer anderen Grenze ab, als der Import annimmt.

### Handlauf mit rund 500 MiB { #handlauf-mit-rund-500-mib }

Ob ein Archiv von rund 500 MiB mit den mitgelieferten Werten durchkommt, zeigt nur ein Lauf gegen eine echte Installation; er läuft von Hand, nie je Pull Request oder nachts. So gehst du vor:

1. **Installation:** eine Testinstallation mit den mitgelieferten Helm-Werten — ohne Überschreibungen für `tenantExport`, `persistence.backend-tmp`, `persistence.celery-worker-tmp` und die Ressourcen von Backend und Worker. Weil ein Import neben dem Original an eigenen Arten scheitert (siehe oben), brauchst du eine zweite ArangoDB-Datenbank als Ziel, einen Quellgarten ohne eigene Arten, oder du löschst den Quellgarten vor dem Import.
2. **Quellgarten anlegen:** ein Garten mit einigen Pflanzen und **einigen Hundert Fotos von je rund 1 MiB**, zusammen rund 500 MiB. Je Pflanze sind höchstens `STORAGE_MAX_PHOTOS_PER_INSTANCE` Fotos erlaubt (Standard 50), verteile sie also auf mindestens zehn Pflanzen. Fotos, die sich kaum komprimieren lassen, erzeugst du zum Beispiel so:

    ```bash
    python3 -c 'import os,sys
    from PIL import Image
    for i in range(int(sys.argv[1])):
        Image.frombytes("RGB",(1024,1024),os.urandom(1024*1024*3)).save(f"photo-{i:04d}.jpg",quality=95)' 520
    ```

    und lädst sie je Pflanze hoch (höchstens `RATE_LIMIT_UPLOAD` = 30 je Minute):

    ```bash
    for f in photo-0*.jpg; do
      curl -sf -X POST "https://<instanz>/api/v1/t/<slug>/plant-instances/<pflanzen-key>/photos" \
        -H "Authorization: Bearer <access-token>" -F "file=@${f};type=image/jpeg" >/dev/null
      sleep 2
    done
    ```

3. **Exportieren** (Abschnitt [Ablauf](#ablauf)) und warten, bis `completed`; `size_bytes` notieren. Endet er mit `too_large` oder `not_importable`, ist der Handlauf **nicht** bestanden — notiere `failure_detail`.
4. **Messen:** Archiv herunterladen und auswerten. Das Skript zählt jede Datei des Archivs (alles, was ein Foto beiträgt), misst `manifest.json` gegen seine Grenze von 1 MiB und prüft das Archiv mit dem Archivleser des Imports:

    ```bash
    cd src/backend && uv run python -m scripts.measure_tenant_archive /pfad/zu/garden.zip
    ```

5. **Importieren:** einmal über die **Admin-Seite** (Plattform-Verwaltung › Import öffnen), damit auch der SHA-256 im Browser mit dieser Größe läuft. Warten, bis die Statuskarte `completed` zeigt, und den neuen Garten öffnen: er muss **aktiv** sein.
6. **Pods prüfen:** Kein Pod von Backend oder Worker darf neu gestartet, geräumt oder wegen Speichermangels beendet worden sein:

    ```bash
    kubectl -n <namespace> get pods -l app.kubernetes.io/instance=kamerplanter
    kubectl -n <namespace> get events --field-selector reason=Evicted
    kubectl -n <namespace> describe pod <worker-pod> | grep -A3 "Last State"
    ```

    `RESTARTS` muss für Backend und Worker unverändert sein, kein `Evicted`, kein `OOMKilled`.
7. **Ergebnis festhalten:** Archivgröße, Zahl der Dateien, Größe von `manifest.json`, Dauer von Export und Import und das Ergebnis von Schritt 6. Der Handlauf gilt nur als **bestanden**, wenn Export und Import `completed` melden, der Garten aktiv ist und Schritt 6 nichts zeigt — ein übersprungener Lauf zählt nicht.

### Signaturschlüssel

Ohne `TENANT_EXPORT_SIGNING_SECRET` wird der Signaturschlüssel aus `JWT_SECRET_KEY` abgeleitet. Wechselst du dieses Geheimnis, gelten ältere Archive beim Import als nicht verifiziert (`verified: false`); sie lassen sich weiter importieren.

Mit einem eigenen Geheimnis hängen Archiv-Signatur und Anmelde-Tokens nicht mehr am selben Schlüssel: Ein Wechsel des JWT-Geheimnisses lässt die Archive verifiziert, und wer das JWT-Geheimnis kennt, kann kein verifiziertes Archiv fälschen. Erzeuge es mit `openssl rand -hex 32` (mindestens 32 Zeichen, sonst startet das Backend nicht) und lege es ins Kubernetes-Secret:

```bash
kubectl -n <namespace> patch secret kamerplanter-secrets --type merge \
  -p "{\"stringData\": {\"TENANT_EXPORT_SIGNING_SECRET\": \"$(openssl rand -hex 32)\"}}"
kubectl -n <namespace> rollout restart deploy/kamerplanter-backend deploy/kamerplanter-celery-worker
```

Mit `celeryWorkers.dedicatedQueues: true` startest du zusätzlich `deploy/kamerplanter-celery-worker-bulk` neu — dort laufen Export und Import. Backend (prüft Importe) und Celery-Worker (signiert Exporte) lesen den Schlüssel `TENANT_EXPORT_SIGNING_SECRET` aus dem Secret, das `tenantExport.signingSecret.secretName` nennt (Standard `kamerplanter-secrets`, mit External Secrets aus deinem Secret-Store). Fehlt der Schlüssel dort, bleibt es bei der Ableitung aus `JWT_SECRET_KEY`. Wer das Geheimnis getrennt halten will, nennt ein eigenes Secret: `tenantExport.signingSecret.secretName: kp-archive-signing`. Setzt du es zum ersten Mal oder wechselst es, gelten die bis dahin geschriebenen Archive als nicht verifiziert — exportiere einen Garten, den du gerade umziehst, danach neu. Nie in `values.yaml` eintragen.

---

## Siehe auch

- [Backup & Wiederherstellung](backup-restore.md)
- [Plattform-Administration](../user-guide/admin.md)
- [Umgebungsvariablen](../reference/environment-variables.md)
