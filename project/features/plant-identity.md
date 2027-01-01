---
id: F-39
title: Pflanzenprofil anlegen und verwalten
status: in_progress
roadmap_item: R-24
sprint: 14
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: prior-art
    target: src/backend/app/core/permissions.py
    resolution: proceed
    evidence: permissions.py:126-162 — _PLANT_DOMAIN already grants viewer READ, grower/lead CREATE+UPDATE, lead DELETE; auth.py:774 gates on the action
    rationale: The §21 PlantIdentity row equals the existing plant-domain pattern; add SOCIAL to _PLANT_DOMAIN and pin it with the planned guard instead of a separate grant block.
  - kind: prior-art
    target: src/backend/app/domain/services/step_up_service.py
    resolution: proceed
    evidence: step_up_service.py:152-188 closed Literal, :212 TARGETED_ACTIONS; test_step_up_targets_are_bound.py:42-43 pins the call-site count; frontend guard stepUpActionsHaveASurface.test.ts:4-22
    rationale: A new action must decide TARGETED_ACTIONS (target = identity key) and bump the pinned count; the frontend union entry needs a dialog, which only F-43 delivers.
  - kind: prior-art
    target: src/backend/tests/unit/guards/test_tenant_unique_indexes_are_scoped.py
    resolution: proceed
    evidence: guard :16-22, :48 — a unique index without tenant_key on a tenant-bearing collection must be in DECLARED with a reason
    rationale: Instance-wide unique public_slug and unique sparse plant_instance_key (REQ-055:1195) both need a DECLARED entry.
  - kind: prior-art
    target: src/backend/app/domain/engines/tenant_export_engine.py
    resolution: proceed
    evidence: tenant_export_engine.py:437 REDACTED_FIELDS, :441-452 secret-name guard; tenant_import_engine.py:314-340 pure remap, only 'sites' special-cased (:332)
    rationale: Token and slug_history can leave via REDACTED_FIELDS; 'arrives as internal with a freshly checked address' needs a database lookup the pure import engine has no seam for.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-PI-014
    resolution: proceed
    evidence: REQ-055:334 (v1.5 wording) 'Ein Import in eine andere Kamerplanter-Instanz ist nicht im Scope dieser Version (O-09)'; no mention of REQ-055 or plant_identities in REQ-056*
    rationale: Operator decision 2026-12-26 overrides; PS-PI-014 and O-09 were aligned in v1.6 together with this run.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md §9.5
    resolution: proceed
    evidence: REQ-055:368 tombstone keeps public_slug, slug_history, tenant_key, deleted_at, former_plant_instance_key and lives until deleted_at+90d AND no slug_history entry is valid
    rationale: acceptance-5 said only the address stays, for 90 days; after a redirect change the block can last up to twelve months. Wording fixed.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SEC-034
    resolution: proceed
    evidence: REQ-055:1328 POST accepts all §9.2 fields incl. avatar_attachment_id; REQ-055:1006 every attachment_id is resolved at the anchor; the same-plant check is F-41 acceptance-5
    rationale: Between F-39 and F-41 the avatar field would be writable without the same-plant check; F-39 refuses avatar/header until F-41.
  - kind: prior-art
    target: src/backend/app/data_access/arango/collections.py
    resolution: proceed
    evidence: collections.py:261 security_audit_log exists; no social_audit_events in app/; REQ-055:2003 lists social_audit_events under wave 3
    rationale: acceptance-7 writes the audit in sprint 14; F-39 is the first writer, creates the collection and inherits its erasure/export classification.
  - kind: prior-art
    target: src/backend/tests/unit/guards/test_quota_checks_reach_the_entitlement_service.py
    resolution: proceed
    evidence: guard :1-22 — every check of a limited resource decides through EntitlementService; REQ-055:1080 AB-02 counts SOCIAL_MAX_IDENTITIES_PER_TENANT (50) as the mass-creation countermeasure
    rationale: 'Bears on the open question: creation lives in F-39 and AB-02 applies from wave 2; the cap probably has to be an entitlement dimension.'
---

## Description

Eine Pflanze hat heute einen internen Namen, Fotos und einen Verlauf, aber
nichts, was sich nach außen zeigen ließe. Es gibt kein Profil und keine
Adresse, unter der andere sie finden könnten.

Nach dieser Änderung kann ein Gärtner einer Pflanze ausdrücklich ein Profil
geben: einen Anzeigenamen, eine Beschreibung, „Seit …“, ein Profilbild und eine
Adresse. Keine Pflanze bekommt von allein ein Profil. Ein neues Profil ist
zunächst nur im eigenen Garten sichtbar. Die Adresse ist in der ganzen
Installation einmalig; wird sie geändert, leitet die alte auf Wunsch ein Jahr
lang weiter. Beobachter lesen das Profil, Gärtner und Leitung legen es an und
ändern es, löschen kann es nur die Leitung, auch ein vom Betreiber gesperrtes. Verlässt die Pflanze den Bestand,
wandert das Profil ins Archiv; wird sie gelöscht, verschwindet auch das Profil.

Dieses Feature liefert das Profil selbst und seine Regeln. Die Oberfläche
dazu kommt mit F-43, die öffentliche Seite mit F-42.

## Acceptance criteria

- [x] **acceptance-1** Ein Profil entsteht nur durch eine ausdrückliche Aktion an genau einer Pflanze; es ist danach „Nur ich und mein Haushalt“ sichtbar, aktiv und trägt eine vorgeschlagene, in der ganzen Installation einmalige Adresse. Eine Pflanze hat höchstens ein lebendes Profil, ein Garten höchstens 50 Profile (vom Betreiber einstellbar), und keine Migration legt Profile an. Profil- und Titelbild nimmt das Profil erst mit F-41 an; bis dahin werden beide Angaben abgewiesen (PS-PI-001, PS-PI-002, PS-SEC-034, PS-SOC-020; Betreiberentscheidung 2026-12-26).
- [x] **acceptance-2** Eine ungültige, reservierte oder vergebene Adresse wird abgewiesen; bei einer vergebenen Adresse nennt die Antwort drei freie Vorschläge und verrät nicht, ob das fremde Profil intern oder öffentlich ist. Antworten auf eine vergebene Adresse sind auf 30 je Stunde und Person begrenzt, Adressvorschläge auf 60 je Stunde und Person (PS-PI-010, PS-PI-013, PS-SEC-010, PS-SEC-037).
- [x] **acceptance-3** Beim Ändern der Adresse leitet die alte Adresse zwölf Monate auf die neue weiter oder wird auf Wunsch sofort ungültig; ein Namenswechsel ändert die Adresse nicht, und der vierte Adresswechsel innerhalb von 30 Tagen wird abgewiesen (PS-PI-011, PS-PI-016).
- [x] **acceptance-4** Beobachter lesen ein Profil, Gärtner und Leitung legen es an und ändern es, nur die Leitung löscht es — nach erneuter Anmeldebestätigung und Eingabe der Adresse; im Light-Modus genügt die Adresse (Betreiberentscheidung 2027-01-01). Eine Pflanze aus einem anderen Garten antwortet wie eine nicht vorhandene. Ein Prüftest hält die Rollentabelle aus REQ-055 §21 gegen die Berechtigungsmatrix fest (PS-SEC-014, PS-SEC-031, PS-SEC-009).
- [x] **acceptance-5** Wird die Pflanze aus dem Bestand entfernt, wechselt ihr Profil ins Archiv; wird die Pflanze gelöscht, wird das Profil gelöscht. Von einem gelöschten Profil bleiben nur die gesperrten Adressen (die letzte und alle früheren) ohne Profilinhalt, mindestens 90 Tage und so lange, wie eine frühere Adresse noch gesperrt ist; die Pflanze kann sofort ein neues Profil mit anderer Adresse bekommen. War das gelöschte Profil vom Betreiber gesperrt, beginnt das neue gesperrt (Betreiberentscheidung 2027-01-01) (PS-PI-015, PS-PI-001, §9.5).
- [x] **acceptance-6** Bei einer Cannabis-Pflanze ist jede Stufe oberhalb von „Nur ich und mein Haushalt“ gesperrt, mit Erklärung und dem Hinweis, einen Irrtum zu melden; das interne Profil funktioniert unverändert. Der Betreiber kann die Sperre für die ganze Installation aufheben (PS-PRI-040, §17.5). Bis zur öffentlichen Seite (F-42) ist jede höhere Stufe für alle Pflanzen gesperrt.
- [x] **acceptance-7** Jede Änderung am Profil steht ohne Freitext im Protokoll. Profile sind in Datenauskunft, Kontolöschung und Löschung des Gartens eingebunden und reisen im Garten-Archiv mit: Sie werden exportiert und beim Import als „Nur ich und mein Haushalt“ mit frisch geprüfter Adresse angelegt. Der geheime Link-Teil, frühere Adressen, gelöschte Profile und vom Betreiber gesperrte Profile reisen nicht mit (PS-SOC-080, PS-PI-020, PS-PRI-051, PS-PRI-052; Betreiberentscheidungen 2026-12-26).

## Test hooks

- **acceptance-1** — router/service tests on `POST …/plant-instances/{key}/identity` (201, `internal`, `active`, proposed slug; second create 409); migration test: no identity is created; `avatar_attachment_id` / `header_attachment_id` on POST and PATCH → 422 until F-41; `tests/unit/guards/test_tenant_unique_indexes_are_scoped.py` with two `DECLARED` entries (`public_slug`, `plant_instance_key`) and their reasons; the 51st profile of a tenant → 422, the limit `SOCIAL_MAX_IDENTITIES_PER_TENANT` decided through `EntitlementService` (`tests/unit/guards/test_quota_checks_reach_the_entitlement_service.py`) — covered: `src/backend/tests/integration/test_plant_identity_api.py` (start values, second profile 409, two at once for one address and one plant, quota against two at once, images refused on POST and PATCH), `test_v0125_plant_identities.py` (no profile created), `tests/unit/guards/test_tenant_unique_indexes_are_scoped.py`, `test_quota_checks_reach_the_entitlement_service.py`
- **acceptance-2** — unit tests of the slug rules after PS-ACC-003; integration test after PS-ACC-002 (409 with three suggestions, identical answer for an internal and a public holder); rate-limit tests: 31st collision answer and 61st `slug-suggestions` call of one person within an hour → 429; sync test between the reserved-address list and the frontend module catalogue (`src/frontend/src/config/moduleCatalog.ts`, PS-PI-010) — covered: `test_plant_identity_api.py` (address rules, identical answer for an internal, public, deleted, blocked and redirecting holder, suggestions, 31st answer and 61st suggestion 429), `tests/unit/guards/test_plant_identity_rules_match_their_source.py` (module catalogue)
- **acceptance-3** — integration tests after PS-ACC-004 (history entry, redirect mode), `old_slug_mode = invalidate`, and PS-ACC-005 (fourth change 429) — covered: `test_plant_identity_api.py` (redirect and block, fourth change 429, a new name keeps the address)
- **acceptance-4** — router tests per role after PS-ACC-008 (viewer POST 403, grower DELETE 403, foreign tenant 404); delete without step-up and with a wrong address rejected; new guard that pins the §21 matrix against `has_permission` (next to `tests/unit/guards/test_one_permission_source.py`); `tests/unit/guards/test_step_up_targets_are_bound.py` with the new action (target = identity key) and the raised call-site count — covered: `test_plant_identity_api.py` (roles, foreign plant like a missing one, deletion with address and step-up), `test_plant_identity_rules_match_their_source.py` (§21 against `has_permission`), `test_step_up_targets_are_bound.py`, `tests/unit/domain/services/test_step_up_target_binding.py`, `tests/integration/test_plant_identity_deletion.py` (mailed code for an account without a password, light mode, full mode refuses without a factor)
- **acceptance-5** — service tests: soft remove → `archived` (PS-ACC-006), hard delete of the plant → identity deleted, tombstone blocks the address for 90 days and frees the plant (PS-ACC-007, identity part); purge test for R-28/R-35 after PS-ACC-037 — covered: `test_plant_identity_lifecycle.py` (every way a plant leaves, same transaction, tombstone), `tests/unit/guards/test_plant_identities_follow_their_plant.py` (sweep over the writers), `test_plant_identity_api.py` (nightly release after 90 days), `test_plant_identity_deletion.py` (the block outlasts deletion, address and a new profile)
- **acceptance-6** — integration test after PS-ACC-009, identity part: a species whose `scientific_name` starts with `Cannabis ` → 422 `identity.regulated_species` on every level above `internal`; with `SOCIAL_ALLOW_REGULATED_SPECIES=true` allowed — covered: `test_plant_identity_api.py` (422 `identity.regulated_species`, later change or renaming of the species, internal profile unchanged, operator switch), `tests/unit/domain/engines/test_plant_identity_regulated_species.py` (spellings, seed catalogue). The hint to report a mistake is part of the error message; the page shows it with F-43
- **acceptance-7** — audit test (`identity.created/changed/status_changed/deleted`, no free text in `details`); Art. 15 manifest test and field-level account-erasure test (`created_by`); tenant-erasure inventory guard; `tests/unit/guards/test_tenant_export_covers_the_inventory.py` plus an import test: an archived public profile arrives as `internal`, a colliding address gets a fresh one, a `suspended` profile is absent from the import, capability token and `slug_history` are absent from the archive (`REDACTED_FIELDS`), `avatar_attachment_id` / `header_attachment_id` declared as references by hand; the collection `social_audit_events` is created here and classified in the erasure and export inventories — covered: `test_plant_identity_api.py` (audit without text, a year), `test_plant_identity_archive.py` (arrives internal, fresh address, nothing secret, deleted and blocked stay behind, crafted archive shown by both routes), account and tenant erasure reach tests, `scripts/check_privacy_inventory.py`, `test_tenant_export_covers_the_inventory.py`

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend; kein Test und kein Build ist gelaufen. Verdikt: Es
gibt weder eine Überschneidung noch eine Doppelung, nichts blockiert `ready`.
Die zwei Betreiberfragen des Laufs sind am selben Tag entschieden (nächster
Absatz).

**Betreiberentscheidungen 2026-12-26 (zweite Runde).** Die Obergrenze von 50
Profilen je Garten (`SOCIAL_MAX_IDENTITIES_PER_TENANT`, REQ-055 PS-SOC-020,
Missbrauchsfall AB-02) gehört in dieses Feature (`acceptance-1`), weil hier
Profile entstehen; sie wird über den `EntitlementService` entschieden, wie es
der Prüftest `test_quota_checks_reach_the_entitlement_service.py` für jede
begrenzte Ressource verlangt. Ein vom Betreiber gesperrtes Profil reist nicht
ins Garten-Archiv mit (`acceptance-7`): Sonst trüge ein Archiv eine
Betreibersperre in eine fremde Installation.

**Betreiberentscheidungen 2027-01-01 (Issue #2141).** (1) Die Leitung darf ein
gesperrtes Profil löschen; die Sperre der Pflanze bleibt, ein neues Profil
beginnt gesperrt. Der Betreiber hat den Text danach nicht mehr als Beleg.
(2) Im Light-Modus genügt zum Löschen die eingetippte Adresse, weil es dort
keine Anmeldung gibt. (3) Der Betreiber sperrt ein Profil nur und löscht es
nie (REQ-055 v1.12: PS-PI-017, PS-SEC-014, §19.1).

**Festlegungen der Umsetzung, widerruflich (2027-01-01).** Links in ein
lokales Netz und auf IP-Adressen werden abgelehnt (PS-PI-003). Gelöschte
Profile halten höchstens so viele Adressen, wie der Garten Profile haben darf
(PS-SOC-020). Jede Stufe über `internal` bleibt bis F-42 gesperrt, auch bei
eingeschaltetem Schalter.

**Vorhandenes, das genutzt wird.** Die Rollenzeile aus REQ-055 §21 für das
Profil entspricht dem vorhandenen Muster der Pflanzen-Ressourcen
(`src/backend/app/core/permissions.py:126-162`): Die neue Ressource kommt in
dieselbe Gruppe statt in einen eigenen Block. Entschieden wird über
`require_permission` (`src/backend/app/common/auth.py:774`).

**Prüftests, die das Feature erfüllen muss.**
`tests/unit/guards/test_tenant_unique_indexes_are_scoped.py` verlangt für die
zwei Indizes ohne Garten-Bezug (Adresse, Pflanze) je einen begründeten
Eintrag. `tests/unit/guards/test_step_up_targets_are_bound.py:42-43` pinnt die
Zahl der Aufrufstellen; die neue Aktion ist an das Profil gebunden. Der
Frontend-Prüftest `stepUpActionsHaveASurface.test.ts` verlangt zu jeder
Aktion der Frontend-Union eine Oberfläche; die liefert erst F-43, der
Eintrag in die Frontend-Union kommt deshalb mit F-43. Jede neue Collection
muss in Lösch- und Export-Inventar eingestuft sein
(`test_tenant_erasure_inventory_is_complete.py`,
`test_tenant_export_covers_the_inventory.py`).

**Protokoll.** `social_audit_events` gibt es im Code nicht; REQ-055 §37 führt
die Collection unter Welle 3. Dieses Feature schreibt als erstes hinein, legt
sie deshalb an und stuft sie für Löschung und Export ein.

**Profil- und Titelbild.** REQ-055 nimmt beide Felder schon beim Anlegen an;
die Prüfung „nur Fotos derselben Pflanze“ kommt erst mit F-41. Damit das Feld
dazwischen nicht ungeprüft beschreibbar ist, weist F-39 beide Angaben ab
(`acceptance-1`); F-41 schaltet sie zusammen mit der Prüfung frei.

**Import.** `remap_document` im Import ist rein und ohne Datenbankzugriff
(`src/backend/app/domain/engines/tenant_import_engine.py:314-340`); die frisch
geprüfte Adresse braucht eine Abfrage gegen die Zielinstallation und damit
eine neue Nahtstelle im Import.

**Reservierte Adressen.** PS-PI-010 verlangt „alle Werte des Modulkatalogs“.
Der Katalog liegt im Frontend; eine Backend-Liste hat der Lauf nicht
gefunden. Die Kopie im Backend braucht einen Abgleich-Test.

**Spec-Nachzug offen (R-24).** Der Lauf hat sechs Stellen gefunden, an denen
REQ-055 sich selbst oder dem Code widerspricht; sie sind nicht geändert:

- PS-SEC-012 nennt für Betreiberaktionen `require_admin_scope`; das ist die Achse des Gartens (`auth.py:838-850`), gemeint ist `require_platform_admin` (`auth.py:665`).
- PS-NFR-045 verlangt zu jeder Betreiberaktion einen Grundtext, PS-SOC-080 verbietet Freitext im Protokoll.
- PS-ACC-059 sagt, `GET /p/{slug}` funktioniere im einfachen Betriebsmodus, PS-SEC-033 verlangt erst das Einschalten durch den Betreiber.
- §25.2 nennt `?tab=identity` (die App nutzt das URL-Fragment) und führt „Was soll {Name} erzählen?“ unter dem Modul, PS-UX-001 ohne Modul.
- §19.1 erlaubte der Plattform das Löschen eines Profils „mit Grund“, §21 nur der Leitung. Entschieden am 2027-01-01: Der Betreiber sperrt nur.
- Zwei veraltete Angaben: die Zeilenangabe `640-668` in PS-PRI-014 und die Migrationsnummer v0082 in §22.9 (belegt durch `v0082_security_audit_log_collection.py`).

**Vom Lauf nicht geprüft.** `erasure_engine.py` (Form des feldgenauen Plans),
die Einträge im Auskunfts-Manifest, die NFR-011-Tabelle R-28/R-35, REQ-024
und REQ-049 im Volltext; `TenantEngine.generate_slug` nur lokalisiert.

**Abhängigkeiten und Reihenfolge.** Baut auf F-25 (Ereignisindex, Sprint 10)
auf: Das Anlegen eines Profils stößt für die Pflanze das Nachtragen aus F-26
an (PS-EVT-006, PS-ACC-001). Erstes Feature von R-24; Reihenfolge in
Sprint 14: F-39 → F-40 → F-41 → F-42 → F-43.

**Festlegung der Planung, widerruflich: Cannabis-Sperre über den Namen.**
Die Sperre greift über die Namen der Art (REQ-055 §17.5; seit dem Review auch
in abweichenden Schreibweisen und über Trivialnamen und Synonyme). Das Feld
`regulatory_class` an der Art (REQ-001 v4.9) zu pflegen und auszuwerten ist
ein Folgeschritt außerhalb dieses Features.

**Garten-Archiv (Betreiberentscheidung 2026-12-26).** Profile werden
exportiert und als „Nur ich und mein Haushalt“ importiert; die Adresse wird
beim Import neu gegen die Zielinstallation geprüft, weil sie dort vergeben
sein kann. Verknüpfte Konten, Beiträge und das Protokoll bleiben draußen
(F-46, F-50). Die Entscheidung geht über REQ-055 v1.5 hinaus, das einen Import in eine
andere Installation ausdrücklich nicht vorsah; PS-PI-014 und O-09 sind in
v1.6 angeglichen. Jede Collection braucht einen Eintrag im
Export-Inventar (`src/backend/app/domain/engines/tenant_export_engine.py`),
der Import vergibt neue Schlüssel
(`src/backend/app/domain/engines/tenant_import_engine.py`). Gelesen, nicht
geprüft: wie der Import mit dem Capability-Token und der Adress-Historie
eines exportierten Profils umgeht — beide dürfen nicht mitreisen.

**Stoppbedingungen vor der Umsetzung.** Das Feature führt eine neue
RBAC-Ressource ein (`ResourceType` in
`src/backend/app/core/permissions.py:32`, bisher ohne `SOCIAL`) und eine neue
Step-up-Aktion (geschlossenes `Literal` in
`src/backend/app/domain/services/step_up_service.py:152`). Die in der ganzen
Installation einmalige Adresse ist ein bewusstes Signal über Gartengrenzen
hinweg: Wer eine Adresse prüft, erfährt, dass sie irgendwo vergeben ist. Alle
drei Punkte ändern Auth- und RBAC-Semantik und brauchen das Go des Betreibers
vor der Umsetzung.
**Erfüllt:** Der Betreiber hat am 2026-12-31 die Sprints 14 und 15 freigegeben,
ausdrücklich mit der neuen RBAC-Ressource und ihren Rechten, dem Step-up für
das Löschen eines Profils und der in der ganzen Installation einmaligen Adresse
(Kommentar an Issue #2141).

**Erzähl-Einstellungen.** Welche Ereignisse auf dem Profil erscheinen, regelt
F-44. Profile, die zwischen Sprint 14 und Sprint 15 entstehen, haben noch
keine solchen Einstellungen; F-44 muss sie für bestehende Profile mit dem
Standard füllen.

## Risks

- Die einmalige Adresse lässt sich zum Ausprobieren missbrauchen („gibt es `monstera-mona`?“); die Begrenzung je Person und die gleichlautende Antwort für interne und öffentliche Profile mindern das, heben es nicht auf (REQ-055 AB-13, AB-14).
- Cannabis wird nur am Namen der Art erkannt (wissenschaftlicher Name, Trivialnamen, Synonyme); eine absichtlich falsch benannte Art entgeht der Sperre, auch wenn es `regulatory_class` einmal gibt.
- Der Import mit frisch geprüfter Adresse ändert Adressen, die im Quellgarten galten; bereits geteilte Links zeigen danach ins Leere. Das ist gewollt (Import = internes Profil), sollte aber in der Importliste sichtbar sein.

## References

- REQ-055 v1.6 §9, §17.5, §17.6, §21, §22.2, §23.1; Roadmap-Eintrag R-24; Issue #2141 (Umfeld)
