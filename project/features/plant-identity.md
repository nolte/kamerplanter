---
id: F-39
title: Pflanzenprofil anlegen und verwalten
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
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
ändern es, löschen kann es nur die Leitung. Verlässt die Pflanze den Bestand,
wandert das Profil ins Archiv; wird sie gelöscht, verschwindet auch das Profil.

Dieses Feature liefert das Profil selbst und seine Regeln. Die Oberfläche
dazu kommt mit F-43, die öffentliche Seite mit F-42.

## Acceptance criteria

- [ ] **acceptance-1** Ein Profil entsteht nur durch eine ausdrückliche Aktion an genau einer Pflanze; es ist danach „Nur ich und mein Haushalt“ sichtbar, aktiv und trägt eine vorgeschlagene, in der ganzen Installation einmalige Adresse. Eine Pflanze hat höchstens ein lebendes Profil, und keine Migration legt Profile an (PS-PI-001, PS-PI-002).
- [ ] **acceptance-2** Eine ungültige, reservierte oder vergebene Adresse wird abgewiesen; bei einer vergebenen Adresse nennt die Antwort drei freie Vorschläge und verrät nicht, ob das fremde Profil intern oder öffentlich ist. Adressabfragen sind je Person begrenzt (PS-PI-010, PS-PI-013, PS-SEC-010, PS-SEC-037).
- [ ] **acceptance-3** Beim Ändern der Adresse leitet die alte Adresse zwölf Monate auf die neue weiter oder wird auf Wunsch sofort ungültig; ein Namenswechsel ändert die Adresse nicht, und der vierte Adresswechsel innerhalb von 30 Tagen wird abgewiesen (PS-PI-011, PS-PI-016).
- [ ] **acceptance-4** Beobachter lesen ein Profil, Gärtner und Leitung legen es an und ändern es, nur die Leitung löscht es — nach erneuter Anmeldebestätigung und Eingabe der Adresse. Eine Pflanze aus einem anderen Garten antwortet wie eine nicht vorhandene. Ein Prüftest hält die Rollentabelle aus REQ-055 §21 gegen die Berechtigungsmatrix fest (PS-SEC-014, PS-SEC-031, PS-SEC-009).
- [ ] **acceptance-5** Wird die Pflanze aus dem Bestand entfernt, wechselt ihr Profil ins Archiv; wird die Pflanze gelöscht, wird das Profil gelöscht. Von einem gelöschten Profil bleibt nur die gesperrte Adresse, 90 Tage lang; die Pflanze kann sofort ein neues Profil mit anderer Adresse bekommen (PS-PI-015, PS-PI-001, §9.5).
- [ ] **acceptance-6** Bei einer Cannabis-Pflanze ist jede Stufe oberhalb von „Nur ich und mein Haushalt“ gesperrt, mit Erklärung und dem Hinweis, einen Irrtum zu melden; das interne Profil funktioniert unverändert. Der Betreiber kann die Sperre für die ganze Installation aufheben (PS-PRI-040, §17.5).
- [ ] **acceptance-7** Jede Änderung am Profil steht ohne Freitext im Protokoll. Profile sind in Datenauskunft, Kontolöschung und Löschung des Gartens eingebunden und reisen im Garten-Archiv mit: Sie werden exportiert und beim Import als „Nur ich und mein Haushalt“ mit frisch geprüfter Adresse angelegt (PS-SOC-080, PS-PI-020, PS-PRI-051, PS-PRI-052; Betreiberentscheidung 2026-12-26).

## Test hooks

- **acceptance-1** — router/service tests on `POST …/plant-instances/{key}/identity` (201, `internal`, `active`, proposed slug; second create 409); migration test: no identity is created — pending
- **acceptance-2** — unit tests of the slug rules after PS-ACC-003; integration test after PS-ACC-002 (409 with three suggestions, identical answer for an internal and a public holder); rate-limit test on `slug-suggestions` — pending
- **acceptance-3** — integration tests after PS-ACC-004 (history entry, redirect mode), `old_slug_mode = invalidate`, and PS-ACC-005 (fourth change 429) — pending
- **acceptance-4** — router tests per role after PS-ACC-008 (viewer POST 403, grower DELETE 403, foreign tenant 404); delete without step-up and with a wrong address rejected; new guard that pins the §21 matrix against `has_permission` (next to `tests/unit/guards/test_one_permission_source.py`) — pending
- **acceptance-5** — service tests: soft remove → `archived` (PS-ACC-006), hard delete of the plant → identity deleted, tombstone blocks the address for 90 days and frees the plant (PS-ACC-007, identity part); purge test for R-28/R-35 after PS-ACC-037 — pending
- **acceptance-6** — integration test after PS-ACC-009, identity part: a species whose `scientific_name` starts with `Cannabis ` → 422 `identity.regulated_species` on every level above `internal`; with `SOCIAL_ALLOW_REGULATED_SPECIES=true` allowed — pending
- **acceptance-7** — audit test (`identity.created/changed/status_changed/deleted`, no free text in `details`); Art. 15 manifest test and field-level account-erasure test (`created_by`); tenant-erasure inventory guard; `tests/unit/guards/test_tenant_export_covers_the_inventory.py` plus an import test: an archived public profile arrives as `internal`, a colliding address gets a fresh one — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Baut auf F-25 (Ereignisindex, Sprint 10)
auf: Das Anlegen eines Profils stößt für die Pflanze das Nachtragen aus F-26
an (PS-EVT-006, PS-ACC-001). Erstes Feature von R-24; Reihenfolge in
Sprint 14: F-39 → F-40 → F-41 → F-42 → F-43.

**Festlegung der Planung, widerruflich: Cannabis-Sperre über die Gattung.**
Die Sperre greift, wenn der wissenschaftliche Name der Art mit `Cannabis `
beginnt (REQ-055 §17.5, Rückfall bis zur Seed-Pflege). Das Feld
`regulatory_class` an der Art (REQ-001 v4.9) zu pflegen und auszuwerten ist
ein Folgeschritt außerhalb dieses Features.

**Garten-Archiv (Betreiberentscheidung 2026-12-26).** Profile werden
exportiert und als „Nur ich und mein Haushalt“ importiert; die Adresse wird
beim Import neu gegen die Zielinstallation geprüft, weil sie dort vergeben
sein kann. Verknüpfte Konten, Beiträge und das Protokoll bleiben draußen
(F-46, F-50). Die Entscheidung geht über REQ-055 PS-PI-014 hinaus, das einen
Import in eine andere Installation ausdrücklich nicht vorsah (O-09); REQ-055
ist in diesem Punkt nicht angepasst. Jede Collection braucht einen Eintrag im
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

**Erzähl-Einstellungen.** Welche Ereignisse auf dem Profil erscheinen, regelt
F-44. Profile, die zwischen Sprint 14 und Sprint 15 entstehen, haben noch
keine solchen Einstellungen; F-44 muss sie für bestehende Profile mit dem
Standard füllen.

## Risks

- Die einmalige Adresse lässt sich zum Ausprobieren missbrauchen („gibt es `monstera-mona`?“); die Begrenzung je Person und die gleichlautende Antwort für interne und öffentliche Profile mindern das, heben es nicht auf (REQ-055 AB-13, AB-14).
- Der Rückfall über die Gattung erkennt nur Arten, deren Name mit `Cannabis ` beginnt; eine falsch benannte Art entgeht der Sperre, bis `regulatory_class` gepflegt ist.
- Der Import mit frisch geprüfter Adresse ändert Adressen, die im Quellgarten galten; bereits geteilte Links zeigen danach ins Leere. Das ist gewollt (Import = internes Profil), sollte aber in der Importliste sichtbar sein.

## Open questions

- REQ-055 PS-SOC-020 nennt eine Obergrenze von 50 Profilen je Garten (`SOCIAL_MAX_IDENTITIES_PER_TENANT`, Missbrauchsfall AB-02). Sie ist keinem Kriterium von R-24 zugeordnet. Gehört sie in dieses Feature oder zu den Obergrenzen in F-49?

## References

- REQ-055 v1.6 §9, §17.5, §17.6, §21, §22.2, §23.1; Roadmap-Eintrag R-24; Issue #2141 (Umfeld)
