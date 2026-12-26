---
id: F-46
title: Zugangsdaten für verknüpfte Konten
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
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
- [ ] **acceptance-2** Ein Konto für eine Pflanze verknüpfen Gärtner und Leitung; ein Konto für den ganzen Garten verknüpft und trennt nur die Leitung, nach erneuter Anmeldebestätigung. Der Verwaltungsbereich „Technik“ allein, ohne die passende Rolle, genügt für keines von beiden (§21, PS-SEC-014; Betreiberentscheidung 2026-11-27).
- [ ] **acceptance-3** Alle Mitglieder des Gartens sehen, dass ein Konto verknüpft ist, mit Kontoname und Zustand, nie die Erlaubnis selbst. Ein Konto eines anderen Gartens oder einer anderen Pflanze antwortet wie ein nicht vorhandenes (PS-SEC-009, PS-SEC-034).
- [ ] **acceptance-4** Das Ziel einer Verknüpfung muss ein öffentlich erreichbarer Server mit verschlüsselter Verbindung sein. Bei jedem Aufruf wird seine Adresse neu aufgelöst und geprüft, die Verbindung geht genau an die geprüfte Adresse, Weiterleitungen werden nicht verfolgt, und ein vom Betreiber gesperrter Server wird ohne Netzwerkaufruf abgewiesen (PS-SEC-005, PS-MAS-010).
- [ ] **acceptance-5** Trennen überschreibt die Erlaubnis sofort; der Datensatz wird nach 30 Tagen gelöscht. Die Kontolöschung der Person, die verknüpft hat, und die Löschung des Gartens widerrufen und vernichten die Erlaubnis. In der Datenauskunft und im Garten-Archiv fehlt sie, jeweils mit einem Hinweis darauf (PS-MAS-024, PS-PRI-051, PS-PRI-052, PS-PRI-053; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-6** Das Geheimnis, mit dem sich Kamerplanter bei einem Zielserver ausweist, ist versioniert: Eine alte Fassung bleibt erhalten, solange ein Konto sie zum Trennen braucht. Nur der Plattform-Admin sieht, dass es existiert, niemand seinen Wert. Die Geheimnisse dieser Funktion sind mit einem eigenen, abgeleiteten Schlüssel verschlüsselt, getrennt von allen anderen (PS-SEC-003, PS-SEC-039).

## Test hooks

- **acceptance-1** — unit test: the stored value never equals the plaintext and carries the Fernet prefix; guard after PS-ACC-050 over all `Social*Response` models (no field named `token`, `secret`, `_encrypted`) plus a log test with an injected `Bearer abc`; startup test after PS-ACC-056 (`SOCIAL_ENABLED=true` without key → abort naming both settings); guard that no social secret is written to `system_settings` — pending
- **acceptance-2** — router tests against the fake provider: grower creates an identity connection, grower on a tenant connection 403, lead without step-up 403, **a viewer holding the `technical` admin scope 403 on both**; disconnect of a tenant connection without step-up 403 — pending
- **acceptance-3** — router tests: viewer reads `GET /social/connections` and `…/{key}` without token fields; foreign tenant 404; a connection of plant Y through plant X 404 (PS-ACC-066, connection part); keyed service methods take `*, tenant_key` (`tests/unit/guards/test_keyed_service_writes_take_the_tenant.py`) — pending
- **acceptance-4** — unit tests after PS-ACC-043 (private address, `localhost`, deny list → 422 without a network call) and PS-ACC-081, second half (domain resolves publicly at connect and to `127.0.0.1` at a later call → refused without a connection); redirect not followed; plain `http` refused — pending
- **acceptance-5** — service tests after PS-ACC-044 (token field null at once, queued posts of the connection fail with `connection_revoked`) and the purge of the record after 30 days (retention R-30); account-erasure and tenant-erasure tests (revoke called on the fake, token gone) and the Art. 15 manifest test with the `disclosure_gap` note after PS-ACC-036; `tests/unit/guards/test_tenant_export_covers_the_inventory.py` with the collections listed as excluded with a reason — pending
- **acceptance-6** — unit tests: a rotated app keeps the old version until its last connection is gone; a value encrypted with the social key cannot be opened with the general key and vice versa; `SOCIAL_FERNET_KEY` overrides the derived key; no response model exposes the client secret — pending

## Consistency notes

Konsistenzlauf steht aus.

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
