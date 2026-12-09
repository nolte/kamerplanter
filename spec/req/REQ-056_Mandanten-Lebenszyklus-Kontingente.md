# Spezifikation: REQ-056 - Mandanten-Lebenszyklus & Kontingente

```yaml
ID: REQ-056
Titel: Mandanten-Lebenszyklus & Kontingente — Zustände, Suspendierungs-Semantik, Registrierungsmodus, Plan-Katalog mit Kontingenten, Mandanten-Export/-Import, Eigentum und Billing-Kontakt, Notfallverwaltung
Kategorie: Plattform & Betrieb
Fokus: Beides
Technologie: Python 3.14+, FastAPI, Celery, ArangoDB, TimescaleDB, Valkey, React 19, TypeScript 6, MUI 9
Status: Entwurf
Priorität: Mittel (Phase 4 des Multi-Tenant-/SaaS-Audits; Voraussetzung für Gate 3 „SaaS Ready“)
Version: 1.18 (Neuberechnen nach dem Löschen von Messwerten dauerhaft vorgemerkt; Rollback und Aufräumlauf eines Imports führen es vor der Rückkehr aus, ein Fehlschlag holt der Hintergrund-Beat nach, #3243); 1.17 (Import der archivierten Stunden- und Tageswerte aus `timeseries/readings.csv`, geschichtet nach den Aufbewahrungsfristen der Zielinstallation, Neuberechnen nur von `sensor_daily` über den eingespielten Stundenwert-Zeitraum, Layout-Prüfung der Aggregate vor dem ersten Schreiben, AK-47 und AK-66 angepasst, AK-67, #3140, F-34); 1.16 (Import der Rohwerte aus `timeseries/readings.csv` ab einem Stichtag, Prüfsumme des Messwert-Teils in der Vorprüfung, Phase `readings`, gezieltes Neuberechnen der Stunden- und Tageswerte nach Import und Löschung, AK-47 angepasst, AK-66, #3140, F-16); 1.15 (Importliste `GET /admin/platform/tenant-imports`, Zustand `expired` 24 Stunden nach dem Upload statt Sechs-Stunden-Zwischenablauf, Phase eines Laufs, Herkunft für jeden Plattform-Admin bis R-40, AK-61 ersetzt, AK-63 … AK-65, #3140, F-33); 1.14 (Rückleseprüfung des Exports wendet die Datensatzprüfung des Imports an — Struktur, Zugehörigkeit, Verweise, Katalogeinträge, Datenmodell; AK-51 erweitert, #3204); 1.13 (Import in drei Schritten: Vorprüfung, Bestätigung je Plattform-Admin, Start; Routen `…/confirm` und `…/start`, Zustände `awaiting_start` und `queued`, handelnder Admin, neue Kontofelder, AK-56 … AK-62, #3140, F-17); 1.12 (AK-55 umgesetzt, Handlauf mit einem echten Garten bestanden; „wie im Archiv“ präzisiert, #3140); 1.11 (Dokumentprüfung beim Import gegen das Datenmodell im Hintergrundprozess, `IMPORT_DOCUMENT_INVALID`, kein stiller Ersatz von `tenant.json`-Angaben, AK-55, #3140); 1.10 (Speicherlimit des Workers 3 GiB für zwei gleichzeitige Importe an der Importgrenze, AK-54, #3140); 1.9 (Archive bis rund 500 MiB: Exportgrenze höchstens die Importgrenze, neuer Abbruchgrund `not_importable`, Archivprüfung nur im Worker mit Ablehnungsdetails am Import-Datensatz, Audit früher Ablehnungen, `/tmp` von Backend und Worker auf Disk, AK-51 … AK-54, #3140); 1.8 (Frost-Frühwarnung und Bewässerungsbedarf zusätzlich nach jedem Wetterabruf, `TENANT_WRITING_CHAINED_TASKS`, #2934); 1.7 (Herkunftsverweise `locations.template_key` und `locations.soil_profile.substrate_key` werden beim Import geleert statt abgelehnt, `nulled_references` im Bericht, AK-50, #2528); 1.6 (TimescaleDB-Messwerte im Archiv, eigenes Signaturgeheimnis, eigene Upload-Grenze der Import-Route, AK-47 … AK-49, #2138); 1.5 (Kontingentprüfung des Zielplans beim Import, §8.4 Schritt 6, AK-46, #2138); 1.4 (Härtung von Export und Import nach dem Security-Review von PR #2267, #2138); 1.3 (Mandanten-Export und -Import umgesetzt ohne TimescaleDB-Messwerte und ohne Kontingentprüfung des Zielplans, #2138); 1.2 (Frontend für Plan-Katalog und Kontingente, AK-45 teilweise); 1.1 (Plan-Katalog und Kontingente umgesetzt, #2142); 1.0 (Erstfassung aus MT-050, #2143)
Datum: 2026-12-09
Tags: [tenant, lifecycle, suspension, quota, entitlements, plan, registration, export, import, key-remapping, owner, billing-contact, saas]
Abhängigkeit: REQ-023 v1.50 (Registrierungsmodus §3.2d, Step-up §3.9, Plattform-Admin §5a), REQ-024 v1.37 (Mandant, Zustände AK-52/AK-56/AK-65, Mitgliederlimit AK-64), REQ-025 v1.39 (Kontolöschung §3.1.3 Regel 2 und 4, Art.-15-Export), REQ-049 v1.14 (Rollen und Zusatzberechtigungen), REQ-031 v2.6 (KI-Tagesbudgets §3), REQ-034 v1.4 (Fotos je Pflanze), REQ-027 v1.8 (Light-Modus), NFR-011 v1.43 (R-01b, R-05, R-38, R-39, R-40), NFR-012 v1.2 (§10.3 Kontingente), NFR-013 v1.12 (Speicherkontingent §5.1, O-03)
Wird benötigt von: #2138 (Mandanten-Export/-Import, MT-042), #2142 (Plan → Entitlements, MT-049); künftig ein Billing-Modul (nicht spezifiziert)
Quelle: spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md, Maßnahmen MT-050, MT-027, MT-007, MT-036, MT-049, MT-042, MT-038
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.18 | 2026-12-09 | **#3243 (REQ-005 v2.13):** §8.4 Schritt 7 „Fehlschlag“: `delete_by_tenant` schreibt die Neuberechnungs-Fenster des Löschens in derselben Transaktion in `aggregate_refresh_outbox`; Rollback und Aufräumlauf (`abandoned_import`) führen ihre Zeile vor der Rückkehr aus, damit ein neu gestarteter Import nicht gleichzeitig in denselben Zeitraum schreibt; scheitert das, holt der Beat `catch_up_aggregate_refreshes` es nach, statt dass der Zeitraum verloren geht. Die Stichtage stehen in der Zeile. Mandantenlöschung wartet nicht mehr auf das Neuberechnen. |
| 1.17 | 2026-12-09 | **Stunden- und Tageswerte der Sensor-Historie beim Import (#3140, Feature F-34, Sprint 5, Betreiberentscheidungen 2026-11-28 A/D/E; Review-Befunde S1–S4, N1–N4 und Review 2 SF1–SF3, N1–N3 eingearbeitet).** (1) **§8.4 Schritt 7:** Der Lauf schreibt die archivierten Stunden- und Tageswerte (`series = hourly`/`daily`) im selben Durchgang wie die Rohwerte direkt als materialisierte Werte: Stundenwerte ab dem ersten Tag der Stundenwert-Aufbewahrung bis vor den Stichtag, Tageswerte ab dem Tageswert-Stichtag bis vor den Tag, ab dem sie gebildet werden (der erste Tag mit vollständigen Stundenwerten nach dem Import: der Tag nach dem ersten archivierten Stundenwert oder der Stichtag, das Frühere, nie vor dem Stundenwert-Stichtag); Werte im Fenster einer Refresh-Policy (`jetzt − start_offset`) schreibt er nicht, sie zählen als gebildet oder `in_refresh_window`; jüngere bildet die Installation aus den eingespielten Daten. **Überlappung:** Rohwerte schreibt der Lauf ab der ersten vollen Stunde der Rohwert-Aufbewahrung (bis v1.16 erst ab dem Stichtag), Stundenwerte auch am ersten Tag der Stundenwert-Aufbewahrung — so bildet ein späteres Neuberechnen dort dieselben Werte, statt die geschriebenen zu löschen. Danach berechnet er in einem Schritt `sensor_hourly` ab dem Stichtag und `sensor_daily` ab dem Tag, ab dem Tageswerte gebildet werden, neu — nie früher. Der Stichtag liegt höchstens beim heutigen Tagesbeginn und nicht vor dem ersten Tag der Stundenwert-Aufbewahrung. Vor dem ersten Stunden- oder Tageswert prüft er Layout, Bucket-Breite und `materialized_only` der Aggregate; eine Abweichung beendet den Lauf, bevor ein Messwert geschrieben ist (ein Archiv ohne Stunden- und Tageswerte prüft er nicht). Bericht: `readings:hourly`/`readings:daily`, `rebuilt:readings:hourly`/`…:daily` und `skipped:readings:<Reihe>:<Grund>` ersetzen `not_imported:readings:hourly`/`…:daily`; ein gebildeter Wert zählt als gebildet, nicht als `not_finite`. Das Neuberechnen nach einem Löschen liest nur noch die Retention-Policies der Ebenen, aus denen die Aggregate gebildet werden (eine `sensor_daily`-Policy mit `drop_created_before` blockierte vorher jedes Löschen); der Import liest die Tageswert-Aufbewahrung nur für ein Archiv mit Tageswerten. Rollback und Aufräumlauf eines gescheiterten Imports berechnen nicht früher neu als der Import selbst (Stichtag bzw. Tag, ab dem Tageswerte gebildet werden). (2) **§8.3:** Der Archivleser verlangt für Stunden- und Tageswerte eine Stichprobenzahl von 1 bis 2⁶³−1, einen `sensor_type` von höchstens 50 Zeichen und einen Bucket, der auf einer ganzen UTC-Stunde bzw. einem UTC-Tagesbeginn liegt. (3) Rollback und Aufräumlauf entfernen auch die direkt geschriebenen Werte (`delete_by_tenant` löscht alle Stunden- und Tageswerte des Mandanten ohne Zeitgrenze, unverändert). AK-47, AK-66 angepasst, neues AK-67. |
| 1.16 | 2026-12-09 | **Rohwerte der Sensor-Historie beim Import (#3140, Feature F-16, Sprint 5, Betreiberentscheidungen 2026-11-17, 2026-11-28 A/D/F).** (1) **§8.3:** Der Archivleser liest `timeseries/readings.csv` jetzt in einem Durchgang ohne ihn zu behalten: Prüfsumme gegen das Manifest, Kompressionsrate wie bei jedem Eintrag, Kopfzeile und jede Zeile (Spalten, Zeitstempel mit Zeitzone, Zahlen, `metadata` als JSON-Objekt, Feldlängen der Tabelle, Qualitätswert 0 … 1; das führende `'` vor einem Formelzeichen wird entfernt). Eine falsche Prüfsumme → `IMPORT_CHECKSUM_MISMATCH`, eine unlesbare Zeile → `IMPORT_FORMAT_UNSUPPORTED` mit `<Teil>: row <n>: <Grund>`. Das gilt auch für die Rückleseprüfung des Exports (AK-51). Für Messwerte gilt nur die Größengrenze des Archivs, nicht die Zeilengrenzen der Datensätze. (2) **§8.4 Schritt 7 (neu):** Der Lauf spielt die Rohwerte nach den Datensätzen und vor der Aktivierung ein, gestreamt aus dem gespeicherten Upload, zugeordnet zu den neuen Sensorschlüsseln, ab einem **Stichtag** (Tagesbeginn in UTC nach dem ersten Rohwert und mindestens einen Tag innerhalb der wirksamen Rohwert-Aufbewahrung der Zielinstallation, gelesen aus ihrer Retention-Policy). Nicht eingespielt und gezählt: Rohwerte eines Sensors, der nicht im Archiv steht, und Rohwerte vor dem Stichtag. Danach berechnet er `sensor_hourly` und `sensor_daily` über den eingespielten Zeitraum neu, begrenzt auf die Aufbewahrungsfristen. Archivierte Stunden- und Tageswerte spielt er nicht ein (F-34); der Bericht nennt sie `not_imported:readings:hourly`/`…:daily`. Ohne TimescaleDB: `skipped:no_timeseries_database:timeseries/readings.csv` statt `not_imported:timeseries/readings.csv`. (3) **§13.5:** `phase` kennt `readings`. (4) **Nach dem Review von PR #3242:** weitere Gründe für nicht eingespielte Rohwerte (`retention_too_short` statt eines gescheiterten Imports, `not_finite`, `in_future`), Fensterende an der Grenze der Refresh-Policy, Seiten auch nach Größe begrenzt, Eigentumsprüfung vor jedem Schreiben, `metadata`-Grenze gemeinsam mit der Erfassung. (5) **Löschen (REQ-005 v2.12, §3 „Löschen von Messwerten“):** `delete_by_sensor` und `delete_by_tenant` berechnen den Zeitraum der gelöschten Zeilen an einer Stelle im Datenzugriff neu (Stundenwerte innerhalb der Rohwert-, Tageswerte innerhalb der Stundenwert-Aufbewahrung); damit auch Rollback und Aufräumlauf eines Imports. AK-47 angepasst, neues AK-66. |
| 1.15 | 2026-12-09 | **Importliste und Ablauf vorgeprüfter Archive (#3140, Feature F-33, Sprint 5, Betreiberentscheidungen 2026-11-17 R6 und 2026-11-27 D1).** (1) **§8.4 Schritt 5, §12.1:** Der Sechs-Stunden-Zwischenablauf für `awaiting_start` entfällt. Ein vorgeprüfter Datensatz ist 24 Stunden ab dem Upload (`requested_at`) startbar, auch nach einem gescheiterten Lauf; danach lehnen Start und Bestätigung `409 IMPORT_NOT_STARTABLE` ab, und der stündliche Lauf setzt ihn auf den neuen Zustand `expired`, löscht den Upload (bei einem Fehler erneut im nächsten Lauf) und leert Mitgliedervorschau, Bestätigungen und Zuordnung. Für `pending`, `validating`, `queued` und `running` bleibt die Sechs-Stunden-Frist (`IMPORT_ABANDONED`). (2) **§13.5:** neues Feld `phase` (`validating`, `writing`) eines Laufs; die Herkunft (`source_name`, `source_slug`) bleibt nach dem Ende am Datensatz, bis R-40 ihn löscht, und die Antwort nennt sie jedem Plattform-Admin (ersetzt die Herkunftshälfte der F-17-Review-Entscheidung SEC-002, Betreiberentscheidung 2026-12-09; die Namen bleiben an die eigene Bestätigung gebunden). Die Herkunft eines persönlichen Gartens endet mit dem Konto seiner Eigentümerin (`source_owner_user_key`, §12.3). R-40 erfasst `expired` (nur ohne Upload). (3) **§14, §15:** neue Route `GET /admin/platform/tenant-imports` (seitenweise, Plattform-Admin als Person, ohne Mitglieder) und die Importliste auf der Import-Seite. AK-61 ersetzt, neue AK-63 … AK-65. |
| 1.14 | 2026-12-08 | **Rückleseprüfung des Exports mit der Datensatzprüfung des Imports (#3204).** v1.11 gab dem Import die Dokumentprüfung gegen das Datenmodell, die Rückleseprüfung des Exports (v1.9) wandte sie nicht an: Ein Mandant mit einem gespeicherten Datensatz, den das Datenmodell nicht mehr annimmt (etwa ein Wert einer entfallenen Aufzählung), wurde `completed` exportiert und beim Import mit `IMPORT_DOCUMENT_INVALID` abgelehnt — der Fall, den AK-51 ausschließt. **§8.3, AK-51:** Der Export liest sein Archiv jetzt mit dem Archivleser, der Datensatzprüfung (Struktur, Zugehörigkeit und Verweise jedes Datensatzes und jeder Kante, benötigte Katalogeinträge dieser Installation, jeder Datensatz und `tenant.json` gegen das Datenmodell, §12.4) und der Objektprüfung des Imports — dieselbe Funktion, dieselbe Zuordnung Datenart → Modell, dieselben Ausnahmen, dasselbe Eintragsformat `<Datenart>/<Schlüssel>: <Feldpfad>` ohne Werte, dieselbe Obergrenze von 200 Einträgen. Ein Befund beendet den Export `failed`/`not_importable`. Ungeprüft bleibt das Dekodieren der Bilder. §13.3: `failure_entries` des Exports kann damit Datensatz-Bezeichner tragen. |
| 1.13 | 2026-12-06 | **Import in drei Schritten (#3140, Feature F-17, Sprint 5, Betreiberentscheidungen 2026-11-27 D1/D2 und 2026-11-28 A/B).** (1) **§8.2, §8.4:** Der Upload fordert nur noch die Vorprüfung an; Zuordnung und Plan kommen mit dem Start (`POST …/{import_key}/start`), ein Upload mit `member_mapping` oder `plan_key` → `422` (Verhaltensänderung für API-Nutzer). Die Vorprüfung im Worker legt Herkunft, `verified` und Mitgliedervorschau am Datensatz ab und wartet `awaiting_start`; erst der Start gründet. Neue Zustände `awaiting_start` und `queued`. (2) **§12.1:** Bestätigung je Plattform-Admin (`POST …/{import_key}/confirm`, Step-up gegen `step_up_target`, auch per E-Mail-Code), gültig eine Stunde, an diesen Admin und dieses Archiv gebunden; der Step-up des Uploads ist die Bestätigung des Hochladenden; ohne sie `401 IMPORT_CONFIRMATION_REQUIRED`. Herkunft und Mitgliedernamen nur mit eigener Bestätigung. (3) **§8.4 Schritt 4:** Der startende Admin ist Audit-Akteur und Ersatz-Eigentümer, der Hochladende bleibt `requested_by_user_key`. (4) **§8.4 Schritt 5 und 6:** Ein abgelehnter Start (`409 IMPORT_NOT_STARTABLE`, `422 IMPORT_MEMBER_NOT_FOUND`, `422 VALIDATION_ERROR`, `422 MEMBER_LIMIT_REACHED`, `503 IMPORT_DISPATCH_FAILED`) oder ein gescheiterter Lauf gründet nichts und lässt den Datensatz startbar (Upload bleibt; Mitgliederlimit jetzt synchron am Start); der Lauf prüft den SHA-256 des gespeicherten Uploads (`IMPORT_CHECKSUM_MISMATCH`), die zugeordneten Konten (`IMPORT_MEMBER_NOT_FOUND`) und den Startenden (`FORBIDDEN`) erneut. Bis F-33 beendet der Sechs-Stunden-Lauf auch eine wartende Vorprüfung (`IMPORT_ABANDONED`). (5) **§12.3, §13.5:** neue Felder `source_name`, `source_slug`, `member_preview`, `confirmations`, `started_by_user_key`, `started_at`; die Kontolöschung anonymisiert die drei neuen Kontofelder (zwei davon in Listen); der Upload wird nicht mehr nach jedem Fehlschlag gelöscht. (6) **§14, §15:** Routen und Oberfläche. AK-46, AK-52, AK-53 angepasst, neue AK-56 … AK-62. |
| 1.12 | 2026-12-06 | **AK-55 umgesetzt (#3140, F-32).** Integrationstest grün, Handlauf mit dem Export eines bestehenden Gartens dieser Installation endete `completed`. AK-55 präzisiert: Die Datensätze stehen danach so in der Datenbank, wie die Schlüsselzuordnung sie schreibt (§8.4 Schritt 3), nicht wörtlich wie im Archiv. |
| 1.11 | 2026-12-06 | **Dokumentprüfung beim Import (#3140, Feature F-32, Sprint 5, Betreiberentscheidung 2026-11-27).** §12.4 versprach eine „Schema-Validierung jedes Dokuments gegen das Domänenmodell (`422`)“, der Code lieferte sie nicht. (1) **§8.4 Schritt 1:** Der Hintergrundprozess prüft jeden Datensatz des Archivs gegen jedes Datenmodell, das seiner Collection zugeordnet ist, bevor er den Mandanten gründet; ein Befund beendet den Import `failed`/`IMPORT_DOCUMENT_INVALID` mit Einträgen `<Collection>/<Schlüssel>: <Feldpfad>` (höchstens 200, nie der abgelehnte Wert). Geprüft wird eine Kopie, geschrieben wird der Datensatz wie im Archiv. Ausgenommen: Kanten (keine Datenmodelle; es gelten die Regeln für importierbare Kanten) und Collections ohne Datenmodell oder Teilmodelle, einzeln mit Begründung in der Laufzeit-Zuordnung, die ein Guard an die abgeleitete Zuordnung bindet. (2) **`tenant.json`:** Fehlen Name, Kurzname oder Einstellungen oder haben sie (oder die Beschreibung) den falschen Typ, lehnt der Import mit demselben Code ab, statt still „Imported garden“, `None` oder `{}` einzusetzen (Verhaltensänderung). (3) **§12.4** nennt die Prüfung als fehlgeschlagenen Import statt `422`. Neues AK-55. (4) Nach dem Review: geprüft wird der Datensatz in der Form, die der Import schreibt (nach der Schlüsselzuordnung), nicht die Archivzeile; Feldpfade nennen nur Feldnamen des Modells; `diagnosis_requests` wird nicht mehr exportiert, ein Archiv mit dieser Collection abgelehnt. |
| 1.10 | 2026-12-05 | **Speicherlimit des Workers 3 GiB (#3140, Feature F-15, Betreiberentscheidung 2026-12-05).** Das Review von PR #3196 maß den Speicherbedarf: Der Export prüft beim Zurücklesen jede Datei in Blöcken, ohne sie zu behalten (+4 MiB für 200 MiB Fotos); der Import hält die Dateien des Archivs einmal (+203 MiB für 200 MiB Fotos) und die eingelesenen Datensätze (rund das 5,4-Fache ihrer Bytes, an der Lesegrenze von 128 MiB rund 700 MiB). Zwei gleichzeitige Importe an der Importgrenze (`--concurrency=2`) brauchen damit bis zu 2 × (512 + 700) + 512 MiB = 2936 MiB. Das Speicherlimit des Workers (mit `celeryWorkers.dedicatedQueues` auch des Bulk-Workers) steigt deshalb von 2 GiB auf 3 GiB; das des Backends bleibt 2 GiB, die Anforderung des Workers 512 MiB. AK-54 und §8.3 „Mitgelieferte Helm-Werte“ nachgezogen; der Chart-Contract prüft die Summe. Zweite Entscheidung desselben Tages: Die große Upload-Grenze des Imports gilt nur noch für ein von dieser Installation signiertes Zugriffstoken mit Plattform-Admin-Angabe, auch abgelaufen bis zur Lebensdauer eines Refresh-Tokens (§8.4 „Upload-Grenze des Imports“). |
| 1.9 | 2026-11-28 | **Archive bis rund 500 MiB mit klarer Grenze (#3140, Feature F-15, Sprint 5).** (1) **Exportgrenze (§8.3, AK-44):** das kleinere aus `wirksam(storage_mb)` + 10 % und der Importgrenze dieser Installation; ein unbegrenztes Kontingent lässt die Importgrenze stehen. Der Worker kennt dieselbe Importgrenze wie das Backend (`TENANT_IMPORT_MAX_UPLOAD_MB` und `UPLOAD_SPOOL_BUDGET_MB` stehen im Chart an beiden). Meldet das Dateisystem beim Schreiben „kein Platz“ (ENOSPC), endet der Export `too_large` statt `internal_error`. (2) **Importierbarkeit (§8.3, AK-51):** Ein Export gilt erst als `completed`, wenn Archivleser und Objektprüfung des Imports derselben Installation das fertige Archiv annehmen (Messwerte ausgenommen); sonst `failed` mit dem neuen Grund `not_importable`, `failure_detail` nennt die verletzte Grenze, `failure_entries` die betroffenen Einträge. Die Grenze von 1 MiB für `manifest.json` bleibt; damit ist die Zahl der Dateien neben der Größe eine zweite wirksame Grenze. (3) **Synchron und asynchron (§8.4, AK-34, AK-46, AK-52):** Die Upload-Antwort prüft nur noch, was ohne Öffnen des Archivs feststeht (Person, Plattform-Admin-Rolle, Größe, Step-up, Plan vorhanden, Zuordnung E-Mail → aktives Konto mit gültiger Rolle, Objektspeicher, Ratenlimit); jedes andere Archiv wird mit `202` angenommen. Archivprüfung, Abgleich der zugeordneten Schlüssel mit `members.jsonl`, Katalog und Kontingente laufen nur im Worker; ein Befund beendet den Import `failed` ohne Mandanten, mit Code und höchstens 200 Einträgen in `failure_entries` (Bezeichner, nie Inhalte), das hochgeladene Archiv ist gelöscht. `verified` ist bis zur Prüfung `null`. Das Backend hält ein Archiv damit nicht mehr im Speicher. (4) **Audit früher Ablehnungen (§8.4, AK-53):** Rolle, Größe und fehlende, falsche oder gesperrte Bestätigung schreiben `tenant_import_requested` mit `refused:<Code>` und dem Konto; ohne erkennbares Konto (unangemeldet, `413` aus Proxy oder Middleware) kein Eintrag. (5) **Mitgelieferte Helm-Werte (§8.3, AK-49, AK-54):** `/tmp` von Backend (1 GiB) und Worker (1,5 GiB) liegt auf Disk statt im Arbeitsspeicher, `UPLOAD_SPOOL_BUDGET_MB` = Importgrenze + 1 MiB + Budget der übrigen Uploads (565 MiB); ein Archiv bis 512 MiB kommt durch, die Speicherlimits bleiben 2 GiB. Der Nachweis mit einem Archiv von rund 500 MiB ist ein verpflichtender Handlauf (AK-54, offen). |
| 1.8 | 2026-11-22 | **#2934 (§5.2, AK-07):** `evaluate_forecast_frost_warnings` und `compute_irrigation_demand` laufen auf ihrem täglichen Beat **und** nach jedem erfolgreichen Wetterabruf (REQ-046 §3.6a). Sie bleiben in `TENANT_WRITING_BEATS`; `TENANT_WRITING_CHAINED_TASKS` (Teilmenge davon) nennt die Aufgaben, die der Wetterabruf zusätzlich einreiht. Der Guard liest diese Menge aus `weather_tasks._dispatch_followups`, vergleicht sie mit der Konstante und hält beide Wege am `ActiveTenants`-Gate. Der Wetterabruf selbst ist ein stündlicher Beat in `TENANT_WRITING_BEATS`. |
| 1.7 | 2026-10-29 | **Herkunftsverweise beim Import (#2528, Gruppe `2026-10-29-delete-cascades`).** §8.4 Schritt 1: Als Herkunft deklarierte mandanteninterne Verweise in Hybrid-Kataloge (`locations.template_key`, `locations.soil_profile.substrate_key`) lehnen den Import nicht mehr ab, wenn der Eintrag weder im Archiv noch im Zielkatalog steht — der Verweis wird geleert und gezählt; der Importbericht trägt `nulled_references` (Gesamtzahl, nur wenn > 0; persistiert und in der API-Antwort). Schritt 3: die Referenz-Deklaration kennt das Flag `provenance` (`TenantReference.provenance`); Herkunftsschlüssel werden weiterhin gegen den Zielkatalog aufgelöst, ein vorhandener Systemeintrag bleibt erhalten. Alle anderen Katalogreferenzen lehnen unverändert ab (AK-34). Neue AK-50. Hintergrund: REQ-053 §20.12 (Vorlage löschen gibt Beete frei). |
| 1.6 | 2026-10-13 | **Drei Betreiberentscheidungen vom 2026-10-12 zu §8 umgesetzt (#2138).** (1) **Messwerte:** `timeseries/readings.csv` ist ein **optionaler** Teil des Formats `kamerplanter-tenant-export/1` (keine neue Formatversion): Rohwerte aus `sensor_readings` und die Buckets aus `sensor_hourly`/`sensor_daily`, je Zeile `series` (`raw`/`hourly`/`daily`), gelesen über `IObservationRepository.iter_tenant_readings(tenant_key, page_size=…)` — die Mandantenbindung steht als `WHERE tenant_key = …` in der Abfrage (MT-010), nie eine vom Aufrufer genannte Liste von Reihen; Zeilen ohne Mandant (vor #2076) werden nie gelesen. Ein Snapshot (`REPEATABLE READ, READ ONLY`), Server-Cursor, Seite für Seite durch denselben `TenantArchiveWriter`, der die Größe nach jeder Seite gegen `wirksam(storage_mb)` + 10 % prüft (`too_large` beendet und schließt den Lesevorgang). Im Manifest: Prüfsumme unter `files`, Beschreibung unter `timeseries.readings` (Spalten, Zeilen, Reihen); die Zeile `timescale:sensor_readings` in `excluded[]` entfällt. Ohne TimescaleDB (`TIMESCALEDB_ENABLED=false`) kein Leser, kein Teil. Ein Leser des Formats 1 prüft nur, dass jeder `timeseries/`-Teil im Manifest steht, entpackt ihn nicht und importiert nichts daraus; der Importbericht nennt `not_imported:timeseries/readings.csv` mit der Zeilenzahl. Textzellen, die mit `=`, `+`, `-`, `@`, Tab oder CR beginnen, tragen ein führendes `'` (CSV-Injection). Kein Import von Messwerten in dieser Fassung. (2) **Signatur:** neues Setting `TENANT_EXPORT_SIGNING_SECRET` (leer oder ≥ 32 Zeichen); leer = Ableitung aus `JWT_SECRET_KEY` wie bisher. Nur **ein** Schlüssel signiert und prüft — mit eigenem Geheimnis gilt ein unter dem JWT-Schlüssel signiertes Archiv als nicht verifiziert. Chart: optionaler `secretKeyRef` (`tenantExport.signingSecret`) an Backend und Worker. (3) **Upload-Grenze:** `RequestBodyLimitMiddleware` kennt Routen-Grenzen (`RouteBodyCeiling`, genaue Methode und Pfad); nur `POST /api/v1/admin/platform/tenant-imports` erhält `TENANT_IMPORT_MAX_UPLOAD_MB` + 1 MiB, jede andere Route behält `STORAGE_MAX_FILE_SIZE_MB` + 1 MiB. Die Grenze wird beim Start auf `UPLOAD_SPOOL_BUDGET_MB` gesenkt, wenn sie darüber liegt (Log `upload_route_ceiling_lowered_to_spool_budget`): Der Upload landet vor der Route in `/tmp`, ein Body über dem Budget bekäme sonst nach der Wartezeit `503` statt `413`. Mit den Standardwerten nimmt der Import damit Archive bis etwa 51 MiB an (vorher 26 MiB); größere verlangen Budget, `/tmp` und Speicherlimit (Runbook). Chart: `tenantExport.importMaxUploadMb` setzt Backend-Env, eine `location =` im Frontend-nginx (Request-Buffering aus) und ein abgeleitetes Ingress `tenant-import` (ingress-nginx kennt die Body-Grenze nur je Ingress); `ingress.main` behält seinen Namen. Step-up und Plattform-Admin-Prüfung unverändert; sie laufen wie bisher erst nach dem Parsen — bis dahin begrenzt für eine Anfrage an diesen Pfad nur die Größe (das gemeinsame Budget bleibt die Schranke für `/tmp`). Neue AK-47 … AK-49. Offen in §8 bleiben das Einspielen der Messwerte (bräuchte das Neuberechnen der Aggregate außerhalb des Refresh-Fensters), die Schema-Validierung jedes Dokuments und das Frontend. |
| 1.5 | 2026-10-12 | **§8.4 Schritt 6 umgesetzt (#2138):** Der Import misst das Archiv vor dem Schreiben an den Kontingenten des Plans, auf dem er den neuen Mandanten gründet — den gibt es noch nicht, darum fragt er `EntitlementService.require_for_new_tenant(plan_key, …)` statt `require(tenant_key, …)`. Gezählt werden die Konten, mit denen der Mandant entsteht (alle abgebildeten plus Eigentümer, ohne abgebildete Verwaltung ∧ Leitung der importierende Admin), die Bytes der Anhänge so, wie das Speicherkontingent sie nach dem Schreiben zählt (je Speicher-Schlüssel einmal, Länge des Objekts im Archiv, ohne Objekt das angegebene `byte_size`), und die längste Galerie einer Pflanze. Ablehnung mit dem Code der Dimension: am Antrag synchron (`422 MEMBER_LIMIT_REACHED`, `409 STORAGE_QUOTA_EXCEEDED`, `409 PHOTO_QUOTA_EXCEEDED`, auditiert als `refused:<Code>`, kein Upload gespeichert), im Lauf erneut vor der Gründung (der Plan kann sich dazwischen geändert haben) mit `failed`/`<Code>` ohne Mandanten. Ein inzwischen gelöschter Plan gilt wie bei einem bestehenden Mandanten als Default-Plan (AK-25). Neues AK-46. Offen in §8 bleiben `timeseries/readings.csv`, die Schema-Validierung jedes Dokuments gegen das Domänenmodell und das Frontend. |
| 1.4 | 2026-10-11 | **Härtung §8 nach dem Security-Review von PR #2267 (#2138):** §8.3 Signatur (HMAC-SHA256 über das Manifest mit einem aus `JWT_SECRET_KEY` abgeleiteten Installationsschlüssel; Prüfsummen allein weisen nur Beschädigung nach, `verified` am Importantrag), Ausschluss von Geheimnis-Feldern (`REDACTED_FIELDS`, z. B. `weather_source_configs…api_key_ref`; Guard über alle exportierten Modelle), Kanten-Allowlist (`IMPORTABLE_EDGES` ⊎ `EXCLUDED_EDGES` = alle Kanten-Collections, Guard in beide Richtungen). §8.4: jede Zeile gehört dem archivierten Mandanten (eigener `tenant_key` bzw. Elternzeile im Archiv, sonst `422`), ihr `tenant_key` wird auf den neuen Mandanten gesetzt; eine Kante braucht ein Ende im Archiv oder am Mandanten; Speicher-Schlüssel nur unter `t/<Quelle>/` ohne `..` (zweite Verteidigung in `AttachmentService`); Rolle und Zusatzberechtigungen bestätigt der Admin im `member_mapping`, nicht das Archiv; der neue Mandant entsteht im Zustand `importing` mit inaktiven Mitgliedschaften und wird erst nach dem letzten Datensatz `active`; ein abgebrochener Import wird stündlich über das Löschinventar entfernt (`origin: abandoned_import`); ZIP-Verzeichnis (Einträge, Einzel- und Gesamtgröße, `tenant.json` ≤ 1 MiB, JSON-Tiefe ≤ 32) vor dem Entpacken geprüft; Step-up `tenant_import` vor jedem Parsen, Ziel `archive:<SHA-256-Präfix>`; Objekte nur mit Anhang und erlaubtem Typ (nie SVG/HTML). §8.2: Auflisten und Herunterladen nie per API-Schlüssel, jeder Download auditiert (`tenant_export_downloaded`). |
| 1.3 | 2026-10-11 | **#2138 (MT-042) umgesetzt, Backend und Runbook:** §8 mit zwei offenen Punkten. Export über `POST /tenants/{slug}/exports` (Leitung ∧ Verwaltung aus der gespeicherten Mitgliedschaft, Step-up `tenant_export` an den Mandantenschlüssel gebunden) und `POST /admin/platform/tenants/{key}/exports`; Celery-Aufgabe auf `bulk`; Archiv `kamerplanter-tenant-export/1` unter `t/{tenant}/tenant_export/{export_key}.zip`, Ablauf über `retention.expire_data_exports` (R-05), Antragsdatensätze nach R-40; Import über `POST /admin/platform/tenant-imports` (Step-up `tenant_import`, Ziel `new:<slug>`) mit vollständiger Prüfung vor dem Schreiben und Rückbau bei Fehlschlag. Deklarationen in `TenantExportEngine` (`EXCLUDED`, `FIELD_REFERENCES`, `COLLECTION_REFERENCES`, Kontofelder aus der Kontolöschung), Schlüssel-Neuvergabe in `TenantImportEngine` (UUID-Schlüssel, nicht auflösbare mandanteninterne Verweise werden geleert statt übernommen). AK-26 … AK-36, AK-43 (Import-Routen), AK-44 umgesetzt. **Offen:** `timeseries/readings.csv` (TimescaleDB-Messwerte stehen als Ausschluss im Manifest; ein Import bräuchte das Neuberechnen der Aggregate außerhalb des Refresh-Fensters) und §8.4 Schritt 6 (Kontingente des Zielplans vor dem Schreiben; heute gilt nur die Mitglieder-Obergrenze). Frontend §15 (Export-Abschnitt, Admin › Importe) offen. |
| 1.2 | 2026-10-11 | **Frontend zu §7 (§15, AK-45 teilweise):** Seite Admin › Pläne (`AdminPlansPage`, Route `admin/plans` hinter `RequirePlatformAdmin`, nur Full-Modus; DataTable mit Standard-Markierung und Anzahl Mandanten, Formular `PlanFormDialog` mit react-hook-form + Zod, `FormActions`, `UnsavedChangesGuard`; Löschen über `ConfirmDialog`, für den Default-Plan und genutzte Pläne gesperrt mit Begründung); Karte „Plan und Verbrauch“ auf der Admin-Seite eines Mandanten (`TenantPlanCard`: Planauswahl, Verbrauch je Dimension als Fortschrittsbalken, Plattform-Mandant und Mandant in `deleted` ohne Auswahl mit Begründung) und Eigentümer-Anzeige; Tab „Kontingente“ in den Garten-Einstellungen für jedes Mitglied (`TenantQuotaCard`); Fehlertexte DE/EN für `ORGANIZATION_LIMIT_REACHED`, `MEMBER_LIMIT_REACHED`, `SERVICE_ACCOUNT_LIMIT_REACHED`, `STORAGE_QUOTA_EXCEEDED`, `PHOTO_QUOTA_EXCEEDED`. Die UI hält `null` im Plan („wie Instanz-Einstellung“) und `0` („unbegrenzt“ bzw. „Budget aus“) auseinander und zeigt `0` nie als Zahl. Stand-Spalten in §2, §15, §16.7 und §20 nachgezogen. Offen in AK-45: Billing-Kontakt und Pflichtgrund beim Sperren (Backend fehlt, §5.3, §9.2). |
| 1.1 | 2026-10-11 | **#2142 (MT-049) umgesetzt:** §6.2 und §7 ohne Frontend. `Tenant.plan_key` (neue Mandanten erhalten den als Default markierten Plan), Collection `plans` mit dem fatalen Seed-Job `plans` aus `plans.yaml` (`standard`, alle Limits `null`; läuft bei jedem Start direkt nach den Migrationen), Migration `v0091` (stempelt `standard` auf jeden Mandanten ohne Plan, idempotent), `EntitlementService` (`limit`, `require`, `usage`, `ai_budget_limits`) als einzige Leserin der Settings aus §7.2 — Mitgliederlimit, Dienstkonten, Speicher, Fotos je Pflanze und `AiCallBudget` fragen nur noch ihn; `PlanService` und die Routen aus §7.6/§7.7; `TENANT_MAX_ORGANIZATIONS_PER_USER` mit `422 ORGANIZATION_LIMIT_REACHED`. Stand-Spalten in §2, §14, §16.2, §16.3, §16.6 und §20 nachgezogen. Abweichungen vom Entwurf: (1) kein eindeutiger Index auf `is_default` — „genau ein Default“ hält eine einzelne AQL-Anweisung (`make_default`), das Löschen prüft Nutzung und Default in derselben Anweisung (`delete_unused`); (2) kein Cache, der Plan wird bei jeder Prüfung frisch gelesen (§7.3 lässt beides zu); (3) zusätzlich zu `tenant_plan_changed`/`plan_changed` die Audit-Aktionen `plan_created` und `plan_deleted`; (4) `require` entscheidet die KI-Dimensionen nicht — sie bleiben Valkey-Zähler in `AiCallBudget`, das seine Grenzen über `ai_budget_limits` bezieht. Nach dem Security-Review: ein Plan-Dokument, das nicht validiert, gilt als fehlend (Log `entitlement.plan_invalid`, Rückfallkette), das Lesemodell ignoriert unbekannte Limit-Felder; Plan ändern und Plan zuordnen sind je eine AQL-Anweisung (die Zuordnung schreibt nur, solange der Plan existiert, und kollidiert mit seiner gleichzeitigen Löschung → `409`); `plan_changed` trägt für Limits alten und neuen Wert und markiert Aufhebungen (`to_unlimited`, `to_instance_setting`); jede Dimension hat eine Obergrenze; der Plattform-Mandant folgt immer den Instanzwerten und nimmt keinen Plan an (`422`). „`0` = unbegrenzt“ bei Speicher/Fotos/KI bleibt wie in §7.2 (überstimmbar), die Admin-Antwort listet solche Dimensionen in `unlimited`. Offen: Frontend (§15, AK-45). |
| 1.0 | 2026-10-11 | Erstfassung (#2143, MT-050). Bestandsaufnahme gegen `develop` @ `1fc021724` (§2): Zustände, Gnadenfrist, verwaiste Organisationen, Registrierungsmodus, Mitglieder-, Dienstkonto-, Speicher-, Foto- und KI-Limits sind umgesetzt und in REQ-023/REQ-024/REQ-025/REQ-031 spezifiziert; dieses Dokument führt sie zusammen, ohne sie zu duplizieren (§1.2). Neu spezifiziert: Hintergrundjobs eines nicht aktiven Mandanten (§5.2, fünf Beat-Aufgaben ohne Prüfung gemessen), Sperrgrund und Benachrichtigung (§5.3/§5.4), Abbruch einer Löschung stellt den Zustand **vor** der Löschung her (§4.3, gemessener Ausweg aus einer Sperre), Plan-Katalog mit Default-Plan `standard` = heutige Grenzen (§7, Betreiberentscheidung), Mandanten-Export und -Import mit Schlüssel-Neuvergabe (§8), Eigentümerwechsel und Billing-Kontakt mit Step-up (§9), Billing nur als dokumentierter Anknüpfungspunkt (§11). 45 Abnahmekriterien (§16), 10 überstimmbare Entscheidungen (§19). Folgeänderungen: REQ-023 v1.50, REQ-024 v1.35, REQ-025 v1.39, NFR-011 v1.43, NFR-012 v1.2 (§10.3 neu), NFR-013 v1.12 (O-03 beantwortet). |

---

## Inhalt

1. Zweck und Einordnung · 2. Ausgangslage (gemessen) · 3. Begriffe · 4. Lebenszyklus · 5. Suspendierungs-Semantik · 6. Registrierung und Gründung · 7. Plan-Katalog und Kontingente · 8. Mandanten-Export und -Import · 9. Eigentum und Billing-Kontakt · 10. Notfallverwaltung · 11. Billing-Anknüpfungspunkt · 12. Sicherheit und Datenschutz · 13. Datenmodell · 14. API-Übersicht · 15. Frontend · 16. Abnahmekriterien · 17. Abhängigkeiten · 18. Scope-Abgrenzung · 19. Entscheidungen und offene Punkte · 20. Umsetzungsreihenfolge

---

## 1. Zweck und Einordnung

### 1.1 Business Case

Kamerplanter wird heute als Self-Hosted-Installation für einen Haushalt, einen Gemeinschaftsgarten oder einen Verein betrieben; ein geteilter Betrieb für viele fremde Mandanten ist vorbereitet, aber nicht geregelt. Das Audit vom 2026-10-04 (REQ-09) stellt fest: Kein Requirement beschreibt, **in welchen Zuständen** ein Mandant sein kann und was jeder Zustand bewirkt, **wie viel** ein Mandant nutzen darf, **wer** für einen Mandanten gegenüber dem Betreiber steht und **wie** ein Mandant als Ganzes gesichert oder umgezogen wird. Solche Entscheidungen landeten bisher einzeln im Code.

**User Stories**

- Als **Betreiberin** einer Installation will ich einen Mandanten sperren können, der gegen die Nutzungsregeln verstößt, und mich darauf verlassen, dass ab der nächsten Anfrage niemand mehr hineinkommt und keine Aufgaben, Benachrichtigungen oder Synchronisationen mehr für ihn laufen.
- Als **Betreiber** will ich festlegen, wie viel Speicher, wie viele Mitglieder und wie viele KI-Anfragen ein Mandant hat — für alle gleich über einen Standardplan, für einzelne Mandanten abweichend über einen eigenen Plan —, ohne dafür Umgebungsvariablen zu ändern und die Installation neu zu starten.
- Als **Leitung eines Gemeinschaftsgartens mit Verwaltungsrecht** will ich den ganzen Garten exportieren, bevor wir die Installation wechseln, und ihn in der neuen Installation wieder einspielen lassen.
- Als **Gründer eines Vereinsgartens** will ich die Verantwortung für den Garten an die neue Vorsitzende übergeben, und der Betreiber soll wissen, wen er bei Fragen zum Garten anschreibt.
- Als **Mitglied** will ich erfahren, wenn mein Garten gesperrt wurde, statt ihn kommentarlos aus meiner Auswahl verschwinden zu sehen.

### 1.2 Verhältnis zu anderen Dokumenten (Vorrangregel)

Dieses Dokument ist der **eine Ort** für den Lebenszyklus eines Mandanten und für Kontingente. Teile davon sind bereits umgesetzt und in anderen Dokumenten beschrieben; dort bleiben die Detailregeln stehen, hier steht die Zusammenführung:

| Thema | Detailregel (normativ) | Hier |
|---|---|---|
| Zustände, Gnadenfrist, Abbruch | REQ-024 AK-52, AK-53, AK-65; NFR-011 R-01b | §4 (Übersicht, neue Regel §4.3) |
| Sperre durch Plattform-Admin | REQ-024 AK-48, AK-56; REQ-023 §5a.5 | §5 (Wirkung auf Hintergrundjobs, Sperrgrund, Benachrichtigung — **neu**) |
| Verwaiste Organisation | REQ-025 §3.1.3 Regel 4; REQ-024 AK-65 | §10 (Übersicht) |
| Registrierungsmodus | REQ-023 §3.2d | §6 (Übersicht, Gründungslimit — **neu**) |
| Mitgliederlimit | REQ-024 AK-64 | §7 (als Plan-Dimension) |
| Dienstkonto-Limit | REQ-023 §5b, REQ-024 v1.27 | §7 (als Plan-Dimension) |
| Speicherkontingent | NFR-013 §5.1 Schritt 3 | §7 (als Plan-Dimension); NFR-012 §10.3 |
| Fotos je Pflanze | REQ-034 §3 | §7 (als Plan-Dimension) |
| KI-Tagesbudgets | REQ-031 §3 | §7 (als Plan-Dimension) |
| Plan-Katalog, Export/Import, Eigentum, Billing-Kontakt | — | §7, §8, §9, §11 (**neu**) |

Widersprechen sich dieses Dokument und eine Detailregel, gilt bis zur Angleichung die Detailregel für das **umgesetzte** Verhalten und dieses Dokument für das **neue** Verhalten; der Widerspruch ist ein Defekt beider Dokumente.

---

## 2. Ausgangslage (gemessen an `develop` @ `1fc021724`, 2026-10-11)

Alle Pfade relativ zu `src/backend/app/`.

| Thema | Ist | Fundstelle | Stand |
|---|---|---|---|
| Zustandsmodell | `Tenant.status: TenantStatus` mit `active`, `suspended`, `pending_deletion`, `orphaned`, `deleted`; `is_active` ist daraus abgeleitet (Migration `v0085`) | `common/enums.py` (`TenantStatus`), `domain/models/tenant.py` | umgesetzt (#2123) |
| Auflösung | Nur `active` löst auf; Pfad, Header `X-Active-Tenant`, MCP und tenant-gebundener API-Schlüssel antworten wie für einen unbekannten Kurznamen | `common/auth.py`, `tests/integration/test_inactive_tenant_resolution_reach.py` | umgesetzt (#2105) |
| Gnadenfrist | `RETENTION_TENANT_ERASURE_GRACE_DAYS` (Default 90, Untergrenze 0, Obergrenze 90); Abbruch `POST /tenants/{slug}/erasure/cancel` | `config/settings.py`, `domain/services/tenant_service.py` (`cancel_tenant_erasure`) | umgesetzt (#2123) |
| Abbruch nach gesperrtem Zustand | Der Abbruch setzt **immer** `active` (`_set_tenant_status(tenant_key, TenantStatus.ACTIVE, None)`); `delete_tenant` prüft den Zustand nicht. Ein Plattform-Admin plant die Löschung eines **gesperrten** Mandanten → dessen Verwaltung bricht über die nicht am Resolver hängende Abbruch-Route ab → der Mandant ist `active` | `domain/services/tenant_service.py` (`delete_tenant`, `cancel_tenant_erasure`) | **Defekt**, §4.3 |
| Beats bei nicht aktivem Mandanten | `ActiveTenants` (`tasks/tenant_gate.py`) wird von Pflege-, Gieß-, Benachrichtigungs- (außer Digest), Frost- und drei Tank-Aufgaben gefragt. **Nicht** gefragt wird er von `check_tank_alerts`, `send_email_digests`, `ingest_ha_readings`, `fetch_weather_forecasts`, `inventree.sync_stock_levels`, `inventree.push_pending_transactions` | `tasks/*.py`, `tasks/__init__.py` (`beat_schedule`) | **Lücke**, §5.2 |
| Sperrgrund, Benachrichtigung | Kein Sperrgrund; Mitglieder erfahren von einer Sperre nichts | `api/v1/admin/platform/schemas.py` (`AdminTenantUpdate`) | fehlt, §5.3/§5.4 |
| Verwaiste Organisation | Kontolöschantrag der letzten Verwaltung: dienstälteste Leitung übernimmt, sonst `orphaned` mit Löschfrist; kein Notfall-Admin | `domain/services/tenant_service.py` (`settle_organisations_of_erased_account`) | umgesetzt (#2134, #2166) |
| Registrierungsmodus | `REGISTRATION_MODE` (`open`/`invite_only`/`closed`) und `REGISTRATION_ALLOWED_DOMAINS` | `config/settings.py`, REQ-023 §3.2d | umgesetzt (#2132) |
| Organisationen je Konto | Fest **10** im Code (`TenantEngine.can_create_organization(existing_org_count, max_orgs=10)`), gezählt über `owner_user_key`; Ablehnung als allgemeiner Validierungsfehler | `domain/engines/tenant_engine.py`, `tenant_service.py` (`create_organization`) | hartkodiert, §6.2 — seit v1.1 Setting `TENANT_MAX_ORGANIZATIONS_PER_USER` (#2142) |
| Mitgliederlimit | `min(max_members, TENANT_MAX_MEMBERS_CEILING)` (Default 50), `422 MEMBER_LIMIT_REACHED` | REQ-024 AK-64 | umgesetzt (#2133) |
| Dienstkonten je Mandant | `TENANT_MAX_SERVICE_ACCOUNTS` (Default 20), `422 SERVICE_ACCOUNT_LIMIT_REACHED` | `config/settings.py` | umgesetzt (#2137) |
| Speicher je Mandant | `STORAGE_TENANT_QUOTA_MB` (Default 2048, `0` = unbegrenzt), `409 STORAGE_QUOTA_EXCEEDED` | `domain/services/attachment_service.py` | umgesetzt |
| Fotos je Pflanze | `STORAGE_MAX_PHOTOS_PER_INSTANCE` (Default 50, `0` = unbegrenzt), `409 PHOTO_QUOTA_EXCEEDED` | `domain/services/plant_photo_service.py` | umgesetzt |
| KI-Tagesbudgets | `AI_BUDGET_USER_CALLS_PER_DAY` (50), `AI_BUDGET_TENANT_CALLS_PER_DAY` (500), `AI_BUDGET_TENANT_TOKENS_PER_DAY` (2 000 000), `429 AI_BUDGET_EXCEEDED` | `domain/services/ai_call_budget.py` | umgesetzt (#2110) |
| Plan, Entitlements | Kein `plan_key`, keine Plan-Collection, kein Entitlement-Dienst; jede Grenze liest ihr Setting selbst | — | fehlt, §7 (#2142) — seit v1.1 umgesetzt, Frontend seit v1.2: `domain/services/entitlement_service.py`, `domain/services/plan_service.py`, `migrations/versions/v0091_tenant_plan_key.py` |
| Mandanten-Export | Kein Export eines ganzen Mandanten; `AttachmentCategory.TENANT_EXPORT` ist deklariert und ungenutzt; `_key` wird je Collection von ArangoDB vergeben | `common/enums.py`, `data_access/arango/base_repository.py` | fehlt, §8 (#2138) — seit v1.3 umgesetzt ohne TimescaleDB-Messwerte: `domain/engines/tenant_export_engine.py`, `domain/engines/tenant_import_engine.py`, `domain/services/tenant_export_service.py`; Kontingente des Zielplans vor dem Schreiben seit v1.5 (AK-46); TimescaleDB-Messwerte als optionaler Teil seit v1.6 (AK-47, nur Export); Import der Rohwerte und Neuberechnen nach Import und Löschung seit v1.16 (AK-66) |
| Eigentum | `owner_user_key` verleiht kein Recht (REQ-049), zählt aber für das Organisationslimit des Kontos; kein Wechsel möglich; bei Kontolöschung wird er anonymisiert | `domain/engines/erasure_engine.py`, `domain/engines/membership_engine.py` | fehlt, §9 |
| Billing-Kontakt | existiert nicht | — | fehlt, §9 |
| Kontingent-Anzeige im Admin-Panel | Die Anwenderdoku nennt „Mandanten-Kontingente und Limits einsehen“; die Admin-Seite eines Mandanten zeigt weder Plan noch Verbrauch | `src/frontend/src/pages/admin/AdminEditTenantPage.tsx` | fehlt, §15 — seit v1.2 umgesetzt: Karte „Plan und Verbrauch“ (`components/admin/TenantPlanCard.tsx`) |

---

## 3. Begriffe

| Begriff | Bedeutung |
|---|---|
| **Zustand** | Genau einer der Werte von `TenantStatus` (§4). |
| **Sperre / Suspendierung** | Zustand `suspended`, gesetzt und aufgehoben nur von einem Plattform-Admin. Umkehrbar, nichts wird gelöscht. |
| **Plan** | Benannter Satz von Kontingenten, global (nicht mandantenbezogen), vom Plattform-Admin gepflegt. Jeder Mandant verweist auf genau einen Plan (`plan_key`). |
| **Dimension** | Eine begrenzte Größe, z. B. Mitglieder oder Speicher in MB (§7.2). |
| **Instanzwert** | Der Wert, den das zugehörige Setting (Umgebungsvariable) heute liefert. Ein Plan-Eintrag `null` bedeutet „Instanzwert“. |
| **Wirksames Limit** | Das Limit, das eine Prüfung tatsächlich anwendet (§7.3). |
| **Eigentümer** | `owner_user_key`: das Konto, das gegenüber dem Betreiber für eine Organisation steht. Verleiht **kein** Recht im Mandanten (REQ-049 §2). |
| **Billing-Kontakt** | `billing_contact_user_key`: das Konto, das der Betreiber zu Kontingent- und künftigen Abrechnungsfragen anschreibt. Default = Eigentümer. Verleiht kein Recht. |
| **Mandanten-Export** | Ein Archiv aller Daten eines Mandanten (§8), zu unterscheiden vom persönlichen Art.-15-Export eines Kontos (REQ-025). |

---

## 4. Lebenszyklus

### 4.1 Zustände

| Zustand | Bedeutung | Löst auf | Beats für den Mandanten | Daten |
|---|---|---|---|---|
| `active` | in Nutzung | ja | laufen | unverändert |
| `suspended` | vom Plattform-Admin gesperrt | nein (wie unbekannter Kurzname) | laufen **nicht** (§5.2) | unverändert |
| `pending_deletion` | Löschung geplant, Gnadenfrist läuft | nein | laufen nicht | unverändert, Mitgliedschaften aktiv gespeichert |
| `orphaned` | Organisation ohne Verwaltung nach Kontolöschantrag, Gnadenfrist läuft | nein | laufen nicht | unverändert |
| `deleted` | Frist abgelaufen, Löschinventar läuft | nein | laufen nicht | wird gelöscht bzw. pseudonymisiert (REQ-024 AK-16) |
| `importing` | von einem Import angelegt, Datensätze werden noch geschrieben (§8.4, v1.4) | nein | laufen nicht | Mitgliedschaften inaktiv bis zum Abschluss; ein abgebrochener Import wird gelöscht |

### 4.2 Übergänge

```mermaid
stateDiagram-v2
    [*] --> active: Gründung (Registrierung, POST /tenants, Seed)
    active --> suspended: Plattform-Admin sperrt (Step-up)
    suspended --> active: Plattform-Admin reaktiviert (Step-up)
    active --> pending_deletion: Verwaltung ∧ Leitung oder Plattform-Admin löscht (Step-up)
    suspended --> pending_deletion: Plattform-Admin löscht (Step-up)
    active --> orphaned: Kontolöschantrag der letzten Verwaltung, keine Leitung übrig
    pending_deletion --> active: Abbruch, wenn vorher active (§4.3)
    pending_deletion --> suspended: Abbruch, wenn vorher suspended (§4.3)
    pending_deletion --> deleted: Fristablauf
    orphaned --> deleted: Fristablauf
    deleted --> [*]: Inventar abgeschlossen, Dokument entfernt
```

| Übergang | Wer | Route | Step-up | Audit (`security_audit_log`) | Stand |
|---|---|---|---|---|---|
| `active` ↔ `suspended` | Plattform-Admin | `PATCH /admin/platform/tenants/{key}` (`is_active`) | ja (`admin_tenant_update`) | `tenant_suspended` / `tenant_reactivated` | umgesetzt |
| `active` → `pending_deletion` | Verwaltung ∧ Leitung | `DELETE /tenants/{slug}` | ja (`tenant_deletion`) | `tenant_deletion_requested` | umgesetzt |
| `active`/`suspended` → `pending_deletion` | Plattform-Admin | `DELETE /admin/platform/tenants/{key}` | ja (`tenant_deletion`) | `tenant_deletion_requested` | umgesetzt |
| `active` → `orphaned` | System (Kontolöschantrag) | `POST /privacy/erasure`, `DELETE /users/me` | (der des Antrags) | `membership_*` mit `via=account_erasure` | umgesetzt |
| `pending_deletion` → vorheriger Zustand | Verwaltung ∧ Leitung oder Plattform-Admin | `POST /tenants/{slug}/erasure/cancel` | ja (`tenant_erasure_cancel`) | `tenant_deletion_cancelled` | umgesetzt nur nach `active`; §4.3 |
| `pending_deletion`/`orphaned` → `deleted` | Beat `resume_tenant_erasures` | — | — | — | umgesetzt |

Der Plattform-Mandant (`platform`) und der einzige Mandant einer Light-Installation werden weder gesperrt noch gelöscht (umgesetzt, `403`).

### 4.3 Abbruch stellt den Zustand vor der Löschung her (neu)

Gemessen (§2): Der Abbruch einer geplanten Löschung setzt den Mandanten immer auf `active`. Plant ein Plattform-Admin die Löschung eines gesperrten Mandanten, kann dessen Verwaltung die Löschung abbrechen — die Abbruch-Route hängt absichtlich nicht am Slug-Resolver, und die Berechtigung wird aus der gespeicherten Mitgliedschaft bewiesen — und hat danach einen **entsperrten** Mandanten. Die Sperre ist damit umgehbar.

**Regel.** Beim Planen einer Löschung wird der bisherige Zustand in `status_before_deletion` festgehalten (`active` oder `suspended`). Der Abbruch stellt **diesen** Zustand her. Ein Abbruch, der einen gesperrten Mandanten zurückgibt, ist für die Verwaltung des Mandanten erlaubt (sie verhindert damit den Datenverlust), ändert an der Sperre aber nichts; nur ein Plattform-Admin hebt sie auf. Für bestehende Datensätze ohne `status_before_deletion` gilt `active` (das Verhalten vor dieser Regel).

---

## 5. Suspendierungs-Semantik

### 5.1 Zugriffe (umgesetzt)

Ein Mandant in einem anderen Zustand als `active` ist für jedes Mitglied, jeden API-Schlüssel und jeden MCP-Client gesperrt: Pfad `/api/v1/t/{slug}/…`, Header `X-Active-Tenant`, MCP-Mandantenliste und ein auf den Mandanten gescopter API-Schlüssel antworten wie für einen unbekannten Kurznamen (`403` mit derselben Meldung, kein Existenz-Orakel, REQ-024 AK-48). Sitzungen der Mitglieder bleiben bestehen und wirken in ihren anderen Mandanten weiter. Einladungen in einen nicht aktiven Mandanten lassen sich nicht annehmen (`422`, REQ-024 AK-07). Der Plattform-Admin sieht und verwaltet den Mandanten weiter im Admin-Bereich.

Für den Weg über einen tenant-gebundenen API-Schlüssel fehlt ein eigener Negativtest (REQ-024 AK-56); er ist hier als AK-04 gefordert.

### 5.2 Hintergrundjobs (neu)

**Regel.** Eine periodische Aufgabe, die **in** einen Mandanten schreibt (Aufgaben, Messwerte, Wetterdaten, Bestände) oder **über** einen Mandanten benachrichtigt, lässt jeden nicht aktiven Mandanten aus. Sie fragt dafür den gespeicherten Mandanten (`ActiveTenants`, `tasks/tenant_gate.py`), nicht die Mitgliedschaft — die bleibt in `suspended` und `pending_deletion` absichtlich aktiv.

**Weiter laufen** für einen nicht aktiven Mandanten: Aufbewahrung und Löschung (`retention.*`, `tenant_tasks.resume_tenant_erasures`, `security_audit.purge_expired`), Speicher-Rekonziliation (`storage_tasks.*`), Ablauf von Einladungen und Exporten sowie globale Katalogaufgaben ohne Mandantenbezug (Anreicherung, Wissensbasis, OIDC-Discovery). Diese Aufgaben dürfen einen gesperrten Mandanten nicht auslassen: Fristen nach NFR-011 laufen auch in einer Sperre ab.

**Klassifikation (Pflicht).** Jeder Eintrag im `beat_schedule` (`tasks/__init__.py`) ist in genau einer deklarierten Liste geführt: `TENANT_WRITING_BEATS` (muss `ActiveTenants` fragen) oder `TENANT_AGNOSTIC_BEATS` (läuft unabhängig vom Zustand, mit Begründung). Ein Guard-Test schlägt fehl, wenn ein Beat in keiner Liste steht, und — für jede Aufgabe aus `TENANT_WRITING_BEATS` — wenn ein nicht aktiver Mandant in ihrem Lauf etwas erhält. Mandantenschreibende Beats, die ein anderer Beat **zusätzlich** einreiht, stehen außerdem in `TENANT_WRITING_CHAINED_TASKS` (Teilmenge von `TENANT_WRITING_BEATS`): heute Frost-Frühwarnung und Bewässerungsbedarf, die der Wetterabruf nach jedem erfolgreichen Abruf einreiht (REQ-046 §3.6a, #2934). Das Gate liegt in der Aufgabe selbst, gilt also auf beiden Wegen.

Gemessener Rückstand (§2), der mit dieser Regel geschlossen wird:

| Beat | Wirkung heute bei gesperrtem Mandanten |
|---|---|
| `tank_maintenance_tasks.check_tank_alerts` | Tank-Warnungen an Mitglieder |
| `notifications.send_email_digests` | stellt Benachrichtigungen der letzten 24 Stunden zu, auch solche über den Mandanten, die vor der Sperre entstanden sind (filtert weder Mandant noch Zustand) |
| `sensor_ingestion_tasks.ingest_ha_readings` | Home-Assistant-Messwerte werden weiter geschrieben |
| `weather_tasks.fetch_weather_forecasts` | Wetterdaten werden weiter geholt und geschrieben (Kontingent externer Anbieter) |
| `inventree.sync_stock_levels`, `inventree.push_pending_transactions` | Synchronisation mit InvenTree läuft weiter |

Eine bereits eingereihte, nicht periodische Aufgabe (z. B. eine Bildanalyse), die nach der Sperre startet, prüft den Zustand ebenfalls, bevor sie in den Mandanten schreibt; eine laufende wird nicht abgebrochen.

### 5.3 Sperrgrund (neu)

Beim Sperren gibt der Plattform-Admin einen **Grund** an: `suspension_reason: Literal['abuse', 'legal', 'non_payment', 'operator_request', 'other']` (Pflicht beim Sperren, `422` ohne) und optional eine Notiz `suspension_note` (höchstens 500 Zeichen). Beides steht am Mandanten-Dokument, ist nur im Admin-Bereich sichtbar und wird beim Reaktivieren geleert. Der Audit-Eintrag `tenant_suspended` trägt den Code, nie die Notiz (die Notiz kann personenbezogene Angaben enthalten und lebt deshalb nur so lange wie der Mandant, nicht 730 Tage im Audit, NFR-011 R-38). `non_payment` setzt kein Billing voraus; der Betreiber vermerkt damit einen außerhalb von Kamerplanter festgestellten Grund.

### 5.4 Benachrichtigung (neu)

Beim Sperren und beim Reaktivieren erhält jedes aktive menschliche Mitglied eine E-Mail: „Dein Garten ‚{Name}‘ wurde vom Betreiber vorübergehend gesperrt“ bzw. „… ist wieder verfügbar“, mit dem Hinweis, dass die Daten erhalten bleiben und der persönliche Datenexport weiter möglich ist. Weder Code noch Notiz werden genannt. Ein persönlicher Mandant wird nicht mit Namen genannt (sein Name ist der Anzeigename des Eigentümers; dieselbe Regel wie bei der Benachrichtigung über eine geplante Mandantenlöschung, #1824). Die Mail ist kein Existenz-Orakel: Sie geht nur an Mitglieder, die den Mandanten kennen. Zustellung *best effort* — ein Mailfehler macht die Sperre nicht rückgängig.

### 5.5 Was eine Sperre nicht berührt

- **Betroffenenrechte** der Mitglieder (REQ-025): Auskunft, persönlicher Export, Berichtigung und Kontolöschung laufen über das Konto (`/api/v1/privacy/…`) und bleiben in einer Sperre möglich. Der persönliche Export enthält nur, was REQ-025 §3.1.2 ihm zuordnet.
- **Kontingente**: Ein gesperrter Mandant zählt weiter für das Organisationslimit seines Eigentümers (§6.2) und belegt seinen Speicher.
- **Löschung**: Nur ein Plattform-Admin kann die Löschung eines gesperrten Mandanten planen (die Route der Verwaltung hängt am Resolver); §4.3 gilt für den Abbruch.

---

## 6. Registrierung und Gründung

### 6.1 Registrierungsmodus (umgesetzt, REQ-023 §3.2d)

`REGISTRATION_MODE` (`open` · `invite_only` · `closed`, Default `open`) und `REGISTRATION_ALLOWED_DOMAINS` entscheiden, wer ein Konto anlegen darf — lokal und bei der ersten OIDC-Anmeldung. Eine passende E-Mail-Einladung ist die Ausnahme von `invite_only` und der Domain-Liste, nicht von `closed`. Jede Ablehnung ist `403 REGISTRATION_NOT_ALLOWED` mit einer Meldung. Bestehende Konten melden sich in jedem Modus an. Light-Modus: `closed`. Dieses Dokument ändert daran nichts.

Jede neue Registrierung erzeugt den persönlichen Mandanten des Kontos; er erhält den Default-Plan (§7.1).

### 6.2 Organisationen je Konto (neu)

Das hartkodierte Limit von zehn Organisationen je Eigentümer wird ein Setting: `TENANT_MAX_ORGANIZATIONS_PER_USER` (Default `10`, `ge=0`). `0` bedeutet: Kein Konto gründet selbst Organisationen über `POST /tenants`; Organisationen entstehen dann nur durch den Plattform-Admin (geschlossener Betrieb, ergänzt `REGISTRATION_MODE=closed`). Gezählt werden Organisationen mit `owner_user_key` des Kontos in jedem Zustand außer `deleted`. Ablehnung: `422 ORGANIZATION_LIMIT_REACHED` (bisher ein allgemeiner Validierungsfehler; der Code ändert sich, der Status nicht). Ein Plattform-Admin, der eine Organisation anlegt, ist an das Limit nicht gebunden.

Das Limit hängt am **Konto**, nicht an einem Mandanten; es ist deshalb keine Plan-Dimension (§19, E-04). Der Eigentümerwechsel (§9.1) prüft es für das empfangende Konto.

---

## 7. Plan-Katalog und Kontingente

### 7.1 Plan

Ein **Plan** ist ein globales Dokument (Collection `plans`, nicht mandantenbezogen) mit einem Schlüssel, einem Namen und einem Satz von Kontingenten (§7.2). Jeder Mandant verweist mit `plan_key` auf genau einen Plan.

- **Default-Plan `standard`** (Betreiberentscheidung, #2143): wird geseedet, ist der Default jedes neuen Mandanten, kann umbenannt, aber nicht gelöscht werden. Alle seine Kontingente stehen auf `null` = Instanzwert. Er verhält sich damit **genau wie heute**, einschließlich jeder Grenze, die ein Betreiber per Umgebungsvariable gesetzt hat.
- Die Migration setzt `plan_key = "standard"` auf jedem bestehenden Mandanten, auch dem Plattform-Mandanten.
- Weitere Pläne legt **nur der Plattform-Admin** an (§7.6). Es gibt keine Preise, keine Laufzeiten, keine Testphasen (§11, §18).
- Ein Plan kennt in dieser Fassung **nur Kontingente**, keine Feature-Freischaltungen. Welche Module ein Mandant sieht, regelt weiter REQ-042 (§19, E-05).

### 7.2 Dimensionen

| Dimension (`limits.<name>`) | Bedeutung | Instanzwert (Setting, Default) | Wertebereich im Plan | Durchgesetzt in | Ablehnung (unverändert) |
|---|---|---|---|---|---|
| `members` | aktive Mitgliedschaften eines Mandanten (inkl. Dienstkonten) | `TENANT_MAX_MEMBERS_CEILING` (50) | `null` oder 1 … Obergrenze | Einladungsannahme, Admin-Hinzufügen, Dienstkonto anlegen; der OIDC-Auto-Join überspringt einen vollen Mandanten still (REQ-024 AK-09) | `422 MEMBER_LIMIT_REACHED` |
| `service_accounts` | aktive Dienstkonten eines Mandanten | `TENANT_MAX_SERVICE_ACCOUNTS` (20) | `null` oder ≥ 1 | Dienstkonto anlegen | `422 SERVICE_ACCOUNT_LIMIT_REACHED` |
| `storage_mb` | Summe der Anhang-Bytes eines Mandanten | `STORAGE_TENANT_QUOTA_MB` (2048) | `null` oder ≥ 0 (`0` = unbegrenzt) | Upload-Pipeline Schritt 3 (NFR-013 §5.1) | `409 STORAGE_QUOTA_EXCEEDED` |
| `photos_per_instance` | Galeriefotos je Pflanze | `STORAGE_MAX_PHOTOS_PER_INSTANCE` (50) | `null` oder ≥ 0 (`0` = unbegrenzt) | Foto-Upload (REQ-034) | `409 PHOTO_QUOTA_EXCEEDED` |
| `ai_calls_per_user_day` | KI-Aufrufe eines Kontos im Mandanten je UTC-Tag | `AI_BUDGET_USER_CALLS_PER_DAY` (50) | `null` oder ≥ 0 (`0` = aus) | `AiCallBudget` (REQ-031 §3) | `429 AI_BUDGET_EXCEEDED` |
| `ai_calls_per_tenant_day` | KI-Aufrufe aller Mitglieder je UTC-Tag | `AI_BUDGET_TENANT_CALLS_PER_DAY` (500) | `null` oder ≥ 0 (`0` = aus) | `AiCallBudget` | `429 AI_BUDGET_EXCEEDED` |
| `ai_tokens_per_tenant_day` | LLM-Tokens des Mandanten je UTC-Tag | `AI_BUDGET_TENANT_TOKENS_PER_DAY` (2 000 000) | `null` oder ≥ 0 (`0` = aus) | `AiCallBudget` | `429 AI_BUDGET_EXCEEDED` |

„`0` = aus“ bei den KI-Budgets heißt wie heute: Das Budget ist abgeschaltet (keine Begrenzung durch dieses Budget). Ein Plan, der KI für einen Mandanten sperren soll, ist damit nicht ausdrückbar; KI-Sichtbarkeit regeln REQ-031/REQ-042.

Die Ablehnungscodes und HTTP-Status bleiben je Dimension, wie sie heute sind (kein `402`, kein neuer Sammelcode) — Clients, Doku und Tests hängen an ihnen (§19, E-06).

**Nicht** Plan-Dimension in dieser Fassung (Audit MT-049 nannte sie): `organizations_per_user` (Konto-Limit, §6.2), `sensors` und `api_keys` (heute ohne jede Grenze; eine neue Grenze ist eine eigene Entscheidung mit eigener Messung).

### 7.3 Wirksames Limit

```text
wirksam(mandant, d) = plan(mandant).limits[d]  falls nicht null
                      instanzwert(d)           sonst
wirksam(mandant, members) = min(mandant.max_members, plan.limits.members ?? CEILING, CEILING)
```

- `TENANT_MAX_MEMBERS_CEILING` bleibt die harte Obergrenze für Mitglieder; ein Plan mit `members` über der Obergrenze wird beim Speichern abgelehnt (`422`). `max_members` am Mandanten bleibt die mandanteneigene, niedrigere Grenze (REQ-024 AK-64).
- Für alle anderen Dimensionen darf ein Plan über dem Instanzwert liegen: Der Instanzwert ist der Default, keine Obergrenze.
- Die Prüfung liest den Plan bei jeder Entscheidung frisch (oder aus einem Cache mit höchstens 60 s Lebensdauer, der beim Plan-Wechsel und beim Ändern des Plans invalidiert wird).
- Fehlt der referenzierte Plan (Datenfehler), gilt der Default-Plan und ein Log-Ereignis `entitlement.plan_missing` wird geschrieben; die Prüfung öffnet nie auf „unbegrenzt“.

### 7.4 `EntitlementService` (eine Quelle)

Alle Prüfungen der Dimensionen aus §7.2 laufen über **einen** Dienst in der Business-Schicht:

```python
class EntitlementService:
    def limit(self, tenant_key: str, dimension: EntitlementDimension) -> int | None:
        """Wirksames Limit (§7.3); ``None`` = unbegrenzt."""

    def require(self, tenant_key: str, dimension: EntitlementDimension, *, projected: int) -> None:
        """Wirft die dimensionsspezifische Ablehnung aus §7.2, wenn ``projected`` das Limit überschreitet."""

    def usage(self, tenant_key: str, *, user_key: str | None = None) -> list[EntitlementUsage]:
        """Limit und Verbrauch je Dimension für die Anzeige (§7.7)."""
```

- Die heutigen Prüfstellen (Mitgliederlimit in `TenantService`, Dienstkonten, `AttachmentService`, `PlantPhotoService`, `AiCallBudget`) lesen ihr Limit nur noch über `EntitlementService.limit`/`require`; ihre Zählweise (vor und nach dem Einfügen, Valkey-Zähler je UTC-Tag) bleibt unverändert.
- **Guard:** Kein Modul unter `app/` außer `EntitlementService` und `config/settings.py` liest die Settings aus §7.2 (`tenant_max_members_ceiling`, `tenant_max_service_accounts`, `storage_tenant_quota_mb`, `storage_max_photos_per_instance`, `ai_budget_*`). Ein AST-Guard-Test hält das fest (AK-19).
- `EntitlementService` liegt in `domain/services/`, kennt das Plan-Repository über ein Interface (NFR-001) und ist im Light-Modus derselbe Dienst.

### 7.5 Senken eines Limits und Planwechsel

Ein niedrigeres Limit — durch Planwechsel oder Ändern eines Plans — **entfernt nichts**: Ein Mandant über seinem neuen Limit behält Mitglieder, Dienstkonten, Dateien und Fotos; abgelehnt wird erst die nächste Anlage (Regel aus REQ-024 AK-64 und `TENANT_MAX_SERVICE_ACCOUNTS`, auf alle Dimensionen ausgedehnt). Ein Planwechsel wirkt ab der nächsten Prüfung; der KI-Zähler des laufenden UTC-Tages wird nicht zurückgesetzt.

### 7.6 Pflege durch den Plattform-Admin

| Aktion | Route | Regeln |
|---|---|---|
| Pläne listen | `GET /admin/platform/plans` | mit Anzahl zugeordneter Mandanten |
| Plan anlegen | `POST /admin/platform/plans` | `key` `^[a-z][a-z0-9_-]{1,39}$`, eindeutig (`409`); `name` 1–100 Zeichen; Limits nach §7.2 (`422` außerhalb) |
| Plan ändern | `PATCH /admin/platform/plans/{plan_key}` | `key` unveränderlich; wirkt für alle zugeordneten Mandanten (§7.5) |
| Plan löschen | `DELETE /admin/platform/plans/{plan_key}` | `409`, solange ein Mandant ihn nutzt oder er der Default ist |
| Default festlegen | `PATCH /admin/platform/plans/{plan_key}` mit `is_default: true` | genau ein Default; der bisherige verliert die Markierung in derselben Transaktion |
| Plan zuordnen | `PATCH /admin/platform/tenants/{key}` mit `plan_key` | unbekannter Plan `422`; auch für gesperrte Mandanten; nicht in `deleted` |

Kein Step-up für diese Aktionen (sie sperren niemanden aus und löschen nichts, §7.5; §19, E-07). Jede Zuordnung und jede Änderung eines Plans schreibt einen Audit-Eintrag (`tenant_plan_changed` mit `from_plan`/`to_plan`; `plan_changed` mit den geänderten Dimensionen, ohne Werte anderer Felder). Mandanten-Verwaltungen können ihren Plan **nicht** selbst wählen.

### 7.7 Anzeige von Plan und Verbrauch

`GET /tenants/{slug}/entitlements` (jedes Mitglied; Lesen ist für jedes Mitglied offen, REQ-024 §1a) liefert:

```json
{
  "plan": {"key": "standard", "name": "Standard"},
  "limits": [
    {"dimension": "members", "limit": 50, "used": 12},
    {"dimension": "storage_mb", "limit": 2048, "used": 731},
    {"dimension": "photos_per_instance", "limit": 50, "used": null},
    {"dimension": "ai_calls_per_user_day", "limit": 50, "used": 3},
    {"dimension": "ai_calls_per_tenant_day", "limit": 500, "used": 41}
  ]
}
```

`limit: null` = unbegrenzt; `used: null` = je Pflanze, nicht je Mandant gezählt. `ai_calls_per_user_day.used` ist der Verbrauch des **anfragenden** Kontos, nie der eines anderen Mitglieds. `service_accounts` und `ai_tokens_per_tenant_day` sieht nur, wer Leitung ist (Dienstkonten verwalten Leitung ∧ Technik, REQ-049 v1.12; Token-Zahlen sind eine Betriebsgröße). Der Plattform-Admin erhält dieselbe Struktur für jeden Mandanten über `GET /admin/platform/tenants/{key}` (Feld `entitlements`).

### 7.8 Light-Modus

Im Light-Modus gibt es keine Admin-Routen; der einzige Mandant hat den Plan `standard`, und alle Grenzen sind die Instanzwerte — wie heute.

---

## 8. Mandanten-Export und -Import

### 8.1 Zweck

1. **Sicherung und Umzug** eines Mandanten durch seine Verwaltung (Installation wechseln, Shared → Dedicated).
2. **Einzel-Wiederherstellung** eines Mandanten durch den Plattform-Admin, ohne die gemeinsame Datenbank zurückzuspielen (das Chart-Backup sichert nur die ganze Datenbank, NFR-002 §8.0).
3. **Exportfenster in der Gnadenfrist**: Die Verwaltung kann den Mandanten während `pending_deletion` noch exportieren.

Der Mandanten-Export ersetzt **nicht** den persönlichen Art.-15/Art.-20-Export eines Kontos (REQ-025); er ist eine Funktion der Mandantenverwaltung.

### 8.2 Wer, wann

| Aktion | Wer | Zustände | Route | Step-up |
|---|---|---|---|---|
| Export anfordern | Verwaltung ∧ Leitung, menschliches Konto, kein API-Schlüssel | `active`, `pending_deletion` | `POST /tenants/{slug}/exports` (nicht am Slug-Resolver, Berechtigung aus der gespeicherten Mitgliedschaft wie beim Löschabbruch) | ja (`tenant_export`, an den Mandantenschlüssel gebunden) |
| Export anfordern | Plattform-Admin | alle außer `deleted` | `POST /admin/platform/tenants/{key}/exports` | ja (`tenant_export`) |
| Exporte listen / herunterladen | wer ihn angefordert hat | solange nicht abgelaufen | `GET /tenants/{slug}/exports`, `GET /tenants/{slug}/exports/{export_key}/download` bzw. die Admin-Entsprechungen | nein |
| Import hochladen (Vorprüfung anfordern, v1.13) | nur Plattform-Admin | erzeugt **keinen** Mandanten | `POST /admin/platform/tenant-imports` | ja (`tenant_import`, an das Archiv gebunden; zugleich die Bestätigung des Hochladenden, §12.1) |
| Import bestätigen (v1.13) | jeder Plattform-Admin, nur für sich selbst | Import `pending`, `validating`, `awaiting_start` | `POST /admin/platform/tenant-imports/{import_key}/confirm` | ja (`tenant_import`, Ziel aus dem Import-Datensatz) |
| Import starten (v1.13) | Plattform-Admin mit eigener, höchstens eine Stunde alter Bestätigung dieses Archivs | Import `awaiting_start`; erzeugt immer einen **neuen** Mandanten | `POST /admin/platform/tenant-imports/{import_key}/start` | nein — die Bestätigung gilt (§12.1) |
| Import-Stand lesen | jeder Plattform-Admin; Herkunft und Mitgliedernamen nur mit eigener gültiger Bestätigung | — | `GET /admin/platform/tenant-imports/{import_key}` | nein |

Export und Import gibt es nicht als MCP-Werkzeug und nicht für Dienstkonten. Ein Mandant hat höchstens **einen** laufenden Export (`409 EXPORT_ALREADY_RUNNING`) und höchstens drei angeforderte Exporte je 24 Stunden (`429`). Ein Export ist eine teure Operation; er läuft als Celery-Aufgabe (`202 Accepted` mit `export_key`), in Stapeln mit Lebenszeichen wie das Löschinventar. Upload, Bestätigung und Start eines Imports tragen das Ratenlimit `RATE_LIMIT_TENANT_IMPORT` je Konto (v1.13).

### 8.3 Inhalt des Archivs

Grundlage ist das **Mandanten-Löschinventar** (`TenantErasureEngine`, REQ-024 AK-16): Was die Löschung eines Mandanten erfasst, erfasst auch der Export — abzüglich der unten ausdrücklich ausgeschlossenen Collections; ein Guard hält beide Listen deckungsgleich (AK-29). Damit fehlt nichts, was dem Mandanten gehört, und nichts kommt hinzu, was ihm nicht gehört.

| Teil | Inhalt |
|---|---|
| `manifest.json` | Formatversion (`kamerplanter-tenant-export/1`), Migrationsstand der Quelle, Erstellzeit (UTC), Quell-Instanz-ID (zufällig, keine URL), Anzahl und SHA-256 je Datei |
| `collections/<name>.jsonl` | jedes Dokument jeder Inventar-Collection mit `tenant_key` des Mandanten, wie gespeichert (inkl. pseudonymisierter aufbewahrungspflichtiger Zeilen, R-16…R-18) |
| `edges/<name>.jsonl` | jede Kante, deren beide Enden im Export liegen oder deren eines Ende ein **globaler** Katalogeintrag ist (Art, Sorte, Familie, Schädling …) |
| `members.jsonl` | je Mitgliedschaft: `user_key`, Anzeigename, Rolle, Zusatzberechtigungen, `joined_at` — **keine** E-Mail-Adresse, kein Konto-Dokument |
| `objects/` | jedes Speicherobjekt unter `t/{tenant_key}/` samt Renditionen |
| `timeseries/readings.csv` | **optional** (v1.6): Sensor-Messwerte des Mandanten aus TimescaleDB (Rohdaten und Aggregate, soweit nach NFR-011 noch vorhanden), Spalten `series`, `time`, `sensor_key`, `sensor_type`, `value`, `unit`, `source`, `quality_score`, `raw_value`, `metadata`, `avg_value`, `min_value`, `max_value`, `sample_count`; nur mit TimescaleDB und nur mit mindestens einer Zeile. Seit v1.16 liest der Archivleser ihn in einem Durchgang, ohne ihn zu behalten: Prüfsumme gegen das Manifest (`IMPORT_CHECKSUM_MISMATCH`), Kompressionsrate, Kopfzeile und jede Zeile (Zeitstempel mit Zeitzone, Zahlen, `metadata` als JSON-Objekt, Feldlängen, Qualitätswert 0 … 1; sonst `IMPORT_FORMAT_UNSUPPORTED` mit `<Teil>: row <n>: <Grund>`); das führende `'` einer Textzelle vor einem Formelzeichen entfernt er. Für ihn gilt nur die Größengrenze des Archivs, nicht die Zeilengrenzen der Datensätze. Eine `metadata`-Zelle darf höchstens 131072 Zeichen lang und höchstens 32 Ebenen tief sein — dieselbe Grenze, die seit v1.16 die Erfassung von Messwerten setzt (REQ-005 v2.12), sodass ein gespeicherter Messwert die Rückleseprüfung eines Exports nicht scheitern lässt; ebenso liest ein leerer `sensor_type` und ein `NaN`-Wert zurück. Eingespielt werden die Rohwerte und, seit v1.17, die Stunden- und Tageswerte innerhalb der Aufbewahrungsfristen der Zielinstallation (§8.4 Schritt 7); für Stunden- und Tageswerte verlangt der Leser seit v1.17 eine Stichprobenzahl von 1 bis 2⁶³−1, einen `sensor_type` von höchstens 50 Zeichen (die Spalte der Aggregate) und einen Bucket auf einer ganzen UTC-Stunde bzw. einem UTC-Tagesbeginn (so bündeln die Aggregate; ein Export erzeugt keinen anderen). Ein anderer `timeseries/`-Teil muss im Manifest stehen und wird nicht entpackt |

**Ausgeschlossen**, auch wenn sie mandantenbezogen sind: Konten und Anmeldedaten, Sitzungen, API-Schlüssel und deren Hashes, Einladungstoken, Step-up-Daten, verschlüsselte Integrationsgeheimnisse (Home-Assistant-Token, InvenTree-Zugang, Anbieter-Schlüssel), das Sicherheits-Audit, Benachrichtigungs-Zustellprotokolle, Export-Anträge und Übergabe-Angebote, Erkennungsvektoren in pgvector (werden beim Import aus den Fotos neu berechnet oder fehlen). Ausgeschlossenes steht mit Begründung im Manifest (`excluded[]`).

**Signatur (v1.4, v1.6):** `manifest.json` trägt `signature` = HMAC-SHA256 über das kanonische Manifest mit einem Installationsschlüssel, abgeleitet aus `TENANT_EXPORT_SIGNING_SECRET` oder — ist das leer — aus `JWT_SECRET_KEY` (v1.6; ein Schlüssel signiert und prüft, mit eigenem Geheimnis ist ein unter dem JWT-Schlüssel signiertes Archiv nicht verifiziert). Die SHA-256 je Teil weisen nur Beschädigung nach; erst die Signatur zeigt, dass das Archiv unverändert aus dieser Installation stammt. Ein fremdes oder unsigniertes Archiv wird nicht abgelehnt, sondern als `verified: false` importiert. Felder mit Geheimnissen werden vor dem Export entfernt (`TenantExportEngine.REDACTED_FIELDS`, z. B. `weather_source_configs.sources.config.api_key_ref`); ein Guard verlangt für jedes geheimnis-förmige Feld eines exportierten Modells (`*_ref`, `*token*`, `*secret*`, `*encrypted*`, `*password*`, `*api_key*`) eine Entscheidung.

Das Archiv ist **ein** ZIP, wird über die Speicherpipeline des Art.-15-Exports unter der Kategorie `tenant_export` abgelegt, ist nur für die anfordernde Person über die Download-Route erreichbar (kurzlebiger, an Person und Export gebundener Link wie beim persönlichen Export) und läuft nach 72 Stunden ab (NFR-011 R-05, gleiche Frist und gleicher Beat `retention.expire_data_exports`). Größer als die **Exportgrenze** darf es nicht werden (v1.9): das kleinere aus `wirksam(storage_mb)` plus 10 % und der Importgrenze dieser Installation (`TENANT_IMPORT_MAX_UPLOAD_MB`, höchstens `UPLOAD_SPOOL_BUDGET_MB` − 1 MiB); ein unbegrenztes Kontingent lässt die Importgrenze stehen. Messwerte zählen mit, geprüft wird nach jeder Seite, jedem Teil und jedem Objekt; sonst bricht der Export mit Status `failed` und Grund `too_large` ab. Meldet das Dateisystem beim Schreiben „kein Platz“ (`ENOSPC`), endet er ebenfalls mit `too_large` statt mit `internal_error`. Der Worker kennt dieselbe Importgrenze wie das Backend: Das Chart setzt `TENANT_IMPORT_MAX_UPLOAD_MB` und `UPLOAD_SPOOL_BUDGET_MB` an beiden.

**Importierbarkeit (v1.9, v1.14, AK-51):** Bevor ein Export `completed` wird, liest der Worker das fertige Archiv mit dem Archivleser, der Datensatzprüfung und der Objektprüfung des Imports dieser Installation, mit denselben Grenzen (Einträge, `manifest.json` und `tenant.json` je höchstens 1 MiB, Schachtelungstiefe, entpackte Größe, Bytes der Datensätze, Zeilen je Teil und gesamt, Kompressionsrate, Zeilenlänge, JSON-Werte, Objektgrenze je Eintrag, nie importierte Dateitypen; von `timeseries/` seit v1.16 Prüfsumme und Zeilen des Messwert-Teils wie beim Import). Die Datensatzprüfung (v1.14, #3204) ist die des Imports, nicht eine Kopie: Struktur, Zugehörigkeit und Verweise jedes Datensatzes und jeder Kante (§8.4 Schritt 1 und 2), die benötigten Katalogeinträge dieser Installation und die Dokumentprüfung jedes Datensatzes und von `tenant.json` gegen das Datenmodell (§12.4) — jeder Datensatz so, wie der Import ihn schriebe, mit derselben Zuordnung Datenart → Modell, denselben Ausnahmen, demselben Eintragsformat `<Datenart>/<Schlüssel>: <Feldpfad>` ohne Werte und derselben Obergrenze. Ein gespeicherter Datensatz, den das Datenmodell nicht mehr annimmt (etwa ein Wert einer entfallenen Aufzählung), beendet damit den Export, statt erst den Import. Nicht geprüft wird das Dekodieren der Bilder (§8.4); geprüft wird gegen diese Installation, eine andere Zielinstallation kann anders entscheiden. Lehnt eine davon ab, endet der Export `failed` mit dem Grund `not_importable`; der Datensatz nennt die verletzte Grenze (`failure_detail`) und höchstens 200 betroffene Einträge (`failure_entries`, Bezeichner wie Teil- und Objektpfade, Katalogeinträge oder `<Datenart>/<Schlüssel>: <Feldpfad>`, nie Inhalte). `too_large` bleibt der Grund der Bytegrenze. Die Zahl der Dateien ist damit neben der Größe eine zweite wirksame Grenze: `manifest.json` führt je Datei einen Eintrag und darf 1 MiB nicht überschreiten — geschätzt einige Tausend Dateien, nicht gemessen; ein Garten mit sehr vielen kleinen Dateien wird mit `not_importable` abgelehnt, statt ein Archiv zu liefern, das kein Import annähme.

**Upload-Grenze des Imports (v1.6):** Nur die Import-Route nimmt einen Body bis `TENANT_IMPORT_MAX_UPLOAD_MB` + 1 MiB an (`RequestBodyLimitMiddleware`, genaue Methode und Pfad, vor dem Parsen); jede andere Route behält `STORAGE_MAX_FILE_SIZE_MB` + 1 MiB. Seit v1.10 (Betreiberentscheidung 2026-12-05) gilt die Import-Grenze nur für eine Anfrage, deren Zugriffstoken diese Installation signiert hat und Plattform-Admin-Rechte angibt (Vorfilter vor dem Parsen, kein Tor — `require_platform_admin` entscheidet weiter); jede andere Anfrage an diesen Pfad behält die globale Grenze, damit eine unangemeldete Anfrage das gemeinsame Budget nicht belegen kann. Der Ablauf des Tokens wird dabei bewusst nicht geprüft (höchstens so alt wie ein Refresh-Token): Ein Admin, dessen 15-Minuten-Token während der Hash-Berechnung abläuft, bekommt so das `401` der Route und die Erneuerung der Oberfläche statt eines `413`, das eine Größe nennt, die das Archiv nicht hat. Die Grenze liegt höchstens bei `UPLOAD_SPOOL_BUDGET_MB`, weil FastAPI den Upload vor der Route nach `/tmp` schreibt; das Budget bleibt die Schranke dessen, was `/tmp` hält. Edge (Chart): `location =` im Frontend-nginx und ein abgeleitetes Ingress mit eigener `proxy-body-size` für genau diesen Pfad. **Mitgelieferte Helm-Werte (v1.9):** `UPLOAD_SPOOL_BUDGET_MB` = `importMaxUploadMb` + 1 + das Budget der übrigen Uploads (`max(52, maxFileSizeMb + 1)`, zusammen 565 MiB), `/tmp` des Backends (`backend-tmp`, 1 GiB) und des Workers (`celery-worker-tmp`, 1,5 GiB — zwei gleichzeitige Läufe an der Grenze samt einem Objekt Überhang) liegen auf Disk (`emptyDir` ohne `medium: Memory`); das Speicherlimit des Backends bleibt 2 GiB, das des Workers ist 3 GiB (v1.10: zwei gleichzeitige Importe an der Grenze halten je die Dateien des Archivs und die eingelesenen Datensätze, 2 × (Importgrenze + 700 MiB) + 512 MiB). Ein Archiv bis 512 MiB wird damit angenommen. Ohne Chart (Docker Compose) gilt der Default `UPLOAD_SPOOL_BUDGET_MB=52`, die Grenze liegt dort bei rund 51 MiB.

### 8.4 Import mit Schlüssel-Neuvergabe

`_key` wird je Collection von ArangoDB vergeben und ist über alle Mandanten hinweg eindeutig. Ein Archiv kann deshalb nicht in eine lebende, geteilte Datenbank zurückgespielt werden, ohne fremde Dokumente zu überschreiben. Der Import vergibt **jeden** Schlüssel neu.

**Drei Schritte: Vorprüfung, Bestätigung, Start (v1.13, F-17, AK-56 … AK-61).** Ein Import gründet erst, wenn ein Plattform-Admin ihn nach der Vorprüfung startet. Zustände des Import-Datensatzes: `pending` → `validating` → `awaiting_start` → `queued` → `running` → `completed`; `failed` (Vorprüfung abgelehnt, Upload fehlt, sechs Stunden ohne Fortschritt); `expired` (24 Stunden nach dem Upload nicht gestartet, v1.15); `cleanup_pending` (ein halber Mandant wird gelöscht, Schritt 5). Ein Lauf in `running` nennt seinen Schritt in `phase`: `validating` ab der Übernahme durch den Worker (erneute Prüfung von Upload, Archiv, Konten und Rolle, Kontingente), `writing` ab dem Moment, in dem er den Zielmandanten benennt (v1.15), `readings`, solange er Rohwerte, Stunden- und Tageswerte schreibt und Stunden- und Tageswerte neu berechnen lässt (v1.16, v1.17, Schritt 7).

- **Upload (synchron, AK-52):** Die Upload-Antwort prüft nur, was ohne Öffnen des Archivs feststeht: eine angemeldete Person ohne API-Schlüssel, die Plattform-Admin-Rolle, die Größe, den Step-up (an den Hash des Uploads gebunden), einen vorhandenen Objektspeicher und das Ratenlimit (nicht abschließend). Zuordnung und Plan gehören seit v1.13 zum Start: Ein nicht leeres `member_mapping` oder `plan_key` am Upload lehnt die Route mit `422 VALIDATION_ERROR` und einem Verweis auf die Start-Route ab (v1.9 bis v1.12 prüfte der Upload beide selbst). Lehnt der Upload ab, speichert er weder Upload noch Import-Datensatz. Jedes andere Archiv nimmt er mit `202` an (`status: pending`, `verified: null`), auch ein fehlerhaftes; das Backend öffnet das Archiv nicht. Nimmt der Objektspeicher den Upload selbst nicht an, endet der eben angelegte Datensatz `failed`/`IMPORT_STORAGE` (auditiert `failed:IMPORT_STORAGE` mit dem SHA-256 des Archivs, nicht bestätigbar und nicht startbar), und die Route antwortet `503 IMPORT_STORAGE`; weiter geht es nur mit einem neuen Upload. Der Step-up des Uploads ist die Bestätigung des Hochladenden (§12.1).
- **Vorprüfung (Worker):** Der Worker liest den gespeicherten Upload mit jeder Prüfung, die keinen Plan braucht (Schritt 1). Zusätzlich muss jeder Mitgliedsschlüssel in `members.jsonl` druckbar und höchstens 256 Zeichen lang sein, denn der Start ordnet genau die Schlüssel zu, die die Vorschau zeigt; sonst `IMPORT_FORMAT_UNSUPPORTED`. Ein Befund beendet den Import `failed`, ohne dass ein Mandant entsteht; `failure_reason` trägt den Code, `failure_entries` höchstens 200 betroffene Einträge (Bezeichner aus dem Archiv wie Katalog-, Mitglieds- und Datensatzschlüssel oder Objektpfade mit angegebenem Dateityp, nie der Inhalt eines Datensatzes oder einer Datei), und das hochgeladene Archiv ist gelöscht. Besteht das Archiv, wartet der Datensatz `awaiting_start` mit Herkunft (`source_name`, `source_slug` aus `tenant.json`), `verified` und Mitgliedervorschau (`member_preview`: Archiv-Schlüssel, Anzeigename, Rolle und Zusatzberechtigungen aus `members.jsonl`, druckbar und auf 256 Zeichen gekürzt, nie in Log oder Audit); der Upload bleibt gespeichert. `source_format` ist das Format, das der Leser liest; `verified` steht erst nach der Vorprüfung fest (`null` bis dahin).
- **Bestätigung:** Herkunft und Mitgliedernamen liefert `GET …/{import_key}` nur einem Plattform-Admin mit eigener, höchstens eine Stunde alter Bestätigung dieses Archivs (`members_visible`, `confirmed_until`); jeder andere Plattform-Admin sieht Zustand, Signaturstatus, `step_up_target` und die Zahl der Mitglieder (`member_count`), keine Namen und keine Herkunft (ein persönlicher Garten trägt den Namen seiner Eigentümerin). Bestätigen kann jeder Plattform-Admin für sich über `POST …/{import_key}/confirm`, ohne Datei und ohne Zuordnung (§12.1).
- **Start (synchron):** `POST …/{import_key}/start` mit `member_mapping` und `plan_key` als JSON (unbekannte Felder → `422`). Geprüft wird in dieser Reihenfolge: Der Datensatz wartet `awaiting_start` und hat seinen Upload (sonst `409 IMPORT_NOT_STARTABLE`); der Startende hat eine eigene gültige Bestätigung (sonst `401 IMPORT_CONFIRMATION_REQUIRED`); jede Zeile der Zuordnung nennt ein Mitglied der Vorschau (ein Eintrag, den die Kontolöschung anonymisiert hat, `_anonymized`, ist keines) und ein bestehendes, aktives, menschliches Konto, jedes Konto einmal, Rolle und Zusatzberechtigungen gültig (sonst `422 IMPORT_MEMBER_NOT_FOUND` mit den Archiv-Schlüsseln der betroffenen Zeilen in `details`); der Plan existiert (sonst `422 VALIDATION_ERROR`; ohne Angabe der Default-Plan) und lässt die Mitglieder zu (Schritt 6, sonst `422 MEMBER_LIMIT_REACHED`). Eine Ablehnung gründet nichts, ändert den Datensatz nicht (er bleibt startbar) und wird `refused:<Code>` mit dem SHA-256 des Archivs auditiert. Angenommen, wechselt der Datensatz atomar von `awaiting_start` nach `queued` (von zwei gleichzeitigen Starts gewinnt einer, der andere erhält `409`), hält Zuordnung, Plan, `started_by_user_key` und `started_at`, leert den Fehler des vorigen Laufs und antwortet `202`. Nimmt die Warteschlange den Lauf nicht an, kehrt der Datensatz nach `awaiting_start` zurück (`failure_reason` `IMPORT_DISPATCH_FAILED`, Upload bleibt; Zuordnung, Plan, `started_by_user_key` und `started_at` werden geleert), die Route antwortet `503 IMPORT_DISPATCH_FAILED` und auditiert `refused:IMPORT_DISPATCH_FAILED`. Hat ein Worker den Lauf trotz gemeldeten Fehlers schon übernommen, gilt der Start: Der Datensatz bleibt beim Worker, die Route antwortet mit ihm und auditiert `started`.
- **Lauf (Worker):** Der Worker liest den gespeicherten Upload erneut und vergleicht seinen SHA-256 mit dem des Uploads; weichen sie ab, sind die gespeicherten Bytes nicht das bestätigte Archiv: Der Import endet `failed`/`IMPORT_CHECKSUM_MISMATCH`, das gespeicherte Objekt wird gelöscht, weitergeht es nur mit einem neuen Upload. Er prüft das Archiv noch einmal (Schritt 1), jeder zugeordnete Schlüssel muss ein Mitglied in `members.jsonl` sein, jedes zugeordnete Konto weiterhin aktiv und menschlich (`IMPORT_MEMBER_NOT_FOUND` mit den Archiv-Schlüsseln) und der Startende weiterhin ein aktiver Plattform-Admin (`FORBIDDEN`) — beides kann sich seit dem Start geändert haben. Dann folgen Kontingente (Schritt 6), Gründung und Schreiben (Schritte 2 bis 5). Scheitert der Lauf, entsteht kein Mandant: Der Datensatz kehrt nach `awaiting_start` zurück, `failure_reason` und `failure_entries` nennen den Fehler des Laufs, Upload, Vorschau und Bestätigungen bleiben, die Zuordnung wird geleert (der nächste Start bringt seine eigene); auditiert `failed:<Code>` mit dem Startenden. Hinterlässt der Rückbau Datensätze, steht der Datensatz `cleanup_pending`, bis der stündliche Lauf den halben Mandanten gelöscht hat, und wartet danach wieder auf den Start (Schritt 5). Fehlt der gespeicherte Upload, endet der Import `failed`/`IMPORT_STORAGE`. Endet der Import `completed`, `failed` oder `expired`, werden Upload, Zuordnung, Phase, Mitgliedervorschau und Bestätigungen geleert; die Herkunft bleibt für die Importliste, bis R-40 den Datensatz löscht (v1.15; bis v1.14 wurde auch sie geleert). Eine Vorprüfung, die am Archiv scheitert, legt keine Mitgliedervorschau an.

**Audit früher Ablehnungen (v1.9, AK-53):** Lehnt der Upload wegen fehlender Plattform-Admin-Rolle, wegen der Größe (Prüfung des Dienstes) oder wegen fehlender, falscher oder gesperrter Bestätigung ab, schreibt er `tenant_import_requested` mit `refused:<Code>` und dem Konto als Handelndem; bei der Bestätigung mit dem SHA-256 des Uploads. Seit v1.13 gilt dasselbe für Bestätigung und Start (fehlende Rolle an der Route oder im Dienst, Bestätigung, Startbarkeit, Zuordnung, Plan, Mitgliederlimit, Übergabe an die Warteschlange), jeweils mit dem SHA-256 des Archivs. Ein Import schreibt außerdem `accepted` (Upload), `confirmed`, `started`, `failed:<Code>` und `cleanup_pending:<Code>`, stets mit dem handelnden Konto und dem Hash, nie mit einem Namen aus dem Archiv. Ausgenommen sind Anfragen, die kein Konto erkennen lassen: unangemeldete und solche, die schon die Body-Grenze von Proxy oder `RequestBodyLimitMiddleware` mit `413` abweist.

Die Schritte:

1. **Prüfen** (v1.13: in der Vorprüfung und im Lauf vor der Gründung noch einmal): Formatversion bekannt, Prüfsummen stimmen, Migrationsstand der Quelle ≤ Zielstand (ältere Archive werden durch die Migrationen gehoben, die sich auf Archive anwenden lassen; sonst `422 IMPORT_FORMAT_UNSUPPORTED`). **Dokumentprüfung (v1.11, AK-55):** Jeder Datensatz muss von **jedem** Datenmodell angenommen werden, das seiner Collection zugeordnet ist (Wertebereich auch verschachtelter Felder, Pflichtfelder, Typen); die Zuordnung Collection → Modelle hält der Dienst zur Laufzeit, ein Guard bindet sie an die aus den Repositories abgeleitete. Geprüft wird der Datensatz **so, wie der Import ihn schreibt** — nach der Schlüsselzuordnung (neue Schlüssel, umgeschriebene Verweise gegen die Katalogeinträge des Ziels, geleerte Verweise auf im Archiv fehlende Datensätze, entfernte geschwärzte Felder, Mandant, Dateifakten eines Anhangs) —, wie ein Repository ihn liest; der Befund nennt den Schlüssel aus dem Archiv. Geschrieben wird dieser umgeschriebene Datensatz, nie die Ausgabe des Modells. Ein Feldpfad nennt nur Feldnamen des Modells: Schlüssel eines Wörterbuchfelds erscheinen als `[key]`, ein unbekanntes Feld eines strikten Modells als Pfad des umgebenden Objekts; ein Validator, der anders als mit einem Validierungsfehler scheitert, lehnt den ganzen Datensatz ab (`(document)`). Ausgenommen sind **Kanten** (es gibt keine Kantenmodelle; für sie gelten weiter nur die Regeln für importierbare Kanten und ihre Enden, Schritt 2) sowie Modelle, die nur einen Teil des Datensatzes beschreiben — einzeln mit Begründung. Eine Collection ohne Datenmodell wird nicht exportiert (`diagnosis_requests`, kein Code schreibt oder liest sie); ein Archiv, das sie trägt, wird abgelehnt. Unbekannte Felder weist die Prüfung nicht ab, soweit das Modell sie ignoriert. Ebenso müssen die Angaben zum Mandanten in `tenant.json` vorhanden und vom richtigen Typ sein (Name, Kurzname, Einstellungen; die Beschreibung darf fehlen); ein Ersatzwert wird nicht eingesetzt. Ein Befund beendet den Lauf `failed`/`IMPORT_DOCUMENT_INVALID`, `failure_entries` nennt `<Collection>/<Schlüssel>: <Feldpfad>` bzw. `tenant.json: <Feld>` — nie den abgelehnten Wert, auch nicht in Log und Audit. Die Prüfung läuft im Hintergrundprozess und setzt dabei das Lebenszeichen des Laufs (Schritt 5). Jede Referenz auf einen globalen Katalogeintrag muss im Ziel existieren. **Ausnahme (#2528):** als Herkunft deklarierte mandanteninterne Verweise in Hybrid-Kataloge (`locations.template_key`, `locations.soil_profile.substrate_key`) — steht der Eintrag weder im Archiv noch im Zielkatalog, wird der Verweis geleert und im Bericht gezählt (`nulled_references`), der Import wird dafür nicht abgelehnt; steht er im Zielkatalog (etwa eine Systemvorlage), bleibt er erhalten; fehlende werden gesammelt gemeldet (der Lauf endet `failed`/`IMPORT_MISSING_CATALOG_ENTRIES`, die Liste steht in `failure_entries` und `missing_catalog_entries`; bis v1.8 synchron `422` mit Liste im Body), nichts wird geschrieben.
2. **Neuer Mandant**: Der Import legt immer einen neuen Mandanten an (neuer Schlüssel, Kurzname aus dem Archiv oder mit Suffix, wenn vergeben), Plan = Default-Plan oder der im Antrag genannte. Er führt nie in einen bestehenden Mandanten zusammen. Der Mandant entsteht im Zustand `importing` (löst für niemanden auf) mit inaktiven Mitgliedschaften und wird erst nach dem letzten geschriebenen Datensatz `active` (v1.4). Jede Zeile muss dem archivierten Mandanten gehören — über ihren eigenen `tenant_key` (= Quellschlüssel) oder, bei Collections mit Eltern im Löschinventar, über eine Elternzeile des Archivs; sonst `422 IMPORT_FORMAT_UNSUPPORTED`. Geschrieben wird jede Zeile mit dem `tenant_key` des neuen Mandanten. Kanten nur aus `IMPORTABLE_EDGES` und nur mit mindestens einem Ende im Archiv oder am Mandanten; Speicher-Schlüssel nur unter `t/<Quelle>/` ohne `..`-Segment.
3. **Schlüssel-Tabelle**: Jedes Dokument erhält einen neuen `_key`; eine Abbildungstabelle `alt → neu` je Collection entsteht im Speicher des Laufs. Jedes Referenzfeld (`*_key`, `_from`, `_to`, Listen davon, Speicher-Schlüssel `t/{tenant}/…`) wird über die Tabelle umgeschrieben. Welche Felder Referenzen sind, ist je Collection **deklariert** (Erweiterung der Inventar-Deklaration um `references`); ein Guard schlägt fehl, wenn eine Inventar-Collection ein Feld auf `_key` endend führt, das weder als mandanteninterne Referenz, als globale Referenz noch als Kontoreferenz deklariert ist (AK-31). Eine mandanteninterne Referenz in einen Hybrid-Katalog kann zusätzlich als **Herkunft** (`provenance`) deklariert sein: Sie wird aufgelöst wie jede andere, ihr Fehlen führt aber zum Leeren statt zur Ablehnung (Schritt 1, #2528).
4. **Konten**: Mitgliedschaften werden nur für Konten angelegt, die der startende Admin in der Start-Anfrage ausdrücklich abbildet (`member_mapping: {alter user_key: {email, role, admin_scopes}}`; der alte Schlüssel muss ein Mitglied der Vorschau sein, die Zieladresse ein bestehendes, aktives Konto). Rolle und Zusatzberechtigungen sind die vom Admin bestätigten, nie die aus `members.jsonl` (v1.4); die Werte der Vorschau sind in der Oberfläche nur vorausgewählt (v1.13). Nicht abgebildete Mitglieder entfallen; ihre Kontoreferenzen in Fachdaten (`created_by` u. ä.) werden auf das Pseudonym `_anonymized` gesetzt. Eigentümer und Billing-Kontakt des neuen Mandanten ist ein abgebildetes Konto mit Leitung und Verwaltung, sonst der **startende** Admin bis zur Übergabe (§9). **Handelnder Admin (v1.13):** Wer startet, ist Akteur im Audit des Laufs (`tenant_imported`, `failed:<Code>`, jede angelegte Mitgliedschaft) und Ersatz-Eigentümer; wer hochgeladen hat, bleibt als `requested_by_user_key` am Datensatz. Startet nach einem gescheiterten Lauf ein anderer Admin, ist er der handelnde Admin dieses Laufs (`started_by_user_key` nennt den letzten Startenden).
5. **Transaktion und Abbruch**: Dokumente werden in Stapeln geschrieben; scheitert der Import, entfernt er alles Geschriebene und den Mandanten und meldet `failed` (seit v1.13 kehrt ein gestarteter Lauf stattdessen nach `awaiting_start` zurück, siehe oben). Ein Lauf, dessen Lebenszeichen sechs Stunden ausbleibt, wird vom stündlichen `retention.expire_data_exports` beendet: Der `importing`-Mandant wird über das Löschinventar ohne Gnadenfrist entfernt (`origin: abandoned_import`), der Upload gelöscht, der Antrag `failed`/`IMPORT_ABANDONED`. Ein halber Mandant bleibt nicht stehen. Dieselbe Sechs-Stunden-Frist gilt für einen Datensatz in `pending`, `validating` und `queued`: Aktivität ist ein Zustandswechsel oder ein Lebenszeichen eines Laufs, eine Bestätigung zählt nicht; er endet `failed`/`IMPORT_ABANDONED`, sein Upload wird gelöscht. **Ablauf vorgeprüfter Archive (v1.15, F-33, ersetzt den Zwischenablauf aus v1.13):** Ein Datensatz in `awaiting_start` ist 24 Stunden ab dem Upload (`requested_at`) startbar — unabhängig von Aktivität, Bestätigungen und gescheiterten Läufen. Danach lehnen Start und Bestätigung `409 IMPORT_NOT_STARTABLE` ab, auch bevor der stündliche Lauf ihn erfasst hat. Der stündliche Lauf setzt ihn per Compare-and-set von `awaiting_start` auf `expired` (Ende in `completed_at`/`updated_at`; der Fehler eines letzten Laufs bleibt in `failure_reason`), leert Mitgliedervorschau, Bestätigungen und Zuordnung und löscht dann den Upload; `upload_storage_key` bleibt stehen, bis das Objekt gelöscht ist, sodass der nächste Lauf eine gescheiterte Löschung wiederholt. Der stündliche Lauf übernimmt einen Datensatz nur per Compare-and-set (unverändert im gelesenen Zustand und seitdem ohne Aktivität); ein Lauf, der seinen Datensatz so verloren hat, schreibt nichts mehr und gründet nicht. Ein `cleanup_pending`-Datensatz eines gestarteten Laufs, dessen Upload noch gespeichert ist, wartet nach dem Löschen des halben Mandanten wieder auf den Start.
6. **Kontingente**: Der Import prüft die Kontingente des Zielplans (Mitglieder, Speicher, Fotos je Pflanze) **vor** dem Schreiben und lehnt mit dem Code der Dimension ab. Mitglieder = abgebildete Konten plus Eigentümer; Speicher = Bytes der Anhänge, je Speicher-Schlüssel einmal, aus der Länge der Objekte im Archiv; Fotos = längste Galerie einer Pflanze. Die Mitglieder hängen nur an Zuordnung und Plan und werden seit v1.13 schon beim Start synchron geprüft (`422 MEMBER_LIMIT_REACHED`, Datensatz bleibt startbar). Speicher und Fotos brauchen das Archiv und werden im Lauf vor der Gründung geprüft, die Mitglieder dort noch einmal (ein seit dem Start gesenkter Plan); ein Befund führt den Datensatz mit dem Code der Dimension nach `awaiting_start` zurück, ohne Mandanten (v1.13; v1.9 bis v1.12 `failed` mit gelöschtem Upload; v1.5 bis v1.8 zusätzlich synchron am Antrag, AK-46).

7. **Messwerte (v1.16, F-16, AK-66):** Nach den Datensätzen und vor der Aktivierung spielt der Lauf die **Rohwerte** (`series = raw`) aus `timeseries/readings.csv` ein, gestreamt aus dem gespeicherten Upload in Seiten (höchstens 5000 Zeilen und höchstens rund 1 MiB Zellinhalt je Seite), nie ganz im Speicher. Vor jedem Schreiben einer Seite prüft der Lauf, dass er seinen Datensatz noch hält; hat der Aufräumlauf ihn übernommen, schreibt er nichts mehr. `sensor_key` wird über die Schlüssel-Tabelle auf den neuen Sensor abgebildet, `tenant_key` ist der neue Mandant.
   - **Welche Rohwerte (v1.17, F-34-Review):** alle ab der ersten vollen Stunde innerhalb der Rohwert-Aufbewahrung der Zielinstallation (aufgerundet `jetzt − Aufbewahrung`). Die Aufbewahrung liest der Lauf aus der wirksamen Retention-Policy von `sensor_readings` (heute 90 Tage), nicht aus einer Konstante. Ist sie kürzer als zwei Tage, liegt kein ganzer Tag in ihr: Der Import gelingt, schreibt aber keinen Rohwert. Bis v1.16 schrieb der Lauf Rohwerte erst ab dem Stichtag (unten); seit v1.17 auch davor, weil jedes spätere Neuberechnen von `sensor_hourly` ab dieser Stunde die Stundenwerte aus den Rohwerten bildet, die es dort findet — fehlen die des eingespielten Gartens, löscht es seine Stundenwerte (gemessen, TimescaleDB 2.32.2).
   - **Stichtag:** der früheste Tagesbeginn in UTC, der nach dem Tag des ersten Rohwerts des Archivs liegt und mindestens einen Tag jünger ist als die Rohwert-Aufbewahrung, höchstens aber der heutige Tagesbeginn (v1.17; vorher konnte er bei einem Garten, der heute begann, morgen liegen) und nicht vor dem ersten Tag der Stundenwert-Aufbewahrung. Ab dem Stichtag bildet der Lauf die Stundenwerte aus den eingespielten Rohwerten; davor kommen sie aus dem Archiv — auch die des ersten, angebrochenen Tages, die die Quelle aus dem ganzen Tag gebildet hat.
   - **Nicht eingespielt und je Grund gezählt** (der erste zutreffende Grund zählt, in dieser Reihenfolge): alle Rohwerte, wenn die Rohwert-Aufbewahrung kürzer als zwei Tage ist (`skipped:readings:raw:retention_too_short`); Rohwerte eines Sensors, der nicht im Archiv steht (`skipped:readings:raw:unknown_sensor`); Rohwerte, deren `value` oder `raw_value` keine endliche Zahl ist (`NaN`, `±inf`, `skipped:readings:raw:not_finite` — die Erfassung nimmt sie an, deshalb lehnt der Archivleser sie nicht ab; geschrieben machten sie jeden Stunden- und Tageswert ihres Buckets zu `NaN`); Rohwerte, die mehr als fünf Minuten nach dem Zeitpunkt des Laufs liegen (`skipped:readings:raw:in_future`); Rohwerte vor der ersten vollen Stunde der Rohwert-Aufbewahrung (`skipped:readings:raw:before_cutoff`; bis v1.16: vor dem Stichtag). Die drei Gründe `retention_too_short`, `not_finite` und `in_future` stehen nur im Bericht, wenn sie eine Zeile gezählt haben.
   - **Stunden- und Tageswerte (v1.17, F-34, AK-67):** Im selben Durchgang schreibt der Lauf die archivierten Stunden- und Tageswerte (`series = hourly`/`daily`) **direkt als materialisierte Werte** in die Tabellen, in denen TimescaleDB die beiden Aggregate hält (dieselben, aus denen die Löschung eines Mandanten sie entfernt), unter dem neuen Mandanten und Sensor. Maßgeblich sind die wirksamen Retention-Policies von `sensor_readings`, `sensor_hourly` und `sensor_daily` (heute 90 Tage, 2 Jahre, 5 Jahre; ohne Policy die Frist der Migration):
     - Stundenwerte schreibt der Lauf ab dem **ersten Tag der Stundenwert-Aufbewahrung** (aufgerundet `jetzt − Aufbewahrung`) bis vor den Stichtag; ab dem Stichtag bildet er sie aus den Rohwerten.
     - Tageswerte schreibt er ab dem **Tageswert-Stichtag** (ein Tagesbeginn mindestens einen Tag innerhalb der Tageswert-Aufbewahrung) bis vor den **Tag, ab dem sie gebildet werden**: den ersten Tag, an dem der Garten nach dem Import vollständige Stundenwerte hat — den Tag nach dem ersten Tag der archivierten Stundenwerte (der erste kann angeschnitten sein) oder den Stichtag, ab dem der Lauf Stundenwerte aus Rohwerten bildet, je nachdem, was früher liegt, nie aber vor dem Stundenwert-Stichtag (ein Tag nach dem ersten Tag der Stundenwert-Aufbewahrung). Rohwerte vor dem Stichtag bilden im Import keinen Stundenwert und verschieben diesen Tag deshalb nicht (v1.17-Review 2; vorher folgte er dem ersten Rohwert, und Tageswerte zwischen dem Tag danach und dem Stichtag zählten als gebildet, obwohl darunter kein Stundenwert stand — bis zu rund 89 Tage, wenn das Archiv keine oder später beginnende Stundenwerte hat). Davor gäbe es keinen vollständigen Stundenwert-Tag, aus dem ein Tageswert entstehen könnte. Hat das Archiv weder Stunden- noch Rohwerte, schreibt er alle Tageswerte innerhalb der Aufbewahrung.

     | Zeitraum (Standard-Fristen, jüngster zuerst) | Rohwerte | Stundenwerte | Tageswerte |
     |---|---|---|---|
     | ab dem Stichtag | eingespielt | aus den Rohwerten gebildet | aus den Stundenwerten gebildet |
     | ab dem Tag, ab dem Tageswerte gebildet werden | eingespielt, soweit in der Aufbewahrung | wie im Archiv | aus den Stundenwerten gebildet |
     | ab dem ersten Tag der Stundenwert-Aufbewahrung | — | wie im Archiv | wie im Archiv |
     | ab dem Tageswert-Stichtag | — | nicht eingespielt (`before_cutoff`) | wie im Archiv |
     | älter | — | nicht eingespielt (`before_cutoff`) | nicht eingespielt (`before_cutoff`) |

     Ist die Rohwert-Aufbewahrung länger als die Stundenwert-Aufbewahrung, beginnt der Stichtag frühestens am ersten Tag der Stundenwert-Aufbewahrung; die Tageswerte bis zum Stundenwert-Stichtag sind dann die des Archivs (v1.17-Review; vorher endeten sie am Stichtag und die Tage dazwischen fehlten). Nicht geschrieben und je Reihe und Grund gezählt (der erste zutreffende Grund zählt, in dieser Reihenfolge): alle Stunden- und Tageswerte, wenn eine der drei Aufbewahrungen kürzer als zwei Tage ist (`skipped:readings:<Reihe>:retention_too_short`); Werte eines Sensors, der nicht im Archiv steht (`…:unknown_sensor`); Werte, deren Bucket mehr als fünf Minuten nach dem Zeitpunkt des Laufs beginnt (`…:in_future`); Werte vor dem Beginn ihrer Ebene (`…:before_cutoff`); Werte, deren Bucket nach dem Beginn des Fensters der Refresh-Policy seiner Ebene endet (`jetzt − start_offset`, heute 3 Stunden bzw. 3 Tage, aus der wirksamen Policy; v1.17-Review 2): Die Policy bildet ihn bei einem ihrer nächsten Läufe aus der Ebene darunter neu — oberhalb ihrer Invalidierungsschwelle beim nächsten Lauf, der ihn abdeckt, sonst sobald ein Messwert irgendeines Mandanten seine Stunde vormerkt (gemessen, TimescaleDB 2.32.2). Hat das Archiv die Ebene darunter (Rohwerte für Stundenwerte, Stunden- oder Rohwerte für Tageswerte), zählt er als gebildet, sonst als `…:in_refresh_window` — ein direkt geschriebener Wert würde dort aus nichts neu gebildet und verschwände; geschriebene Werte, deren Mittel, Minimum oder Maximum keine endliche Zahl ist (`…:not_finite` — ein gebildeter Wert entsteht aus den Zeilen darunter und zählt als gebildet). Einen Wert, den das Archiv für denselben Sensor, Typ und Zeitpunkt zweimal nennt, schreibt der Lauf einmal (`…:duplicate`). Werte, die die Installation aus den eingespielten Daten bildet, zählt der Bericht als `rebuilt:readings:<Reihe>` (die der letzten Stunde und des laufenden Tages bilden die Refresh-Policies bei ihren nächsten Läufen). Die Gründe `retention_too_short`, `not_finite`, `in_future`, `duplicate` und `in_refresh_window` stehen nur im Bericht, wenn sie einen Wert gezählt haben. Die Tageswert-Aufbewahrung liest der Lauf nur, wenn das Archiv Tageswerte enthält: Eine Policy auf `sensor_daily` ohne lesbares Alter (`drop_created_before`) lässt nur einen solchen Import scheitern, bevor ein Messwert geschrieben ist (v1.17-Review 2).
   - **Überlappung (v1.17, F-34-Review):** Ein späteres Neuberechnen — nach dem Löschen eines Sensors oder Gartens, ein weiterer Import — darf `sensor_hourly` ab der ersten vollen Stunde der Rohwert-Aufbewahrung und `sensor_daily` ab dem ersten Tag der Stundenwert-Aufbewahrung für **alle** Mandanten neu bilden, aus den Zeilen, die es dort findet. Deshalb schreibt der Lauf ab dort auch die Ebene darunter: Rohwerte neben den archivierten Stundenwerten vor dem Stichtag, Stundenwerte neben den archivierten Tageswerten des ersten Tages der Stundenwert-Aufbewahrung. Ein solches Neuberechnen ersetzt den geschriebenen Wert durch denselben, aus den eingespielten Zeilen gebildeten; es entsteht kein zweiter (gemessen, TimescaleDB 2.32.2; die Duplikatprüfung des Imports sieht den neu gebildeten Wert ebenso). Was der Lauf dort schreibt, lässt er nicht selbst neu berechnen; die Vormerkungen dieser Zeilen bleiben offen, bis ein späteres Neuberechnen sie aufnimmt oder die Aufbewahrung über sie hinweggeht.
   - **Neuberechnen (v1.16, v1.17):** Nach dem Schreiben berechnet der Lauf in einem Schritt `sensor_hourly` über die eingespielten Rohwerte ab dem Stichtag und `sensor_daily` über die Tage der eingespielten Roh- und Stundenwerte ab dem Tag, ab dem Tageswerte gebildet werden, neu — beide auf ganze Buckets erweitert und auf die Aufbewahrungsfristen begrenzt (Stundenwerte innerhalb der Rohwert-, Tageswerte innerhalb der Stundenwert-Aufbewahrung, jeweils aus der wirksamen Retention-Policy der Ebene darunter; eine Policy auf `sensor_daily` ohne lesbares Alter, etwa `drop_created_before`, hindert dieses und jedes Neuberechnen nach einem Löschen nicht, v1.17-Review). Das Ende jedes Fensters liegt höchstens beim letzten Bucket, den die Refresh-Policy schon hinter sich hat (`end_offset`, heute 1 Stunde bzw. 1 Tag): Ein Neuberechnen materialisiert sonst die laufende Stunde und den laufenden Tag **aller** Mandanten vorzeitig (gemessen, TimescaleDB 2.32.1). Früher als dort berechnet der Lauf nichts neu: Ein Neuberechnen bildet die Werte **aller** Mandanten in seinem Fenster aus der Ebene darunter neu; wo die Aufbewahrung dort die Zeilen entfernt hat oder ein Wert direkt geschrieben wurde, löscht es sie (gemessen, Issue #3172). Die direkt geschriebenen Werte überstehen die Läufe der Refresh-Policies, auch in einer Installation, deren Aggregate nie über den ganzen Zeitraum neu berechnet wurden, ohne Rohwert oder ganz leer (gemessen). Ein Neuberechnen von Hand jenseits der Rohwert-Aufbewahrung — etwa `refresh_continuous_aggregate(…, NULL, NULL)` — überstehen dagegen weder die eingespielten noch die älteren Stunden- und Tageswerte irgendeines Gartens (Issue #3172, unabhängig vom Import). Gemessen dauerte das Neuberechnen von `sensor_daily` über zwei Jahre bei 50 Sensoren (rund 870 000 Stundenwerte aller Mandanten im Fenster) auf einer nie neu berechneten Datenbank 1,6 s; es wächst mit den Stundenwerten aller Mandanten im Fenster.
   - **Layout der Aggregate (v1.17):** Bevor der Lauf einen Stunden- oder Tageswert schreibt, prüft er, dass beide Aggregate bestehen, nur materialisierte Werte lesen (`materialized_only = true`; sonst mischte die Abfrage Werte aus Rohwerten zur Abfragezeit unter die geschriebenen), nach ganzen UTC-Stunden bzw. -Tagen bündeln (`time_bucket` ohne Ursprung, Versatz oder Zeitzone, aus dem Katalog von TimescaleDB) und ihre Tabellen genau die Spalten und Typen haben, die der Import schreibt (`bucket`, `tenant_key`, `sensor_key`, `sensor_type`, `avg_value`, `min_value`, `max_value`, `sample_count`; gemessen an TimescaleDB 2.32). Eine Abweichung — etwa nach einem TimescaleDB-Upgrade — beendet den Lauf `IMPORT_FAILED`, bevor ein Messwert geschrieben ist, und der Garten wird zurückgerollt. Ein Archiv ohne Stunden- und Tageswerte schreibt keinen und hängt deshalb nicht vom Layout ab.
   - **Grenze (v1.17-Review, Review 2):** Ungeschützt bleiben direkt geschriebene Werte, zu denen das Archiv die Ebene darunter nicht enthält. Ein späteres Neuberechnen über sie — ausgelöst durch das Löschen eines Sensors oder eines ganzen Gartens irgendeines Mandanten mit Werten in diesem Zeitraum oder durch einen weiteren Import — entfernt sie, bis die Aufbewahrung ihrer Ebene über sie hinweggegangen ist:
     - **Stundenwerte** zwischen der ersten vollen Stunde der Rohwert-Aufbewahrung und dem ersten Rohwert des Archivs, wenn die Quelle Rohwerte kürzer aufbewahrt hat als das Ziel (Breite: der Unterschied der beiden Fristen; Dauer: höchstens die Rohwert-Aufbewahrung des Ziels, heute 90 Tage). Ebenso alle Stundenwerte innerhalb der Rohwert-Aufbewahrung eines Archivs ganz ohne Rohwerte.
     - **Tageswerte** zwischen dem ersten Tag der Stundenwert-Aufbewahrung und dem Tag, ab dem sie gebildet werden, wenn das Archiv dort keine Stundenwerte hat: bei einer Quelle, die Stundenwerte kürzer aufbewahrt hat (Breite: der Unterschied der beiden Fristen — bei 250 gegen 730 Tagen rund 480 Tage; Dauer: jeder Tag bleibt ungeschützt, bis er die Stundenwert-Aufbewahrung des Ziels verlässt, im Beispiel bis zu rund 480 Tage), und bei einem Archiv ohne Stundenwerte zwischen dem ersten Tag der Stundenwert-Aufbewahrung und dem Stichtag (bis zu rund 640 Tage). Ein Neuberechnen von `sensor_daily` über einen solchen Tag entsteht etwa, wenn ein Mandant mit mehr als einem Jahr Stundenwerten gelöscht wird: Das Löschen berechnet die Tage seiner gelöschten Stundenwerte neu.
     - Bei einem Archiv ohne Stundenwerte bildet ein späteres Neuberechnen von `sensor_hourly` die Stunden der Überlappung aus den eingespielten Rohwerten; der erste, angeschnittene Tag (ab der ersten vollen Stunde der Rohwert-Aufbewahrung) ergäbe bei einem späteren Neuberechnen seines Tageswerts einen Wert nur aus diesen Stunden. Die offenen Vormerkungen der Überlappung eines späteren Imports machen ein Neuberechnen solcher Stunden etwas wahrscheinlicher: Ein Fenster, das sie berührt, bildet die vorgemerkten Stunden aller Mandanten neu. Rohwerte der Stunde des ersten Archiv-Rohwerts gelten als vollständig (die Quelle verwirft Rohwerte in ganzen Chunks, deren Grenzen auf Tagesbeginne fallen; bei anders gesetzter Chunk-Größe kann ein späteres Neuberechnen dieser einen Stunde einen anderen Wert bilden).
   - **Bericht:** `readings:raw` (eingespielte Rohwerte, seit v1.17 auch die der Überlappung), die Zähler oben, `readings:hourly`/`readings:daily` (geschriebene Stunden- und Tageswerte), `rebuilt:readings:hourly`/`…:daily` und die Gründe der Stunden- und Tageswerte; `not_imported:readings:hourly`/`…:daily` (v1.16) entfällt. Ohne TimescaleDB gelingt der Import und meldet `skipped:no_timeseries_database:timeseries/readings.csv` mit der Zeilenzahl.
   - **Fehlschlag:** Scheitert der Lauf nach dem Schreiben von Messwerten, entfernen Rollback und stündlicher Aufräumlauf sie über das Löschinventar (`delete_by_tenant`): Es löscht die Rohwerte und alle Stunden- und Tageswerte des Mandanten ohne Zeitgrenze, auch die direkt geschriebenen, und schuldet ein Neuberechnen des gelöschten Zeitraums (REQ-005 v2.12/v2.13, §3 „Löschen von Messwerten“): Die Fenster stehen in derselben Transaktion in `aggregate_refresh_outbox`, Rollback und Aufräumlauf führen sie vor der Rückkehr aus, und scheitert das, holt der Beat `catch_up_aggregate_refreshes` sie nach (v1.18, #3243) — beim halben Garten eines Imports (Löschauftrag mit Herkunft `abandoned_import`) aber nicht früher als der Import selbst: `sensor_hourly` ab dem Stichtag, `sensor_daily` ab dem Tag, ab dem Tageswerte gebildet werden, beide aus den ersten gelöschten Werten und dem Zeitpunkt des Löschens berechnet, die nie vor denen des Imports liegen (v1.17-Review 2). Ein Neuberechnen über die ganze gelöschte Überlappung bildete sonst auch die direkt geschriebenen Werte eines früher eingespielten Mandanten dort neu und löschte sie (gemessen). Die Vormerkungen davor bleiben offen wie nach einem gelungenen Import (Überlappung oben); ein späteres Neuberechnen, das sie berührt, kann solche Werte dann wie dort entfernen (gemessen).

**Roundtrip-Eigenschaft:** Export → Import in eine leere Datenbank → erneuter Export ergibt bis auf Schlüssel, Zeitstempel des Imports und Instanz-ID dieselben Daten (AK-32). Ein Import ändert keinen anderen Mandanten (AK-33).

---

## 9. Eigentum und Billing-Kontakt

### 9.1 Eigentümerwechsel (neu)

`owner_user_key` verleiht kein Recht im Mandanten (REQ-049) — Verwalten, Einladen, Löschen hängen an Rolle und Zusatzberechtigung. Er ist aber das Konto, das gegenüber dem Betreiber steht, zählt für dessen Organisationslimit (§6.2) und ist Default des Billing-Kontakts. Er lässt sich bisher nicht ändern.

- **Nur Organisationen.** Ein persönlicher Mandant gehört zu seinem Konto und wird nicht übertragen (`422 OWNERSHIP_TRANSFER_NOT_ALLOWED`); ebenso der Plattform-Mandant.
- **Anbieten**: `POST /tenants/{slug}/ownership-transfer` mit `to_user_key`. Wer: Verwaltung ∧ Leitung (nicht zwingend der bisherige Eigentümer — der kann ausgetreten sein). Step-up `tenant_ownership_change`, an den Mandantenschlüssel gebunden. Ziel: aktives **menschliches** Mitglied mit Leitung **und** Verwaltung (sonst `422`), nicht der bisherige Eigentümer. Höchstens ein offenes Angebot je Mandant (ein neues ersetzt das alte). Gültig 7 Tage. Das Ziel erhält eine E-Mail und einen Hinweis in den Garten-Einstellungen.
- **Annehmen**: `POST /tenants/{slug}/ownership-transfer/accept` durch das Zielkonto (angemeldete Sitzung, kein API-Schlüssel). Geprüft werden erneut Mitgliedschaft, Rolle und Verwaltung sowie das Organisationslimit des Ziels (`422 ORGANIZATION_LIMIT_REACHED`). Dann wird `owner_user_key` gesetzt; war der Billing-Kontakt der bisherige Eigentümer, wechselt er mit.
- **Zurückziehen / Ablehnen**: `DELETE /tenants/{slug}/ownership-transfer` durch die Anbietenden, jede Person mit Verwaltung ∧ Leitung oder das Ziel.
- Nur in `active`; ein offenes Angebot verfällt, wenn der Mandant einen anderen Zustand erreicht oder das Ziel die Mitgliedschaft, die Leitung oder die Verwaltung verliert.
- Audit: `tenant_ownership_offered`, `tenant_ownership_transferred`, `tenant_ownership_offer_withdrawn`.

**Kontolöschung des Eigentümers** (Ergänzung zu REQ-025 §3.1.3 Regel 4, nicht umgesetzt): Übernimmt nach Regel 4 (a) die dienstälteste Leitung die Verwaltung einer Organisation, deren Eigentümer die gelöschte Person war, wird sie auch Eigentümerin (und Billing-Kontakt, falls er beim Eigentümer lag); bleibt die Verwaltung bei einem anderen Mitglied, wird die dienstälteste Person mit Leitung ∧ Verwaltung Eigentümerin. Erst wenn niemand bleibt, gilt die heutige Anonymisierung (der Mandant ist dann `orphaned`). Eine Migration ersetzt bei bestehenden Organisationen einen anonymisierten Eigentümer (`_anonymized`) nach derselben Regel; ohne passendes Mitglied bleibt er.

### 9.2 Billing-Kontakt (neu)

- Feld `billing_contact_user_key: str | None` am Mandanten; `None` heißt „wie Eigentümer“.
- **Setzen**: `PUT /tenants/{slug}/billing-contact` mit `user_key` (oder `null`). Wer: Verwaltung ∧ Leitung, Step-up `tenant_ownership_change`. Ziel: aktives menschliches Mitglied in **beliebiger** Rolle (z. B. die Kassenwartin eines Vereins ohne Verwaltung). Persönlicher Mandant: `422` (dort ist es immer der Eigentümer).
- Das Ziel erhält eine E-Mail, dass es als Kontakt hinterlegt wurde und was das bedeutet (der Betreiber kann es zu Kontingent- und Abrechnungsfragen anschreiben; keine Rechte im Garten).
- **Ende der Mitgliedschaft** des Kontakts (Austritt, Entfernen, Kontolöschung): Das Feld wird in derselben Operation auf `None` gesetzt (fällt auf den Eigentümer zurück).
- Gespeichert wird **nur** der Kontoschlüssel — keine Rechnungsadresse, keine Zahlungsdaten, keine Steuernummer. Die E-Mail-Adresse liest der Plattform-Admin aus dem Konto (`GET /admin/platform/tenants/{key}` zeigt Eigentümer und Billing-Kontakt mit Anzeigename und E-Mail).
- Audit: `tenant_billing_contact_changed`.

---

## 10. Notfallverwaltung

Entschieden und umgesetzt (REQ-023 v1.43 §5a.5, REQ-025 §3.1.3 Regel 4, #2134, #2166):

- Freiwillig verliert eine Organisation ihre letzte Verwaltung nie: Entfernen, Austritt und Entzug der Zusatzberechtigung scheitern an INV-1 (REQ-024).
- Beim **Kontolöschantrag** der letzten Verwaltung übernimmt die dienstälteste verbleibende Leitung die Verwaltung; bleibt keine Leitung oder gar kein Mitglied, wird die Organisation `orphaned` und läuft in die Gnadenfrist der Mandantenlöschung. Mitglieder und Plattform-Admins werden benachrichtigt; das Admin-Panel zeigt den Zustand.
- Eine verwaiste Organisation wird **nicht** wiederbelebt: kein Notfall-Admin, kein Abbruch der Löschung (`422`). Ihre Mitglieder sichern ihre persönlichen Daten über den persönlichen Export.

Ergänzt durch dieses Dokument: Der Plattform-Admin kann eine verwaiste Organisation während der Frist exportieren (§8.2), damit ein Betreiber auf Anfrage der Mitglieder einen Import in eine neue Organisation mit neuer Verwaltung anstoßen kann (§8.4) — ohne die gestrichene Notfall-Ernennung wieder einzuführen.

Offen bleibt der Fall eines **gesperrten Kontos** als letzter Verwaltung (Plattform-Admin sperrt das Konto, nicht den Mandanten): §19, O-01.

---

## 11. Billing-Anknüpfungspunkt (dokumentiert, nicht implementiert)

Kamerplanter rechnet nicht ab. Dieses Dokument legt nur fest, woran ein späteres Billing-Modul anknüpft, damit es nichts im Kern umbauen muss:

| Anknüpfung | Quelle heute / nach diesem Dokument |
|---|---|
| Wer zahlt / wird angeschrieben | `billing_contact_user_key`, sonst `owner_user_key` (§9) |
| Was ist gebucht | `plan_key` (§7) |
| Was wird genutzt | `EntitlementService.usage` (§7.4) |
| Was hat sich wann geändert | Audit-Einträge `tenant_plan_changed`, `plan_changed`, `tenant_suspended`/`tenant_reactivated`, `tenant_deletion_requested`/`tenant_deletion_cancelled`, `tenant_ownership_transferred`, `tenant_billing_contact_changed` (`security_audit_log`, 730 Tage, NFR-011 R-38) |
| Zahlungsverzug | manuelle Sperre mit `suspension_reason: non_payment` (§5.3) |

**Nicht** Teil dieses Dokuments und nicht im Code anzulegen: Preise, Währungen, Rechnungen, Steuern, Zahlungsanbieter, Webhooks an Dritte, Testphasen, automatische Sperre bei Zahlungsverzug, Selbstbedienung beim Planwechsel. Ein Billing-Modul ist ein eigenes Requirement; es liest die obigen Quellen und schreibt höchstens `plan_key` und die Sperre über die bestehenden Admin-Routen.

---

## 12. Sicherheit und Datenschutz

### 12.1 Neue Step-up-Aktionen (Ergänzung zu REQ-023 §3.9)

| Aktion | Route(n) | Ziel (`target`) | Wer |
|---|---|---|---|
| `tenant_export` | `POST /tenants/{slug}/exports`, `POST /admin/platform/tenants/{key}/exports` | Mandantenschlüssel | handelndes Konto |
| `tenant_import` | `POST /admin/platform/tenant-imports`, `POST /admin/platform/tenant-imports/{import_key}/confirm` (v1.13) | `archive:<erste 32 Hex-Zeichen des SHA-256 des Uploads>` (v1.4; geprüft vor jedem Parsen; seit v1.13 nennt der Import-Datensatz das Ziel als `step_up_target`) | Plattform-Admin (Upload: wer hochlädt; Bestätigung: jeder Plattform-Admin für sich) |
| `tenant_ownership_change` | `POST /tenants/{slug}/ownership-transfer`, `PUT /tenants/{slug}/billing-contact` | Mandantenschlüssel | handelndes Konto |

Alle drei laufen durch den `StepUpVerifier` (Passwort, frische OIDC-Anmeldung oder Code), nie mit API-Schlüssel oder Dienstkonto (`403`), mit Sperre nach Fehlversuchen (`429 STEP_UP_LOCKED`). Begründung: Export und Import bewegen die Daten aller Mitglieder einschließlich Standortkoordinaten aus der bzw. in die Installation; der Eigentümerwechsel ändert, wer gegenüber dem Betreiber steht.

**Gültigkeit und Bindung der Import-Bestätigung (v1.13, Betreiberentscheidung D2 vom 2026-11-27, B vom 2026-11-28):** Ein bestandener Step-up `tenant_import` — beim Upload oder über `…/confirm` — wird als Bestätigung am Import-Datensatz gespeichert (`confirmations[]`: Konto und Zeitpunkt; je Admin höchstens ein Eintrag, abgelaufene fallen bei der nächsten Bestätigung weg). Sie gilt **eine Stunde** ab dem Step-up, **nur für dieses Archiv** (das Ziel ist an seinen SHA-256 gebunden, und der Lauf prüft, dass die gespeicherten Bytes diesen Hash haben) und **nur für den Admin, der sie gegeben hat**: Sie zeigt ihm die Mitgliedernamen (die Herkunft sieht seit v1.15 jeder Plattform-Admin) und lässt ihn ohne erneuten Step-up starten; einen anderen Admin bestätigt sie nicht. Die Start-Route trägt keine Faktoren; ohne gültige eigene Bestätigung antwortet sie `401 IMPORT_CONFIRMATION_REQUIRED` — ein eigener Code, damit die Oberfläche die Bestätigung öffnet, statt die Anmeldung zu erneuern. Ein Konto ohne Passwort bestätigt mit einem Code, den es für Aktion und Ziel anfordert (`POST /users/me/step-up-code`), oder mit einer frischen Anmeldung bei seinem Anbieter. Bestätigen lässt sich in `pending`, `validating` und `awaiting_start` (sonst `409 IMPORT_NOT_STARTABLE`). Eine Bestätigung ist keine Aktivität des Imports: Sie ändert `updated_at` nicht und verlängert die 24-Stunden-Frist (§8.4 Schritt 5) nicht. Endet der Import (`completed`, `failed`, `expired`), werden alle Bestätigungen geleert.

### 12.2 Orakelfreiheit

- Routen unter `/tenants/{slug}/…`, die nicht am Resolver hängen (Export, Löschabbruch), antworten auf einen unbekannten Kurznamen und auf fehlende Berechtigung mit derselben `403`-Meldung.
- `GET /tenants/{slug}/entitlements` hängt am Resolver: Ein nicht aktiver Mandant antwortet wie ein unbekannter.
- Die Sperr-Mail (§5.4) geht nur an Mitglieder.

### 12.3 Aufbewahrung (NFR-011)

| Daten | Regel |
|---|---|
| Mandanten-Export-Archiv | NFR-011 R-05 (72 Stunden, `retention.expire_data_exports`) |
| Antragsdatensätze der Exporte und Importe (inkl. Importbericht) | NFR-011 R-40: 30 Tage nach Abschluss bzw. Ablauf; mit dem Mandanten über das Inventar |
| Hochgeladenes Import-Archiv (v1.13) | von der Vorprüfung über jeden gescheiterten Start gespeichert, höchstens 24 Stunden ab dem Upload ungestartet (v1.15); gelöscht, sobald der Import `completed`, `failed` oder `expired` endet |
| Mitgliedervorschau (`member_preview`: Archiv-Schlüssel, Anzeigename, Rolle, Zusatzberechtigungen) und Bestätigungen eines Imports (v1.13) | am Import-Datensatz von der Vorprüfung bis zum Ende des Imports (`completed`, `failed`, `expired` — spätestens 24 Stunden nach dem Upload, v1.15), dann geleert; nach einem gescheiterten, wieder startbaren Lauf bleiben sie. Namen sieht nur ein Plattform-Admin mit eigener gültiger Bestätigung (§8.4); nie in Log, Audit oder Importliste |
| Herkunft eines Imports (`source_name`, `source_slug`; der Name eines persönlichen Gartens kann ein Personenname sein) (v1.15) | am Import-Datensatz ab der Vorprüfung, bis R-40 ihn 30 Tage nach seinem Ende löscht; sichtbar für jeden Plattform-Admin in Importliste und Statusabfrage, nie in Log oder Audit. Bei einem persönlichen Quellgarten (`tenant_type: personal`) speichert die Vorprüfung zusätzlich den Archivschlüssel seines einzigen `lead` (`source_owner_user_key`, in keiner Antwort); die Kontolöschung dieses Kontos ersetzt den Schlüssel durch den Marker und leert Name und Kurzname. Nennt ein persönliches Archiv nicht genau ein `lead`, speichert die Vorprüfung keine Herkunft |
| `suspension_reason`, `suspension_note` | am Mandanten, beim Reaktivieren geleert, mit dem Mandanten gelöscht |
| Eigentümerwechsel-Angebote | NFR-011 R-39: 7 Tage, sofort bei Annahme, Rückzug oder Zustandswechsel |
| Neue Audit-Aktionen (§7.6, §8, §9) | NFR-011 R-38 (730 Tage), ohne Freitext |
| Neue Kontoreferenzen bei Kontolöschung | `billing_contact_user_key` → `None` (bzw. Übergabe nach §9.1), `ownership_transfer_offers` des Kontos (als Anbietende oder Ziel) → löschen, `requested_by_user_key` in Export-/Import-Anträgen → `_anonymized`. Seit v1.13 am Import-Datensatz außerdem: `started_by_user_key` → `_anonymized`; `confirmations[].confirmed_by_user_key` → `_anonymized` (der Zeitpunkt bleibt, ein Marker bestätigt niemanden); `member_preview[].user_key` → `_anonymized` mit geleertem `display_name` (die Rolle bleibt, die Zeile ist beim Start nicht mehr zuordenbar) — die beiden Listenfelder über eine Listenregel der Kontolöschung (`in_list`), die nur die Elemente des Kontos umschreibt und die anderer Konten unverändert lässt. Alle diese Felder gehören in das Löschinventar der Kontolöschung (Guard R6, `scripts/check_privacy_inventory.py`). **Art.-15-Export (v1.13):** neue Quelle „Importe, die das Konto gestartet hat“ (`started_by_user_key`: Zustand, Zielmandant, Bericht, `started_at`, `completed_at`) neben „Importe, die das Konto angefordert hat“. Bestätigungen und Mitgliedervorschau stehen **nicht** im Export: Eine Exportquelle filtert nach einem Feld des Datensatzes, nicht nach Elementen einer Liste. Bekannte Lücke, begrenzt durch die kurze Lebensdauer beider Listen (bis zum Ende des Imports) |

### 12.4 Missbrauch

| Fall | Gegenmaßnahme |
|---|---|
| Gekaperte Sitzung einer Verwaltung zieht den ganzen Garten ab | Step-up `tenant_export`, Ratenlimit (§8.2), Audit `tenant_export_requested`, Mail an alle Verwaltungen des Mandanten bei jedem Export |
| Präpariertes Archiv beim Import | nur Plattform-Admin, Prüfsummen, Prüfung jedes Dokuments gegen die Datenmodelle seiner Collection und von `tenant.json` im Hintergrundprozess vor der Gründung (Lauf endet `failed`/`IMPORT_DOCUMENT_INVALID`, v1.11; ausgenommen Kanten — für sie gelten die Regeln für importierbare Kanten; §8.4 Schritt 1), Speicherobjekte durch dieselbe Upload-Pipeline (MIME, Magic Bytes, Pixelgrenze, Virenscan, NFR-013 §5.1), keine Schlüssel aus dem Archiv übernommen (§8.4) |
| Sperre umgehen | §4.3; Beats §5.2 |
| Eigentum aufdrängen | Annahme durch das Ziel (§9.1) |
| Kontingent durch parallele Anfragen überschreiten | Zählung vor und nach dem Einfügen wie heute (REQ-024 AK-64); Valkey-Zähler für KI |

---

## 13. Datenmodell

### 13.1 `Tenant` (Ergänzung)

```python
class Tenant(BaseModel):
    # bestehend (REQ-024 §2): name, slug, tenant_type, owner_user_key, max_members,
    # status: TenantStatus, deletion_scheduled_at, ...
    plan_key: str = "standard"                            # §7.1, Migration setzt "standard"
    billing_contact_user_key: str | None = None           # §9.2, None = Eigentümer
    status_before_deletion: TenantStatus | None = None    # §4.3, gesetzt beim Planen der Löschung
    suspension_reason: Literal['abuse', 'legal', 'non_payment', 'operator_request', 'other'] | None = None  # §5.3
    suspension_note: str | None = Field(default=None, max_length=500)                                     # §5.3
```

`plan_key` steht bewusst **nicht** in `Tenant.settings` (schemalos, Audit MT-056).

### 13.2 `Plan` (Collection `plans`, global)

```python
class PlanLimits(BaseModel):
    members: int | None = Field(default=None, ge=1)
    service_accounts: int | None = Field(default=None, ge=1)
    storage_mb: int | None = Field(default=None, ge=0)
    photos_per_instance: int | None = Field(default=None, ge=0)
    ai_calls_per_user_day: int | None = Field(default=None, ge=0)
    ai_calls_per_tenant_day: int | None = Field(default=None, ge=0)
    ai_tokens_per_tenant_day: int | None = Field(default=None, ge=0)

class Plan(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,39}$")   # _key
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    limits: PlanLimits
    is_default: bool = False
    created_at: datetime
    updated_at: datetime
```

Seed (`migrations/seed_data/plans.yaml`): `standard`, Name „Standard“, alle Limits `null`, `is_default: true`. Index: eindeutig auf `is_default` für `true` (sparse/persistent mit Prüfung im Service). Persistenter Index `tenants.plan_key` (Zählung zugeordneter Mandanten).

### 13.3 `TenantExportRequest` (Collection `tenant_export_requests`, mandantenbezogen)

```python
class TenantExportRequest(BaseModel):
    tenant_key: str
    requested_by_user_key: str
    origin: Literal['tenant_management', 'platform_admin']
    status: Literal['pending', 'running', 'completed', 'failed', 'expired']
    failure_reason: Literal['too_large', 'not_importable', 'tenant_not_exportable',
                            'storage_unavailable', 'internal_error'] | None = None   # kein Stacktrace
    failure_detail: str | None = None        # v1.9: bei not_importable die verletzte Grenze (Bezeichner, nie Inhalte)
    failure_entries: list[str] = []          # v1.9: höchstens 200 betroffene Einträge (Teil- und Objektpfade;
                                             # v1.14: auch <Datenart>/<Schlüssel>: <Feldpfad>, nie ein Wert)
    attachment_key: str | None = None        # Archiv, Kategorie tenant_export
    size_bytes: int | None = None
    requested_at: datetime
    completed_at: datetime | None = None
    expires_at: datetime | None = None       # completed_at + R-05
```

### 13.4 `OwnershipTransferOffer` (Collection `ownership_transfer_offers`, mandantenbezogen)

```python
class OwnershipTransferOffer(BaseModel):
    tenant_key: str
    offered_by_user_key: str
    to_user_key: str
    created_at: datetime
    expires_at: datetime                     # created_at + 7 Tage
```

Höchstens ein Dokument je Mandant (eindeutiger Index auf `tenant_key`).

### 13.5 `TenantImportRequest` (Collection `tenant_import_requests`, global — der Zielmandant entsteht erst)

```python
class TenantImportPreviewMember(BaseModel):  # v1.13: eine Zeile aus members.jsonl, wie die Vorprüfung sie zeigt
    user_key: str                            # Schlüssel im Archiv; den nennt die Zuordnung beim Start
    display_name: str | None = None          # personenbezogen: nur mit eigener Bestätigung sichtbar, nie in Log/Audit
    role: str                                # aus dem Archiv: nur Vorauswahl, nie eine Vergabe
    admin_scopes: list[str] = []

class TenantImportConfirmation(BaseModel):   # v1.13: Step-up eines Plattform-Admins für dieses Archiv (§12.1)
    confirmed_by_user_key: str
    confirmed_at: datetime                   # gültig bis confirmed_at + 1 Stunde

class TenantImportRequest(BaseModel):
    requested_by_user_key: str               # Plattform-Admin, der hochgeladen hat (bleibt, wer auch startet)
    status: Literal['pending', 'validating', 'awaiting_start', 'queued', 'running',
                    'completed', 'failed', 'expired', 'cleanup_pending']   # v1.13: awaiting_start, queued; v1.15: expired
    source_format: str                       # z. B. "kamerplanter-tenant-export/1"
    verified: bool | None = None             # v1.9: null bis die Vorprüfung die Signatur geprüft hat
    archive_sha256: str | None = None        # Hash des Uploads; Step-up-Ziel und Audit nennen das Archiv darüber
    upload_storage_key: str | None = None    # v1.13: bleibt über jeden gescheiterten Start; leer ab completed/failed,
                                             # bei expired erst, wenn das Objekt gelöscht ist (v1.15)
    source_name: str | None = None           # v1.13: Herkunft aus tenant.json (Vorprüfung); v1.15: bleibt bis R-40
    source_slug: str | None = None
    source_owner_user_key: str | None = None  # v1.15: nur bei persönlichem Quellgarten; Anker der Kontolöschung
    member_preview: list[TenantImportPreviewMember] = []    # v1.13: leer ab completed/failed/expired
    confirmations: list[TenantImportConfirmation] = []      # v1.13: leer ab completed/failed/expired
    member_grants: list[TenantImportStoredGrant] = []       # Zuordnung des Starts; leer nach jedem Lauf; je Element
                                             # archive_key + account_key/role/admin_scopes (#3229: Liste statt
                                             # {archive_key: …}, damit die Kontolöschung beide Schlüssel erreicht)
    plan_key: str | None = None              # Plan des Starts
    started_by_user_key: str | None = None   # v1.13: der zuletzt startende Admin = handelnder Admin des Laufs
    started_at: datetime | None = None
    phase: Literal['validating', 'writing', 'readings'] | None = None    # v1.15: Schritt eines Laufs in running; sonst leer; `readings` seit v1.16
    target_tenant_key: str | None = None     # gesetzt, bevor der neue Mandant angelegt wird
    report: dict[str, int] = {}              # Anzahl je Collection; keine Inhalte
    failure_reason: str | None = None        # Code, kein Stacktrace; bei awaiting_start/expired der Fehler des letzten Laufs
    failure_entries: list[str] = []          # v1.9: je Code höchstens 200 betroffene Einträge (Bezeichner, nie Inhalte)
    missing_catalog_entries: list[str] = []  # §8.4 Schritt 1 (Teilmenge von failure_entries, für bestehende Clients)
    requested_at: datetime                   # Upload; v1.15: Beginn der 24-Stunden-Frist
    completed_at: datetime | None = None     # Ende (auch expired); Beginn der R-40-Frist
    updated_at: datetime | None = None       # letzte Aktivität (Zustandswechsel, Lebenszeichen); keine Bestätigung
```

`tenant_export_requests` und `ownership_transfer_offers` gehören in das Mandanten-Löschinventar; `tenant_import_requests` laufen nach NFR-011 R-40 ab: 30 Tage nach ihrem Ende löscht der stündliche Lauf `completed`, `failed` und `expired` (ein `expired`-Datensatz erst, wenn sein Upload gelöscht ist). Das hochgeladene Archiv eines Imports bleibt seit v1.13 über jeden gescheiterten Start gespeichert, damit derselbe Datensatz ohne neuen Upload erneut startet, höchstens aber 24 Stunden ab dem Upload ungestartet (v1.15, statt einer sofortigen Löschung bis v1.12), und wird gelöscht, sobald der Import `completed`, `failed` oder `expired` endet. Die Antwort der Import-Routen (`TenantImportResponse`) gibt `member_preview` als `members` nur zusammen mit `members_visible: true` aus; jedem Plattform-Admin nennt sie `source_name`, `source_slug` (v1.15; bis v1.14 nur mit `members_visible`), `phase`, `member_count`, `step_up_target`, `requested_by_user_key`, `started_by_user_key` und `started_at`. Die Importliste (`TenantImportListEntryResponse`, v1.15) nennt je Datensatz Schlüssel, Zustand, Phase, `verified`, Upload-, Start- und Endzeit, Herkunft, Zielmandant (Schlüssel, Name, Kurzname), hochladenden und startenden Admin (Schlüssel, Anzeigename), `failure_reason` und `failure_entries` — nie Mitglieder oder ihre Zahl; Namen von Admins und Zielmandant löst sie beim Lesen auf.

### 13.6 Settings (neu)

| Setting | Default | Bedeutung |
|---|---|---|
| `TENANT_MAX_ORGANIZATIONS_PER_USER` | `10` | §6.2; `0` = keine Selbstgründung |
| `TENANT_EXPORTS_PER_DAY` | `3` | §8.2 (Exporte je Mandant und 24 Stunden) |
| `TENANT_IMPORT_MAX_UPLOAD_MB` | `512` | §8.3/§8.4 (v1.6): eigene Body-Grenze der Import-Route, höchstens `UPLOAD_SPOOL_BUDGET_MB`; v1.9 zugleich Obergrenze jedes Exports (das Chart setzt sie auch am Worker) |
| `UPLOAD_SPOOL_BUDGET_MB` | `52` (Chart: `importMaxUploadMb` + 1 + `max(52, maxFileSizeMb + 1)` = 565) | v1.9: Budget aller gleichzeitig nach `/tmp` geschriebenen Uploads; die Import- und Exportgrenze liegt höchstens 1 MiB darunter |
| `TENANT_EXPORT_SIGNING_SECRET` | leer | §8.3 (v1.6): Signaturgeheimnis der Archive; leer = aus `JWT_SECRET_KEY` abgeleitet; gesetzt ≥ 32 Zeichen |

---

## 14. API-Übersicht

| Methode | Pfad | Zweck | Berechtigung | Stand |
|---|---|---|---|---|
| PATCH | `/admin/platform/tenants/{key}` | `is_active` (mit `suspension_reason`, `suspension_note`), `plan_key` | Plattform-Admin; Step-up bei `is_active` | `is_active`, `plan_key` umgesetzt (#2142); Sperrgrund neu |
| GET | `/admin/platform/tenants/{key}` | + `plan_key`, `entitlements`, Eigentümer, Billing-Kontakt, Sperrgrund | Plattform-Admin | `plan_key`, `entitlements` umgesetzt (#2142); Rest neu |
| GET/POST | `/admin/platform/plans` | Pläne listen/anlegen | Plattform-Admin | umgesetzt (#2142) |
| PATCH/DELETE | `/admin/platform/plans/{plan_key}` | Plan ändern/löschen | Plattform-Admin | umgesetzt (#2142) |
| GET | `/tenants/{slug}/entitlements` | Plan, Limits, Verbrauch | jedes Mitglied (Teile nur Leitung, §7.7) | umgesetzt (#2142) |
| POST | `/tenants/{slug}/exports` | Export anfordern (`202`) | Verwaltung ∧ Leitung + Step-up | umgesetzt (#2138) |
| GET | `/tenants/{slug}/exports` | eigene Exporte listen | Anfordernde | umgesetzt (#2138) |
| GET | `/tenants/{slug}/exports/{export_key}/download` | Archiv laden | Anfordernde | umgesetzt (#2138) |
| POST | `/admin/platform/tenants/{key}/exports` | Export durch Admin | Plattform-Admin + Step-up | umgesetzt (#2138) |
| POST | `/admin/platform/tenant-imports` | Archiv hochladen, Vorprüfung anfordern (`202`); `member_mapping` oder `plan_key` → `422`; Objektspeicher nimmt den Upload nicht an → `503 IMPORT_STORAGE` | Plattform-Admin + Step-up | umgesetzt (#2138; Vorprüfung v1.13, #3140) |
| POST | `/admin/platform/tenant-imports/{import_key}/confirm` | eigene Bestätigung des Archivs, eine Stunde gültig (`200`); `409 IMPORT_NOT_STARTABLE` | Plattform-Admin + Step-up | umgesetzt (v1.13, #3140) |
| POST | `/admin/platform/tenant-imports/{import_key}/start` | Zuordnung und Plan, Start (`202`); `401 IMPORT_CONFIRMATION_REQUIRED`, `409 IMPORT_NOT_STARTABLE`, `422 IMPORT_MEMBER_NOT_FOUND`/`VALIDATION_ERROR`/`MEMBER_LIMIT_REACHED`, `503 IMPORT_DISPATCH_FAILED` | Plattform-Admin mit eigener Bestätigung (≤ 1 Stunde) | umgesetzt (v1.13, #3140) |
| GET | `/admin/platform/tenant-imports` | Importliste, neueste zuerst (`offset`, `limit` 1–200): Zustand, Phase, Herkunft, Zielmandant, hochladender und startender Admin, Fehler mit Einträgen; keine Mitglieder | Plattform-Admin als Person (kein API-Schlüssel) | umgesetzt (v1.15, #3140, F-33) |
| GET | `/admin/platform/tenant-imports/{import_key}` | Zustand, Phase, Herkunft, `step_up_target`, `member_count`, Bericht, Fehler; Mitglieder nur mit eigener Bestätigung | Plattform-Admin | umgesetzt (#2138; Vorschau v1.13, #3140; Herkunft und Phase v1.15) |
| POST | `/tenants/{slug}/ownership-transfer` | Eigentum anbieten | Verwaltung ∧ Leitung + Step-up | neu |
| POST | `/tenants/{slug}/ownership-transfer/accept` | annehmen | Zielkonto | neu |
| DELETE | `/tenants/{slug}/ownership-transfer` | zurückziehen/ablehnen | Anbietende, Verwaltung ∧ Leitung, Ziel | neu |
| PUT | `/tenants/{slug}/billing-contact` | Billing-Kontakt setzen | Verwaltung ∧ Leitung + Step-up | neu |
| POST | `/tenants/{slug}/erasure/cancel` | Löschabbruch, stellt vorherigen Zustand her | Verwaltung ∧ Leitung oder Plattform-Admin + Step-up | umgesetzt; §4.3 neu |

Fehler folgen NFR-006 (`ErrorResponse`, keine internen Details). Alle neuen Routen sind im Full-Modus registriert und im Light-Modus nicht eingebunden (außer `GET /tenants/{slug}/entitlements`, falls der Light-Modus die Mandanten-Routen einbindet).

---

## 15. Frontend

| Ort | Inhalt | Stand |
|---|---|---|
| Admin › Mandanten › Mandant | Zustand, Löschdatum (umgesetzt); **neu:** Plan (Auswahl), Verbrauch je Dimension als Fortschrittsbalken, Eigentümer, Billing-Kontakt, beim Sperren Pflichtauswahl Grund + optionale Notiz, Schaltfläche „Garten exportieren“ | teilweise — Plan, Verbrauch und Eigentümer umgesetzt (v1.2, `TenantPlanCard`); Billing-Kontakt, Sperrgrund und Export fehlen (Backend fehlt) |
| Admin › Pläne | Liste (DataTable) mit Anzahl Mandanten, Formular anlegen/ändern (react-hook-form + Zod, `FormActions`, `UnsavedChangesGuard`), Löschen mit `ConfirmDialog`; leeres Feld = „wie Instanz-Einstellung“ | umgesetzt (v1.2, `pages/admin/AdminPlansPage.tsx`, `components/admin/PlanFormDialog.tsx`) |
| Admin › Importe | Archiv hochladen, Vorschau nach der Vorprüfung (Herkunft, Signatur, Mitglieder), Archiv bestätigen, Mitglieder-Zuordnung je Zeile der Vorschau (bisherige Rolle vorausgewählt, ohne Adresse „wird pseudonymisiert“), Plan, Start, Fortschritt mit Phase, Fehler des letzten Laufs mit erneutem Start, Bericht, Hinweis auf eine abgelaufene Vorprüfung; Importliste (Datum, Herkunft, Zielgarten, hochladender und startender Admin, Zustand mit Phase, Fehlercode mit Einträgen, „Öffnen“; auf dem Smartphone als Karten; keine Mitglieder) | umgesetzt (#2138; Vorschau, Bestätigung und Start v1.13, #3140, `components/admin/TenantImportPreflight.tsx`; Importliste v1.15, F-33, `components/admin/TenantImportList.tsx`) |
| Garten-Einstellungen | Karte „Kontingente“ (für alle Mitglieder; §7.7), Abschnitt „Garten exportieren“ (Verwaltung ∧ Leitung), „Verantwortung übergeben“ und „Ansprechperson für den Betreiber“ (Verwaltung ∧ Leitung), Hinweis auf ein offenes Übergabeangebot (Ziel) | teilweise — Kontingente als eigener Tab umgesetzt (v1.2, `components/tenants/TenantQuotaCard.tsx`); Export, Übergabe und Ansprechperson fehlen |
| Fehlermeldungen | `ORGANIZATION_LIMIT_REACHED`, `EXPORT_ALREADY_RUNNING`, `OWNERSHIP_TRANSFER_NOT_ALLOWED`, Import-Codes mit verständlichem Text (i18n DE/EN) | teilweise — `ORGANIZATION_LIMIT_REACHED` und die Kontingent-Codes aus §7.2 umgesetzt (v1.2, `utils/entitlements.ts`, `useApiError`); Export-, Übergabe- und Import-Codes fehlen mit ihren Routen |

Alle Texte über i18n; Kontingentkarte auf dem Smartphone als Liste.

---

## 16. Abnahmekriterien

Status: **umgesetzt** (mit Testbeleg) oder **nicht implementiert**. Testart: U = Unit, I = Integration (ArangoDB), A = API, G = Guard, F = Frontend (vitest).

### 16.1 Lebenszyklus und Sperre

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-01 | Ein Mandant hat genau einen Zustand aus `TenantStatus`; nur `active` löst auf (REQ-024 AK-65). | I `test_inactive_tenant_resolution_reach.py` | umgesetzt |
| AK-02 | Pfad, `X-Active-Tenant` und MCP antworten für einen nicht aktiven Mandanten wie für einen unbekannten Kurznamen (gleiche Meldung). | U `test_path_tenant_oracle.py`, `test_active_tenant_header.py` | umgesetzt |
| AK-03 | Reaktivieren stellt den Zugriff jedes Mitglieds mit unveränderter Rolle wieder her. | I `test_inactive_tenant_resolution_reach.py` | umgesetzt |
| AK-04 | GIVEN ein API-Schlüssel mit `tenant_scope` auf Mandant M, WHEN M gesperrt ist, THEN antwortet jede tenant-gebundene Route mit demselben Status und derselben Meldung wie für einen unbekannten Mandanten; nach Reaktivieren wieder `200`. | A | nicht implementiert (Test fehlt) |
| AK-05 | GIVEN ein gesperrter Mandant, WHEN ein Plattform-Admin die Löschung plant und die Verwaltung sie abbricht, THEN ist der Mandant `suspended`, nicht `active`; `status_before_deletion` wird geleert. | U + I | nicht implementiert (Defekt §4.3) |
| AK-06 | GIVEN ein aktiver Mandant mit geplanter Löschung, WHEN abgebrochen wird, THEN ist er `active` (unverändert zu heute); ein Datensatz ohne `status_before_deletion` ergibt `active`. | U | teilweise (ohne Feld umgesetzt) |
| AK-07 | Jeder Eintrag im `beat_schedule` steht in genau einer der Listen `TENANT_WRITING_BEATS` / `TENANT_AGNOSTIC_BEATS`; ein neuer Beat ohne Einordnung lässt den Guard fehlschlagen. | G | nicht implementiert |
| AK-08 | Für jede Aufgabe aus `TENANT_WRITING_BEATS`: GIVEN je ein aktiver und ein gesperrter Mandant mit fälligen Daten, WHEN die Aufgabe läuft, THEN schreibt bzw. benachrichtigt sie nur für den aktiven (umfasst die sechs Beats aus §5.2). | U je Beat | teilweise (Pflege, Gießen, Benachrichtigung, Frost, drei Tank-Aufgaben umgesetzt: `test_care_beats_skip_closed_tenants.py` u. a.) |
| AK-09 | Aufbewahrungs- und Lösch-Beats verarbeiten Daten eines gesperrten Mandanten weiter (Frist läuft ab). | U | nicht implementiert (Test) |
| AK-10 | Sperren ohne `suspension_reason` → `422`, nichts geschrieben; mit Grund → Grund und Notiz am Mandanten, Audit `tenant_suspended` trägt den Code und nicht die Notiz; Reaktivieren leert beides. | U + A | nicht implementiert |
| AK-11 | Beim Sperren und Reaktivieren erhält jedes aktive menschliche Mitglied eine Mail ohne Grund und Notiz; ein Mailfehler lässt die Sperre bestehen. | U | nicht implementiert |
| AK-12 | Plattform-Mandant und Light-Mandant lassen sich weder sperren noch löschen (`403`). | U | umgesetzt |

### 16.2 Registrierung und Gründung

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-13 | `REGISTRATION_MODE` und `REGISTRATION_ALLOWED_DOMAINS` wirken nach REQ-023 §3.2d. | U `test_registration_mode.py`, I `test_registration_mode_reach.py`, A `test_registration_mode_api.py` | umgesetzt |
| AK-14 | GIVEN `TENANT_MAX_ORGANIZATIONS_PER_USER=2` und ein Konto mit zwei Organisationen (eine davon gesperrt), WHEN es eine dritte gründet, THEN `422 ORGANIZATION_LIMIT_REACHED`, nichts angelegt. | U `test_tenant_quotas_follow_the_plan.py`, A `test_plan_and_entitlement_routes.py`, I `test_v0091_tenant_plan_key.py` (Zählung ohne `deleted`) | umgesetzt (#2142) |
| AK-15 | GIVEN `TENANT_MAX_ORGANIZATIONS_PER_USER=0`, WHEN ein Konto `POST /tenants` aufruft, THEN `422 ORGANIZATION_LIMIT_REACHED`; ein Plattform-Admin legt weiterhin Organisationen an. | U `test_tenant_quotas_follow_the_plan.py` | umgesetzt (#2142; die Grenze sitzt nur in `TenantService.create_organization`, das allein `POST /tenants` ruft — eine Admin-Route zum Anlegen einer Organisation gibt es nicht, der Plattform-Admin ist also an nichts gebunden) |

### 16.3 Plan und Kontingente

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-16 | Nach der Migration trägt jeder Mandant `plan_key = "standard"`; der Plan `standard` existiert mit allen Limits `null` und `is_default: true`; die Migration ist idempotent. | I `test_v0091_tenant_plan_key.py` | umgesetzt (#2142) |
| AK-17 | Mit Plan `standard` und unveränderten Settings ist jede Ablehnung (Code, Status, Schwelle) dieselbe wie vor der Umstellung — die bestehenden Tests der sechs Prüfstellen bleiben unverändert grün. | U `test_entitlement_service.py` + bestehende Suiten | umgesetzt (#2142; drei KI-API-Suiten ersetzen zusätzlich die beiden Repository-Blätter des Dienstes, ihre Assertions sind unverändert) |
| AK-18 | Je Dimension aus §7.2: GIVEN ein Plan mit Limit n, WHEN die (n+1)-te Anlage versucht wird, THEN Ablehnung mit dem Code der Dimension; `null` übernimmt den Instanzwert; `0` bei Speicher/Fotos = unbegrenzt, bei KI = Budget aus. | U `test_entitlement_service.py`, `test_tenant_quotas_follow_the_plan.py` | umgesetzt (#2142) |
| AK-19 | Kein Modul unter `app/` außer `EntitlementService` und `config/settings.py` liest die Settings aus §7.2 (AST-Guard). Der Guard schlägt bei einem eingeschleusten direkten Lesezugriff fehl (Selbsttest). | G `test_quota_settings_are_read_by_the_entitlement_service.py`, `test_quota_checks_reach_the_entitlement_service.py` | umgesetzt (#2142) |
| AK-20 | Ein Plan mit `members` über `TENANT_MAX_MEMBERS_CEILING` → `422` beim Anlegen und Ändern; wirksam ist `min(max_members, plan.members ?? Obergrenze, Obergrenze)`. | U `test_entitlement_service.py`, `test_plan_service.py` | umgesetzt (#2142) |
| AK-21 | Senken eines Limits (Planwechsel oder Plan ändern) entfernt nichts; die nächste Anlage wird abgelehnt. | U `test_tenant_quotas_follow_the_plan.py`, `test_entitlement_service.py` | umgesetzt (#2142) |
| AK-22 | Plan löschen, der genutzt wird oder Default ist → `409`; Default wechseln setzt genau einen Default (Transaktion). | U `test_plan_service.py`, I `test_v0091_tenant_plan_key.py` | umgesetzt (#2142; eine AQL-Anweisung statt Transaktion) |
| AK-23 | Plan zuordnen und Plan ändern schreiben `tenant_plan_changed` bzw. `plan_changed`; ein Nicht-Admin erhält `403`; die Verwaltung eines Mandanten kann `plan_key` über keine Route setzen. | A `test_plan_and_entitlement_routes.py`, U `test_tenant_quotas_follow_the_plan.py` | umgesetzt (#2142) |
| AK-24 | `GET /tenants/{slug}/entitlements` liefert Plan, Limits und Verbrauch; `ai_calls_per_user_day.used` ist der eigene Verbrauch; `service_accounts` und `ai_tokens_per_tenant_day` fehlen für Nicht-Leitung; ein gesperrter Mandant antwortet wie ein unbekannter. | A `test_plan_and_entitlement_routes.py` | umgesetzt (#2142; der gesperrte Mandant über den Resolver `get_current_tenant`, AK-02) |
| AK-25 | Fehlt der referenzierte Plan, gelten die Limits des Default-Plans und `entitlement.plan_missing` wird geloggt; es wird nie unbegrenzt. | U `test_entitlement_service.py` | umgesetzt (#2142) |

### 16.4 Export und Import

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-26 | `POST /tenants/{slug}/exports` durch Verwaltung ∧ Leitung mit Step-up → `202`; ohne Step-up `401`; mit API-Schlüssel oder als Dienstkonto `403`; Gärtner/Beobachter und unbekannter Kurzname dieselbe `403`. | A `test_tenant_export_routes.py`, U `test_tenant_export_service.py` (Dienstkonto) | umgesetzt (#2138) |
| AK-27 | Export ist in `active` und `pending_deletion` möglich, für die Verwaltung nicht in `suspended`/`orphaned`; der Plattform-Admin exportiert in jedem Zustand außer `deleted`. | U `test_tenant_export_service.py` | umgesetzt (#2138) |
| AK-28 | Zweiter Export während eines laufenden → `409 EXPORT_ALREADY_RUNNING`; vierter innerhalb 24 h → `429`. | U `test_tenant_export_service.py` | umgesetzt (#2138) |
| AK-29 | Die Collections des Exports sind genau die des Mandanten-Löschinventars abzüglich der deklarierten Ausschlüsse (`excluded[]`, jeder mit Begründung); eine neue Inventar-Collection ohne Einordnung lässt den Guard fehlschlagen (Guard in beide Richtungen). | G `test_tenant_export_covers_the_inventory.py` | umgesetzt (#2138) |
| AK-30 | Das Archiv enthält keine E-Mail-Adresse, keinen Passwort-Hash, keinen API-Schlüssel-Hash, kein Einladungstoken, kein Integrationsgeheimnis und keine Zeile eines anderen Mandanten (Test mit zwei Mandanten und präparierten Geheimnissen). | I `test_tenant_export_roundtrip.py` | umgesetzt (#2138) |
| AK-31 | Jedes Feld einer Inventar-Collection, das auf `_key` endet (oder `_from`/`_to` ist), ist als mandanteninterne, globale oder Kontoreferenz deklariert (Guard). | G `test_tenant_export_covers_the_inventory.py`, U `test_tenant_import_engine.py` (Ablehnung zur Laufzeit) | umgesetzt (#2138) |
| AK-32 | Roundtrip: Export → Import in eine leere Datenbank → Export ergibt bis auf Schlüssel, Importzeitpunkt und Instanz-ID dieselben Daten. | I `test_tenant_export_roundtrip.py` | umgesetzt (#2138) |
| AK-33 | Import von Mandant A in eine Datenbank mit Mandant B ändert kein Dokument von B und überschreibt keinen Schlüssel. | I `test_tenant_export_roundtrip.py` | umgesetzt (#2138) |
| AK-34 | Fehlende globale Katalogeinträge → der Import endet `failed`/`IMPORT_MISSING_CATALOG_ENTRIES`, die Liste steht am Import-Datensatz (`failure_entries`, `missing_catalog_entries`), nichts geschrieben, kein Mandant; ein Fehler mitten im Import hinterlässt keinen Mandanten. (Bis v1.8 synchron `422` mit Liste.) | I `test_tenant_export_roundtrip.py` | umgesetzt (#2138; v1.9 asynchron, #3140) |
| AK-35 | Das Archiv läuft nach 72 Stunden ab (R-05) und ist danach nicht mehr ladbar (`410` oder `404`). | U `test_tenant_export_service.py` (`404`) | umgesetzt (#2138) |
| AK-36 | Jeder Export schreibt `tenant_export_requested` und mailt alle Verwaltungen des Mandanten. | U `test_tenant_export_service.py` | umgesetzt (#2138) |
| AK-47 | GIVEN TimescaleDB mit Messwerten zweier Mandanten auf **demselben** Sensorschlüssel und Zeilen ohne Mandant, WHEN Mandant A exportiert wird, THEN enthält `timeseries/readings.csv` genau A's Rohwerte und Stunden-/Tageswerte (sonst nichts), das Manifest führt Prüfsumme und Beschreibung und keinen Ausschluss `timescale:*`, die Signatur deckt den Teil; ohne TimescaleDB oder ohne Zeile fehlen Teil und Beschreibung; über der Größengrenze endet der Export `too_large` und der Lesevorgang ist geschlossen, bevor der Fehler eingesammelt wird; der Archivleser prüft Prüfsumme, Kompressionsrate und jede Zeile des Teils, ohne ihn zu behalten (v1.16; vorher entpackte er ihn nicht und der Import meldete `not_imported:timeseries/readings.csv`); seit v1.17 lehnt er Stunden- und Tageswerte mit einer Stichprobenzahl außerhalb 1 bis 2⁶³−1, einem `sensor_type` über 50 Zeichen oder einem Bucket abseits einer ganzen UTC-Stunde bzw. eines UTC-Tagesbeginns ab. | U `test_tenant_export_service.py` (`TestReadingsTravelAsAnOptionalPart`, `TestTheReaderChecksTheReadingsPart`), I `test_tenant_export_readings_timescale.py` | umgesetzt (#2138; Leser v1.16, #3140, F-16; v1.17, F-34) |
| AK-48 | GIVEN `TENANT_EXPORT_SIGNING_SECRET` gesetzt, THEN signiert und prüft der Dienst mit dem daraus abgeleiteten Schlüssel, ein unter dem JWT-Schlüssel signiertes Archiv ist `verified: false`; leer = Ableitung aus `JWT_SECRET_KEY` (unverändert); unter 32 Zeichen startet das Backend nicht (Wert nicht im Fehler); das Chart reicht den Schlüssel optional per `secretKeyRef` an Backend und Worker. | U `test_tenant_export_wiring.py`, Chart `assert_chart_contracts.sh` (#2138-Block) | umgesetzt (#2138) |
| AK-49 | `POST /api/v1/admin/platform/tenant-imports` nimmt einen Multipart-Body bis `TENANT_IMPORT_MAX_UPLOAD_MB` + 1 MiB an; jede andere Methode, jeder andere Pfad und jede Pfadvariante behält `STORAGE_MAX_FILE_SIZE_MB` + 1 MiB, ein Nicht-Multipart-Body 1 MiB; eine Grenze über `UPLOAD_SPOOL_BUDGET_MB` wird auf das Budget gesenkt (`413` statt `503`); die Grenze benennt die Route, die den Import bedient (Guard); Frontend-nginx und Ingress tragen die Grenze nur auf diesem Pfad. Mit den mitgelieferten Helm-Werten (v1.9) senkt das Budget die Grenze nicht: ein Archiv von 100 MiB wird angenommen, ein Body über 512 + 1 MiB mit `413` abgelehnt, die Meldung nennt die Grenze. | A `test_tenant_import_body_ceiling.py`, G `test_tenant_import_body_ceiling_names_the_route.py`, `test_proxy_body_limit.py`, Chart `assert_chart_contracts.sh` | umgesetzt (#2138; Standardwerte v1.9, #3140) |
| AK-50 | GIVEN ein Archiv, dessen Beet `template_key` und `soil_profile.substrate_key` auf Einträge zeigt, die weder im Archiv noch im Zielkatalog stehen, WHEN importiert wird, THEN läuft der Import durch, das wiederhergestellte Beet trägt keinen der beiden Schlüssel, der Bericht nennt `nulled_references ≥ 2`; AND ein Beet mit `template_key` einer im Ziel vorhandenen Systemvorlage behält den Schlüssel; AND ein fehlender `species`-Eintrag lehnt weiterhin mit `IMPORT_MISSING_CATALOG_ENTRIES` ab | I `tests/integration/test_tenant_export_roundtrip.py` (`test_a_bed_whose_template_and_substrate_are_gone_imports_with_the_references_cleared`) | umgesetzt (#2528) |
| AK-55 | GIVEN ein Archiv mit einem Datensatz, den eines der Datenmodelle seiner Collection nicht annimmt (ein Wert außerhalb des Wertebereichs, auch verschachtelt wie die Bodengefahr eines Beets; ein fehlendes Pflichtfeld; ein falscher Typ) oder einem `tenant.json` ohne Name, Kurzname oder Einstellungen bzw. mit einem Wert falschen Typs, WHEN der Import läuft, THEN nimmt der Upload es mit `202` an, und die Hintergrundprüfung endet `failed`/`IMPORT_DOCUMENT_INVALID`, bevor ein Mandant gegründet ist; kein Datensatz ist geschrieben, `failure_entries` nennt höchstens 200 Einträge `<Collection>/<Schlüssel>: <Feldpfad>` und nie den abgelehnten Wert (auch nicht in Log und Audit). AND ein unverändertes Archiv dieser Installation besteht die Prüfung, auch wenn Datensätzen später eingeführte Felder fehlen, und die Datensätze stehen danach so in der Datenbank, wie die Schlüsselzuordnung sie schreibt (neuer Schlüssel und Mandant, umgeschriebene oder geleerte Verweise, sonst die Werte des Archivs; §8.4 Schritt 3). AND die Laufzeit-Zuordnung Collection → Modelle entspricht der abgeleiteten, jede Ausnahme trägt eine Begründung, eine neue exportierte Collection ohne Entscheidung lässt den Guard fehlschlagen; Kanten werden nicht gegen ein Modell geprüft. | U `test_tenant_export_service.py` (`TestTheRunRefusesARowTheDataModelRejects`, `TestTheFoundingTakesTenantJsonAsStated`), `test_tenant_import_engine.py` (`TestTheDocumentCheck`, `TestTheTenantPartIsChecked`), G `test_tenant_export_covers_the_inventory.py` (`TestEveryArchivedDocumentIsModelChecked`), I `test_tenant_export_roundtrip.py`, F `TenantImportStatusCard.test.tsx`; manuell vor dem Merge: Lauf gegen den Export eines bestehenden Gartens (bestanden 2026-12-06) | umgesetzt (#3140) |
| AK-46 | GIVEN ein Zielplan mit Limit n für Mitglieder, Speicher oder Fotos je Pflanze, WHEN ein Archiv importiert wird, das mehr Konten abbildet (Eigentümer eingeschlossen), mehr Anhang-Bytes oder eine längere Galerie trägt, THEN lehnt der Start mehr Mitglieder synchron ab (`422 MEMBER_LIMIT_REACHED`, Datensatz bleibt startbar, v1.13), und der Lauf kehrt bei mehr Anhang-Bytes, einer längeren Galerie oder einem seit dem Start gesenkten Plan mit dem Code der Dimension (`MEMBER_LIMIT_REACHED`, `STORAGE_QUOTA_EXCEEDED`, `PHOTO_QUOTA_EXCEEDED`) nach `awaiting_start` zurück, bevor ein Mandant gegründet ist, auditiert `failed:<Code>` und behält den Upload (v1.13). Genau n wird angenommen; geteilte Objekte zählen einmal. (Bis v1.8 lehnte zusätzlich der Antrag synchron ab; v1.9 bis v1.12 endete der Lauf `failed` mit gelöschtem Upload.) | U `test_tenant_export_service.py` (`TestTheTargetPlansQuotasAreCheckedBeforeTheWrite`, `TestARefusedOrFailedStartLeavesTheRecordStartable`), `test_entitlement_service.py` (`require_for_new_tenant`), I `test_tenant_export_roundtrip.py` (`test_the_target_plans_member_limit_refuses_the_start_before_anything_is_written`, `test_the_target_plans_member_limit_counts_the_inactive_imported_members`) | umgesetzt (#2138; v1.9 nur im Lauf, #3140; v1.13 Mitglieder am Start, #3140) |
| AK-66 | (v1.16) GIVEN ein Archiv mit Rohwerten eigener Sensoren, Rohwerten eines Sensors, der nicht im Archiv steht, und Rohwerten vor dem Stichtag, WHEN es in eine Installation mit TimescaleDB importiert wird, THEN stehen die Rohwerte ab dem Stichtag (seit v1.17: ab der ersten vollen Stunde der Rohwert-Aufbewahrung) unter den neuen Sensorschlüsseln und dem neuen Mandanten, auch bei mehr Zeilen als die Zeilengrenze der Datensätze; der Bericht zählt `readings:raw`, `skipped:readings:raw:unknown_sensor`, `skipped:readings:raw:before_cutoff` (bis v1.16 nannte er zudem `not_imported:readings:hourly`/`…:daily`, seit v1.17 AK-67); der Stichtag folgt der wirksamen Retention-Policy; Stunden- und Tageswerte des neuen Mandanten stehen für den eingespielten Zeitraum, und ein Neuberechnen innerhalb der Aufbewahrungsfristen danach ändert keinen Wert irgendeines Mandanten. Eine falsche Prüfsumme des Teils beendet die Vorprüfung `failed`/`IMPORT_CHECKSUM_MISMATCH`. Ein Lauf, der danach scheitert (Rollback oder Aufräumlauf), hinterlässt keinen Messwert und ab dem Stichtag keine offene Vormerkung (seit v1.17-Review 2: davor bleiben die Vormerkungen der Überlappung offen wie nach einem gelungenen Import, §8.4 Schritt 7 „Fehlschlag“). Ohne TimescaleDB gelingt der Import mit `skipped:no_timeseries_database:timeseries/readings.csv`. | U `test_tenant_export_service.py` (`TestAWrongReadingsChecksumFailsThePreCheck`, `TestTheImportWritesTheRawReadings`), `test_tenant_readings_engine.py`, I `test_tenant_export_readings_timescale.py`, `test_timescale_delete_refreshes_its_period.py` | umgesetzt (#3140, F-16) |
| AK-67 | (v1.17) GIVEN ein Archiv, dessen Quelle ihre Stunden- und Tageswerte vollständig berechnet hat, mit Rohwerten, Stundenwerten, deren Rohwerte die Aufbewahrung entfernt hat, Stundenwerten am ersten Tag der Stundenwert-Aufbewahrung, Tageswerten älter als die Stundenwert-Aufbewahrung, Werten älter als die Fristen und Werten eines Sensors, der nicht im Archiv steht, WHEN es in eine Installation mit TimescaleDB importiert wird — eine mit einem Garten, dessen ältere Werte nur noch als Stunden- und Tageswerte bestehen, eine, deren Aggregate nur die Refresh-Policies gesehen haben, eine ohne Rohwert und eine leere —, THEN liefert die Messwert-Abfrage des neuen Mandanten jeden Stunden- und Tageswert innerhalb der Fristen genau einmal: die geschriebenen wie im Archiv, die gebildeten aus den eingespielten Daten (relative Abweichung höchstens 1e-9); der Bericht zählt `readings:hourly`/`…:daily`, `rebuilt:…` und jeden Grund; die Grenzen folgen den wirksamen Retention-Policies; kein Wert eines anderen Mandanten geht verloren, auch nicht direkt geschriebene Stunden- und Tageswerte ohne die Ebene darunter zwischen dem Ende der Rohwert-Aufbewahrung und dem Stichtag bzw. am ersten Tag der Stundenwert-Aufbewahrung; die Policy-Läufe danach ändern keinen Wert; der Lauf berechnet `sensor_hourly` nie vor dem Stichtag und `sensor_daily` nie vor dem Tag neu, ab dem Tageswerte gebildet werden. AND nach dem Löschen eines Sensors eines anderen Mandanten mit Rohwerten in der Überlappung und einem Neuberechnen beider Ebenen über das weiteste Fenster, das die Aufbewahrung zulässt (ein weiterer Import mit früherem Stichtag), stehen die Stunden- und Tageswerte des neuen Mandanten unverändert. AND kein Tageswert, den der Bericht als gebildet zählt, fehlt — auch nicht, wenn die Quelle Stundenwerte kürzer aufbewahrt oder das Ziel Rohwerte länger als Stundenwerte. AND die Stunden eines Gartens, der vor wenigen Stunden begann, überstehen einen neuen Messwert eines anderen Mandanten im Fenster der Refresh-Policy und deren Lauf. AND ein Lauf, der nach dem Schreiben scheitert (Rollback oder Aufräumlauf) — auch zwischen dem Neuberechnen der Stunden- und der Tageswerte —, hinterlässt keinen Stunden- oder Tageswert des neuen Mandanten, und kein Wert eines anderen Mandanten geht dabei verloren, auch kein direkt geschriebener ohne die Ebene darunter in der Überlappung. AND kein Tageswert, den der Bericht als gebildet zählt, fehlt, auch wenn die Rohwerte des Archivs vor den Stichtag reichen und es keine oder später beginnende Stundenwerte hat. AND kein Stunden- oder Tageswert ohne die Ebene darunter wird ins Fenster einer Refresh-Policy geschrieben (`in_refresh_window`), und die geschriebenen überstehen deren Läufe nach Messwerten anderer Mandanten. AND eine Tageswert-Policy ohne lesbares Alter lässt einen Import ohne Tageswerte gelingen. AND ein Aggregat mit `materialized_only = false`, mit anderen Spalten, mit anderer Bucket-Breite oder ein fehlendes beendet den Lauf, bevor ein Messwert geschrieben ist, und rollt den Garten zurück. AND eine Retention-Policy auf `sensor_daily` mit `drop_created_before` hindert das Löschen eines Sensors nicht. AND Export → Vorprüfung → Zuordnung per E-Mail → Start → erneuter Export ergibt bis auf Schlüssel, Importzeitpunkt und Instanz-ID dieselben Daten einschließlich der Sensor-Historie im Rahmen der Fristen (Rohwerte innerhalb der Rohwert-Aufbewahrung genau). | U `test_tenant_export_service.py` (`TestTheImportWritesTheArchivedBuckets`, `TestTheReaderChecksTheReadingsPart`), `test_tenant_readings_engine.py` (`TestTheLayerCutOffs`, `TestTheArchivedBuckets`, `TestTheRefreshAfterTheImport`), `test_observation_repository.py`, `test_aggregate_refresh.py`, I `test_tenant_export_readings_timescale.py` (F-34-Abschnitt) | umgesetzt (#3140, F-34) |

### 16.5 Eigentum und Billing-Kontakt

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-37 | Angebot an ein Mitglied ohne Leitung ∧ Verwaltung, an ein Dienstkonto oder für einen persönlichen Mandanten → `422`; ohne Step-up `401`. | U + A | nicht implementiert |
| AK-38 | Annahme durch das Ziel setzt `owner_user_key`; lag der Billing-Kontakt beim bisherigen Eigentümer, wechselt er mit; ein Ziel am Organisationslimit → `422 ORGANIZATION_LIMIT_REACHED`, nichts geändert. | U | nicht implementiert |
| AK-39 | Ein Angebot verfällt nach 7 Tagen, bei Zustandswechsel des Mandanten und wenn das Ziel Mitgliedschaft, Leitung oder Verwaltung verliert; eine Annahme danach → `422`. | U | nicht implementiert |
| AK-40 | Billing-Kontakt setzen (Verwaltung ∧ Leitung + Step-up) auf ein beliebiges aktives menschliches Mitglied; das Ziel erhält eine Mail; Ende seiner Mitgliedschaft setzt das Feld in derselben Operation auf `None`. | U + I | nicht implementiert |
| AK-41 | Kontolöschantrag des Eigentümers einer Organisation, die nach REQ-025 Regel 4 weiterbesteht: Eigentum geht an die neue bzw. dienstälteste Verwaltung mit Leitung über; nur ohne solche Person bleibt die Anonymisierung. | U + I | nicht implementiert |

### 16.6 Notfallverwaltung und Light-Modus

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-42 | Kontolöschantrag der letzten Verwaltung: dienstälteste Leitung übernimmt, sonst `orphaned` mit Löschfrist; eine verwaiste Organisation ist nicht abbrechbar (`422`). | U `test_erasure_settles_organisations_at_request.py`, I `test_erasure_orphaned_organisations.py` | umgesetzt |
| AK-43 | Im Light-Modus sind Plan- und Import-Routen nicht eingebunden; die Grenzen entsprechen den Instanzwerten. | A `test_plan_routes_follow_the_mode.py` | umgesetzt (Plan-Routen #2142; Export- und Import-Routen #2138, A `test_tenant_export_routes.py`) |

### 16.7 Ergänzungen zu Export und Frontend

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-44 | Überschreitet das Archiv die Exportgrenze — das kleinere aus `wirksam(storage_mb)` plus 10 % und der Importgrenze, bei unbegrenztem Kontingent die Importgrenze (v1.9) —, oder meldet das Dateisystem beim Schreiben `ENOSPC`, endet der Export mit `failed`/`too_large`, ohne ein Teilarchiv zum Download anzubieten; der Antrag zählt für das Tageslimit. Der Worker erhält vom Chart dieselbe Importgrenze wie das Backend. | U `test_tenant_export_service.py` (`TestTheExportStopsAtTheImportLimit`), Chart `assert_chart_contracts.sh` (#3140-Block) | umgesetzt (#2138; Importgrenze und ENOSPC v1.9, #3140) |
| AK-51 | Jedes Archiv, das ein Export als `completed` meldet, nehmen Archivleser, Datensatzprüfung (v1.14: Struktur, Zugehörigkeit, Verweise, Katalogeinträge, Dokumentprüfung gegen das Datenmodell) und Objektprüfung des Imports derselben Installation an (Messwerte und das Dekodieren der Bilder ausgenommen); würde eine ihrer Ablehnungen greifen (etwa ein gespeicherter Datensatz, den das Datenmodell nicht annimmt, Einträge, `manifest.json` oder `tenant.json` über 1 MiB, Tiefe, entpackte Größe, Datensatz-Bytes, Zeilen, Kompressionsrate, Zeilenlänge, JSON-Werte, ein Eintrag über der Objektgrenze, ein nie importierter Dateityp), endet der Export `failed`/`not_importable`, der Datensatz nennt die verletzte Grenze (`failure_detail`) und die betroffenen Einträge, kein Archiv wird gespeichert. | U `test_tenant_export_service.py` (`TestAnExportTheImportWouldRefuseIsNotImportable`, `TestAnExportWithARowTheDataModelRefusesIsNotImportable`) | umgesetzt (#3140, #3204) |
| AK-52 | Die Upload-Antwort lehnt nur aus Gründen ab, die ohne Öffnen des Archivs feststehen (u. a. Plattform-Admin-Rolle, Größe, Step-up; seit v1.13 außerdem ein nicht leeres `member_mapping` oder `plan_key`, die zum Start gehören — unbekannter Plan und Zuordnung entscheidet seitdem der Start, AK-60), und speichert dann weder Upload noch Datensatz; jedes andere Archiv, auch ein fehlerhaftes, wird mit `202` angenommen, ohne dass der Archivleser läuft. Scheitert die Prüfung im Worker (Vorprüfung), endet der Import `failed` ohne Mandanten, Statusabfrage und Statuskarte nennen Code und höchstens 200 Einträge (Bezeichner, nie Inhalte), der Upload ist gelöscht. | U `test_tenant_export_service.py` (`TestTheUploadDecidesOnlyWhatNeedsNoArchive`, `TestTheWorkerRefusesWhatTheArchiveHolds`), A `test_tenant_export_routes.py` (`test_the_upload_refuses_a_mapping_or_a_plan`), I `test_tenant_export_roundtrip.py`, F `TenantImportStatusCard.test.tsx` | umgesetzt (#3140) |
| AK-53 | Lehnt der Upload wegen fehlender Plattform-Admin-Rolle (an der Route oder im Dienst), wegen der Größe oder wegen fehlender, falscher oder gesperrter Bestätigung ab, steht `tenant_import_requested` mit `refused:<Code>` und dem Konto im Sicherheits-Audit; ebenso jede Ablehnung von Bestätigung und Start (v1.13, mit dem SHA-256 des Archivs); eine unangemeldete Anfrage und ein `413` der Body-Grenze schreiben keinen Eintrag (benannte Grenze). | U `test_tenant_export_service.py` (`TestEarlyRefusalsAreAudited`, `TestNamesAndStartNeedAnOwnFreshConfirmation`, `TestARefusedOrFailedStartLeavesTheRecordStartable`), A `test_tenant_export_routes.py` (`test_a_member_who_is_no_platform_admin_is_403_and_audited`) | umgesetzt (#3140) |
| AK-54 | Mit den mitgelieferten Helm-Werten gelingen Export und anschließender Import eines Archivs von rund 500 MiB mit realistischer Objektzahl (einige Hundert Fotos von je rund 1 MiB); der importierte Garten ist danach aktiv, kein Pod wird wegen Speicher- oder Plattenmangels beendet. Dauerhaft geprüft: `/tmp` von Backend und Worker liegt nicht im Arbeitsspeicher und fasst ein Archiv an der Importgrenze (Worker: zwei gleichzeitige Läufe), das Spool-Budget senkt die Importgrenze nicht, das Speicherlimit des Backends ist 2 GiB, das des Workers (auch des Bulk-Workers mit `dedicatedQueues`) fasst zwei gleichzeitige Importe an der Importgrenze, 2 × (Importgrenze + 700 MiB) + 512 MiB — mit den mitgelieferten Werten 3 GiB (v1.10). | Chart `assert_chart_contracts.sh` (#3140-Block); Handlauf nach Runbook „Handlauf mit rund 500 MiB“ (`workflow_dispatch`, nur Betreiber) | teilweise (#3140: Chart-Werte umgesetzt; Handlauf offen, darf nur bestanden schließen) |
| AK-45 | Die Garten-Einstellungen zeigen jedem Mitglied die Kontingentkarte mit Plan und Verbrauch (§7.7, ohne Dienstkonten und Tokens für Nicht-Leitung); die Admin-Seite eines Mandanten zeigt Plan, Verbrauch, Eigentümer und Billing-Kontakt; das Sperren verlangt einen Grund; die Plan-Pflege nutzt DataTable, Formular mit `FormActions`/`UnsavedChangesGuard` und `ConfirmDialog`. Alle Texte DE/EN. | F `AdminPlansPage.test.tsx`, `TenantPlanCard.test.tsx`, `TenantQuotaCard.test.tsx`, `usePlanCatalogue.test.tsx`, `useTenantEntitlements.test.tsx`, `entitlements.test.ts`, `TenantCreateOrganizationLimit.test.tsx`, a11y `adminPlans.a11y.test.tsx` | teilweise (v1.2: Kontingentkarte, Plan, Verbrauch, Eigentümer und Plan-Pflege umgesetzt; Billing-Kontakt und Pflichtgrund beim Sperren fehlen, weil das Backend sie noch nicht hat — §5.3, §9.2) |

### 16.8 Vorprüfung, Bestätigung und Start (v1.13, F-17)

| AK | Kriterium | Test | Stand |
|---|---|---|---|
| AK-56 | GIVEN ein Archiv, WHEN ein Plattform-Admin es mit Step-up hochlädt, THEN antwortet der Upload `202` mit `status: pending` und `verified: null`; die Vorprüfung im Worker setzt den Datensatz auf `awaiting_start` mit Herkunft (`source_name`, `source_slug`), `verified` und Mitgliedervorschau (Archiv-Schlüssel, Anzeigename, Rolle, Zusatzberechtigungen), und es gibt keinen Mandanten, bis jemand startet; eine zweite Zustellung der Aufgabe ändert nichts; Vorschautexte sind druckbar und auf 256 Zeichen gekürzt, ein Mitgliedsschlüssel, den die Vorschau verändern müsste, lehnt die Vorprüfung mit `IMPORT_FORMAT_UNSUPPORTED` ab; Anzeigenamen stehen weder im Log noch im Audit. AND ein Upload mit nicht leerem `member_mapping` oder `plan_key` → `422`. AND die Import-Seite zeigt die Vorschau, sobald die Abfrage die abgeschlossene Vorprüfung findet. | U `test_tenant_export_service.py` (`TestThePreCheckShowsTheArchiveAndFoundsNothing`, `test_a_member_key_the_preview_would_alter_is_refused_in_the_precheck`), A `test_tenant_export_routes.py` (`test_the_upload_refuses_a_mapping_or_a_plan`), I `test_tenant_export_roundtrip.py`, F `AdminTenantImportsPage.test.tsx`, `TenantImportStatusCard.test.tsx` | umgesetzt (#3140) |
| AK-57 | GIVEN ein vorgeprüftes Archiv, THEN startet der Hochladende bis 59 Minuten nach dem Step-up des Uploads ohne erneuten Step-up und ohne erneuten Upload; nach 61 Minuten und für jeden anderen Plattform-Admin ohne eigene Bestätigung liefert `GET` weder Namen noch Herkunft (nur `member_count`), und der Start antwortet `401 IMPORT_CONFIRMATION_REQUIRED`. `POST …/confirm` mit Faktoren für `step_up_target` gewährt Namen, Herkunft und Start für eine Stunde, auch einem Konto ohne Passwort mit einem für dieses Archiv gemailten Code; eine fehlgeschlagene Bestätigung gewährt nichts und steht als `refused:<Code>` im Audit; außerhalb `pending`/`validating`/`awaiting_start` → `409 IMPORT_NOT_STARTABLE`; eine Bestätigung verschiebt den Zwischenablauf nicht; der Lauf lehnt einen seit der Bestätigung veränderten Upload mit `IMPORT_CHECKSUM_MISMATCH` ab. Die Oberfläche bestätigt gegen das Ziel des Datensatzes (nicht gegen eine Datei) und öffnet bei `401 IMPORT_CONFIRMATION_REQUIRED` die Bestätigung, ohne die Sitzung zu erneuern oder abzumelden. | U `test_tenant_export_service.py` (`TestTheConfirmingAdminStartsWithinTheHour`, `TestNamesAndStartNeedAnOwnFreshConfirmation`, `TestAConfirmationIsNoActivity`), A `test_tenant_export_routes.py` (`test_the_record_names_the_step_up_target_and_hides_names_without_an_own_confirmation`, `test_confirm_then_start_by_another_admin`, `test_the_new_routes_carry_the_imports_rate_limit`), F `AdminTenantImportsPage.test.tsx`, `TenantImportStatusCard.test.tsx`, `AuthProvider.test.tsx`, `adminTenantImports.test.ts`, `tenantImport.test.ts` | umgesetzt (#3140) |
| AK-58 | GIVEN Admin A lädt hoch, Admin B bestätigt und startet, THEN nennt `tenant_imported` B als Akteur, B ist Eigentümer, wenn kein zugeordnetes Mitglied Leitung mit Verwaltung erhält, ein gescheiterter Lauf wird `failed:<Code>` mit B auditiert, und der Datensatz nennt A als `requested_by_user_key` und B als `started_by_user_key`. | U `test_tenant_export_service.py` (`TestTheStarterIsTheActingAdmin`), A `test_tenant_export_routes.py` (`test_confirm_then_start_by_another_admin`) | umgesetzt (#3140) |
| AK-59 | Rolle und Zusatzberechtigungen der angelegten Mitgliedschaften sind die der Start-Anfrage, nie die aus `members.jsonl`; der Start-Body lehnt unbekannte Felder ab. Die Import-Seite belegt je Mitglied der Vorschau eine Zeile mit der bisherigen Rolle und den Zusatzberechtigungen vor, sendet nur Zeilen mit Adresse, lehnt ein doppelt zugeordnetes Konto vor dem Senden ab, markiert bei `422 IMPORT_MEMBER_NOT_FOUND` genau die betroffenen Zeilen und kennzeichnet Mitglieder ohne Adresse vor dem Start als „wird pseudonymisiert“. | U `test_tenant_export_service.py` (`TestTheRoleIsTheStartsNeverTheArchives`), A `test_tenant_export_routes.py` (`test_a_start_with_an_unmappable_row_is_422_row_exact`, `test_the_start_body_refuses_unknown_fields`), F `AdminTenantImportsPage.test.tsx`, a11y `adminTenantImports.a11y.test.tsx` | umgesetzt (#3140) |
| AK-60 | Lehnt der Start ab (unbekannter Plan, eine nicht zuordenbare Zeile, mehr Mitglieder als der Plan zulässt), entsteht kein Mandant, `refused:<Code>` mit dem Hash steht im Audit, der Datensatz bleibt `awaiting_start`. Scheitert ein gestarteter Lauf (Fehler beim Schreiben, Speicher- oder Fotokontingent, ein seit dem Start deaktiviertes Konto `IMPORT_MEMBER_NOT_FOUND`, ein Startender ohne Plattform-Admin-Rolle `FORBIDDEN`), entsteht kein Mandant, der Datensatz wartet wieder `awaiting_start` mit `failure_reason`, der Upload bleibt, und derselbe Datensatz startet erneut ohne neuen Upload; ein halber Mandant hält ihn `cleanup_pending`, bis der stündliche Lauf ihn gelöscht hat. Nimmt die Warteschlange den Start nicht an, `503 IMPORT_DISPATCH_FAILED`, und der Datensatz wartet wieder. Von zwei gleichzeitigen Starts läuft genau einer. Die Statuskarte erklärt den Fehler des letzten Laufs und bietet den erneuten Start an. | U `test_tenant_export_service.py` (`TestARefusedOrFailedStartLeavesTheRecordStartable`, `TestTheRunChecksTheAccountsAgain`, `TestAStartTheBrokerRefusedWaitsAgain`), A `test_tenant_export_routes.py` (`test_a_start_with_an_unmappable_row_is_422_row_exact`), I `test_tenant_export_roundtrip.py` (`test_the_target_plans_member_limit_refuses_the_start_before_anything_is_written`), F `AdminTenantImportsPage.test.tsx`, `TenantImportStatusCard.test.tsx` | umgesetzt (#3140) |
| AK-61 | (v1.15, ersetzt den Zwischenablauf aus v1.13) Ein Datensatz in `awaiting_start` bleibt 24 Stunden ab dem Upload startbar, auch wenn er länger als sechs Stunden ohne Aktivität wartet oder ein Lauf gescheitert ist; der Sechs-Stunden-Lauf erfasst ihn nicht. Ab 24 Stunden lehnen Start und Bestätigung `409 IMPORT_NOT_STARTABLE` ab, und der stündliche Lauf setzt ihn auf `expired`, löscht den Upload (eine gescheiterte Löschung wiederholt der nächste Lauf), leert Mitgliedervorschau und Bestätigungen und behält Herkunft und den Fehler des letzten Laufs. Ein Datensatz in `pending`, `validating` oder `queued` ohne Aktivität seit sechs Stunden endet weiter `failed`/`IMPORT_ABANDONED`; der Lauf übernimmt nur einen Datensatz, der seit dem Lesen weder gestartet wurde noch ein Lebenszeichen gab, und ein Lauf, der seinen Datensatz verloren hat, schreibt nichts mehr und gründet nicht. | U `test_tenant_export_service.py` (`TestAPreCheckWaitsTwentyFourHoursFromItsUpload`, `TestTheSweepTakesOnlyARecordNobodyRevived`, `TestAConfirmationIsNoActivity`), I `test_tenant_import_list_and_expiry.py` (`test_the_stale_sweep_never_takes_a_waiting_precheck`, `test_the_expiry_takes_a_waiting_precheck_by_its_upload_and_a_pending_deletion`), `test_retention_instant_comparisons.py` (`tenant_import.list_expiry_due`), F `TenantImportStatusCard.test.tsx` | umgesetzt (#3140, F-33) |
| AK-62 | Die Kontolöschung setzt am Import-Datensatz `started_by_user_key`, die eigenen Elemente von `confirmations[]` (`confirmed_by_user_key`) und `member_preview[]` (`user_key`, mit geleertem `display_name`) auf `_anonymized` und lässt die Elemente anderer Konten unverändert; eine Listenregel, die umbenennt oder tiefer greift, wird abgelehnt; Guard R6 kennt die drei Felder. Der Art.-15-Export führt die vom Konto gestarteten Importe. | U `test_erasure_executor.py` (`TestAKeyInAListOfObjects`), `test_privacy_engines.py` (Feldpfade der Listenregeln), I `test_account_erasure_reach.py`, Guard `scripts/check_privacy_inventory.py` | umgesetzt (#3140); die Art.-15-Quelle hat keinen eigenen Test |
| AK-63 | (v1.15) `GET /admin/platform/tenant-imports` listet jedem Plattform-Admin als Person alle Datensätze, neueste zuerst und seitenweise, mit Datum, Herkunft (Name, Kurzname), Zielmandant, hochladendem und startendem Admin, Zustand, Fehlercode und Einträgen — nie Mitglieder, auch nicht mit eigener Bestätigung; ein Mitglied ohne Plattform-Admin-Rolle und ein API-Schlüssel erhalten `403`, im Light-Modus gibt es die Route nicht. Eine Vorprüfung, die am Archiv scheitert (auch `IMPORT_DOCUMENT_INVALID`), steht als `failed` mit Code und Einträgen in der Liste; eine Ablehnung vor dem Speichern (Rolle, Größe, Bestätigung) legt keinen Datensatz an und steht nur im Audit; ein `413` der Körpergrenze und eine Anfrage ohne Anmeldung hinterlassen weder Datensatz noch Audit. Die Import-Seite zeigt die Liste (Karten auf dem Smartphone) und öffnet einen Eintrag in der Statuskarte. | U `test_tenant_export_service.py` (`TestTheListShowsEveryRecordWithoutMemberNames`, `TestArchiveErrorsAreListedRefusalsBeforeStorageAreNot`), A `test_tenant_export_routes.py` (`test_the_list_names_source_admins_and_state_and_never_a_member`, `test_the_list_shows_a_failed_precheck_with_code_and_entries`, `test_the_list_is_paginated`, `test_the_list_refuses_a_member_who_is_no_platform_admin_and_an_api_key`, `test_an_unauthenticated_import_writes_no_audit_entry`, `test_a_body_above_the_import_ceiling_is_413_before_any_account_is_known`), I `test_tenant_import_list_and_expiry.py` (`test_the_list_pages_newest_upload_first`), F `AdminTenantImportsPage.test.tsx`, `adminTenantImports.a11y.test.tsx` | umgesetzt (#3140, F-33) |
| AK-64 | (v1.15) Ein Lauf nennt in `phase` seinen Schritt: `validating` ab der Übernahme durch den Worker, `writing`, sobald er den Zielmandanten benennt, `readings`, solange er Messwerte schreibt und neu berechnen lässt (v1.16); am Ende und bei der Rückkehr nach `awaiting_start` ist `phase` leer. Liste und Statuskarte zeigen die Phase eines laufenden Imports. | U `test_tenant_export_service.py` (`TestARunningImportShowsItsPhase`), F `AdminTenantImportsPage.test.tsx`, `TenantImportStatusCard.test.tsx` | umgesetzt (#3140, F-33) |
| AK-65 | (v1.15) Die Mitgliedervorschau ist leer, sobald der Import `completed` oder `expired` endet, ist bei einer am Archiv gescheiterten Vorprüfung nie gefüllt und bleibt bei einem gescheiterten, wieder startbaren Lauf; R-40 löscht `completed`, `failed` und `expired` 30 Tage nach ihrem Ende (`expired` erst ohne Upload), nie einen wartenden Datensatz. | U `test_tenant_export_service.py` (`TestTheMemberPreviewEndsWithTheRecord`, `TestTheOriginStaysForTheList`), I `test_tenant_import_list_and_expiry.py` (`test_the_purge_takes_every_ended_record_30_days_after_its_end`), `test_retention_instant_comparisons.py` | umgesetzt (#3140, F-33) |

---

## 17. Abhängigkeiten

### Abhängig von

| REQ/NFR | Bezug |
|---|---|
| REQ-023 v1.50 | Registrierungsmodus §3.2d, Step-up §3.9 (drei neue Aktionen, §12.1), Plattform-Admin §5a |
| REQ-024 v1.35 | Mandant, Zustände (AK-48, AK-52, AK-56, AK-65), Mitgliederlimit (AK-64), Löschinventar (AK-16), INV-1 |
| REQ-025 v1.39 | Kontolöschung §3.1.3 Regel 2/4 (Ergänzung Eigentum §9.1, dort vermerkt), persönlicher Export |
| REQ-049 v1.14 | Leitung, Verwaltung, Technik; `owner_user_key` ohne Recht |
| REQ-031 v2.6 | KI-Tagesbudgets §3 |
| REQ-034 v1.4 | Fotos je Pflanze |
| REQ-027 v1.8 | Light-Modus |
| NFR-001 | `EntitlementService` in der Business-Schicht, Plan-Repository hinter Interface |
| NFR-006 | Fehlerformat |
| NFR-011 v1.43 | R-01b (Gnadenfrist), R-05 (Export-Archive), R-38 (Audit), R-39 (Übergabe-Angebote), R-40 (Export-/Import-Anträge) |
| NFR-012 v1.2 | §10.3 Kontingent-Tabelle (aus diesem Dokument abgeleitet) |
| NFR-013 v1.12 | §5.1 Upload-Pipeline (Speicherkontingent, Import-Objekte) |

### Wird benötigt von

| Vorhaben | Bezug |
|---|---|
| #2142 (MT-049) | §7, §13.1/§13.2, AK-16 … AK-25 |
| #2138 (MT-042) | §8, §13.3, §13.5, §13.6, AK-26 … AK-36, AK-44, AK-46 … AK-49 |
| #3140 (Rest von #2138, R-19, Feature F-15) | §8.3, §8.4, §13.3, §13.5, §13.6, AK-34, AK-44, AK-46, AK-49, AK-51 … AK-54 |
| #3140 (R-19, Feature F-17) | §8.2, §8.4, §12.1, §12.3, §13.5, §14, §15, AK-46, AK-52, AK-53, AK-56 … AK-62 |
| #3140 (R-19, Feature F-33) | §8.4 Schritt 5, §12.1, §12.3, §13.5, §14, §15, AK-61, AK-63 … AK-65 |
| #3204 | §8.3, §13.3, AK-51 |
| #2528 (Gruppe `2026-10-29-delete-cascades`) | §8.4 Schritt 1 und 3, AK-50 |
| künftiges Billing-Requirement | §11 |
| NFR-013 O-03 | beantwortet durch §7 und NFR-012 §10.3 |

---

## 18. Scope-Abgrenzung

**In Scope:** Zustände und Übergänge (Zusammenführung), Suspendierungs-Semantik inkl. Hintergrundjobs, Sperrgrund und Benachrichtigung, Organisationslimit als Setting, Plan-Katalog mit Kontingenten, `EntitlementService`, Kontingent-Anzeige, Mandanten-Export und -Import mit Schlüssel-Neuvergabe, Eigentümerwechsel, Billing-Kontakt, dokumentierter Billing-Anknüpfungspunkt.

**Nicht in Scope:**

- Preise, Rechnungen, Zahlungsanbieter, Steuern, Testphasen, Selbstbedienung beim Planwechsel, automatische Sperre bei Zahlungsverzug (§11)
- Feature-Freischaltungen je Plan (§7.1; Module regelt REQ-042)
- Neue Grenzen für Sensoren und API-Schlüssel (§7.2)
- Zusammenführen eines Imports in einen bestehenden Mandanten
- Import durch die Mandanten-Verwaltung selbst
- Wiedereinführung eines Notfall-Admins (REQ-023 §5a.5 gestrichen)
- Hierarchische Mandanten, Untergruppen (REQ-024 §8)

---

## 19. Entscheidungen und offene Punkte

### 19.1 Getroffene Entscheidungen dieses Entwurfs (überstimmbar)

| Nr. | Entscheidung | Begründung | Alternative |
|---|---|---|---|
| E-01 | Default-Plan heißt `standard` (nicht `free` wie in Issue und Audit) und hat alle Limits `null` = Instanzwert | Betreiberentscheidung; „free“ suggeriert ein Preismodell, das es nicht gibt; `null` hält jede Umgebungsvariablen-Anpassung eines Betreibers wirksam | `standard` mit festen Zahlen (verliert Betreiber-Overrides) |
| E-02 | Abbruch einer Löschung stellt den Zustand **vor** der Löschung her (§4.3) | schließt den gemessenen Ausweg aus einer Sperre | Abbruch für die Verwaltung verbieten, wenn ein Admin gelöscht hat |
| E-03 | Mitglieder werden bei Sperre und Reaktivierung per Mail informiert, ohne Grund | „Garten kommentarlos weg“ ist für Mitglieder nicht verständlich; Mail an Mitglieder ist kein Orakel | keine Mail (heutiger Stand, REQ-023 §5a.5 „erscheint nicht“) |
| E-04 | `organizations_per_user` ist ein Instanz-Setting, keine Plan-Dimension; `0` = keine Selbstgründung | das Limit hängt am Konto, Pläne hängen am Mandanten | Plan des persönlichen Mandanten bestimmt das Limit |
| E-05 | Pläne enthalten in v1.0 nur Kontingente, keine `features` | ein Feature-Feld ohne Leser wäre inert | `features: set[str]` mit FeatureGuard (MT-049) |
| E-06 | Ablehnungscodes und Status bleiben je Dimension (409/422/429), kein `402` und kein Sammelcode | kein Billing; Clients und Tests hängen an den Codes | `402 ENTITLEMENT_EXCEEDED` |
| E-07 | Plan zuordnen und ändern ohne Step-up, mit Audit | sperrt niemanden aus, löscht nichts (§7.5) | Step-up wie `admin_tenant_update` |
| E-08 | Export durch Verwaltung ∧ Leitung mit Step-up; Import nur durch den Plattform-Admin, immer als neuer Mandant | Import schreibt beliebige Dokumente; Zusammenführen ist nicht beherrschbar | Self-Service-Import in einen leeren eigenen Mandanten |
| E-09 | Export-Archiv ohne E-Mail-Adressen und Geheimnisse; Mitglieder nur mit Schlüssel, Anzeigename, Rolle | Datenminimierung; Konten gehören nicht dem Mandanten | E-Mail-Adressen für die Zuordnung beim Import mitnehmen |
| E-10 | Eigentum nur an Leitung ∧ Verwaltung, mit Annahme durch das Ziel; Billing-Kontakt an jedes menschliche Mitglied ohne Annahme, mit Mail | Eigentum ist Verantwortung und braucht Zustimmung; der Kontakt ist nur eine Adresse | Billing-Kontakt ebenfalls mit Annahme |

### 19.2 Offene Punkte

| Nr. | Frage | Empfehlung | Entscheider |
|---|---|---|---|
| O-01 | Ist das **Konto** der letzten Verwaltung einer Organisation gesperrt (nicht gelöscht), verwaltet niemand die Organisation. INV-1 zählt nur lebende Konten. Soll der Plattform-Admin dann einer bestehenden Leitung die Verwaltung geben dürfen (eng begrenzt: nur ohne aktive Verwaltung, Step-up, Audit, Mail an Mitglieder)? | ja, als eng begrenzte Ausnahme — oder bewusst „Konto reaktivieren“ als einziger Weg | Betreiber |
| O-02 | Soll ein Export während `pending_deletion` auch für Gärtner/Beobachter möglich sein (Art.-20-Fenster für gemeinsame Daten)? | nein; der persönliche Export deckt ihre eigenen Daten | Betreiber + Datenschutz |
| O-03 | Gilt für Archive, die eine Verwaltung herunterlädt, eine eigene DSFA-Notiz (Standortkoordinaten aller Mitglieder verlassen die Installation)? | ja, Ergänzung im DSFA-Abschnitt von REQ-025 bei Umsetzung | Datenschutz |

---

## 20. Umsetzungsreihenfolge

| Schritt | Inhalt | AK | Issue |
|---|---|---|---|
| 1 | Abbruch stellt vorherigen Zustand her (§4.3) — Sicherheitsdefekt, unabhängig vom Rest | AK-05, AK-06 | neues Issue |
| 2 | Beat-Klassifikation und Lückenschluss (§5.2), API-Key-Negativtest | AK-04, AK-07 … AK-09 | neues Issue |
| 3 | Sperrgrund und Mitglieder-Mail | AK-10, AK-11 | neues Issue |
| 4 | Plan-Collection, Migration, `EntitlementService`, Organisationslimit-Setting | AK-14 … AK-25 | #2142 (umgesetzt, v1.1; Frontend v1.2) |
| 5 | Eigentümerwechsel, Billing-Kontakt, Eigentum bei Kontolöschung | AK-37 … AK-41 | neues Issue |
| 6 | Export (Inventar-Deckung, Archiv, Ablauf) | AK-26 … AK-30, AK-35, AK-36, AK-44 | #2138 |
| 7 | Import mit Schlüssel-Neuvergabe, Kontingente des Zielplans | AK-31 … AK-34, AK-46 | #2138 |
| 8 | Frontend (§15) | AK-45 | mit den Schritten — Plan-Teil umgesetzt (v1.2) |
