# Mandanten exportieren und importieren (Runbook)

Mit dem Mandanten-Export sicherst du **einen** Garten (Mandanten) als Archiv, ohne die ganze Datenbank anzufassen. Mit dem Import spielst du so ein Archiv als **neuen** Mandanten ein — in dieselbe oder in eine andere Kamerplanter-Installation. Damit kannst du einen einzelnen Garten wiederherstellen, ihn von einer geteilten in eine eigene Installation umziehen oder ihn vor der endgültigen Löschung noch sichern.

!!! danger "Ältere Archive sind nicht mehr verwendbar – exportiere deine Gärten neu"
    Archive im Format `kamerplanter-tenant-export/1` lehnt der Import mit `IMPORT_FORMAT_OUTDATED` ab, auch in der Installation, die sie geschrieben hat. Sie nennen Katalogeinträge (Arten, Phasen, Schädlinge …) nur mit internen Schlüsseln, und ein Schlüssel bezeichnet anderswo einen anderen Eintrag. Umwandeln lässt sich ein altes Archiv nicht. **Exportiere jeden Garten neu, dessen Archiv du aufbewahrst.** Liegt ein Garten nur noch als altes Archiv vor, spiel es **vor** dem Update mit der bisherigen Version ein und exportiere ihn nach dem Update neu. <!-- REQ-056 §8.4 / Issue #3393 -->

Diese Seite richtet sich an Betreiber und Plattform-Admins. Die Datenbank-Sicherung der ganzen Installation beschreibt [Backup & Wiederherstellung](backup-restore.md).

!!! info "Wo du Export und Import findest"
    Den Export startest du in den Garten-Einstellungen (Tab **Export**), den Import als Plattform-Admin in der **Plattform-Verwaltung** über **Import öffnen** (Karte „Garten importieren“) (interne Referenz: REQ-056 §15). Nach der Vorprüfung zeigt dir die Seite die Mitglieder des Archivs, und du ordnest sie dort zu. Frühere Importe zeigt die [Importliste](#importliste). Die Sensor-Messwerte spielt der Import innerhalb der Aufbewahrungsfristen deiner Installation ein — Rohwerte, Stunden- und Tageswerte (siehe [Messwerte beim Import](#messwerte-beim-import)). <!-- REQ-056 / Issue #2138, #3140 -->

---

## Was im Archiv steckt — und was nicht

Das Archiv ist eine ZIP-Datei im Format `kamerplanter-tenant-export/2`. Es enthält alles, was beim Löschen des Mandanten entfernt würde — abzüglich einer festen Liste von Ausnahmen, die mit Begründung im Archiv selbst steht (`manifest.json`, Feld `excluded`).

| Teil | Inhalt |
|---|---|
| `manifest.json` | Format, Migrationsstand der Quelle, Erstellzeit, eine zufällige Kennung der Quelle, je Datei Anzahl und SHA-256-Prüfsumme, die Liste der Ausnahmen |
| `tenant.json` | Name, Kurzname, Beschreibung und Einstellungen des Gartens |
| `collections/<name>.jsonl` | jeder Datensatz des Gartens: Standorte, Pflanzen, Durchläufe, Tagebuch, Aufgaben, Tanks, Sensoren, Ernte- und Behandlungsdokumentation, eigene Arten, Sorten, Dünger, Substrate und alles Weitere |
| `edges/<name>.jsonl` | die Verbindungen zwischen diesen Datensätzen und zu globalen Katalogeinträgen (Arten, Familien, Schädlinge …) |
| `members.jsonl` | je Mitglied: interne Kontokennung, Anzeigename, Rolle, Zusatzberechtigungen, Beitrittsdatum — **keine** E-Mail-Adresse |
| `catalogue.jsonl` | der Name jedes gemeinsamen Katalogeintrags, auf den diese Datensätze verweisen; darüber findet ihn der Import |
| `objects/…` | die Originale der Fotos und Anhänge; Vorschaubilder entstehen nach dem Import beim ersten Aufruf neu |
| `timeseries/readings.csv` | nur mit TimescaleDB und nur, wenn der Garten Messwerte hat: die Sensor-Messwerte des Gartens — Rohwerte der letzten 90 Tage und die Stunden- und Tageswerte, soweit sie noch aufbewahrt werden (Spalte `series`: `raw`, `hourly`, `daily`) |

**Messwerte im Archiv:** `timeseries/readings.csv` ist eine CSV-Datei mit Kopfzeile, eine Zeile je Messwert bzw. je Stunden- oder Tageswert. Die Spalten stehen in `manifest.json` unter `timeseries.readings.columns`; leere Zellen heißen „kein Wert“. Beginnt ein Text mit `=`, `+`, `-` oder `@`, steht ein `'` davor, damit eine Tabellenkalkulation ihn nicht als Formel ausführt. Die Datei zählt zum Archiv wie jeder andere Teil: Sie hat ihre Prüfsumme im Manifest, die Signatur deckt sie ab, und sie zählt gegen die Größengrenze des Exports. Export und Import lesen sie einmal ganz durch: Prüfsumme, Kopfzeile und jede Zeile müssen stimmen, sonst lehnt schon die Vorprüfung mit `IMPORT_CHECKSUM_MISMATCH` bzw. `IMPORT_FORMAT_UNSUPPORTED` ab. Was der Import daraus einspielt, steht unter [Messwerte beim Import](#messwerte-beim-import). Ohne TimescaleDB (`TIMESCALEDB_ENABLED=false`) fehlt die Datei; das Archiv ist trotzdem vollständig.

**Nicht** im Archiv: Konten und Anmeldedaten, Sitzungen, API-Schlüssel, Einladungen, verschlüsselte Zugangsdaten von Integrationen (KI-Anbieter, InvenTree), verknüpfte Konten bei anderen Diensten, die Freigaben der Home-Assistant-Entitäten, das Sicherheitsprotokoll und die anderen Audit-Protokolle, Benachrichtigungen, iCal-Abonnements, KI-Gespräche und Caches, Parzellen-Zuordnungen, Export-Anträge und Erkennungsvektoren. Ebenso fehlen eigene Phasenziele zur Art eines anderen Gartens, wenn sonst nichts in deinem Garten auf sie verweist; sie werden nicht gezählt. Dasselbe gilt für Verknüpfungen zu einer solchen Art oder Sorte; deren Zahl nennt die Exportliste.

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
    - `not_importable`: Das Archiv hätte die Größe eingehalten, aber der Import würde es ablehnen — zum Beispiel weil `manifest.json` bei sehr vielen Dateien über 1 MiB wüchse, eine Datei mehr Zeilen hätte, als der Import liest, oder ein gespeicherter Datensatz nicht mehr zum Datenmodell passt. `failure_detail` nennt die verletzte Grenze, `failure_entries` die betroffenen Dateien oder Datensätze (`plant_instances/<Schlüssel>: <Feld>`, nie den Wert). Siehe [Archivgröße und /tmp](#archivgrosse-und-tmp).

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

    Auch der Ereignis-Index der Pflanzen (`plant_events`) fehlt: Er ist aus Gießprotokollen, Tagebuch, Phasen und den anderen Einträgen abgeleitet, und die stehen im Archiv. Nach dem Import baut eine Hintergrundaufgabe ihn daraus neu auf, mit der Herkunft „Nachgetragen“. Nicht wieder da sind Umzüge zwischen Stellplätzen und Einträge, die sich keiner Pflanze sicher zuordnen lassen.

    Pflanzenprofile reisen mit, aber nur im eigenen Garten sichtbar: Nach dem Import wählst du die Sichtbarkeit neu, sobald es mehr als eine gibt. Ist die Adresse in der Zielinstallation vergeben, bekommt das Profil sie mit einem zufälligen Ende. Frühere Adressen, der geheime Teil eines Links sowie gelöschte und gesperrte Profile stehen nicht im Archiv, auch nicht die Sperre einer Pflanze. Das Profil einer Pflanze, die du aus dem Garten entfernt hattest, kommt archiviert an. Profil- und Titelbild bleiben gesetzt, wenn ihr Foto zu dieser Pflanze im Archiv gehört; sonst ist das Feld leer. Die Regeln, was ein Profil von allein zeigt, reisen mit. Einzeln freigegebene Ereignisse nicht: Nach dem Import sind alle wieder nur im Garten sichtbar.

---

## Archiv importieren (Plattform-Admin)

Ein Import legt **immer einen neuen Garten** an. Er führt nie in einen bestehenden Garten zusammen, und jeder Datensatz bekommt eine neue interne Kennung — so kann ein Archiv keinen Datensatz eines anderen Gartens überschreiben.

Der Import läuft in drei Schritten, und erst der letzte legt den Garten an:

1. **Hochladen und vorprüfen:** Du lädst das Archiv hoch und bestätigst dich dabei. Der Hintergrundprozess prüft das Archiv und zeigt dir danach eine Vorschau: die Herkunft (Name und Kurzname des archivierten Gartens), die Signatur und die Mitglieder mit Anzeigenamen, bisheriger Rolle und Zusatzberechtigungen.
2. **Bestätigen:** Die Herkunft sieht jeder Plattform-Admin, die Namen der Mitglieder nur, solange deine eigene Bestätigung dieses Archivs höchstens eine Stunde alt ist. Wer hochgeladen hat, hat sich dabei schon bestätigt; jeder andere Plattform-Admin bestätigt das Archiv selbst.
3. **Starten:** Du ordnest die Mitglieder bestehenden Konten zu, wählst den Plan und startest — innerhalb von 24 Stunden nach dem Upload. Erst jetzt entsteht der Garten.

Unter dem Upload zeigt die Import-Seite die Liste aller Vorprüfungen und Importe (siehe [Die Importliste](#importliste)).

!!! info "Änderung für alle, die die API direkt aufrufen"
    Zuordnung (`member_mapping`) und Plan (`plan_key`) schickst du nicht mehr mit dem Upload, sondern mit dem Start (`POST /api/v1/admin/platform/tenant-imports/<import-key>/start`, als JSON). Ein Upload, der eines der beiden Felder noch mitschickt, bekommt `422 VALIDATION_ERROR` mit einem Hinweis auf die Start-Route. Ein Skript, das bisher nur hochgeladen und auf `completed` gewartet hat, muss nach der Vorprüfung zusätzlich starten — sonst entsteht kein Garten, und der vorgeprüfte Import läuft ab (siehe [Wie lange ein vorgeprüfter Import wartet](#wartezeit-vorpruefung)).

### Einen Garten in eine andere Installation umziehen { #umzug }

1. **Beide Installationen auf denselben Stand bringen.** Der Import nimmt kein Archiv aus einer neueren Installation an.
2. **In der Quelle exportieren** (siehe [Garten exportieren](#garten-exportieren)). Warnt die Exportliste vor Katalogeinträgen, klärst du zuerst diese und exportierst dann neu.
3. **Im Ziel hochladen und die Vorprüfung abwarten.** Gemeinsame Katalogeinträge findet der Import über ihren Namen. Fehlt etwas oder ist ein Name doppelt, nennt die Import-Seite jeden Eintrag mit Grund und nächstem Schritt (siehe [Katalogeinträge klären](#katalogeintraege-klaeren)). Es ist dann nichts übernommen.
4. **Klären und erneut hochladen,** bis die Vorprüfung durchläuft. Danach ordnest du die Mitglieder zu und startest.
5. **Den neuen Garten ansehen und erst dann den alten löschen.** Bis dahin bleibt der alte Garten deine einzige vollständige Kopie.

Ein Archiv aus einer Version, die Katalogeinträge noch nicht beim Namen nannte, nimmt keine Installation mehr an, auch nicht die, die es geschrieben hat (`IMPORT_FORMAT_OUTDATED`). Exportiere den Garten dann neu.

### Vorbereiten

- **Mitglieder zuordnen:** Das Archiv kennt die Mitglieder nur über ihre alte interne Kennung (`user_key` in `members.jsonl`); die Vorschau zeigt sie dir mit ihren Anzeigenamen. Für jedes Mitglied, das im neuen Garten wieder dabei sein soll, nennst du beim Start die E-Mail-Adresse eines **bestehenden** Kontos in der Zielinstallation (es muss **aktiv** sein — ein deaktiviertes Konto lehnt der Import ab) **und die Rolle und Zusatzberechtigungen**, die diese Person bekommt. Die Import-Seite wählt Rolle und Zusatzberechtigungen aus dem Archiv vor; vergeben wird nur, was du beim Start bestätigst. Nicht zugeordnete Mitglieder entfallen — die Seite kennzeichnet sie vor dem Start mit „Wird pseudonymisiert“ —, und Einträge, die sie verfasst haben, tragen danach das Pseudonym `_anonymized`.
- **Eigentümer:** Der neue Garten gehört dem dienstältesten zugeordneten Mitglied, dem du Leitung und Verwaltung gibst — mit genau den Zusatzberechtigungen, die du ihm gibst (gibst du nur `management`, bekommt es nicht zusätzlich `technical`). Ordnest du keines zu, gehört er dem Admin, der den Import **startet**, mit beiden Zusatzberechtigungen, bis er ihn übergibt; so hat jeder importierte Garten jemanden, der ihn verwalten kann. Im Sicherheitsprotokoll steht in beiden Fällen der startende Admin als Handelnde:r jeder angelegten Mitgliedschaft.
- **Katalog:** Die Zielinstallation braucht jeden gemeinsamen Katalogeintrag, auf den das Archiv verweist (Arten, Familien, Schädlinge …), unter demselben Namen. Der Import sucht nach dem Namen, nie nach dem Schlüssel; Groß- und Kleinschreibung und Leerzeichen am Rand zählen nicht. Fehlt ein Eintrag oder ist sein Name mehrfach vergeben, endet schon die Vorprüfung mit `failed` und der Liste, und nichts wird geschrieben. Der Import ändert den gemeinsamen Katalog nie: Lege fehlende Einträge selbst an. Verglichen wird nur der Name. Heißt ein Nährstoffplan im Ziel gleich, gelten dort seine Werte.
- **Arten und Sorten eines anderen Gartens:** Hat ein anderer Garten dir eine Art oder Sorte freigegeben, sucht der Import sie im gemeinsamen Katalog des Ziels. Eine Freigabe entsteht dabei nie.
- **Steuerprofile:** Ein [Steuerprofil](../reference/api-reference.md#phasengebundene-profile) reist mit seiner Art, wie deine eigenen Klima- und Lichtziele. Gehört die Art einem anderen Garten, reist es nur mit, wenn auch etwas anderes in deinem Garten auf sie verweist, zum Beispiel eine Pflanze. Sonst und bei einer gelöschten Art fehlt das Profil im Archiv; der Export läuft trotzdem durch und zählt es unter `counts` als `skipped:phase_control_profiles`.
- **Eigene Arten:** Sie reisen mit allem, wonach sie wachsen: Lebenszyklus, Wachstumsphasen, Klima- und Nährstoffziele, Übergangsregeln und Erntezeichen. Pflanzen, Phasenverläufe und Ernte-Beobachtungen zeigen danach auf die mitgereisten Einträge. Jeder wissenschaftliche Name ist je Installation nur einmal vergeben. Gibt es ihn im Ziel schon, im Katalog oder in einem Garten, lehnt die Vorprüfung ab (`IMPORT_SPECIES_ALREADY_EXISTS`) und nennt die Art. Eine Übergangsregel in eine Phase, die nicht zum Garten gehört, fehlt im Archiv und zählt unter `counts` als `skipped:phase_transition_rules`. Ebenso fehlt eine Phase, die die App nur bei einer gemeinsamen Art zeigt, obwohl sie einen Lebenszyklus des Gartens nennt (`skipped:growth_phases`). Verknüpfungen deines Gartens, deren anderes Ende nicht mitreist, zählen als `omitted_edges`. Nutzt ein anderer Garten eine freigegebene Art, zählt das nicht mit. Verknüpfungen zwischen Fischen und eigenen Arten (`compatible_fish_plant`, `incompatible_fish_plant`) lässt der Import weg; sie stehen in `report` unter `nulled_references`. Der Grund `own_species` steht noch bei älteren Archiven: Exportiere den Garten dann neu. Er steht auch bei einem gemeinsamen Katalogeintrag, der an einer eigenen Art hängt, etwa einer Sorte ohne Garten; dann ändere im Quellgarten den Verweis. <!-- REQ-056 §8.3 / F-62 / Issue #3393 -->
- **Verweise auf die Herkunft:** Die Beetvorlage oder das Substrat eines Beets, die weder im Archiv noch eindeutig im Katalog stehen, lassen den Import nicht scheitern — der Import entfernt diesen Verweis am Beet und importiert das Beet ohne Vorlage bzw. Substrat. Dasselbe gilt für die Angabe, wovon ein Nährstoffplan, ein Arbeitsablauf oder eine Aufgabenvorlage kopiert wurde: Der Eintrag bleibt, der Verweis entfällt, und der Bericht zählt ihn in `nulled_references`. Hast du einen Dünger schon in der Quelle gelöscht, leert bereits der Export den Verweis in Pflegebuch, Dünge-, Gieß- und Tankeinträgen; die Mengen bleiben, und die Exportliste nennt die Anzahl. Einen Dünger, den nur die Zielinstallation nicht hat, nennt der Import und lehnt ab. Für Vorlagen und Nährstoffpläne gilt das nur, soweit es nicht die [Vergangenheit](#vergangenheit) betrifft.

### Schritt für Schritt

**1. Hochladen.** Auf der Import-Seite (Plattform-Verwaltung › **Import öffnen**) wählst du das Archiv und klickst **Hochladen und prüfen**. Über die API:

```bash
curl -X POST https://<deine-instanz>/api/v1/admin/platform/tenant-imports \
  -H "Authorization: Bearer <access-token>" \
  -F "archive=@garden.zip" \
  -F "current_password=<dein Passwort>"
```

Deine Bestätigung ist an diese Datei gebunden: Bestätigst du statt mit dem Passwort mit einem Code oder einem Token einer frischen Anmeldung, forderst du es für das Ziel `archive:<die ersten 32 Hex-Zeichen des SHA-256 der Datei>` an (`sha256sum garden.zip | cut -c1-32`). Die Antwort ist `202` mit dem Schlüssel des Imports (`key`), `status: pending` und `verified: null`. Geprüft ist zu diesem Zeitpunkt nur, was ohne Öffnen des Archivs feststeht (siehe [Wenn der Import ablehnt](#wenn-der-import-ablehnt)); einen Garten gibt es noch nicht.

**2. Vorprüfung abwarten.** Den Stand liest du so:

```bash
curl https://<deine-instanz>/api/v1/admin/platform/tenant-imports/<import-key> \
  -H "Authorization: Bearer <access-token>"
```

Die Import-Seite fragt den Stand selbst ab und zeigt die Vorschau, sobald die Prüfung fertig ist. Den Stand liest du wie den Import selbst nur angemeldet als Person, nicht mit einem API-Schlüssel (`403`). `status` nimmt diese Werte an:

| `status` | Bedeutung |
|---|---|
| `pending` | hochgeladen, die Vorprüfung hat noch nicht begonnen |
| `validating` | die Vorprüfung läuft |
| `awaiting_start` | die Vorprüfung ist bestanden, `verified` steht fest (siehe [Signatur](#signatur)), und der Import wartet auf deinen Start — höchstens 24 Stunden ab dem Upload; das hochgeladene Archiv bleibt so lange gespeichert. Nach einem gescheiterten Lauf steht der Import wieder hier, dann mit `failure_reason` |
| `queued` | gestartet, wartet darauf, dass der Hintergrundprozess ihn übernimmt |
| `running` | der Lauf arbeitet; `phase` nennt den Schritt: `validating` (Archiv, Konten und Rolle erneut prüfen) oder `writing` (der neue Garten wird geschrieben) |
| `completed` | fertig; `target_tenant_key` nennt den neuen Garten |
| `failed` | die Vorprüfung hat abgelehnt, das gespeicherte Archiv war nicht mehr lesbar, oder die Vorprüfung oder ein Lauf blieb sechs Stunden ohne Fortschritt; das Archiv ist gelöscht |
| `expired` | der Import wurde nicht innerhalb von 24 Stunden nach dem Upload gestartet; Archiv und Mitgliederliste sind gelöscht, ein Start ist nicht mehr möglich (siehe [Wie lange ein vorgeprüfter Import wartet](#wartezeit-vorpruefung)) |
| `cleanup_pending` | ein gescheiterter Lauf hat einen halben Garten hinterlassen, den der stündliche Aufbewahrungsjob gerade löscht |

**3. Bestätigen, falls nötig.** Die Herkunft (`source_name`, `source_slug`) nennt die Antwort jedem Plattform-Admin, sobald die Vorprüfung sie gelesen hat — wie die Importliste. Die Mitglieder (`members`) nennt sie nur, wenn deine eigene Bestätigung dieses Archivs höchstens eine Stunde alt ist (`members_visible: true`; `confirmed_until` nennt ihr Ende). Sonst siehst du Zustand, Herkunft, Signatur und die Zahl der Mitglieder (`member_count`), aber keine Namen. Wer hochgeladen hat, ist eine Stunde lang bestätigt. Danach — oder als anderer Plattform-Admin — bestätigst du das Archiv selbst, ohne Datei: auf der Import-Seite mit **Archiv bestätigen**, über die API so:

```bash
curl -X POST https://<deine-instanz>/api/v1/admin/platform/tenant-imports/<import-key>/confirm \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"current_password": "<dein Passwort>"}'
```

Hast du kein Passwort (du meldest dich nur über einen Anbieter an), forderst du einen Code für die Aktion `tenant_import` und das Ziel an, das der Import in `step_up_target` nennt (`POST /api/v1/users/me/step-up-code` mit `{"action": "tenant_import", "target": "<step_up_target>"}`), und schickst ihn als `step_up_code`. Die Bestätigung gilt eine Stunde, nur für dich und nur für dieses Archiv; einen anderen Admin bestätigt sie nicht. Bestätigen kannst du, solange die Vorprüfung läuft oder der Import auf seinen Start wartet, sonst bekommst du `409 IMPORT_NOT_STARTABLE`. Eine Bestätigung verlängert die Frist von 24 Stunden nicht.

**4. Starten.** Auf der Import-Seite steht je Mitglied eine Zeile: Trag die E-Mail-Adresse ein (leer lassen heißt „wird pseudonymisiert“), prüf Rolle und Zusatzberechtigungen, wähl den Plan und klick **Import starten** — ohne neue Bestätigung und ohne neuen Upload. Über die API:

```bash
curl -X POST https://<deine-instanz>/api/v1/admin/platform/tenant-imports/<import-key>/start \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"member_mapping": {"<alter user_key>": {"email": "anna@example.com", "role": "lead", "admin_scopes": ["management"]}}, "plan_key": "<plan>"}'
```

Die alten Kennungen für `member_mapping` stehen in der Antwort unter `members[].user_key`. Ohne `plan_key` bekommt der Garten den Standardplan. Die Antwort ist `202` mit `status: queued`, danach folgt `running`. Ab dem Start bist du der **handelnde Admin** dieses Imports: Du stehst im Sicherheitsprotokoll des Laufs und wirst Eigentümer:in, wenn kein zugeordnetes Mitglied Leitung mit Verwaltung bekommt. Wer hochgeladen hat, bleibt im Datensatz als `requested_by_user_key`; dich nennt `started_by_user_key`.

Solange der Import schreibt, hat der neue Garten den Zustand **Wird importiert**: Niemand kann ihn öffnen, und die Mitgliedschaften werden erst am Ende aktiv. Am Ende liest du über dieselbe Statusabfrage den Bericht (Anzahl je Datenart, keine Inhalte; über null auch `nulled_references`, die Zahl der Verweise, die der Import entfernen musste). `completed` nennt in `target_tenant_key` den neuen Garten; Mitgliederliste und Bestätigungen löscht der Import dann aus dem Datensatz, ebenso das hochgeladene Archiv. Die Herkunft bleibt für die Importliste, bis der Datensatz gelöscht wird.

Das Sicherheitsprotokoll vermerkt jeden Schritt als `tenant_import_requested` mit dem handelnden Konto und dem SHA-256 des Archivs, nie mit einem Namen aus dem Archiv (ohne SHA-256 bleiben nur Ablehnungen wegen fehlender Plattform-Admin-Rolle und ein zu großer Upload: Sie fallen, bevor das Backend Archiv oder Import-Datensatz liest): `accepted` (Upload), `confirmed`, `started`, `failed:<Code>` und `cleanup_pending:<Code>`, dazu `tenant_imported` und jede angelegte Mitgliedschaft. Auch Ablehnungen stehen dort (`refused:<Code>`), sodass du nachvollziehen kannst, wer welches Archiv versucht hat — beim Upload eine fehlende Plattform-Admin-Rolle (`refused:FORBIDDEN`), ein zu großes Archiv (`refused:PAYLOAD_TOO_LARGE`) oder eine fehlende, falsche oder gesperrte Bestätigung (zum Beispiel `refused:UNAUTHORIZED`, `refused:STEP_UP_LOCKED`), beim Bestätigen und Starten jede Ablehnung aus den Tabellen unten. `refused:FORBIDDEN` wird je Konto höchstens so oft vermerkt, wie `RATE_LIMIT_TENANT_IMPORT` Import-Anfragen zulässt (Standard 10 je Stunde, gemeinsam für Upload, Bestätigung und Start); weitere Versuche im selben Zeitfenster werden weiter abgelehnt, aber nicht mehr protokolliert. Keinen Eintrag hinterlassen Anfragen ohne Anmeldung und Uploads, die schon Proxy oder Backend wegen ihrer Größe mit `413` abweisen, bevor ein Konto feststeht.

### Messwerte beim Import { #messwerte-beim-import }

Hat die Zielinstallation TimescaleDB, spielt der Import nach den Datensätzen und vor der Freigabe des Gartens die Messwerte aus `timeseries/readings.csv` ein — die **Rohwerte** und die archivierten **Stunden- und Tageswerte** — und ordnet sie den Sensoren des neuen Gartens zu. Die Importliste zeigt diesen Schritt als Phase „Messwerte“. Die Datei wird dabei aus dem gespeicherten Archiv gelesen, nie ganz im Speicher; für sie gilt nur die Größengrenze des Archivs, nicht die Zeilengrenzen der Datensätze.

- **Rohwerte:** Eingespielt werden alle Rohwerte ab der ersten vollen Stunde innerhalb der Rohwert-Aufbewahrung deiner Installation (Standard 90 Tage; maßgeblich ist die eingestellte Retention-Policy der Datenbank).
- **Stichtag:** Ab einem Stichtag berechnet der Import die Stunden- und Tageswerte aus den neuen Rohwerten. Das ist der früheste Tagesbeginn (UTC), der nach dem Tag des ersten Rohwerts im Archiv liegt und mindestens einen Tag innerhalb der Rohwert-Aufbewahrung, höchstens aber der heutige. Die Stunden davor — bei einem jungen Garten sein erster, angebrochener Tag — kommen aus dem Archiv: Die Quelle hat sie aus dem ganzen Tag gebildet. Die letzte Stunde sowie den laufenden und den Vortag überlässt der Import der regelmäßigen Aktualisierung der Datenbank, wie bei frisch erfassten Messwerten; ihre Stunden- und Tageswerte erscheinen also mit deren üblicher Verzögerung.
- **Nicht eingespielt und gezählt** werden Rohwerte vor der ersten vollen Stunde der Aufbewahrung (`skipped:readings:raw:before_cutoff`) und Rohwerte eines Sensors, der nicht im Archiv steht (`skipped:readings:raw:unknown_sensor`). Nur wenn sie vorkommen, nennt der Bericht außerdem: Rohwerte ohne endliche Zahl (`NaN`, unendlich; `skipped:readings:raw:not_finite`), Rohwerte mehr als fünf Minuten in der Zukunft (`skipped:readings:raw:in_future`) und — wenn deine Rohwert-Aufbewahrung kürzer als zwei Tage ist — alle Rohwerte (`skipped:readings:raw:retention_too_short`); der Garten wird dann ohne Messverlauf importiert.
- **Ältere Stunden- und Tageswerte:** Was vor dem Stichtag liegt, kommt aus den archivierten Stunden- und Tageswerten, soweit die Aufbewahrung deiner Installation reicht (Standard: Stundenwerte 2 Jahre, Tageswerte 5 Jahre; maßgeblich sind die eingestellten Retention-Policies):

    | Zeitraum (jüngster zuerst) | Stundenwerte | Tageswerte |
    |---|---|---|
    | ab dem Stichtag | aus den eingespielten Rohwerten berechnet | aus den Stundenwerten berechnet |
    | ab dem Tag, ab dem Tageswerte berechnet werden | wie im Archiv | aus den Stundenwerten berechnet |
    | ab dem ersten Tag der Stundenwert-Aufbewahrung | wie im Archiv | wie im Archiv |
    | ab dem Stichtag der Tageswerte (ein Tag nach dem ersten vollen Tag ihrer Aufbewahrung) | nicht eingespielt | wie im Archiv |
    | älter | nicht eingespielt | nicht eingespielt |

    Tageswerte berechnet der Import ab dem ersten Tag, an dem dein Garten nach dem Import vollständige Stundenwerte hat: ab dem Tag nach dem ersten Tag der Stundenwerte im Archiv (frühestens ab dem Tag nach dem ersten Tag der Stundenwert-Aufbewahrung) oder ab dem Stichtag, je nachdem, was früher liegt. Rohwerte vor dem Stichtag zählen dafür nicht: Aus ihnen berechnet der Import keine Stundenwerte. Davor schreibt er die Tageswerte des Archivs.

    Die Werte „wie im Archiv“ schreibt der Import direkt in die Tabellen, in denen TimescaleDB die Stunden- und Tageswerte hält. Neu berechnen lässt er nur ab dem Stichtag (Stundenwerte) und ab dem Tag, ab dem Tageswerte berechnet werden — **nie** früher: Dort fehlen die Rohwerte bzw. Stundenwerte vieler Gärten, und ein Neuberechnen würde ihre Werte löschen. Die regelmäßige Aktualisierung der Datenbank berührt die geschriebenen Werte nicht; sie bleiben so lange wie die übrige Historie deiner Installation.
- **Überlappung:** Wo ein späteres Neuberechnen die geschriebenen Werte doch erreichen kann — etwa weil jemand einen Sensor löscht, dessen Rohwerte dort liegen, oder ein weiterer Garten importiert wird —, schreibt der Import auch die Ebene darunter: Rohwerte schon ab der ersten Stunde der Rohwert-Aufbewahrung, Stundenwerte schon am ersten Tag der Stundenwert-Aufbewahrung. So berechnet ein solches Neuberechnen dieselben Werte, statt die geschriebenen zu löschen.
- **Nicht eingespielt und gezählt** werden je Reihe (`hourly`, `daily`) Werte vor dem Beginn ihrer Ebene (`skipped:readings:hourly:before_cutoff`, `skipped:readings:daily:before_cutoff`) und Werte eines Sensors, der nicht im Archiv steht (`…:unknown_sensor`). Nur wenn sie vorkommen, nennt der Bericht außerdem geschriebene Werte ohne endliche Zahl (`…:not_finite`; ein Wert, den deine Installation selbst berechnet, zählt als berechnet), Werte mehr als fünf Minuten in der Zukunft (`…:in_future`), Werte, die das Archiv doppelt nennt und die der Import deshalb einmal schreibt (`…:duplicate`), Werte, die die regelmäßige Aktualisierung der Datenbank in Kürze selbst neu berechnet und für die das Archiv keine Ebene darunter hat (`…:in_refresh_window` — etwa Stundenwerte der letzten zwei, drei Stunden aus einem Archiv ohne Rohwerte; geschrieben würden sie dabei gelöscht), und — wenn eine der drei Aufbewahrungen kürzer als zwei Tage ist — alle Stunden- und Tageswerte (`…:retention_too_short`). Die Aufbewahrung der Tageswerte liest der Import nur, wenn das Archiv Tageswerte enthält; eine Retention-Policy auf `sensor_daily` mit `drop_created_before` lässt also nur einen solchen Import scheitern.
- **Bericht:** `readings:raw`, `readings:hourly` und `readings:daily` sind die eingespielten Rohwerte, Stunden- und Tageswerte. `rebuilt:readings:hourly` und `rebuilt:readings:daily` zählen die archivierten Werte, die der Import nicht geschrieben hat, weil deine Installation sie aus den eingespielten Daten selbst berechnet. Die Statuskarte zählt nur die eingespielten Werte und die Datensätze als geschrieben, nicht die übersprungenen, neu berechneten oder nicht eingespielten Zeilen.
- **Wenn die Aggregate anders aussehen:** Enthält das Archiv Stunden- oder Tageswerte, prüft der Import vor dem ersten Messwert, dass sie so in TimescaleDB liegen, wie er sie schreibt (Spalten und Typen, Bündelung nach ganzen UTC-Stunden und -Tagen, und dass die Abfragen nur gespeicherte Werte lesen, `materialized_only`). Weicht das ab — etwa nach einem Upgrade von TimescaleDB oder wenn du `materialized_only` umgestellt hast —, endet der Import mit `IMPORT_FAILED`, bevor er einen Messwert schreibt, und der Garten wird zurückgerollt. Im Log des Workers steht dann `timescale_aggregate_layout_mismatch` mit dem Grund. Ein Archiv nur mit Rohwerten prüft er nicht.
- **Ohne TimescaleDB** gelingt der Import trotzdem; der Bericht nennt die übergangenen Zeilen als `skipped:no_timeseries_database:timeseries/readings.csv`.
- **Fehlschlag:** Scheitert der Import, nachdem er Messwerte geschrieben hat, entfernen Rückbau oder stündlicher Aufräumlauf sie mit dem halben Garten — Rohwerte, Stunden- und Tageswerte, auch die direkt geschriebenen älteren. Neu berechnen lassen sie dabei nicht früher als der Import selbst (ab dem Stichtag bzw. dem Tag, ab dem Tageswerte berechnet werden), damit die Werte anderer Gärten unberührt bleiben, auch die direkt geschriebenen eines früher importierten Gartens.

!!! warning "Kein Neuberechnen von Hand über alte Zeiträume"
    Rufst du `refresh_continuous_aggregate` von Hand über einen Zeitraum auf, der älter ist als die Rohwert-Aufbewahrung — etwa `CALL refresh_continuous_aggregate('sensor_hourly', NULL, NULL)` —, berechnet TimescaleDB dort die Stundenwerte aller Gärten aus Rohwerten neu, die es nicht mehr gibt, und löscht sie: die eingespielten ebenso wie die eigene ältere Historie jedes Gartens. Dasselbe gilt für die Tageswerte jenseits der Stundenwert-Aufbewahrung. Das gilt unabhängig vom Import; eine Sperre dagegen ist geplant. <!-- Issue #3172 -->

!!! info "Wo eingespielte Werte ungeschützt bleiben"
    Direkt geschriebene Werte, zu denen das Archiv die Ebene darunter nicht hat, verschwinden, sobald ein späteres Neuberechnen sie erreicht — ausgelöst etwa durch das **Löschen eines Sensors oder eines ganzen Gartens** irgendeines Mandanten mit Werten in diesem Zeitraum oder durch einen weiteren Import. Das betrifft:

    - **Stundenwerte** zwischen dem Beginn deiner Rohwert-Aufbewahrung und dem ersten Rohwert des Archivs, wenn die Quelle Rohwerte kürzer aufbewahrt hat als deine Installation (bei einem Archiv ganz ohne Rohwerte alle Stundenwerte der letzten 90 Tage). Sie bleiben ungeschützt, bis deine Rohwert-Aufbewahrung über sie hinweggegangen ist.
    - **Tageswerte** zwischen dem Beginn deiner Stundenwert-Aufbewahrung und dem ersten Tag der Stundenwerte im Archiv, wenn die Quelle Stundenwerte kürzer aufbewahrt hat. Bei 250 statt 730 Tagen sind das rund 480 Tage, und jeder davon bleibt ungeschützt, bis er deine Stundenwert-Aufbewahrung verlässt. Löschst du später einen Garten mit mehr als einem Jahr Stundenwerten, berechnet das Löschen die Tage dieser Stundenwerte neu — die eingespielten Tageswerte eines solchen Gartens gehen dabei verloren. Bei einem Archiv ganz ohne Stundenwerte reicht der Zeitraum bis zum Stichtag (rund 640 Tage).

!!! info "Löschen berechnet nur seinen Zeitraum neu — im Hintergrund"
    Löschst du einen Sensor oder einen Garten, entfernt Kamerplanter dessen Rohwerte, Stunden- und Tageswerte und merkt sich im selben Schritt den gelöschten Zeitraum in TimescaleDB (Tabelle `aggregate_refresh_outbox`). Ein Hintergrundjob (`catch_up_aggregate_refreshes`, alle 5 Minuten) berechnet die Stunden- und Tageswerte genau dieses Zeitraums neu, innerhalb der Aufbewahrungsfristen, die dann gelten, und ohne die jüngste Stunde sowie den laufenden und den Vortag, die die Datenbank selbst aktualisiert. Das Löschen eines Sensors wartet nicht darauf. Rückbau und Aufräumlauf eines gescheiterten Imports versuchen es sofort; gelingt das nicht, übernimmt der Hintergrundjob.

    **Während ein Import Messwerte schreibt, wird nichts nachgeholt.** Der Import schreibt Rohwerte seitenweise; ein Neuberechnen zwischen zwei Seiten würde eine Stunde aus einem Teil ihrer Rohwerte bilden, und der Import überspringt dann den Stundenwert aus dem Archiv. Das gilt für das Nachholen nach einem Löschen ebenso wie für das eigene Neuberechnen eines zweiten Imports. Darum hält der Import für seine ganze Messwert-Phase eine Sperre in TimescaleDB, die nur einer zur Zeit halten kann: **Mehrere Importe schreiben ihre Messwerte nacheinander.** Ein wartender Import bleibt dabei am Leben (sein Heartbeat läuft weiter) und scheitert nach einer Stunde Warten (`tenant_import.readings_lock_wait_exceeded`). Seine Stichtage berechnet er erst, wenn er die Sperre hat — also vom Zeitpunkt nach dem Warten aus. Verliert der Import die Sperre unterwegs — ihre Verbindung ruht und kann etwa an einem Idle-Timeout oder einer Firewall sterben —, scheitert er (`tenant_import.readings_lock_lost`) und wird zurückgerollt; starte ihn dann neu. Der Hintergrundjob und das sofortige Neuberechnen nach einem gescheiterten Import warten nicht auf die Sperre, sondern lassen ihre Einträge für den nächsten Lauf stehen (`aggregate_refresh_catch_up_deferred`, nach einem gescheiterten Import `aggregate_refresh_drain_deferred`). Das passiert auch, wenn gerade ein anderer Lauf irgendeinen Eintrag neu berechnet. Folgen Importe lückenlos aufeinander, wartet das Nachholen, bis eine Pause kommt. Stirbt der Worker eines Imports, gibt die Datenbank die Sperre mit seiner Verbindung frei. Ein Neuberechnen nach dem Import (Löschen → Import → Nachholen) ergibt dieselben Werte, weil dann alle Rohwerte da sind. Die eigenen Läufe von TimescaleDB (Refresh-Policies) nehmen keine Sperre; was sie zwischen zwei Seiten aus den Daten des Imports gebildet haben, berechnet der Import am Ende seiner Messwert-Phase für die letzten Stunden und Tage neu.

    Scheitert das Neuberechnen, stehen `aggregate_refresh_after_change_failed` (mit Zeitraum) und `aggregate_refresh_pending_failed` (mit Versuchszahl) im Log des Workers. Der Zeitraum bleibt gespeichert und wird bei einem späteren Lauf wiederholt; die Werte anderer Gärten sind nicht verloren. Ein Lauf nimmt höchstens 50 Einträge, jeden höchstens einmal, und zuerst die noch nie versuchten, dann den am längsten nicht mehr versuchten — Einträge, die immer wieder scheitern, halten neuere also nicht auf. Ab dem fünften gescheiterten Versuch meldet jeder weitere `aggregate_refresh_pending_stuck` (Warnung). Gescheiterte Einträge werden **nie verworfen**: Es gibt keine Ablage für Aufgegebenes, sie bleiben, bis sie gelingen oder du sie löschst. Offene Einträge siehst du in der TimescaleDB-Datenbank mit

    ```sql
    SELECT id, created_at, attempt_count, interrupted_count, last_attempt_at, last_error,
           hourly_start, hourly_end, daily_start, daily_end
    FROM aggregate_refresh_outbox
    ORDER BY attempt_count DESC, id;
    ```

    Bleibt ein Eintrag hängen (der Versuchszähler steigt), behebe die Ursache aus `last_error` — etwa eine Retention-Policy ohne `drop_after` — statt `refresh_continuous_aggregate` von Hand über einen größeren Zeitraum aufzurufen; der nächste Lauf holt den Eintrag dann nach. Erreicht ein Lauf sein Zeitlimit (30 Minuten), bricht Kamerplanter das laufende Neuberechnen in der Datenbank ab, zählt am Eintrag eine Unterbrechung (`interrupted_count`, Log `aggregate_refresh_pending_interrupted`), keinen Fehlversuch, und der nächste Lauf macht weiter. Wird derselbe Eintrag zum zweiten Mal unterbrochen, meldet das Log `aggregate_refresh_pending_stuck` mit Grund `time_limit`: Sein Neuberechnen dauert länger als das Zeitlimit und gelingt so nie — prüfe dann die Größe seines Zeitraums und die Last der Datenbank. Dasselbe gilt, wenn die Löschung eines Gartens ihr Zeitlimit beim sofortigen Neuberechnen nach einem gescheiterten Import erreicht: Der Eintrag zählt eine Unterbrechung, die Löschung wird als offener Versuch vermerkt und beim nächsten Lauf abgeschlossen, und den Eintrag holt der Hintergrundjob nach.

!!! warning "Beim Update auf diese Version: zuerst das Backend (API) starten"
    Die Tabelle `aggregate_refresh_outbox` legt nur das Backend (API) beim Start an (TimescaleDB-Migration 004), nicht der Worker. Läuft ein Worker mit der neuen Version, bevor das Backend einmal gestartet ist, scheitert jedes Löschen von Messwerten im Worker (etwa die Löschung eines Gartens) mit `UndefinedTable` und wird vollständig zurückgerollt — es geht nichts verloren, die Löschung wird später wiederholt —, und der Hintergrundjob `catch_up_aggregate_refreshes` meldet bei jedem Lauf `UndefinedTable`. Beides hört auf, sobald das Backend gestartet ist. Mit dem Helm-Chart starten Backend und Worker zusammen; die Meldungen der ersten Minuten kannst du dann ignorieren. Während eines rollenden Updates schreibt ein Import auf einem Worker der alten Version ohne Sperre, während ein Worker der neuen Version schon nachholt: Lass laufende Importe vor dem Update fertig werden und starte währenddessen keinen.

### Wenn der Import ablehnt

Der Import prüft in vier Stufen: beim Hochladen, in der Vorprüfung, beim Start und noch einmal im Lauf.

**Beim Hochladen** prüft das Backend nur, was ohne Öffnen des Archivs feststeht. Lehnt es ab, speichert es weder das Archiv noch einen Import-Datensatz, und du bekommst die Antwort sofort. Einzige Ausnahme ist `503 IMPORT_STORAGE`: Dann steht ein Import-Datensatz mit `failed` und `IMPORT_STORAGE` in der Liste, den niemand bestätigen oder starten kann.

| Antwort beim Hochladen | Bedeutung | Was du tust |
|---|---|---|
| `401` / `429 STEP_UP_LOCKED` | die Bestätigung fehlt, ist falsch oder nach zu vielen Fehlversuchen gesperrt | mit dem eigenen Passwort (oder Token bzw. Code für genau diese Datei) bestätigen; nach einer Sperre warten |
| `403` | du bist keine Plattform-Admin, oder die Anfrage kommt mit einem API-Schlüssel | als Plattform-Admin angemeldet hochladen |
| `413` | größer als die Upload-Grenze des Imports — `TENANT_IMPORT_MAX_UPLOAD_MB`, höchstens aber `UPLOAD_SPOOL_BUDGET_MB` (siehe [Archivgröße und /tmp](#archivgrosse-und-tmp)) | beide Grenzen gemeinsam anheben oder Garten verkleinern |
| `422 VALIDATION_ERROR` | der Upload schickt noch `member_mapping` oder `plan_key` mit, oder die Installation hat keinen Dateispeicher | Zuordnung und Plan erst beim Start schicken; Speicher einrichten |
| `503 IMPORT_STORAGE` | der Dateispeicher hat das Archiv nicht angenommen (zum Beispiel weil er nicht erreichbar war); der Import endet `failed` mit `IMPORT_STORAGE`, nichts ist gespeichert | Dateispeicher prüfen, dann das Archiv neu hochladen |
| `429` | mehr als `RATE_LIMIT_TENANT_IMPORT` Import-Anfragen | später erneut |

Jedes andere Archiv nimmt das Backend mit `202` an — auch ein beschädigtes. **In der Vorprüfung** prüft der Worker dann das Archiv. Findet er einen Fehler, endet der Import mit `failed`, ohne dass ein Garten entsteht, und das hochgeladene Archiv wird gelöscht. Die Statusabfrage (und die Statuskarte auf der Import-Seite) nennt in `failure_reason` den Code und in `failure_entries` bis zu 200 betroffene Einträge — Bezeichner aus dem Archiv wie Katalog- und Mitgliedsschlüssel, Dateipfade mit ihrem angegebenen Typ oder Datensatz und Feld, nie den Inhalt eines Datensatzes oder einer Datei.

Zu dieser Prüfung gehört die **Dokumentprüfung**: Der Worker hält jeden Datensatz des Archivs gegen das Datenmodell dieser Installation, bevor er den Garten anlegt — und zwar so, wie der Import ihn schreiben würde: mit neuen Schlüsseln und umgeschriebenen Verweisen. Ein Verweis auf einen Datensatz, der im Archiv fehlt, würde dabei geleert; ist das Feld Pflicht (etwa die Pflanze eines Düngevorgangs), lehnt der Worker ab, statt einen Datensatz zu schreiben, den die Anwendung später nicht öffnen kann. Nimmt eines der Datenmodelle einer Datenart einen Datensatz nicht an — ein Wert außerhalb der erlaubten Liste (etwa eine Ausfallursache oder die Bodengefahr eines Beets), ein fehlendes Pflichtfeld oder ein falscher Typ —, lehnt er das ganze Archiv ab. Dasselbe gilt für die Angaben zum Garten selbst in `tenant.json`: Fehlen Name, Kurzname oder Einstellungen oder haben sie (oder die Beschreibung) den falschen Typ, setzt der Import keinen Ersatzwert mehr ein, sondern lehnt ab. Ein Archiv, das diese Installation unverändert exportiert hat, besteht die Prüfung, auch wenn seinen Datensätzen später eingeführte Felder fehlen. Ausgenommen sind **Kanten** (Verbindungen zwischen Datensätzen): Sie haben kein Datenmodell und unterliegen weiter nur den Regeln für importierbare Kanten und ihre Enden. Felder, die ein Datenmodell nicht kennt, prüft der Import nicht. Bei einem großen Archiv dauert die Vorprüfung entsprechend länger; der Import meldet dabei weiter seinen Fortschritt, damit ihn der Aufbewahrungsjob nicht als abgebrochen beendet.

| `failure_reason` der Vorprüfung | Bedeutung | Was du tust |
|---|---|---|
| `IMPORT_FORMAT_UNSUPPORTED` | keine ZIP-Datei, unbekanntes Format, zu viele oder zu große Dateien, ein Archiv, das entpackt zu groß würde (eine Datei mehr als 100-fach komprimiert, mehr als 250 000 Datensätze in einer Datei oder 1 000 000 insgesamt, mehr als 128 MiB Datensätze oder 1 GiB insgesamt, eine Zeile über 1 MiB oder mehr als 5 000 000 JSON-Werte insgesamt), ein `manifest.json` über 1 MiB, ein Datensatz, der nicht zum archivierten Garten gehört, eine Datei eines Typs, den diese Installation nicht annimmt (zum Beispiel SVG), ein Foto, dessen Dateiname einem Vorschaubild vorbehalten ist (`…_t512.webp`), oder das Archiv stammt aus einer neueren Installation | ein von Kamerplanter geschriebenes Archiv verwenden; Zielinstallation aktualisieren |
| `IMPORT_CHECKSUM_MISMATCH` | eine Datei im Archiv passt nicht zur Prüfsumme in `manifest.json` oder fehlt — das Archiv ist beschädigt | eine unbeschädigte Kopie verwenden |
| `IMPORT_UNDECLARED_REFERENCE` | das Archiv enthält ein Verweisfeld, das diese Installation nicht kennt | beide Installationen auf denselben Stand bringen |
| `IMPORT_FORMAT_OUTDATED` | Archiv einer älteren Version: Es nennt Katalogeinträge nicht beim Namen, oder ihm fehlt der Lebenszyklus einer eigenen Art | Garten in der Quelle neu exportieren. Auch ein Archiv, das vor dem Update schon vorgeprüft war, endet beim Start so; der Upload wird gelöscht |
| `IMPORT_MISSING_CATALOG_ENTRIES` | Katalogeinträge fehlen unter ihrem Namen (ausgenommen die [Verweise, die der Import entfernt](#vorbereiten)); die Namen stehen in `failure_entries`, mit Grund in `catalogue_refusals` | siehe [Katalogeinträge klären](#katalogeintraege-klaeren) |
| `IMPORT_AMBIGUOUS_CATALOG_ENTRIES` | Der Name eines Eintrags ist im Ziel (`ambiguous`) oder in der Quelle (`ambiguous_in_source`) mehrfach vergeben, oder der Eintrag wurde umbenannt und ein anderer trägt jetzt seinen alten Namen (`name_reused`) | doppelte Einträge klären: im Ziel und dann neu hochladen, in der Quelle und dann neu exportieren; bei `name_reused` den anderen Eintrag umbenennen oder entfernen und neu hochladen |
| `IMPORT_SPECIES_ALREADY_EXISTS` | eine eigene Art des Gartens trägt einen wissenschaftlichen Namen, den es hier schon gibt (`already_exists`); wem die vorhandene Art gehört, sagt die Meldung nicht | Stammt das Archiv aus einem Garten, der hier noch besteht, in eine andere Installation importieren. Ist es eine andere Art, sie in der Quelle umbenennen und neu exportieren |
| `IMPORT_DOCUMENT_INVALID` | ein Datensatz passt nicht zum Datenmodell dieser Installation, oder `tenant.json` hat keinen Namen, keinen Kurznamen, keine Einstellungen oder einen Wert falschen Typs; `failure_entries` nennt je Fund `<Datenart>/<Schlüssel>: <Feld>` (zum Beispiel `locations/l1: soil_hazards[0].hazard`) bzw. `tenant.json: <Feld>` — den abgelehnten Wert nennt der Import nirgends | den Garten in der Quellinstallation neu exportieren und das unveränderte Archiv importieren; ein von Hand verändertes Archiv repariert der Import nicht. Stammt das Archiv aus einer älteren Installation, deren Werte es heute nicht mehr gibt, lässt es sich derzeit nicht importieren |
| `IMPORT_STORAGE` | das hochgeladene Archiv war im Dateispeicher nicht mehr lesbar | Dateispeicher prüfen, Archiv neu hochladen |
| `IMPORT_ABANDONED` | die Vorprüfung oder ein Lauf blieb sechs Stunden ohne Fortschritt (zum Beispiel nach einem Neustart des Workers) | Archiv neu hochladen |

#### Katalogeinträge klären { #katalogeintraege-klaeren }

Scheitert der Import an Katalogeinträgen, nennt die Import-Seite jeden beim Namen, mit Grund und Zahl der Datensätze deines Gartens, die darauf verweisen. Gespeichert werden höchstens 200 Einträge; sind es mehr, steht die Gesamtzahl dabei. Es ist nichts übernommen.

| Meldung | Grund in `catalogue_refusals` | Was du tust |
|---|---|---|
| fehlt hier | `missing` | Hängt vom Katalog ab, siehe [Was bei einem fehlenden Eintrag hilft](#fehlender-eintrag) |
| fehlt hier, mit dem Angebot, Pflegepläne zu erzeugen | `missing` mit `care_plan` | Klicke auf **Fehlenden Pflegeplan erzeugen** und lade das Archiv erneut hoch |
| Name hier mehrfach vergeben | `ambiguous` | Benenne unter **Plattform-Verwaltung > Doppelte Katalogeinträge** einen der Einträge um oder entferne ihn, dann lade das Archiv erneut hoch |
| Name in der Quelle mehrfach vergeben | `ambiguous_in_source` | Kläre die Einträge in der Quelle und exportiere den Garten neu |
| Name hier inzwischen an einen anderen Eintrag vergeben | `name_reused` | Benenne den anderen Eintrag um oder entferne ihn, dann lade das Archiv erneut hoch |
| gehört zu einer eigenen Art des Gartens und reist nicht mit | `own_species` | Exportiere den Garten neu, wenn das Archiv älter ist; sonst ändere im Quellgarten den Verweis (siehe [Vorbereiten](#vorbereiten)) |
| hat in der Quelle keinen Namen | `unnamed` | Benenne den Eintrag in der Quelle und exportiere den Garten neu |
| gibt es hier schon | `already_exists` | Importiere in eine Installation ohne diese Art. Ist es eine andere Art, benenne sie in der Quelle um und exportiere neu |

Einträge ohne Namen zeigt die Seite nur als Zahl je Katalog und Grund, mit der Summe der Datensätze, die darauf verweisen.

##### Was bei einem fehlenden Eintrag hilft { #fehlender-eintrag }

Der Import sucht nur im gemeinsamen Katalog. Arten, Sorten, Substrate, Dünger, Nährstoffpläne und Vorlagen, die du anlegst, gehören aber immer deinem Garten, auch wenn du Plattform-Admin bist. Sie helfen dem Import deshalb nicht.

| Was fehlt | Was hilft |
|---|---|
| Pflanzenfamilie, Schädling, Krankheit, Behandlung, Tätigkeit, Phase, Phasenablauf, Lebenszyklus, Wachstumsphase | Lege den Eintrag als Plattform-Admin mit genau diesem Namen an und lade das Archiv erneut hoch |
| Bereichstyp, Erntemerkmal | Aktualisiere diese Installation. Hat jemand den Eintrag in der Quelle selbst angelegt, lege ihn als Plattform-Admin über die API an (`POST /api/v1/location-types`, `POST /api/v1/admin/harvest-indicators`); ein Formular gibt es nicht |
| Art, Sorte, Substrat, Dünger | Aktualisiere diese Installation. Heißt der gemeinsame Eintrag hier nur anders, benenne ihn als Plattform-Admin um. Sonst gibt es derzeit keinen Weg |
| Nützling, Fischart, Winterhärtezone, Überwinterungsvorlage, Starter-Kit, Datenquelle, Beetvorlage | Aktualisiere diese Installation. Sonst gibt es derzeit keinen Weg |
| Workflow-Vorlage, Workflow-Phase, Aufgabenvorlage | Aktualisiere diese Installation, wenn die Quelle neuer ist. Sonst geht es nur in der Quelle weiter: Erledige dort die Aufgaben aus dieser Vorlage, die noch offen sind, oder lösche sie. Das gilt auch für übersprungene; begonnene überspringst du vor dem Löschen. Gelöschte Aufgaben sind endgültig weg. Brauchst du sie weiter, dupliziere zuerst die Vorlage und weise deine Kopie zu: Sie gehört dem Garten und reist mit. Nennt eine eigene Aufgabenvorlage oder Beetvorlage den Eintrag, stelle sie um. Erledigte Aufgaben löschst du nicht, sie [halten den Import nicht auf](#vergangenheit). Exportiere den Garten dann neu |
| Nährstoffplan | Aktualisiere diese Installation, wenn die Quelle neuer ist. Sonst klone den Plan in der Quelle, weise den Klon allen Pflanzen und laufenden Durchläufen zu, die den alten nutzen, entferne den alten bei beendeten Durchläufen und entfernten Pflanzen und trage den Klon bei eigenen Arten ein, die den alten vorgeben. Exportiere den Garten dann neu. Gieß- und Tankeinträge [halten den Import nicht auf](#vergangenheit) |
| Eintrag ohne Namen | Es gibt ihn auch in der Quelle nicht mehr. Ändere dort die Datensätze, die darauf verweisen, und exportiere den Garten neu |

**Fehlende Pflegepläne erzeugen.** Kamerplanter erzeugt den gemeinsamen Pflegeplan einer Art erst, wenn ihn jemand öffnet. Im Ziel kann er deshalb fehlen, obwohl es die Art gibt. Ein Plattform-Admin erzeugt ihn dann direkt aus der Meldung, auch wenn sein eigener Garten schon eine eigene Kopie hat. Vorhandene Pläne bleiben unverändert, ein zweiter Klick schadet nicht. Je Klick entstehen höchstens 20 Pläne. Der Import startet danach nicht von selbst.

Das Angebot fehlt, wenn es die Art hier noch nicht gibt, wenn sie keine Phasen hat oder wenn zwei gemeinsame Arten denselben Namen tragen (ausgeliefert ist das bei „Dahlie“ so). Fehlt die Art, hilft nur ein [Update](#fehlender-eintrag). Gibt es sie, öffne ihren Plan in einem Garten ohne eigene Kopie. Der erzeugte Plan entsteht aus den Tätigkeiten dieser Installation. Fehlt hier eine Tätigkeit der Quelle, lege sie an, **bevor** du den Plan erzeugst: Einem vorhandenen gemeinsamen Plan fügt niemand mehr Schritte hinzu.

Steht im Ergebnis „war schon da“, erzeugt den Plan vielleicht gerade jemand anderes. Warte dann einen Moment, bevor du das Archiv hochlädst. Nennt die Meldung nicht alle Einträge, können beim nächsten Versuch weitere erscheinen.

##### Was die Vergangenheit betrifft { #vergangenheit }

Erledigte Aufgaben, beendete Workflows, Gieß- und Tankeinträge lassen sich in der Quelle nicht mehr ändern. Fehlt ihre gemeinsame Vorlage oder ihr Nährstoffplan hier, lehnt der Import den Garten deshalb nicht ab. Er übernimmt den Datensatz vollständig und lässt nur die Verknüpfung leer.

| Datensatz | Verknüpfung, die leer bleiben darf | Wann |
|-----------|------------------------------------|------|
| Aufgabe | Aufgabenvorlage | erledigt oder fehlgeschlagen; auch wenn sie sich wiederholt oder ihr Workflow noch läuft |
| Workflow | Workflow-Vorlage | keine seiner Aufgaben ist mehr offen, begonnen oder ruhend |
| Gießvorgang, Gießprotokoll, Tankbefüllung | Nährstoffplan | immer |

Alles andere lehnt der Import weiter ab: offene, begonnene, ruhende und übersprungene Aufgaben, laufende Workflows, Zuweisungen an Pflanzen und Durchläufe, Vorgaben eigener Arten und eigene Vorlagen. Braucht ein solcher Datensatz denselben Eintrag, zählt die Ablehnung nur ihn, nicht die Vergangenheit. Auch ein mehrfach vergebener Name lehnt weiter ab: Den kannst du klären, und die Verknüpfung bleibt erhalten.

Die Vorschau nennt vor dem Start jeden dieser Einträge beim Namen und die Zahl der Datensätze (`emptied_catalogue_entries`, `emptied_catalogue_entries_total`, `emptied_records`). Nach dem Import steht dort, was tatsächlich leer blieb; der Bericht zählt die Verknüpfungen in `nulled_references` mit.

!!! warning "Eine leere Verknüpfung lässt sich nicht wiederherstellen"
    Willst du sie behalten, starte noch nicht. Aktualisiere zuerst diese Installation, wenn die Quelle neuer ist. Fehlt nur der erzeugte Pflegeplan einer gemeinsamen Art, öffne ihn hier einmal in einem Garten ohne eigene Kopie. Lade das Archiv danach erneut hoch.

**Beim Start** prüft das Backend deine Bestätigung, die Zuordnung, den Plan und die Mitgliederzahl, bevor es den Lauf anstößt. Eine Ablehnung legt nichts an und ändert den Import nicht: Er wartet weiter auf seinen Start, und du startest ihn nach der Korrektur erneut, ohne das Archiv neu hochzuladen.

| Antwort beim Start | Bedeutung | Was du tust |
|---|---|---|
| `401 IMPORT_CONFIRMATION_REQUIRED` | deine eigene Bestätigung dieses Archivs fehlt oder ist älter als eine Stunde | das Archiv bestätigen (Schritt 3), dann erneut starten; die Import-Seite öffnet die Bestätigung selbst |
| `403` | du bist keine Plattform-Admin, oder die Anfrage kommt mit einem API-Schlüssel | als Plattform-Admin angemeldet starten |
| `409 IMPORT_NOT_STARTABLE` | der Import wartet nicht auf seinen Start: die Vorprüfung läuft noch oder ist gescheitert, er wurde schon gestartet (auch von einem anderen Admin), ist abgeschlossen, ein halber Garten wird noch gelöscht, oder die Wartezeit ist abgelaufen | Stand abfragen; ist der Import `failed`, das Archiv neu hochladen |
| `422 IMPORT_MEMBER_NOT_FOUND` | eine Zuordnung nennt eine alte Kennung, die kein Mitglied des Archivs ist, eine Adresse ohne bestehendes, aktives Konto, ein Konto doppelt oder eine ungültige Rolle bzw. Zusatzberechtigung; `details` nennt die betroffenen Zeilen (alte Kennung), die Import-Seite markiert sie | Zuordnung korrigieren, erneut starten |
| `422 VALIDATION_ERROR` | der gewählte Plan existiert nicht, oder der Body enthält ein unbekanntes Feld | `plan_key` korrigieren |
| `422 MEMBER_LIMIT_REACHED` | der Plan lässt weniger Mitglieder zu, als der neue Garten hätte — gezählt werden alle zugeordneten Konten und der Eigentümer (bekommt kein Mitglied Leitung mit Verwaltung, bist das du) | weniger Mitglieder zuordnen oder einen Plan mit mehr Mitgliedern wählen |
| `422 PLANT_IDENTITY_LIMIT_REACHED` | der Garten hat mehr Pflanzenprofile, als der Plan zulässt | einen Plan mit mehr Pflanzenprofilen wählen |
| `429` | mehr als `RATE_LIMIT_TENANT_IMPORT` Import-Anfragen | später erneut |
| `503 IMPORT_DISPATCH_FAILED` | der Server konnte den Start nicht an den Hintergrundprozess übergeben (zum Beispiel weil die Warteschlange nicht erreichbar war); der Import wartet wieder auf seinen Start ohne Zuordnung, Plan und Startenden, `failure_reason` nennt den Code | in ein paar Minuten erneut starten; bleibt es dabei, Worker und Valkey prüfen |

**Im Lauf** liest der Worker das gespeicherte Archiv erneut, prüft, dass es noch genau das hochgeladene ist, und prüft es noch einmal wie in der Vorprüfung. Dann prüft er, dass jedes zugeordnete Konto noch aktiv ist und du noch Plattform-Admin bist, und hält das Archiv gegen die Kontingente des Plans, bevor er den Garten anlegt. Scheitert der Lauf, entsteht kein Garten, und der Import wartet wieder auf seinen Start (siehe [Nach einem gescheiterten Lauf erneut starten](#erneut-starten)):

| `failure_reason` des Laufs | Bedeutung | Was du tust |
|---|---|---|
| `IMPORT_CHECKSUM_MISMATCH` | das gespeicherte Archiv ist nicht mehr dasselbe, das hochgeladen und bestätigt wurde | der Import ist beendet und das gespeicherte Archiv gelöscht; lade das Archiv neu hoch |
| `IMPORT_MEMBER_NOT_FOUND` | ein zugeordnetes Konto wurde seit dem Start gelöscht oder deaktiviert oder ist kein Konto einer Person mehr; `failure_entries` nennt die alten Kennungen — war die Kennung im Archiv die eines gelöschten Kontos dieser Installation, steht dort `_anonymized` (auch nachträglich); sonst die Kennung aus dem Archiv | Zuordnung korrigieren, erneut starten |
| `FORBIDDEN` | wer gestartet hat, ist seit dem Start kein aktiver Plattform-Admin mehr | ein anderer Plattform-Admin bestätigt das Archiv und startet |
| `MEMBER_LIMIT_REACHED` | der Plan wurde nach dem Start verkleinert und lässt weniger Mitglieder zu | weniger Mitglieder zuordnen oder anderen Plan wählen, erneut starten |
| `STORAGE_QUOTA_EXCEEDED` | die Dateien des Archivs sind größer als das Speicherkontingent des Plans (gezählt wie im laufenden Garten: jede Datei einmal) | einen Plan mit mehr Speicher wählen, erneut starten |
| `PHOTO_QUOTA_EXCEEDED` | eine Pflanze im Archiv hat mehr Galeriefotos, als der Plan je Pflanze zulässt; `failure_entries` nennt sie | einen Plan mit mehr Fotos je Pflanze wählen, erneut starten |
| `PLANT_IDENTITY_LIMIT_REACHED` | der Garten hat mehr Pflanzenprofile, als der Plan zulässt | einen Plan mit mehr Pflanzenprofilen wählen, erneut starten |
| `IMPORT_FAILED` | der Import ist mitten im Schreiben gescheitert; alles Geschriebene ist entfernt | erneut starten; scheitert es wieder, das Server-Protokoll prüfen |
| `IMPORT_DISPATCH_FAILED` | siehe „Antwort beim Start“ | erneut starten |

Scheitert der Import erst während des Schreibens, entfernt er alles, was er bis dahin angelegt hat — zuerst die Datensätze, die er kennt, dann über die reguläre Gartenlöschung alles, was dem neuen Garten gehört (auch einen Schreibvorgang, dessen Ausgang unklar war), samt aller Dateien unter seinem Speicherpfad. Gelingt das Entfernen nicht vollständig (zum Beispiel weil die Datenbank gerade nicht erreichbar ist), meldet er `cleanup_pending`: Der halbe Garten bleibt im Zustand **Wird importiert** und damit unerreichbar, `target_tenant_key` nennt ihn, und der nächste stündliche Aufbewahrungsjob löscht ihn über die reguläre Gartenlöschung; danach wartet der Import wieder auf seinen Start. Bricht ein Lauf ab (zum Beispiel bei einem Neustart des Workers), löscht der stündliche Aufbewahrungsjob den halben Garten nach sechs Stunden ohne Fortschritt über die reguläre Gartenlöschung und meldet `failed` mit `IMPORT_ABANDONED`. Ein halber Garten bleibt nicht stehen; nur die Protokolleinträge der angelegten Mitgliedschaften bleiben als Nachweis.

### Nach einem gescheiterten Lauf erneut starten { #erneut-starten }

Nach einem gescheiterten Lauf steht der Import wieder auf `awaiting_start`, `failure_reason` und `failure_entries` nennen den Fehler des letzten Laufs, und die Statuskarte zeigt „Der letzte Start ist gescheitert — es wurde kein Garten angelegt“. Das hochgeladene Archiv, die Vorschau und die Bestätigungen bleiben; die Zuordnung des gescheiterten Starts verwirft der Server, die Import-Seite behält deine Eingaben aber im Formular. Passe Zuordnung oder Plan an und starte erneut — ohne neuen Upload. Ist deine Bestätigung inzwischen älter als eine Stunde, bestätigst du zuerst neu. Startet ein anderer Plattform-Admin, ist er der handelnde Admin dieses Laufs.

### Wie lange ein vorgeprüfter Import wartet { #wartezeit-vorpruefung }

Ein Import, der auf seinen Start wartet, hält das hochgeladene Archiv und die Anzeigenamen der Archiv-Mitglieder in der Installation. Darum ist er **24 Stunden ab dem Upload** startbar — auch nach einem gescheiterten Lauf zählt die Frist weiter ab dem Upload, und weder eine Bestätigung noch ein erneuter Start verlängert sie. Nach Ablauf lehnen Start und Bestätigung mit `409 IMPORT_NOT_STARTABLE` ab, und der stündliche Aufbewahrungsjob setzt den Import auf `expired`, löscht das Archiv und leert Mitgliederliste und Bestätigungen. Den Fehler eines letzten gescheiterten Laufs nennt der Datensatz weiter in `failure_reason`. Lade das Archiv neu hoch, wenn du den Garten noch einspielen willst. Lässt sich das Archiv nicht löschen (der Dateispeicher ist zum Beispiel nicht erreichbar), versucht der Job es stündlich erneut.

Endet ein Import mit `completed` oder `failed`, leert er Mitgliederliste und Bestätigungen sofort; eine Vorprüfung, die am Archiv scheitert, legt gar keine Mitgliederliste an. Herkunft, Zustand, Fehlercode und die beteiligten Admins bleiben für die Importliste. 30 Tage nach seinem Ende löscht der Aufbewahrungsjob den Datensatz ganz — `completed`, `failed` und `expired` gleichermaßen.

### Die Importliste { #importliste }

Unter dem Upload zeigt die Import-Seite alle Vorprüfungen und Importe, die neuesten zuerst: Datum des Uploads, Herkunft (Name und Kurzname des archivierten Gartens), den neuen Garten, wer hochgeladen und wer gestartet hat, den Zustand — während eines Laufs mit seinem Schritt („Archiv prüfen“, „Datensätze schreiben“, „Messwerte“) — und bei einem Fehler den Code mit den ersten Einträgen, Katalogeinträge mit Grund und Zahl der betroffenen Datensätze. Die nächsten Schritte stehen in der Statuskarte. Mitglieder des Archivs nennt die Liste nie, auch nicht ihre Zahl. Stammt das Archiv aus einem persönlichen Garten, trägt es den Namen seiner Besitzerin oder seines Besitzers: Löscht diese Person ihr Konto, verschwindet die Herkunft aus dem Eintrag. Mit **Öffnen** holst du einen Eintrag in die Statuskarte. Solange ein Eintrag läuft, liest die Seite die Liste alle fünf Sekunden neu.

Auch ein Archiv, das die Vorprüfung ablehnt (`IMPORT_FORMAT_UNSUPPORTED`, `IMPORT_DOCUMENT_INVALID` …), steht als `failed` mit Code und Einträgen in der Liste. Was schon vor dem Speichern abgelehnt wird — fehlende Plattform-Admin-Rolle, zu großes Archiv, fehlende Bestätigung —, legt keinen Datensatz an und steht nur im Sicherheitsprotokoll; Anfragen ohne Anmeldung und `413` vor jeder Anmeldung hinterlassen gar nichts.

Über die API liest du die Liste als Person mit Plattform-Admin-Rolle (nicht mit einem API-Schlüssel, nicht im Light-Modus):

```bash
curl "https://<deine-instanz>/api/v1/admin/platform/tenant-imports?offset=0&limit=50" \
  -H "Authorization: Bearer <access-token>"
```

!!! info "Die Prüfsummen sind kein Herkunftsnachweis"
    Die Prüfsummen in `manifest.json` zeigen nur ein beschädigtes Archiv an: Wer eine Datei ändert, kann sie neu berechnen. Ob ein Archiv unverändert aus deiner Installation stammt, sagt allein `verified`.

!!! warning "Wiederherstellen neben dem noch bestehenden Original"
    Spielst du ein Archiv in **dieselbe** Installation ein, während der ursprüngliche Garten noch existiert, lehnt die Vorprüfung eigene Arten ab, weil ihr wissenschaftlicher Name schon vergeben ist (`IMPORT_SPECIES_ALREADY_EXISTS`); es entsteht kein Garten. Für eine Einzel-Wiederherstellung ist der ursprüngliche Garten in der Regel ohnehin verloren; sonst lösche ihn vorher oder importiere in eine andere Installation.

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
- **Die Zahl der Dateien:** `manifest.json` führt je Datei des Archivs einen Eintrag und darf höchstens 1 MiB groß sein. Das reicht geschätzt für einige Tausend Dateien (gemessen ist es noch nicht; der Handlauf unten hält die Manifestgröße fest). Ein Garten mit sehr vielen kleinen Dateien lässt sich deshalb schon unter 512 MiB nicht exportieren: Der Export endet mit `not_importable`, und `failure_detail` nennt die Grenze. Dasselbe gilt für die anderen Lesegrenzen des Imports (Zeilen je Datei, entpackte Größe, Kompressionsrate …, siehe [Wenn der Import ablehnt](#wenn-der-import-ablehnt)) — ein Export meldet nur dann `completed`, wenn der Archivleser, die Datensatzprüfung (Struktur, Zugehörigkeit, Verweise, Katalogeinträge, Datenmodell) und die Dateiprüfung des Imports dieser Installation das Archiv annehmen würden.

!!! warning "Was die Rückleseprüfung des Exports nicht abdeckt"
    Der Export liest sein fertiges Archiv mit dem Archivleser des Imports zurück (Größen, Zahl der Dateien, Prüfsummen, Zeilen, Verschachtelung), prüft jeden Datensatz wie der Import dieser Installation (Struktur, Zugehörigkeit, Verweise, Katalogeinträge und das Datenmodell) und jede Datei wie der Import (gehört zu einem Anhang, erlaubter Dateityp, Größe je Datei). Passt ein gespeicherter Datensatz nicht mehr zum Datenmodell — etwa weil er einen Wert trägt, den es nicht mehr gibt —, endet der Export mit `not_importable`; `failure_entries` nennt Datenart, Schlüssel und Feld, nie den Wert. Eine Ausnahme sind Katalogeinträge, die erst ein Admin klären muss, etwa ein doppelter Name: Der Export gelingt und nennt sie mit Grund in `catalogue_notes`; der Import dieses Archivs lehnt ab, bis sie geklärt sind und du neu exportiert hast. Die Exportliste warnt davor. **Lösche den Garten nicht**, solange diese Warnung am Archiv steht. Dieselbe Warnung steht an Archiven, die vor dem Update fertig wurden (`format_outdated`): Kein Import nimmt sie mehr an, exportiere den Garten neu. **Nicht** geprüft wird das Dekodieren der Bilder: Beim Import wird jedes JPEG, PNG und WEBP streng dekodiert, ohne Metadaten neu geschrieben und gegen die Pixelgrenze geprüft. Ein Export mit `completed` kann deshalb beim Import trotzdem scheitern — zum Beispiel an einem beschädigten älteren Foto (`IMPORT_FORMAT_UNSUPPORTED`, „not a readable image of its stated type“). Von den Messwerten prüft der Export Prüfsumme und Zeilen von `timeseries/readings.csv`, nicht das Einspielen in TimescaleDB (siehe [Messwerte beim Import](#messwerte-beim-import)). Geprüft wird außerdem gegen **diese** Installation: Eine andere Zielinstallation kann das Archiv ablehnen, wenn ihr Datenmodell einen Datensatz nicht annimmt (`IMPORT_DOCUMENT_INVALID`) oder ihr Katalogeinträge fehlen oder dort mehrfach vorkommen.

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
