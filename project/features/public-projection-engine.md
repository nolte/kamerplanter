---
id: F-40
title: Öffentliche Projektion aus Positivliste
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
  - kind: overlap
    target: F-44
    resolution: proceed
    evidence: F-40 acceptance-3 (never more visible than the profile; title/caption only after release; day-rounded date) vs profile-event-visibility.md acceptance-1/-2 (effective level capped by the profile; template text, day date)
    rationale: 'Same rule PS-PRI-001 from two sides: F-40 owns the pure projection function, F-44 the per-event setting, the per-field release and the public events route. Paragraph in ''## Consistency notes''.'
  - kind: overlap
    target: F-50
    resolution: proceed
    evidence: F-40 acceptance-5 (address heuristic, member names, links, block list — PS-SOC-072) vs manual-post-publishing.md:33 (links, member names, block list — PS-SOC-070)
    rationale: F-40 builds the rule steps, F-50 composes them into the pre-send chain and must reuse them. Paragraph in '## Consistency notes'.
  - kind: prior-art
    target: F-25
    resolution: proceed
    evidence: plant-event-recorder.md:67 classifies every field of every event type; F-25 is ready, sprint 10; no plant_events in app/
    rationale: The projection reads F-25's classification; the dependency is ordered (sprint 10 before 14).
  - kind: prior-art
    target: src/backend/app/domain/models/
    resolution: proceed
    evidence: membership.py:20 Membership, observation.py:34 SensorReading, site.py:495 Slot, :630 Location, :821 Site, user.py:54 User
    rationale: All six names of the import guard exist, so it is not vacuous; acceptance-5's member-name check needs memberships and therefore lives outside the guarded projection module.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SEC-010
    resolution: proceed
    evidence: REQ-055:999 an internal profile answers 404 publicly; :934 media URLs are refused for internal and bound to the epoch; :1521 the preview is shown before the first publication
    rationale: acceptance-6 as first written was untestable for the main case (an internal profile has no public page); reworded.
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

- [x] **acceptance-1** Die öffentliche Sicht entsteht je Sichtbarkeitsstufe aus einer festen Positivliste. Ein Vergleichstest je Stufe belegt, dass sie weder Koordinaten noch Garten, Standort, Stellplatz, Sensorwerte, Produkte, Ersteller, Mitgliedernamen noch irgendeinen internen Schlüssel enthält — auch nicht verschachtelt (MT-048, PS-PRI-002).
- [x] **acceptance-2** Der Baustein, der die öffentliche Sicht erzeugt, kann die Modelle für Garten, Standort, Stellplatz, Sensorwerte, Nutzer und Mitgliedschaften nicht einbinden; ein Prüftest schlägt fehl, sobald er es tut (PS-PRI-010, PS-ACC-034, PS-NFR-050).
- [x] **acceptance-3** Ein Ereignis ist nie sichtbarer als sein Profil. Titel und Bildunterschrift erscheinen nur, wenn der Projektion die Freigabe für das Feld übergeben wird (die Einstellung dazu kommt mit F-44), Tagebuchtext nie, und das Datum ist auf den Tag gerundet (PS-PRI-001, PS-PRI-002, §23.6).
- [x] **acceptance-4** Eine Ortsangabe erscheint öffentlich nur als die vom Nutzer gewählte Stufe (keine, Land, Region, Stadt) mit dem vom Nutzer gewählten Namen; ohne Wahl erscheint kein Ort, auch wenn der Garten Koordinaten hat (PS-PRI-010).
- [x] **acceptance-5** Sieht ein Profiltext wie eine Adresse aus oder enthält er den Namen eines Gartenmitglieds, einen Link außerhalb der Profil-Links oder einen Begriff der Sperrliste des Betreibers, erscheint ein Hinweis mit Bestätigung — beim Speichern eines Profils, das nicht nur im Haushalt sichtbar ist, und bevor ein Profil sichtbarer wird (PS-PRI-011, PS-PRI-030, PS-SOC-072).
- [x] **acceptance-6** Die Vorschau im eigenen Garten zeigt, was die öffentliche Seite auf der gewählten Stufe liefern würde: Für ein freigegebenes Profil stimmt sie Feld für Feld mit der öffentlichen Antwort überein, Bildadressen ausgenommen (dort wird das Bild verglichen, nicht die Adresse); für ein Profil, das noch nur im Haushalt sichtbar ist, stammt sie aus derselben Projektion (§23.1, PS-UX-004).

## Test hooks

- **acceptance-1** — golden tests per visibility level against a deny list that also walks nested fields, after PS-ACC-030 and PS-ACC-017; URL values are checked base64- and URL-decoded. `tests/unit/domain/engines/test_public_projection.py`: golden answer per level, a fixture with a marker in every field derived from the models, deny list over nested names and base64-/URL-decoded values with a counter-probe, an unknown field on the profile, its links, an event and a payload — done 2027-01-01
- **acceptance-2** — import guard after PS-ACC-034 (the projection module imports neither `Location`, `Site`, `Slot`, `SensorReading`, `User` nor `Membership`), with a counter-probe inside the test. `tests/unit/guards/test_public_projection_sees_no_place_and_no_person.py`: follows imports through every module, with counter-probes for seven ways to write one and for an import two steps away — done 2027-01-01
- **acceptance-3** — unit tests: `min(event, identity)`; a milestone title and a photo caption stay out unless the release for the field is passed in (PS-ACC-067, first two cases, tested against the function — the events route arrives with F-44); `occurred_on` carries no time of day. `test_public_projection.py`: level matrix event × profile, title and caption each with and without release, a class `never` against a release, day in the garden's time zone — done 2027-01-01
- **acceptance-4** — integration test after PS-ACC-031 (site with GPS and `location_disclosure = none` → no place name; `city` with label "Hamburg" → exactly "Hamburg"). `tests/integration/test_plant_identity_projection.py::test_a_place_only_as_the_garden_chose_it_never_from_the_site` (PS-ACC-031, real site with coordinates) and the unit test per level of disclosure — done 2027-01-01
- **acceptance-5** — service tests on the rule steps (address heuristic, member display names, links outside the profile links, block list); the member-name step lives outside the guarded projection module; save on a non-internal profile and raise of visibility both return the hint and need the confirmation (PS-ACC-067, third case). `tests/unit/domain/engines/test_public_text_rules.py` (each step, misses and false alarms, time on hostile text) and `test_plant_identity_projection.py` (save and raise ask, confirm, change nothing until then; no level opens) — done 2027-01-01
- **acceptance-6** — integration test: for a shared profile `GET …/identity/preview` equals `GET /api/v1/public/plants/{slug}` field by field except media URLs, where the image bytes are compared (needs F-42's route; until then against the projection function); unit test: the preview of an `internal` profile is produced by the same projection function for the chosen level. `test_plant_identity_projection.py`: preview of an internal profile at both levels, of a shared one against the projection function, `null` with a reason for internal, blocked and regulated; F-42 adds the comparison with the public route — done 2027-01-01

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: zwei Überschneidungen, beide mit `proceed`
begründet (die zwei folgenden Absätze); nichts blockiert `ready`.

**Überschneidung mit F-44 (proceed).** F-40 liefert die Projektion als reine
Funktion: Eingaben sind Profil, Ereignis und die je Feld erteilte Freigabe;
sie klemmt auf die Stufe des Profils und rundet das Datum. F-44 liefert die
Einstellung je Ereignis, die Freigabe je Feld und die öffentliche
Ereignis-Route und ruft dieselbe Funktion auf. Keine Regel wird zweimal
gebaut; F-44 prüft dieselbe Regel über die Route.

**Überschneidung mit F-50 (proceed).** Die Prüfschritte (Links außerhalb der
Profil-Links, Namen von Gartenmitgliedern, Sperrliste, Adress-Heuristik)
entstehen hier und werden auf Profiltexte angewendet. F-50 setzt sie mit
Länge, Erwähnungen, Cannabis-Sperre und Limits zur Kette vor dem Senden
zusammen und baut keinen der Schritte neu.

**Namensprüfung außerhalb des Bausteins.** Die Prüfung auf Namen von
Gartenmitgliedern braucht die Mitgliedschaften. Sie liegt deshalb außerhalb
des Bausteins, den der Prüftest aus `acceptance-2` bewacht. Die sechs Modelle
des Prüftests gibt es alle (`membership.py:20`, `observation.py:34`,
`site.py:495`, `:630`, `:821`, `user.py:54`); er ist nicht leer.

**Hinweistext.** Der Hinweis aus `acceptance-5` erscheint auf dem Weg zum
Link (F-43) und darf deshalb weder „Mitglied“ noch „Nutzer“ enthalten
(PS-ACC-078); F-43 nimmt seine Textschlüssel in den Wort-Prüftest auf.

**Umsetzungsfrage: Bilder in der Vorschau.** Wie die Vorschau eines Profils,
das noch nur im Haushalt sichtbar ist, ihre Bilder zeigt, ist offen: Der
öffentliche Bildweg (F-41) verweigert sie, und die Bildadressen für
Mitglieder dürfen in keiner öffentlichen Antwort stehen. In der Vorschau sind
sie zulässig, weil sie nur im eigenen Garten ausgeliefert wird; der Vergleich
in `acceptance-6` nimmt Bildadressen deshalb aus.

**Umsetzung 2027-01-01.**

- **Bilder:** Die Projektion hat kein Bildfeld, und die Vorschau nennt keine
  Bildadresse. F-41 ergänzt `avatar_url` und `header_url` in der Projektion
  mit der öffentlichen, undurchsichtigen Adresse. Für die Vorschau eines
  internen Profils, die der öffentliche Bildweg verweigert, legt F-41 die
  Bildadressen für Mitglieder neben `profile` in die Antwort der Vorschau,
  nicht in die Projektion; so kann keine davon öffentlich werden.
- **Pausiert und archiviert:** bleiben sichtbar (REQ-055 §9.5, PS-SEC-010).
  Nichts zeigen intern, gesperrt, gelöscht und reguliert.
- **Ereignis ohne freigegebenes Feld:** zeigt Typ, Tag und einen festen Satz
  (PS-ACC-017), keine Angaben (REQ-055 PS-PRI-003).
- **Anfang und Ende der Pflanze:** `planted`, `removed` und `propagated` mit
  `role = child` zeigen ihren Tag nur so genau wie „Seit“ und Lebenszeit und
  fehlen, wenn das Profil dazu schweigt (REQ-055 PS-PRI-003).
- **Phasennamen:** nur die der Anwendung (`SYSTEM_PHASE_NAMES`); der Name
  einer eigenen Phase bleibt im Garten.
- **Für F-42:** baut `PublicProjectionEngine` mit
  `SOCIAL_PUBLIC_PROFILES_ENABLED`, setzt `is_regulated` wie die Vorschau aus
  `PlantIdentityEngine.restriction` und ruft `profile(source)` auf. Die
  geltende Stufe bestimmt die Engine selbst. `profile_at_chosen_level` gehört der Vorschau; ein Guard-Test lässt
  keinen anderen Aufrufer zu.
- **Für F-43:** schickt beim Bestätigen `field`, `hint` und `digest` aller
  Treffer der Antwort in `confirm_hints` zurück.
- **Für F-44:** ruft `event` mit den freigegebenen Feldern, den Texten der
  Quelle und `Site.timezone` auf und wendet die Prüfschritte auf freigegebene
  Titel und Bildunterschriften an. **Reihenfolge, Cursor und Anzahl richten
  sich nach dem gezeigten `occurred_on`, nie nach `occurred_at`:** Sonst
  verrät ein `planted` mit „2024“ zwischen zwei Ereignissen vom 13. und
  15. März seinen Tag wieder. Ein gröberes Datum steht am Anfang oder Ende
  seines Zeitraums, für `planted` wie für `removed` immer an derselben Stelle.
  Ein Ereignis, das `event` weglässt, darf auch keine Zahl und keine
  Seitengröße verändern.
- **Für F-50:** nutzt `looks_like_address`, `has_outside_link` und `Phrases`
  aus `public_text_rules_engine.py`.

**Vom Lauf nicht geprüft.** Ob F-25 die Einstufung der Felder als Metadaten
am Modell ablegt (PS-NFR-049); der Inhalt des MT-Audits über die Fundstellen
hinaus.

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
