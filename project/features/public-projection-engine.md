---
id: F-40
title: Öffentliche Projektion aus Positivliste
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
---

## Description

Alles, was Kamerplanter über eine Pflanze weiß, ist heute nur für den eigenen
Garten gedacht: Standort, Sensorwerte, Dünger, Notizen, wer was getan hat.
Eine Stelle, die daraus eine für Fremde unbedenkliche Sicht baut, gibt es
nicht.

Nach dieser Änderung entsteht die öffentliche Sicht auf ein Profil und seine
Ereignisse an genau einer Stelle und nur aus einer Positivliste: Was nicht
ausdrücklich erlaubt ist, kommt nicht hinein. Standort, Sensorwerte, Produkte,
Namen von Personen und interne Schlüssel können deshalb nicht nach außen
gelangen, auch nicht versteckt in verschachtelten Angaben. Ein Ort erscheint
nur als das, was der Nutzer selbst gewählt hat („Hamburg“), nie aus
Koordinaten. Wer in eine Beschreibung etwas tippt, das wie eine Adresse
aussieht oder den Namen eines Gartenmitglieds enthält, wird vor dem Speichern
gewarnt. Die Vorschau im eigenen Garten zeigt genau das, was Fremde sehen
würden.

Das Feature ist der Projektions-Teil von Issue #2141 (MT-048).

## Acceptance criteria

- [ ] **acceptance-1** Die öffentliche Sicht entsteht je Sichtbarkeitsstufe aus einer festen Positivliste. Ein Vergleichstest je Stufe belegt, dass sie weder Koordinaten noch Garten, Standort, Stellplatz, Sensorwerte, Produkte, Ersteller, Mitgliedernamen noch irgendeinen internen Schlüssel enthält — auch nicht verschachtelt (MT-048, PS-PRI-002).
- [ ] **acceptance-2** Der Baustein, der die öffentliche Sicht erzeugt, kann die Modelle für Garten, Standort, Stellplatz, Sensorwerte, Nutzer und Mitgliedschaften nicht einbinden; ein Prüftest schlägt fehl, sobald er es tut (PS-PRI-010).
- [ ] **acceptance-3** Ein Ereignis ist nie sichtbarer als sein Profil. Titel und Bildunterschrift erscheinen nur nach ausdrücklicher Freigabe, Tagebuchtext nie, und das Datum ist auf den Tag gerundet (PS-PRI-001, PS-PRI-002, §23.6).
- [ ] **acceptance-4** Eine Ortsangabe erscheint öffentlich nur als die vom Nutzer gewählte Stufe (keine, Land, Region, Stadt) mit dem vom Nutzer gewählten Namen; ohne Wahl erscheint kein Ort, auch wenn der Garten Koordinaten hat (PS-PRI-010).
- [ ] **acceptance-5** Sieht ein Profiltext wie eine Adresse aus oder enthält er den Namen eines Gartenmitglieds, erscheint ein Hinweis mit Bestätigung — beim Speichern eines Profils, das nicht nur im Haushalt sichtbar ist, und bevor ein Profil sichtbarer wird (PS-PRI-011, PS-PRI-030, PS-SOC-072).
- [ ] **acceptance-6** Die Vorschau im eigenen Garten stimmt Feld für Feld mit dem überein, was die öffentliche Seite desselben Profils liefert (§23.1, PS-UX-004).

## Test hooks

- **acceptance-1** — golden tests per visibility level against a deny list that also walks nested fields, after PS-ACC-030 and PS-ACC-017; URL values are checked base64- and URL-decoded — pending
- **acceptance-2** — import guard after PS-ACC-034 (the projection module imports neither `Location`, `Site`, `Slot`, `SensorReading`, `User` nor `Membership`), with a counter-probe inside the test — pending
- **acceptance-3** — unit tests: `min(event, identity)`; a milestone title and a photo caption stay out without release (PS-ACC-067, first two cases); `occurred_on` carries no time of day — pending
- **acceptance-4** — integration test after PS-ACC-031 (site with GPS and `location_disclosure = none` → no place name; `city` with label "Hamburg" → exactly "Hamburg") — pending
- **acceptance-5** — service tests on the rule steps (address heuristic, member display names, block list): save on a non-internal profile and raise of visibility both return the hint and need the confirmation (PS-ACC-067, third case) — pending
- **acceptance-6** — integration test: `GET …/identity/preview` equals `GET /api/v1/public/plants/{slug}` field by field for the same profile (needs F-42's route; until then against the projection function) — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-39 (Profil). Stützt sich auf F-25
`acceptance-4`: Dort ist jedes Feld jedes Ereignistyps als öffentlich
zulässig, optional oder nie öffentlich eingestuft; die Projektion liest diese
Einstufung und erfindet keine eigene. Vor F-42, das die Projektion ausliefert,
und vor F-44, das Ereignisse auf das Profil bringt.

**Zuschnitt gegenüber MT-048.** MT-048 nennt drei Dinge: die
Projektions-Engine mit Vergleichstests (dieses Feature), Bilder nur nach
Bereinigung und Pixel-Grenze (F-41) und das Outbound-Budget samt Prüftest
gegen direkte Provider-Aufrufe (F-49). Der Vergleichstest hier prüft die
Stufen „Jeder mit dem Link“ und „Für alle im Netz auffindbar“; die Stufe
„Nur für Folgende auf Mastodon“ existiert nur beim Provider und kommt mit
R-25.

**Regelprüfung.** PS-SOC-072 verlangt die Prüfung auch vor der Aufnahme eines
Ereignisses mit freigegebenen Freitextfeldern in die öffentliche Sicht. Der
Teil gehört zu F-44, das die Freigabe je Feld einführt; hier entstehen die
Prüfschritte selbst und ihre Anwendung auf Profiltexte.

**Gelesen, nicht geprüft.** Ob die Feld-Einstufung aus F-25 beim Start von
Sprint 14 für alle Ereignistypen vollständig vorliegt (F-25 ist `ready`, nicht
umgesetzt).

## Risks

- Eine Positivliste, die an einer zweiten Stelle nachgebaut wird (etwa für die Link-Vorschau in F-42), hebt den Schutz auf. Alle öffentlichen Antworten müssen durch diesen einen Baustein gehen.
- Die Erkennung von Adressen und Namen ist eine Heuristik: Sie warnt, sie sperrt nicht. Ein Nutzer kann bewusst bestätigen.

## References

- REQ-055 v1.6 §11.4, §17.1, §17.2, §17.4, §19.4, §23.1, §23.6; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048; Issue #2141; Roadmap-Eintrag R-24
