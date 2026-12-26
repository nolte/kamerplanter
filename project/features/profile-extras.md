---
id: F-45
title: Profil-Extras — Foto zum Profil, Aufrufe, Jahresrückblick, Vorher/Nachher
status: ready
roadmap_item: R-24
sprint: 15
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: overlap
    target: F-44
    resolution: proceed
    evidence: F-45 acceptance-1 and F-44 acceptance-4 both cite PS-SOC-004a; the F-45 hook ('photo is recorded as photo_added with the profile's level', PS-UX-031 :1557) and the F-44 hook (PS-ACC-079) check the same immediate appearance.
    rationale: F-45 owns button, preview and tap count (PS-ACC-085), F-44 the rule and the PS-ACC-079 test. Paragraph in '## Consistency notes'.
  - kind: prior-art
    target: src/frontend/src/components/identification/ImageCapturePanel.tsx:303
    resolution: proceed
    evidence: Camera capture via <input capture="environment"> exists (:303, gallery profile named at :30). An offline queue with a 'plantPhoto' kind exists under features/gardenPlanner/offline (ConflictDialog.tsx:57, OfflineSyncHost.tsx:58).
    rationale: '''Ein zweiter Weg zum Hochladen entsteht nicht'' is achievable; whether the queue is usable outside the garden planner is unestablished.'
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1529
    resolution: proceed
    evidence: PS-UX-018 places the comparison 'Im Verlauf-Tab und auf dem Profil (Opt-in)'. acceptance-4 named no internal place.
    rationale: acceptance-4 now names the tab 'Verlauf'.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:968
    resolution: proceed
    evidence: PS-UX-016 (:1525) asks for day counters 'NFR-011 konform'; the retention table R-28…R-37 (:970-981) has no row for them.
    rationale: Store and lifetime of the day counters are an open question; a new collection would also hit the inventory guards.
  - kind: prior-art
    target: project/features/public-plant-profile.md:41
    resolution: proceed
    evidence: year_review?, before_after? and the absence of view_count are fields of GET /api/v1/public/plants/{slug} (REQ-055:1397), the route F-42 owns.
    rationale: F-45 extends F-42's response; no shared criterion.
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
- [ ] **acceptance-2** Wer ein Profil verwaltet, sieht „Dein Profil wurde {n}-mal angesehen“. Gezählt wird je Tag ohne Absender und ohne Cookie, einzelne Zugriffe werden nicht gespeichert, und die Zahl erscheint nie öffentlich; wie lange die Tageszahlen aufbewahrt werden, ist offen (siehe „Open questions“) (PS-UX-016).
- [ ] **acceptance-3** Der Jahresrückblick („{Name} wurde {Jahr} {n}× gegossen, hat {m} neue Blätter bekommen und {k} Fotos gesammelt“) zählt nur Angaben, die öffentlich zulässig sind; auf dem öffentlichen Profil erscheint er nur, wenn der Gärtner ihn einschaltet (PS-UX-017).
- [ ] **acceptance-4** Der Vergleich „Vorher/Nachher“ steht im Tab „Verlauf“ und stellt das älteste und das neueste Foto nebeneinander, das auf dem Profil wirksam sichtbar ist; auf dem öffentlichen Profil erscheint er nur, wenn der Gärtner ihn einschaltet, und er zeigt nie ein Foto, das dort nicht ohnehin sichtbar wäre (PS-UX-018).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 at 390 × 844 (case behind PS-ACC-085: at most two taps between triggering the camera and the visible result, no dialog); vitest for `photo-to-profile`; integration test: the photo is recorded as `photo_added` with the profile's level (its immediate appearance on the shared profile is tested in F-44 `acceptance-4`, PS-ACC-079) — pending
- **acceptance-2** — integration tests: a public request raises the day counter, no document or log line stores the sender, the counter is absent from `GET /api/v1/public/plants/{slug}`; viewer sees no counter, grower does (`identity-view-count`) — pending
- **acceptance-3** — unit tests on the aggregate behind `GET …/identity/year-review`: only `public_safe` counters, a year without events yields no card; integration test: `year_review` absent from the public answer until `show_year_review` — pending
- **acceptance-4** — vitest: the comparison is shown in the tab "Verlauf" before any opt-in; unit tests on the pair selection (oldest and newest effectively visible photo; with one photo no pair; an internal photo is never chosen); integration test: `before_after` absent from the public answer until `show_before_after` — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: eine Überschneidung, mit `proceed`
begründet (nächster Absatz); nichts blockiert `ready`.

**Überschneidung mit F-44 (proceed).** Beide zitieren PS-SOC-004a. F-44
besitzt die Regel „eigene Handlung erscheint sofort“ und trägt den
Integrationstest nach PS-ACC-079. F-45 besitzt den Knopf, die Vorschau und
die Zahl der Taps (PS-ACC-085) und prüft nur, dass das Foto als Ereignis mit
der Stufe des Profils angelegt wird.

**Öffentliche Antwort.** Jahresrückblick und Vergleich sind Felder der
Antwort von `GET /api/v1/public/plants/{slug}`, die F-42 besitzt; dieses
Feature erweitert sie, ein gemeinsames Kriterium gibt es nicht.

**Vorhandenes, das genutzt wird.** Die Kameraaufnahme gibt es
(`src/frontend/src/components/identification/ImageCapturePanel.tsx:303`). Eine
Warteschlange für Fotos ohne Netz gibt es im Gartenplaner
(`features/gardenPlanner/offline`); ob sie außerhalb des Gartenplaners
nutzbar ist, hat der Lauf nicht festgestellt.

**Vom Lauf nicht geprüft.** REQ-052 §8.2 und das Hochlade-Profil `gallery`
im Backend; das Aggregat des Jahresrückblicks gegen REQ-055 §11.2.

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

## Open questions

- Wie lange werden die Tageszahlen der Aufrufe aufbewahrt? PS-UX-016 verlangt eine Lösung im Sinn von NFR-011, die Aufbewahrungstabelle von REQ-055 (R-28 bis R-37) hat dafür keine Zeile. Vorschlag: Tageszahlen nach einer vom Betreiber gewählten Zahl von Tagen zu einer Summe zusammenfassen und mit dem Profil löschen. Eine eigene Collection müsste in Lösch- und Export-Inventar eingestuft werden.

## References

- REQ-055 v1.6 §25.3, §26, §23.1, §23.6; Roadmap-Eintrag R-24
