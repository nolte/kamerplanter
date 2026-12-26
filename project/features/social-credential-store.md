---
id: F-46
title: Zugangsdaten für verknüpfte Konten
status: ready
roadmap_item: R-25
sprint: 16
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: overlap
    target: F-47
    resolution: proceed
    evidence: F-46 acceptance-5 ('Trennen überschreibt die Erlaubnis sofort …', PS-MAS-024, hook PS-ACC-044 'revoke called on the fake') and F-47 acceptance-5 ('Trennen widerruft die Erlaubnis auch beim Mastodon-Server', PS-MAS-024, PS-ACC-044) check the same disconnect.
    rationale: F-46 owns local destruction, the 30-day record and the port's revoke call against the fake; F-47 owns the Mastodon revoke request and the unreachable case. Paragraph in '## Consistency notes'.
  - kind: prior-art
    target: src/backend/app/domain/services/inventree_service.py:110
    resolution: proceed
    evidence: 'Anchors confirmed: inventree.py:42, inventree_service.py:110-112 and :147, tenant_router.py:55. Deviations beyond the authorization: InvenTree is tenant-wide only, delete_connection hard-deletes (:169-171), the token is rotated by update (:153-161), a disabled feature answers 409 FEATURE_DISABLED (exceptions.py:1398-1411).'
    rationale: F-46 additionally needs the plant anchor (PS-SEC-034), overwrite plus 30-day record and remote revoke.
  - kind: prior-art
    target: src/backend/app/domain/engines/encryption_engine.py:74
    resolution: proceed
    evidence: encrypt() passes plaintext through without a key (:74-76). decrypt() also returns a stored value unchanged when it is not a Fernet token (:111-112). The engine takes one key (:61-67), no MultiFernet, no derivation; the one instance is built in dependencies.py:1340.
    rationale: The start abort covers the write side; the read-side passthrough must be refused for social secrets too. PS-SEC-039 (HKDF, MultiFernet) is new code.
  - kind: prior-art
    target: src/backend/app/main.py:107
    resolution: proceed
    evidence: A missing or malformed FERNET_KEY already stops the backend (:107-108) unless ALLOW_INSECURE_DEFAULTS is set (:145-151); the worker has its own gate (tasks/__init__.py:143-155).
    rationale: acceptance-1 adds behaviour only under ALLOW_INSECURE_DEFAULTS and must hold for the worker as well; the hook names both.
  - kind: prior-art
    target: src/backend/app/common/url_safety.py:129
    resolution: proceed
    evidence: validate_server_side_url (:129-191) enforces https and public addresses and has no allow_private parameter. Connect-time pinning exists (:655-721, pinned_transport :867, pinned_async_transport :877) but only with the HA and InvenTree address policies (:687-694). InvenTree re-validates before each dial (inventree_service.py:90-97).
    rationale: acceptance-4 is feasible with a new address policy for social targets.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:721
    resolution: proceed
    evidence: PS-MAS-010 allows private instances by operator opt-in (SOCIAL_ALLOW_PRIVATE_INSTANCES, default false; §27 :1571). acceptance-4 said the target 'muss ein öffentlich erreichbarer Server … sein'.
    rationale: acceptance-4 reworded.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:964
    resolution: proceed
    evidence: 'PS-PRI-051 wants social_connections exported without *_encrypted, with a disclosure_gap noting the missing token. In the code disclosure_gap withholds the whole source (privacy.py:429-433; refused at personal_data_repository.py:60-64; ''disclosed: false'' at data_export_engine.py:1386).'
    rationale: A manifest test 'with the disclosure_gap note' would remove account name and server from the Art. 15 answer. The hook now uses the fields projection and a note.
  - kind: prior-art
    target: src/backend/tests/unit/guards/test_tenant_export_covers_the_inventory.py:60
    resolution: proceed
    evidence: An EXCLUDED entry that is not in the tenant-erasure inventory fails as stale (:60-66); every new collection must be an inventory entry or NOT_TENANT_SCOPED (test_tenant_erasure_inventory_is_complete.py:66-75). social_provider_apps carries no tenant (PS-SEC-030 :1114).
    rationale: 'social_connections: inventory plus EXCLUDED (precedent tenant_export_engine.py:208). social_provider_apps: NOT_TENANT_SCOPED only. Hook corrected.'
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1795
    resolution: proceed
    evidence: The hook of acceptance-5 took from PS-ACC-044 'queued posts of the connection fail with connection_revoked'; social_posts arrives with F-50 (sprint 17).
    rationale: Not testable in sprint 16; moved to F-50.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1126
    resolution: proceed
    evidence: '§21: a plant connection is disconnected by ''Ersteller, Leitung'', paused by ''Gärtner, Leitung''; routes verify, pause/resume (:1386-1387). No criterion of F-46…F-52 owned user pause/resume, although F-48 acceptance-2 shows ''Pausiert (von dir)''.'
    rationale: acceptance-2 reworded; pause/resume owned here, verify by F-47 acceptance-3.
  - kind: prior-art
    target: src/backend/tests/unit/guards/test_keyed_service_writes_take_the_tenant.py:11
    resolution: proceed
    evidence: Public service methods with a keyed load and a write need keyword-only tenant_key without a default (:11-23); classes whose keys are not tenant data need a _NOT_TENANT_DATA reason (:57-86); Celery-only writes are a declared blind spot (:33-36).
    rationale: The service for social_provider_apps needs such an entry; the 30-day purge task is not seen by the guard.
---

## Description

Kamerplanter kann heute im Namen einer Pflanze nichts nach außen senden. Es
gibt keinen Ort, an dem die Erlaubnis eines fremden Dienstes — etwa eines
Mastodon-Servers — sicher aufbewahrt würde.

Nach dieser Änderung kann zu einer Pflanze oder zu einem ganzen Garten ein
verknüpftes Konto gespeichert werden. Die Erlaubnis des fremden Dienstes
liegt nur verschlüsselt vor und verlässt den Server nie: Sie steht in keiner
Antwort und in keinem Protokoll. Alle Mitglieder des Gartens sehen, dass ein
Konto verknüpft ist und in welchem Zustand; verknüpfen dürfen Gärtner und
Leitung für eine Pflanze, für den ganzen Garten nur die Leitung. Wer trennt,
vernichtet die Erlaubnis sofort. Der Zielserver wird vor jedem Aufruf neu
geprüft.

Das Feature setzt Issue #2140 (MT-047) vollständig um. Es baut außerdem die
Schnittstelle, hinter der ein Dienst wie Mastodon angeschlossen wird, und
einen Test-Dienst, gegen den alle späteren Features geprüft werden; der
Mastodon-Anschluss selbst folgt mit F-47.

## Acceptance criteria

- [ ] **acceptance-1** Die Erlaubnis eines verknüpften Kontos ist nur verschlüsselt gespeichert, erscheint in keiner Antwort und in keinem Protokoll und liegt nie in den Systemeinstellungen. Ist die Funktion eingeschaltet und kein Schlüssel gesetzt, startet die Anwendung nicht und nennt den Grund (MT-047, PS-SEC-002, PS-NFR-011).
- [ ] **acceptance-2** Ein Konto für eine Pflanze verknüpfen Gärtner und Leitung; getrennt wird es von der Person, die es verknüpft hat, und von der Leitung — ein anderer Gärtner trennt es nicht. Pausieren und fortsetzen können es Gärtner und Leitung. Ein Konto für den ganzen Garten verknüpft und trennt nur die Leitung, nach erneuter Anmeldebestätigung. Der Verwaltungsbereich „Technik“ allein, ohne die passende Rolle, genügt für keines von beiden (§21, PS-SEC-014; Betreiberentscheidung 2026-11-27).
- [ ] **acceptance-3** Alle Mitglieder des Gartens sehen, dass ein Konto verknüpft ist, mit Kontoname und Zustand, nie die Erlaubnis selbst. Welche Dienste verfügbar sind und ob die Funktion eingeschaltet ist, beantwortet eine eigene Abfrage, die es auch bei abgeschalteter Funktion gibt. Ein Konto eines anderen Gartens oder einer anderen Pflanze antwortet wie ein nicht vorhandenes (PS-SEC-009, PS-SEC-034).
- [ ] **acceptance-4** Das Ziel einer Verknüpfung muss ein Server mit verschlüsselter Verbindung sein, der öffentlich erreichbar ist — es sei denn, der Betreiber hat Server im eigenen Netz ausdrücklich erlaubt. Bei jedem Aufruf wird seine Adresse neu aufgelöst und geprüft, die Verbindung geht genau an die geprüfte Adresse, Weiterleitungen werden nicht verfolgt, und ein vom Betreiber gesperrter Server wird ohne Netzwerkaufruf abgewiesen (PS-SEC-005, PS-MAS-010).
- [ ] **acceptance-5** Trennen überschreibt die Erlaubnis sofort; der Datensatz wird nach 30 Tagen gelöscht. Die Kontolöschung der Person, die verknüpft hat, und die Löschung des Gartens widerrufen und vernichten die Erlaubnis. In der Datenauskunft und im Garten-Archiv fehlt sie, jeweils mit einem Hinweis darauf (PS-MAS-024, PS-PRI-051, PS-PRI-052, PS-PRI-053; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-6** Das Geheimnis, mit dem sich Kamerplanter bei einem Zielserver ausweist, ist versioniert: Eine alte Fassung bleibt erhalten, solange ein Konto sie zum Trennen braucht. Nur der Plattform-Admin sieht, dass es existiert, niemand seinen Wert. Die Geheimnisse dieser Funktion sind mit einem eigenen, abgeleiteten Schlüssel verschlüsselt, getrennt von allen anderen (PS-SEC-003, PS-SEC-039).

## Test hooks

- **acceptance-1** — unit test: the stored value never equals the plaintext and carries the Fernet prefix; guard after PS-ACC-050 over all `Social*Response` models (no field named `token`, `secret`, `_encrypted`) plus a log test with an injected `Bearer abc`; startup test after PS-ACC-056 (`SOCIAL_ENABLED=true` without key → abort naming both settings), for the backend and for the worker, also with `ALLOW_INSECURE_DEFAULTS=true`; a stored value without the Fernet prefix is refused on read instead of being passed through (`encryption_engine.py:111-112`); guard that no social secret is written to `system_settings` — pending
- **acceptance-2** — router tests against the fake provider: grower creates an identity connection, grower on a tenant connection 403, lead without step-up 403, **a viewer holding the `technical` admin scope 403 on both**; disconnect of a tenant connection without step-up 403; disconnect of an identity connection by another grower 403, by its creator and by a lead 200; `POST …/connections/{key}/pause` and `…/resume` by grower and lead 200, by a viewer 403 — pending
- **acceptance-3** — router tests: viewer reads `GET /social/connections` and `…/{key}` without token fields; foreign tenant 404; `GET /social/providers` is always registered and answers `enabled: false` when the feature is off; a connection of plant Y through plant X 404 (PS-ACC-066, connection part); keyed service methods take `*, tenant_key` (`tests/unit/guards/test_keyed_service_writes_take_the_tenant.py`) — pending
- **acceptance-4** — unit tests after PS-ACC-043 (private address, `localhost`, deny list → 422 without a network call; a private address is accepted only with `SOCIAL_ALLOW_PRIVATE_INSTANCES=true`) and PS-ACC-081, second half (domain resolves publicly at connect and to `127.0.0.1` at a later call → refused without a connection); redirect not followed; plain `http` refused — pending
- **acceptance-5** — service tests after PS-ACC-044 (token field null at once, revoke called on the fake) and the purge of the record after 30 days (retention R-30); account-erasure and tenant-erasure tests (revoke called on the fake, token gone) and the Art. 15 manifest test after PS-ACC-036: account name and server are disclosed through a `fields` projection, the token fields are absent and a note says so (not `disclosure_gap`, which would withhold the whole source); export guards: `social_connections` in the erasure inventory and excluded from the archive with a reason, `social_provider_apps` declared as not tenant-scoped — pending
- **acceptance-6** — unit tests: a rotated app keeps the old version until its last connection is gone; a value encrypted with the social key cannot be opened with the general key and vice versa; `SOCIAL_FERNET_KEY` overrides the derived key; no response model exposes the client secret — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: eine Überschneidung, mit `proceed`
begründet (nächster Absatz); nichts blockiert `ready`. Kein Befund
widerspricht den Betreiberentscheidungen.

**Überschneidung mit F-47 (proceed).** Beide prüfen das Trennen nach
PS-MAS-024. F-46 besitzt das lokale Vernichten der Erlaubnis, den Datensatz
mit seiner 30-Tage-Frist und den Widerruf-Aufruf an der Schnittstelle gegen
den Test-Dienst. F-47 besitzt die Widerruf-Anfrage an den Mastodon-Server
und den Fall, dass der Server nicht erreichbar ist.

**Abgrenzung zu F-48 und F-49.** Die Abfrage, welche Dienste verfügbar sind
(`GET /social/providers`, laut REQ-055 immer registriert), gehört zu diesem
Feature (`acceptance-3`): F-48 braucht sie in Sprint 16. F-49 prüft in
Sprint 17 nur noch, dass bei abgeschalteter Funktion keine weiteren Routen
da sind. Der Router-Test „Konto eines fremden Gartens → nicht gefunden“ liegt
allein hier; F-48 prüft nur die Nicht-gefunden-Seite der Rückkehr.

**Routen und ihre Besitzer.** Pausieren und Fortsetzen
(`POST /social/connections/{key}/pause|resume`) gehören zu diesem Feature
(`acceptance-2`); das Bestätigen der Kennzeichnung (`…/verify`) gehört zu
F-47 `acceptance-3`.

**Lesen ohne Schlüssel.** Auch `decrypt()` reicht einen Wert unverändert
durch, wenn er kein verschlüsselter Wert ist
(`src/backend/app/domain/engines/encryption_engine.py:111-112`). Für die
Geheimnisse dieser Funktion ist beides verboten; der Test-Hook von
`acceptance-1` prüft die Leseseite mit. Die Engine kennt heute einen
Schlüssel, keine Ableitung und keinen Wechsel über mehrere Schlüssel
(`:61-67`); PS-SEC-039 ist neuer Code.

**Startabbruch im Bestand.** Ein fehlender `FERNET_KEY` hält das Backend
schon an (`src/backend/app/main.py:107-108`), außer mit
`ALLOW_INSECURE_DEFAULTS` (`:145-151`); der Worker hat eine eigene Prüfung
(`src/backend/app/tasks/__init__.py:143-155`). `acceptance-1` fügt Verhalten
nur für den unsicheren Modus hinzu und muss für Backend und Worker gelten.

**Zielserver.** Die Prüfung öffentlicher Adressen und das Festnageln der
Verbindung gibt es (`src/backend/app/common/url_safety.py:129-191`,
`:655-721`), bisher nur mit den Adressregeln für Home Assistant und
InvenTree (`:687-694`). `acceptance-4` braucht eine eigene Adressregel für
diese Funktion.

**Weitere Abweichungen vom InvenTree-Vorbild.** InvenTree kennt nur die
Verbindung des ganzen Gartens, löscht beim Trennen sofort
(`inventree_service.py:169-171`) und antwortet bei abgeschalteter Funktion mit
409. Dieses Feature braucht zusätzlich den Bezug zur Pflanze, das
Überschreiben mit 30-Tage-Datensatz und den Widerruf beim fremden Dienst.

**Prüftests, die das Feature erfüllen muss.** `social_connections` kommt ins
Lösch-Inventar und mit Grund auf die Ausschlussliste des Archivs;
`social_provider_apps` trägt keinen Garten und wird nur als „nicht
mandantenbezogen“ eingestuft (`test_tenant_export_covers_the_inventory.py:60-66`,
`test_tenant_erasure_inventory_is_complete.py:66-75`). Der Service für die
Geheimnisse der Zielserver braucht einen begründeten Eintrag im Prüftest für
Schreibpfade (`test_keyed_service_writes_take_the_tenant.py:57-86`); die
Löschaufgabe nach 30 Tagen sieht dieser Prüftest nicht (`:33-36`).

**Datenauskunft.** REQ-055 PS-PRI-051 nennt für die fehlende Erlaubnis den
Vermerk `disclosure_gap`. Im Code hält dieser Vermerk die ganze Quelle zurück
(`privacy.py:429-433`); Kontoname und Server fielen damit aus der Auskunft.
Der Test-Hook nutzt deshalb die Auswahl einzelner Felder und einen Hinweis.

**Spec-Nachzug offen (R-25).** Stellen, an denen REQ-055 oder der MT-Audit
sich selbst oder dem Code widersprechen; sie sind nicht geändert:

- MT-047 nennt den Verwaltungsbereich „Technik“ als Berechtigung; überholt durch die Betreiberentscheidung vom 2026-11-27.
- PS-PRI-051 verlangt `disclosure_gap`, das im Code die ganze Quelle zurückhält (siehe oben).
- PS-MAS-025 kennt acht Zustände einer Verknüpfung, PS-UX-007 nur sieben Anzeigetexte; für `error` und `revoked_remote` fehlt ein Text (F-48).
- Die Rückkehr-Route (§23.5, `…/social/connections/{key}?result=…`) und die Seite der App (§25.2, `/social/konten`) sind verschieden benannt (F-47, F-48).
- PS-SOC-004a sagt nicht, was „erst fragen“ ohne verknüpftes Konto bedeutet (F-44).
- §27 und PS-ACC-079 beschreiben den Wochenrückblick schon ohne Mastodon auf dem Profil, §37 legt ihn in Welle 3.
- Die Aufbewahrungstabelle R-28 bis R-37 hat keine Zeile für die Tageszahlen der Aufrufe (F-45).

**Vom Lauf nicht geprüft.** Der Rumpf von `ErasureEngine` und
`TenantErasureEngine`, `scripts/check_privacy_inventory.py`,
`test_secret_model_fields_are_encrypted.py` über Zeile 70 hinaus,
`log_privacy.py` für Token-Formen, das Verhalten des HTTP-Clients bei
Weiterleitungen.

**Abhängigkeiten und Reihenfolge.** Nach F-39 (ein Konto für eine Pflanze
hängt an ihrem Profil). Erstes Feature von R-25; Reihenfolge in Sprint 16:
F-46 → F-47 → F-48.

**Vorbild und bewusste Abweichung.** Das technische Muster ist die
InvenTree-Anbindung: Verbindung je Garten mit verschlüsseltem Token
(`src/backend/app/domain/models/inventree.py:42`), Eigentumsprüfung im
Service vor jedem Zugriff
(`src/backend/app/domain/services/inventree_service.py:110-112`),
Verschlüsselung beim Anlegen (`:147`). Nicht übernommen wird ihre
Berechtigung: Die InvenTree-Routen verlangen den Verwaltungsbereich „Technik“
(`src/backend/app/api/v1/inventree/tenant_router.py:55`,
`require_admin_scope(AdminScope.TECHNICAL)`), und MT-047 schlug dasselbe vor.
Für verknüpfte Konten gilt stattdessen REQ-055 §21 (Betreiberentscheidung
2026-11-27, Issue #2140); `acceptance-2` hält die Abweichung mit einem
eigenen Negativtest fest.

**Gefahr im Bestand.** `EncryptionEngine.encrypt()` gibt ohne Schlüssel den
Klartext zurück
(`src/backend/app/domain/engines/encryption_engine.py:74-76`). Für diese
Funktion ist dieser Durchreich-Modus verboten; deshalb der Startabbruch in
`acceptance-1`.

**Festlegung der Planung, widerruflich: Schlüssel.** Die Geheimnisse dieser
Funktion werden mit einem aus `FERNET_KEY` abgeleiteten Unterschlüssel
verschlüsselt (PS-SEC-039); `SOCIAL_FERNET_KEY` ist eine optionale
Übersteuerung.

**Garten-Archiv (Betreiberentscheidung 2026-12-26).** Verknüpfte Konten und
die Geheimnisse der Zielserver bleiben vollständig aus dem Archiv; der
Präzedenzfall ist `inventree_connections`
(`src/backend/app/domain/engines/tenant_export_engine.py:208`).

**Schnittstelle und Test-Dienst.** Die Schnittstelle zum fremden Dienst, ihre
Registrierung und der Test-Dienst mit einstellbaren Fähigkeiten und
einspielbaren Fehlern entstehen hier (PS-MAS-001, PS-AP-010, PS-NFR-031).
Sie sind kein eigenes Kriterium, weil ein Nutzer sie nicht sieht; die
Prüfungen aller sechs Kriterien laufen gegen den Test-Dienst.

**Stoppbedingungen vor der Umsetzung.** Neue RBAC-Ressource und Rechte, die
von Daten abhängen (wer hat verknüpft, Konto der Pflanze oder des Gartens)
(`src/backend/app/core/permissions.py`); zwei neue Step-up-Aktionen
(`src/backend/app/domain/services/step_up_service.py:152`, geschlossenes
`Literal`). Beides braucht das Go des Betreibers vor der Umsetzung.

## Risks

- Der abgeleitete Schlüssel hängt am allgemeinen Schlüssel: Wer `FERNET_KEY` wechselt, macht alle verknüpften Konten unbrauchbar, wenn der Wechsel nicht über mehrere gültige Schlüssel läuft. Der Betreiberleitfaden braucht dafür eine Anleitung (PS-SEC-039).
- Das Feature speichert Erlaubnisse, bevor ein Weg existiert, sie zu erhalten (F-47). Bis dahin ist es nur über den Test-Dienst prüfbar.
- „Rechte, die von Daten abhängen“ lassen sich nicht in der statischen Berechtigungsmatrix ausdrücken; sie liegen im Service und brauchen je Weg einen Negativtest.

## References

- REQ-055 v1.6 §13.2, §13.3, §14.3, §17.6, §18, §21, §22.4, §22.5, §27; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-047; Issue #2140; Roadmap-Eintrag R-25
