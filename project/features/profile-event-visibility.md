---
id: F-44
title: Was auf dem Profil erscheint
status: in_progress
roadmap_item: R-24
sprint: 15
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: overlap
    target: F-40
    resolution: proceed
    evidence: F-40 acceptance-3 ('Ein Ereignis ist nie sichtbarer als sein Profil … Datum auf den Tag gerundet', PS-PRI-001) and F-44 acceptance-1/-2 ('Wirksam ist höchstens die Stufe des Profils', 'Tagesdatum') check the same clamp and the same rounding.
    rationale: F-40 owns the projection function (min(), field allowlist, date rounding); F-44 owns PATCH …/timeline/events/{key}, the stored level and the public events route. Paragraph in '## Consistency notes'.
  - kind: overlap
    target: F-51
    resolution: proceed
    evidence: F-51 acceptance-1 ('nicht erzählen / erst fragen / gleich erzählen / einmal pro Woche') and F-44 acceptance-3 ('legt der Gärtner je Art von Ereignis fest, ob es auf dem Profil erscheint') both deliver the editor behind PUT …/identity/policy (REQ-055:1346).
    rationale: F-44 owns model, routes, reset and the profile meaning of the modes; F-51 adds the provider effect, trust phase and governance. Paragraph in '## Consistency notes'.
  - kind: overlap
    target: F-45
    resolution: proceed
    evidence: F-44 acceptance-4 and F-45 acceptance-1 both cite PS-SOC-004a and both test 'own photo appears at once on a shared profile' (PS-ACC-079 names 'Foto zum Profil' as the trigger, REQ-055:1836).
    rationale: F-44 owns the rule (show_own_actions_immediately) for every creation path and carries the PS-ACC-079 integration test; F-45 owns the button and the tap count. Paragraph in '## Consistency notes'.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:393
    resolution: revisit-after operator decision on manual release of backfilled events
    evidence: 'PS-EVT-006: backfill events have visibility = internal and are ''nie automatisch veröffentlicht''; PS-EVT-005 (:389) and PS-PRI-001 (:916) let PATCH store any level for any event.'
    rationale: acceptance-1 and acceptance-2 contradict for a backfilled event set to public; after F-26's migration and after every tenant import all events are backfilled. Open question for the operator.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:542
    resolution: proceed
    evidence: 'PS-SOC-004a: own photos/milestones at once, ''alles andere folgt dem Modus''. PS-ACC-079 (:1836) ties ''watering never appears'' to mode digest. No text defines what mode ''review'' means without a connection; PS-ACC-067 (:1809) only shows that ''auto'' appears.'
    rationale: acceptance-4 reworded to define the modes without a linked account.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1398
    resolution: proceed
    evidence: GET /api/v1/public/plants/{slug}/events is public and falls under 404 parity, capability token and slowapi limits (:1403, PS-SEC-010 :999). F-42 acceptance-3 pins these for the profile route only.
    rationale: Added to the hook of acceptance-2; otherwise the new route is the one public path without the parity test.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1500
    resolution: proceed
    evidence: §25.2 lists 'Was soll {Name} erzählen?' under 'bei Modul social'; PS-UX-001 (:1508) says it works without the module, without the Mastodon column. The module arrives with F-48 (R-25).
    rationale: F-44 follows PS-UX-001; the spec contradicts itself.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:551
    resolution: proceed
    evidence: policy.rules[*].set_by is an account reference (:551) that the account erasure must null (PS-PRI-052 :966). No F-44 criterion says whether R-24 stores it; F-51 acceptance-7 needs it.
    rationale: 'Recorded as an open question: store set_by from F-44 on (then erasure and Art. 15 hook here) or leave it empty until F-51.'
  - kind: prior-art
    target: project/features/plant-event-backfill.md:114
    resolution: proceed
    evidence: 'F-26 outlook: ''Once R-24 makes per-event visibility changeable, plant_events carries user state a backfill cannot reconstruct; the exclusion from the archive has to be re-checked then.'' F-25 acceptance-6 excludes plant_events from the archive.'
    rationale: Consistent with F-39 acceptance-7 (imported profiles arrive internal), but per-event releases are lost on import; stated in the notes.
  - kind: prior-art
    target: project/features/plant-timeline-tab.md:58
    resolution: proceed
    evidence: F-27 owns GET …/timeline only. GET …/timeline/events/{event_key} (REQ-055:1355) has no owner.
    rationale: The single-event GET is owned here; its 404 test is added to the hook of acceptance-5.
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

- [ ] **acceptance-1** Im Verlauf lässt sich für ein Ereignis einstellen, wer es sehen darf. Wirksam ist höchstens die Stufe des Profils; die gewählte Stufe bleibt gespeichert und gilt, sobald das Profil sichtbarer wird, und die Antwort nennt die tatsächlich wirksame Stufe. Das gilt auch für nachgetragene Ereignisse: Sie lassen sich einzeln von Hand freigeben (PS-EVT-005, PS-PRI-001; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-2** Das öffentliche Profil zeigt die wirksam sichtbaren Ereignisse mit Vorlagentext, Tagesdatum, dem Kennzeichen „automatisch“ bei Ereignissen aus Sensoren, Home Assistant, Automationen und KI und Fotos mit Bildbeschreibung aus der Vorlage; nachgetragene Ereignisse sind zunächst intern und erscheinen erst, wenn der Gärtner sie einzeln freigibt — nie von allein (§23.6, PS-PRI-031, PS-SOC-031, PS-EVT-006; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-3** Unter „Was soll {Name} erzählen?“ legt der Gärtner je Art von Ereignis fest, ob es auf dem Profil erscheint — in der einfachen Ansicht mit drei Fragen, in der erweiterten als Tabelle. Freigeben lassen sich nur Angaben, die als optional eingestuft sind; „Standard wiederherstellen“ setzt alles zurück (PS-UX-005, PS-SOC-004, PS-SOC-005).
- [ ] **acceptance-4** Fotos und Meilensteine, die die handelnde Person gerade selbst angelegt hat, erscheinen auf einem geteilten Profil sofort und ohne Rückfrage; einzelne Gießvorgänge erscheinen im Standard nicht. Ohne verknüpftes Konto heißt „gleich erzählen“: erscheint auf dem Profil; „erst fragen“ und „nicht erzählen“: erscheint nicht, bis der Gärtner das einzelne Ereignis freigibt (PS-SOC-004a, §27).
- [ ] **acceptance-5** Ein einzelnes Ereignis lässt sich über seine Pflanze abrufen. Ein Ereignis einer anderen Pflanze oder eines anderen Gartens lässt sich über diese Pflanze weder lesen noch ändern; die Antwort unterscheidet nicht zwischen „fremd“ und „nicht vorhanden“ (PS-SEC-034).

## Test hooks

- **acceptance-1** — router tests on `PATCH …/timeline/events/{event_key}`: every valid level 200, answer carries `effective_visibility`, no error for a level above the profile (PS-ACC-016); vitest: control in the timeline row, hint "Post existiert" not shown without a provider; E2E: change in the timeline, event appears on the shared profile — pending
- **acceptance-2** — integration tests on `GET /api/v1/public/plants/{slug}/events`: template text in the profile language, `occurred_on` without time, `is_automatic`, alt text from the template and never from an unreleased caption (PS-ACC-067), `is_automatic` for each of the origins `sensor`, `home_assistant`, `automation`, `ai`; an event with origin `backfill` is absent until its level is raised by hand through `PATCH`, then present; no rule or mode ever raises the level of a backfilled event; the events route answers like F-42 `acceptance-3` for an internal profile, a wrong secret part and an unknown slug, and its request limits apply; vitest for `public-event-{key}` — pending
- **acceptance-3** — model tests: `disclose` with a field classed `never` or `public_safe` → 422 `policy.field_not_disclosable` (PS-ACC-026, first half), unknown event type 422; router tests on `GET/PUT …/identity/policy` and `…/policy/reset`; vitest: three questions (`policy-simple-{question}`), extended table (`policy-row-{event_type}`), reset — pending
- **acceptance-4** — integration test after PS-ACC-079: a photo created through the own action appears at once in the public events of an `unlisted` profile with template alt text; a watering event of the same plant does not appear; a photo created by another member follows the mode: `auto` appears, `review` and `none` do not until the event is released by hand. This feature carries the PS-ACC-079 test; F-45 tests the button and the tap count only — pending
- **acceptance-5** — negative tests after PS-ACC-066 (timeline part): `PATCH …/{X}/timeline/events/{event_of_Y}` and `GET …/{X}/timeline/events/{event_of_Y}` 404 within one tenant and across tenants; `GET …/{X}/timeline/events/{event_of_X}` 200; AST guard that the route uses both path segments in a lookup — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: drei Überschneidungen, alle mit `proceed`
begründet (die drei folgenden Absätze). Die Betreiberfrage des Laufs ist am
selben Tag entschieden: Nachgetragene Ereignisse sind zunächst intern und
lassen sich einzeln von Hand freigeben, nie automatisch (`acceptance-1`,
`acceptance-2`); nichts blockiert `ready`. Im Code gibt es weder `plant_events` noch eine Verlauf-Route; alles
hier baut auf Spezifiziertem (F-25, F-27).

**Überschneidung mit F-40 (proceed).** F-40 besitzt die Projektion als reine
Funktion: das Klemmen auf die Stufe des Profils, die Positivliste der Felder
und das Runden des Datums. F-44 besitzt das Ändern je Ereignis
(`PATCH …/timeline/events/{key}`), die gespeicherte Stufe, die Freigabe je
Feld und die öffentliche Ereignis-Route und ruft dieselbe Funktion auf. Die
Regel wird einmal gebaut und hier über die Route geprüft.

**Überschneidung mit F-51 (proceed).** Beide Features arbeiten an den
Erzähl-Einstellungen hinter `PUT …/identity/policy`. F-44 besitzt Modell,
Routen, das Zurücksetzen und die Bedeutung der Wahl für das Profil; angeboten
werden hier „nicht erzählen“, „erst fragen“ und „gleich erzählen“. F-51 fügt
die Wirkung auf Mastodon, „einmal pro Woche“, die Vertrauensphase der ersten
zehn Beiträge und die Freigabe-Regel des Gartens hinzu und baut den Editor
nicht neu.

**Überschneidung mit F-45 (proceed).** Beide zitieren PS-SOC-004a. F-44
besitzt die Regel „eigene Handlung erscheint sofort“ für jeden Weg, auf dem
ein Foto entsteht, und trägt den Integrationstest nach PS-ACC-079. F-45
besitzt den Knopf „Foto zum Profil“, die Vorschau und die Zahl der Taps
(PS-ACC-085) und prüft das sofortige Erscheinen nicht noch einmal.

**Einzelnes Ereignis abrufen.** F-27 besitzt nur die Liste
(`GET …/timeline`). Der Abruf eines einzelnen Ereignisses
(`GET …/timeline/events/{event_key}`, REQ-055 §23.2) gehört zu diesem
Feature; `acceptance-5` prüft ihn mit.

**Öffentliche Ereignis-Route.** Sie fällt unter dieselben Regeln wie die
Profil-Route aus F-42: gleiche Antwort für nicht vorhandene und nicht
freigegebene Profile, geheimer Link-Teil, Abrufbegrenzung. Der Test-Hook von
`acceptance-2` nimmt das auf, sonst wäre sie der einzige öffentliche Weg ohne
diese Prüfung.

**Stufen je Ereignis.** REQ-055 §17.1 kennt je Ereignis „intern“, „für
Folgende“ und „öffentlich“. „Für Folgende“ wirkt erst mit einem verknüpften
Konto (R-25); bis dahin wird die Stufe gespeichert und wirkt wie „intern“.

**Garten-Archiv.** Ereignisse reisen nicht im Archiv mit (F-25
`acceptance-6`), Profile schon (F-39 `acceptance-7`). Freigaben je Ereignis
gehen beim Import verloren; die nachgetragenen Ereignisse des importierten
Gartens sind intern. F-26 hat das als Ausblick vermerkt
(`plant-event-backfill.md:114`).

**Widerspruch in der Spec.** §25.2 führt „Was soll {Name} erzählen?“ unter
dem Modul für Veröffentlichungen, PS-UX-001 ohne Modul und ohne die
Mastodon-Spalte. Das Feature folgt PS-UX-001; das Modul kommt erst mit F-48.

**Vom Lauf nicht geprüft.** Die Einstufung der Felder je Ereignistyp über
drei Typen hinaus (§11.2), PS-ACC-026, Anhang M, der Zustand der Zeilen aus
F-27 nach diesem Feature.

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

**Aus der Prüfung von F-40 (2027-01-01).** `care_category`, `pest_name`,
`label` (Krankheit) und `unit` können aus einem Archiv freien Text enthalten.
Bevor ihre Freigabe angeboten wird, sind sie auf bekannte Werte zu beschränken
oder durch die Texthinweise zu führen. Dass Reihenfolge, Cursor und Anzahl dem
gezeigten Datum folgen, braucht einen Test.

**Oberfläche, Stand 2027-01-02.** Gebaut sind „Wer darf das sehen?“ in der
Zeile des Verlaufs (`acceptance-1`), der Verlauf auf der öffentlichen Seite
und in der Vorschau (`acceptance-2`), „Was soll {Name} erzählen?“ mit drei
Fragen und je Art (`acceptance-3`) und der Schalter für eigene Fotos und
Meilensteine (`acceptance-4`). Die erweiterte Ansicht ist auf jeder Breite
eine Liste aus Karten, keine Tabelle: Auf 360 px wäre eine Tabelle seitlich zu
schieben. Nachweise: vitest `ToldEvents`, `TimelineVisibility`,
`PublicEvents` und die axe-Tests; E2E TC-055-048 und TC-055-049 laufen im
Nightly und sind bis dahin nur eingesammelt.

**Pausierte und archivierte Profile.** Was entsteht, während ein Profil
pausiert oder ein Archiv ist, erscheint weder durch eine Regel noch als eigene
Handlung, auch nicht nach dem Fortsetzen (REQ-055 §9.5). Beide Hinweise im Tab
sagen das; einzeln freigeben lässt es sich im Verlauf.

## Risks

- Der Verlauf bestehender Pflanzen besteht größtenteils aus nachgetragenen Ereignissen, und die sind zunächst intern. Ein frisch geteiltes Profil einer alten Pflanze zeigt deshalb kaum Ereignisse, bis der Gärtner einzelne von Hand freigibt; eine Sammelfreigabe gibt es nicht.
- „Eigene Handlung = Zustimmung“ gilt nur für die Person, die das Foto anlegt. In einem Garten mit mehreren Gärtnern erscheint ein Foto sofort auf einem geteilten Profil, ohne dass die Person gefragt wurde, die das Profil angelegt hat.
- Der Nachweis des Wertsatzes deckt „bestimmt je Ereignis“; „ein eben aufgenommenes Foto steht mit zwei Taps auf dem Profil“ steht in F-45 `acceptance-1`.

## Open questions

Keine. Die drei Fragen der Planung sind für die Umsetzung am 2027-01-02
festgelegt, widerruflich (REQ-055 v1.21):

- **„Einmal pro Woche“** wird bis F-51 weder angeboten noch von der API
  angenommen. Der Standard für das Gießen ist „nicht erzählen“.
- **`set_by`** wird bis F-51 nicht gespeichert. An einer Regel steht kein
  Verweis auf ein Konto.
- **Stufe oder Regel:** Eine von Hand gesetzte Stufe am einzelnen Ereignis
  gewinnt in beide Richtungen und ist von einer Stufe aus der Regel
  unterscheidbar gespeichert. Sie bleibt auf die Stufe des Profils begrenzt.

Ebenfalls am 2027-01-02 festgelegt, widerruflich:

- „Meilenstein“ umfasst neues Blatt, Blüte, Frucht, erholt und sonstige
  Meilensteine, „Foto“ die Galerie und Tagebucheinträge der Art „Foto“.
- „Eigene Handlung“ zählt nur für eine angemeldete Person und nur, solange das
  Profil wirklich zu sehen ist, also nicht gesperrt, nicht abgeschaltet und
  nicht von einer eingeschränkten Art. Was vorher entstand, kommt beim Teilen
  nicht nach. Alle Fotos müssen von ihr selbst stammen.
- Eine Freigabe von Hand gilt für die Fotos, die das Ereignis dabei hatte. Ein
  Foto, das später dazukommt, nimmt sie zurück. Ohne Profil lässt sich nichts
  freigeben.
- Was entsteht, während das Profil pausiert, gesperrt oder archiviert ist,
  wartet auf eine Freigabe von Hand, auch nach dem Fortsetzen.
- Ein Text, der eine Person nennt, bleibt zurückgehalten, bis jemand ihn
  bestätigt, auch wenn die Person den Garten verlässt oder ihr Konto löscht.
- Wer ein Profil löscht, nimmt alle Freigaben der Ereignisse dieser Pflanze
  zurück (PS-PI-019). Von Hand auf „intern“ gestellte Ereignisse bleiben es.
- Wird das Konto der handelnden Person gelöscht, folgt ihr Foto wieder der
  Regel seiner Art.

## References

- REQ-055 v1.22 §10.1, §11.4, §12.2, §12.3, §17.1, §23.2, §23.3, §23.6, §25.4; Roadmap-Einträge R-23, R-24
