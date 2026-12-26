---
id: F-45
title: Profil-Extras — Foto zum Profil, Aufrufe, Jahresrückblick, Vorher/Nachher
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
---

## Description

Nach Sprint 14 und F-44 hat eine Pflanze ein Profil, und der Gärtner bestimmt,
was darauf erscheint. Ein neues Foto dorthin zu bringen kostet aber mehrere
Schritte, und das Profil zeigt nicht, ob es jemand angesehen hat oder wie
sich die Pflanze über die Zeit verändert hat.

Nach dieser Änderung gibt es auf der Pflanzenseite den Knopf „Foto zum
Profil“: Kamera, Vorschau, „Zeigen“ — die Bildbeschreibung ist vorbelegt, ein
weiterer Dialog entfällt. Wer ein Profil verwaltet, sieht, wie oft es
angesehen wurde. Ein Jahresrückblick fasst zusammen, wie oft gegossen wurde,
wie viele neue Blätter und Fotos dazukamen, und ein Vergleich stellt das
älteste neben das neueste gezeigte Foto. Rückblick und Vergleich erscheinen
auf dem öffentlichen Profil nur, wenn der Gärtner sie einschaltet.

## Acceptance criteria

- [ ] **acceptance-1** „Foto zum Profil“ auf der Pflanzenseite bringt ein eben aufgenommenes Foto mit höchstens zwei weiteren Taps (Vorschau bestätigen, „Zeigen“) auf ein geteiltes Profil; die Bildbeschreibung ist vorbelegt, und es erscheint kein Pflichtdialog (PS-UX-031, PS-SOC-004a).
- [ ] **acceptance-2** Wer ein Profil verwaltet, sieht „Dein Profil wurde {n}-mal angesehen“. Gezählt wird je Tag ohne Absender und ohne Cookie, einzelne Zugriffe werden nicht gespeichert, und die Zahl erscheint nie öffentlich (PS-UX-016).
- [ ] **acceptance-3** Der Jahresrückblick („{Name} wurde {Jahr} {n}× gegossen, hat {m} neue Blätter bekommen und {k} Fotos gesammelt“) zählt nur Angaben, die öffentlich zulässig sind; auf dem öffentlichen Profil erscheint er nur, wenn der Gärtner ihn einschaltet (PS-UX-017).
- [ ] **acceptance-4** Der Vergleich „Vorher/Nachher“ stellt das älteste und das neueste Foto nebeneinander, das auf dem Profil wirksam sichtbar ist; auf dem öffentlichen Profil erscheint er nur, wenn der Gärtner ihn einschaltet, und er zeigt nie ein Foto, das dort nicht ohnehin sichtbar wäre (PS-UX-018).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 at 390 × 844 (case behind PS-ACC-085: at most two taps between triggering the camera and the visible result, no dialog); vitest for `photo-to-profile`; integration test: the photo is recorded as `photo_added` with the profile's level — pending
- **acceptance-2** — integration tests: a public request raises the day counter, no document or log line stores the sender, the counter is absent from `GET /api/v1/public/plants/{slug}`; viewer sees no counter, grower does (`identity-view-count`) — pending
- **acceptance-3** — unit tests on the aggregate behind `GET …/identity/year-review`: only `public_safe` counters, a year without events yields no card; integration test: `year_review` absent from the public answer until `show_year_review` — pending
- **acceptance-4** — unit tests on the pair selection (oldest and newest effectively visible photo; with one photo no pair; an internal photo is never chosen); integration test: `before_after` absent from the public answer until `show_before_after` — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-44: „Foto zum Profil“ stützt sich
darauf, dass eine eigene Handlung sofort auf dem Profil erscheint (F-44
`acceptance-4`), und der Vergleich darauf, welche Fotos wirksam sichtbar
sind. Zweites und letztes Feature von Sprint 15.

**Kamera und Hochladen.** Die Aufnahme nutzt den vorhandenen Weg für Fotos
(REQ-052, Profil `gallery`); bei schlechtem Netz bleibt das Foto lokal und
wird später hochgeladen. Ein zweiter Weg zum Hochladen entsteht nicht.

**Zählung der Aufrufe.** REQ-055 lässt die Technik offen (HyperLogLog oder
einfache Tageszahl). Eine einfache Tageszahl je Profil genügt; sie zählt
Aufrufe, nicht Besucher. Ob Abrufe für die Link-Vorschau mitzählen, legt die
Umsetzung fest und nennt es im Hilfetext.

**Gelesen, nicht geprüft.** Ob die Bildunterschrift eines Fotos als
vorbelegte Bildbeschreibung taugt: PS-UX-031 nennt „Vorlage/Bildunterschrift“,
PS-SOC-031 lässt die Bildunterschrift nur zu, wenn sie freigegeben ist. Das
Feature belegt aus der Vorlage vor.

## Risks

- Der Jahresrückblick nennt, wie oft gegossen wurde. Das ist ein Zählwert, kein Einzelereignis; trotzdem verrät er über ein Jahr grob, wie regelmäßig jemand zu Hause ist. Er ist deshalb für das öffentliche Profil abgeschaltet, bis der Gärtner ihn einschaltet.
- Die Aufrufzahl lässt sich von außen hochtreiben; sie ist eine Freude für den Besitzer, keine Messgröße.

## References

- REQ-055 v1.6 §25.3, §26, §23.1, §23.6; Roadmap-Eintrag R-24
