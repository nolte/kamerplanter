---
id: F-44
title: Was auf dem Profil erscheint
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check: null
---

## Description

Ein Profil aus Sprint 14 zeigt Name, Art, „Seit …“, Beschreibung und
Profilbild. Was mit der Pflanze passiert — ein neues Blatt, ein Foto, ein
Umtopfen — steht im Verlauf, erscheint aber nirgends auf dem Profil, und der
Verlauf zeigt bei jedem Ereignis „wird nirgends gezeigt“.

Nach dieser Änderung bestimmt der Gärtner, was auf dem Profil erscheint: je
Ereignis im Verlauf und je Art von Ereignis unter „Was soll {Name}
erzählen?“. Ein Ereignis ist dabei nie sichtbarer als das Profil selbst. Das
öffentliche Profil zeigt die freigegebenen Ereignisse mit einem kurzen,
vorgegebenen Satz, dem Tag und den Fotos. Ein Foto oder ein Meilenstein, den
man gerade selbst angelegt hat, steht sofort auf einem geteilten Profil;
einzelne Gießvorgänge erscheinen dort nicht.

Die Änderung der Sichtbarkeit je Ereignis war für R-23 vorgesehen und ist
hierher verschoben, weil sie erst mit einem Profil wirkt.

## Acceptance criteria

- [ ] **acceptance-1** Im Verlauf lässt sich für ein Ereignis einstellen, wer es sehen darf. Wirksam ist höchstens die Stufe des Profils; die gewählte Stufe bleibt gespeichert und gilt, sobald das Profil sichtbarer wird, und die Antwort nennt die tatsächlich wirksame Stufe (PS-EVT-005, PS-PRI-001).
- [ ] **acceptance-2** Das öffentliche Profil zeigt die wirksam sichtbaren Ereignisse mit Vorlagentext, Tagesdatum, dem Kennzeichen „automatisch“ bei Ereignissen aus Sensoren und Automationen und Fotos mit Bildbeschreibung aus der Vorlage; nachgetragene Ereignisse bleiben intern (§23.6, PS-PRI-031, PS-SOC-031, PS-EVT-006).
- [ ] **acceptance-3** Unter „Was soll {Name} erzählen?“ legt der Gärtner je Art von Ereignis fest, ob es auf dem Profil erscheint — in der einfachen Ansicht mit drei Fragen, in der erweiterten als Tabelle. Freigeben lassen sich nur Angaben, die als optional eingestuft sind; „Standard wiederherstellen“ setzt alles zurück (PS-UX-005, PS-SOC-004, PS-SOC-005).
- [ ] **acceptance-4** Fotos und Meilensteine, die die handelnde Person gerade selbst angelegt hat, erscheinen auf einem geteilten Profil sofort und ohne Rückfrage; einzelne Gießvorgänge erscheinen nicht (PS-SOC-004a).
- [ ] **acceptance-5** Ein Ereignis einer anderen Pflanze oder eines anderen Gartens lässt sich über diese Pflanze weder lesen noch ändern; die Antwort unterscheidet nicht zwischen „fremd“ und „nicht vorhanden“ (PS-SEC-034).

## Test hooks

- **acceptance-1** — router tests on `PATCH …/timeline/events/{event_key}`: every valid level 200, answer carries `effective_visibility`, no error for a level above the profile (PS-ACC-016); vitest: control in the timeline row, hint "Post existiert" not shown without a provider; E2E: change in the timeline, event appears on the shared profile — pending
- **acceptance-2** — integration tests on `GET /api/v1/public/plants/{slug}/events`: template text in the profile language, `occurred_on` without time, `is_automatic`, alt text from the template and never from an unreleased caption (PS-ACC-067), an event with origin `backfill` absent; vitest for `public-event-{key}` — pending
- **acceptance-3** — model tests: `disclose` with a field classed `never` or `public_safe` → 422 `policy.field_not_disclosable` (PS-ACC-026, first half), unknown event type 422; router tests on `GET/PUT …/identity/policy` and `…/policy/reset`; vitest: three questions (`policy-simple-{question}`), extended table (`policy-row-{event_type}`), reset — pending
- **acceptance-4** — integration test after PS-ACC-079: a photo created through the own action appears at once in the public events of an `unlisted` profile with template alt text; a watering event of the same plant does not appear; a photo created by another member follows the mode — pending
- **acceptance-5** — negative tests after PS-ACC-066 (timeline part): `PATCH …/{X}/timeline/events/{event_of_Y}` 404 within one tenant and across tenants; AST guard that the route uses both path segments in a lookup — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-39 bis F-43 (Sprint 14) und nach
F-27 (Verlauf-Tab, Sprint 10), dessen Zeilen das Bedienelement bekommen.
Erstes Feature von Sprint 15 und sein Nachweis: `acceptance-1` prüft den
ersten Teil des Wertsatzes.

**Keine Freigabe-Regel des Gartens (Betreiberentscheidung 2026-12-26).** Die
Garten-Einstellung „wer darf Beiträge freigeben“ (REQ-055 PS-SEC-035) liegt
vollständig in R-25 (F-51), Einstellung und Durchsetzung zusammen. Dieses
Feature legt kein solches Feld an und setzt nichts davon durch. In R-24 darf
jeder Gärtner die Erzähl-Einstellungen eines Profils ändern; die in
PS-UX-005 beschriebenen deaktivierten Optionen („Das legt die Leitung fest“)
kommen mit F-51.

**Festlegung der Planung, widerruflich: Wochenrückblick erst in R-25.** Das
Sammeln von Gießvorgängen zu einem Wochenrückblick (PS-SOC-021) bleibt in
R-25 (F-51), wie in REQ-055 §37. R-24 hält einzelne Gießvorgänge nur vom
Profil fern. REQ-055 §27 und PS-ACC-079 lesen sich so, als erschiene der
Wochenrückblick schon ohne Mastodon auf dem Profil; bis F-51 ist das nicht
der Fall.

**Ohne Mastodon.** „Gleich erzählen“ und „Erst fragen“ haben ohne verknüpftes
Konto nur die Bedeutung „auf dem Profil zeigen“ oder nicht; eine Liste
wartender Entwürfe entsteht nicht (PS-SOC-004a, §27). Grenzen für Beiträge,
Ruhezeiten, Hashtags und Erwähnungen in den Einstellungen wirken erst mit
R-25 und werden hier weder angeboten noch geprüft.

**Bestehende Profile.** Profile aus Sprint 14 haben noch keine
Erzähl-Einstellungen; dieses Feature füllt sie mit dem Standard.

**Regelprüfung.** Bevor ein Ereignis mit freigegebenem Titel oder
freigegebener Bildunterschrift in die öffentliche Sicht kommt, laufen die
Prüfschritte aus F-40 (PS-SOC-072).

## Risks

- Der Verlauf bestehender Pflanzen besteht größtenteils aus nachgetragenen Ereignissen, und die bleiben intern. Ein frisch geteiltes Profil einer alten Pflanze zeigt deshalb zunächst kaum Ereignisse, bis der Gärtner einzelne freigibt — ob nachgetragene Ereignisse von Hand freigegeben werden dürfen, sagt PS-EVT-006 nicht ausdrücklich („nie automatisch veröffentlicht“).
- „Eigene Handlung = Zustimmung“ gilt nur für die Person, die das Foto anlegt. In einem Garten mit mehreren Gärtnern erscheint ein Foto sofort auf einem geteilten Profil, ohne dass die Person gefragt wurde, die das Profil angelegt hat.
- Der Nachweis des Wertsatzes deckt „bestimmt je Ereignis“; „ein eben aufgenommenes Foto steht mit zwei Taps auf dem Profil“ steht in F-45 `acceptance-1`.

## Open questions

- Die einfache Ansicht bietet für das Gießen „Einmal pro Woche“ an (PS-UX-005). Bis R-25 den Wochenrückblick liefert, hätte die Wahl keine sichtbare Wirkung. Soll die Option in R-24 fehlen, oder erscheint sie mit dem Hinweis, dass der Wochenrückblick später kommt?

## References

- REQ-055 v1.6 §10.1, §11.4, §12.2, §12.3, §17.1, §23.2, §23.3, §23.6, §25.4; Roadmap-Einträge R-23, R-24
