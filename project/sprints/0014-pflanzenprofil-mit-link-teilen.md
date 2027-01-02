---
number: 14
status: closed
started: 2027-01-01
ended: 2027-01-02
value_statement: Wer einer Pflanze ein Profil gibt, bekommt einen Link, unter dem andere Name, Art, „Seit …“, Beschreibung und Profilbild sehen – nie Standort, Sensorwerte oder den eigenen Namen.
artifact_ref: "develop@d24b05a4b (PR #3521)"
last_commit: d24b05a4bdd3809577e988cd85efdb70a3254a0d
roadmap_items: [R-24]
features: [F-39, F-40, F-41, F-42, F-43]
---

## Goal

Eine Pflanze hat heute nichts, was sich nach außen zeigen ließe. Nach diesem
Sprint kann ein Gärtner ihr in drei Schritten ein Profil geben und bekommt
einen Link, den er weitergeben kann. Was unter dem Link zu sehen ist, entsteht
aus einer Positivliste: Standort, Sensorwerte und Namen von Personen können
nicht hineingeraten (R-24, REQ-055 Welle 2, Issue #2141 Teil Projektion).

Der Sprint enthält fünf Features in dieser Reihenfolge:
[F-39](../features/plant-identity.md) (Profil und seine Regeln),
[F-40](../features/public-projection-engine.md) (öffentliche Sicht aus
Positivliste), [F-41](../features/public-media-delivery.md) (Bilder ohne
Aufnahmedaten), [F-42](../features/public-plant-profile.md) (öffentliche
Seite, Sperren, „Problem melden“) und
[F-43](../features/plant-profile-tab.md) (Tab „Profil“).
Alle Features sind nach den Konsistenzläufen vom 2026-12-26 `ready`.

**Der Wertsatz ist vom Betreiber am 2027-01-01 freigegeben**, im Wortlaut des Vorschlags der Planung vom 2026-12-26.

Der value-verifizierende Nachweis ist **F-43 `acceptance-1`**: Der Ablauf vom
leeren Zustand über drei Schritte bis zum kopierten Link, mit Vorschau der
eigenen Pflanze.

**Betreiberentscheidungen 2026-12-26.** R-24 wird jetzt im Detail geplant und
ist MVP. Das Sperren eines einzelnen Profils durch den Plattform-Admin und
„Problem melden“ liegen in diesem Sprint (F-42), nicht mehr in der
Mastodon-Welle; REQ-055 §37 ist in v1.6 angeglichen. Profile reisen im
Garten-Archiv mit und werden als „Nur ich und mein Haushalt“ importiert
(F-39).

**Reihenfolge der Sprints.** Sprint 14 kann erst starten, wenn Sprint 10
(Verlauf an der Pflanze, R-23) abgeschlossen ist — F-39 und F-40 setzen auf
dem Ereignisindex aus F-25 auf — und wenn kein anderer Sprint `active` ist.

## Features

- [F-39](../features/plant-identity.md) — status: done (PR #3499, develop@f86747d9)
- [F-40](../features/public-projection-engine.md) — status: done (PR #3500, develop@455df7fc)
- [F-41](../features/public-media-delivery.md) — status: done (PR #3508, develop@5a049fc5)
- [F-42](../features/public-plant-profile.md) — status: done (PR #3512, develop@821781679)
- [F-43](../features/plant-profile-tab.md) — status: done (PR #3521, develop@d24b05a4b)

## Out of scope

- Was auf dem Profil an Ereignissen erscheint, „Foto zum Profil“, Aufrufzähler, Jahresrückblick, Vorher/Nachher — Sprint 15 (F-44, F-45).
- Alles mit Mastodon: Konto verknüpfen, Beiträge, Freigabe — R-25, Sprints 16 bis 18.
- Die Garten-Einstellung „wer darf Beiträge freigeben“ — vollständig R-25 (F-51), Betreiberentscheidung 2026-12-26.
- Das Feld `regulatory_class` an der Art — Folgeschritt; die Cannabis-Sperre greift über die Gattung (Festlegung der Planung, widerruflich).
- Die Übersicht des Betreibers über Beiträge je Garten — R-25 (F-49).

## Risks

- **Stoppbedingungen vor der Umsetzung (Go des Betreibers nötig).** Dieser Sprint führt eine neue RBAC-Ressource und Rechte ein, die von Daten abhängen (`src/backend/app/core/permissions.py`), eine neue Step-up-Aktion für das Löschen eines Profils (`src/backend/app/domain/services/step_up_service.py`, geschlossenes `Literal`), die ersten Routen, die ohne Anmeldung Daten eines Gartens ausliefern, eine neue schreibende Betreiberaktion (Profil sperren) und eine in der ganzen Installation einmalige Adresse als bewusstes Signal über Gartengrenzen hinweg. Diese Punkte ändern Auth- und RBAC-Semantik; ohne ausdrückliches Go des Betreibers beginnt die Umsetzung nicht.
- **Fünf Features, davon drei ohne sichtbare Oberfläche.** Der Sprint ist groß; F-39 bis F-41 lassen sich erst mit F-42 und F-43 im Browser zeigen. Reißt der Sprint, fehlt der Nachweis des Wertsatzes ganz.
- **Der Nachweis reicht bis zum kopierten Link.** Dass unter dem Link nie Standort, Sensorwerte oder der eigene Name stehen, belegen F-40 `acceptance-1` und F-42 `acceptance-1`, nicht der value-verifizierende Test.
- **Tab-Index.** Die Tabs der Pflanzenseite sind über ihre Position adressiert; „Profil“ wird ans Ende gehängt, hinter „Verlauf“ aus Sprint 10 (F-43, „Consistency notes“).
- **Betreiber-Postfach.** „Problem melden“ braucht `OPERATOR_CONTACT_EMAIL`; ohne die Einstellung erscheint der Link nicht (Festlegung der Planung, widerruflich).
- **Sprint 0010 nennt R-24 und R-25 noch „grob, kein MVP“** (Stand 2026-12-25); die Betreiberentscheidung vom 2026-12-26 löst das ab. Die Datei von Sprint 10 ist nicht angepasst.
- **Widerspruch in der Spec.** REQ-055 PS-PI-014 schließt den Import von Profilen in eine andere Installation aus; die Betreiberentscheidung zum Garten-Archiv geht darüber hinaus.

## Review notes

- **Wertsatz erfüllt.** F-43 `acceptance-1` ist als TC-055-002 in beiden Browser-Läufen grün (ohne Anmeldung 53266624102, mit Anmeldung 53266665174; je 888 Tests, kein Fehler).
- **Nebenbefund des Browser-Laufs:** In Installationen mit Docker Compose ließ sich kein Foto speichern (#3522), im selben PR behoben.
- **Im Browser nur ohne Anmeldung geprüft:** Melden und Sperren eines Profils (TC-055-046, -047). Mit Anmeldung belegen es die Integrationstests.
- **Nicht geprüft:** auf einem echten Telefon.
