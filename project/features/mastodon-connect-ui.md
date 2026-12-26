---
id: F-48
title: Mastodon-Konto in der Oberfläche verknüpfen und trennen
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check: null
---

## Description

Nach F-47 kann Kamerplanter ein Mastodon-Konto verknüpfen, aber es gibt
keinen Bildschirm dafür. Wer Mastodon nicht kennt, wüsste auch nicht, was er
dort eintragen soll.

Nach dieser Änderung führt „Mit Mastodon verknüpfen“ durch den Ablauf. Zuerst
erklärt ein Bildschirm in zwei Sätzen, was Mastodon ist und dass die Pflanze
dort ein eigenes Konto braucht — mit dem Ausweg „Lieber nicht, nur den Link
nutzen“. Danach wählt man den Server, wird dorthin geleitet und kehrt
zurück. Die Rückkehr zeigt Konto und Server auf einer Karte; erst nach
„Bestätigen“ ist das Konto verknüpft. Jeder Zustand steht als Text da, und
fehlt die Kennzeichnung als automatisches Konto, steht die empfohlene Lösung
an erster Stelle. Trennen ist jederzeit möglich; frühere Beiträge bleiben
mit ihrem Link sichtbar.

## Acceptance criteria

- [ ] **acceptance-1** „Mit Mastodon verknüpfen“ erklärt zuerst, was Mastodon ist und dass die Pflanze dort ein eigenes Konto braucht, führt dann zur Wahl des Servers und nach der Zustimmung dort zurück. Die Rückkehr zeigt Kontoname und Server zur Bestätigung, danach eine Konto-Karte mit dem Zustand „Verknüpft“ (PS-UX-008).
- [ ] **acceptance-2** Jeder Zustand eines verknüpften Kontos steht als Text da, nicht nur als Farbe: „Wartet auf Bestätigung“, „Wartet auf Kennzeichnung“, „Verknüpft“, „Nur selbst posten“, „Pausiert“ mit Grund, „Getrennt“, „Gesperrt“. Fehlt die Kennzeichnung als automatisches Konto, steht „Kamerplanter soll das für mich einstellen“ als empfohlene Wahl an erster Stelle (PS-UX-007, PS-UX-008).
- [ ] **acceptance-3** Nach dem Trennen zeigt die Karte „Getrennt“; früher veröffentlichte Beiträge bleiben mit ihrem Link sichtbar (PS-SOC-063).
- [ ] **acceptance-4** Eine von Hand veränderte Rückkehradresse, die auf ein Konto eines anderen Gartens oder einer anderen Person zeigt, führt auf die Nicht-gefunden-Seite (PS-SEC-013).
- [ ] **acceptance-5** Über ein neu verknüpftes Konto werden die Leitung und die Person, die verknüpft hat, benachrichtigt, mit Kontoname und Server (PS-SOC-081).
- [ ] **acceptance-6** Der Mastodon-Teil ist ein Modul, das sich ein- und ausblenden lässt; ohne das Modul und bei abgeschalteter Funktion erscheint er nirgends, Profil und Verlauf bleiben unverändert. Alle Texte liegen in Deutsch und Englisch vor und verwenden die Rollennamen Beobachter, Gärtner, Leitung; die Nutzerdoku erklärt Mastodon und das Verknüpfen (PS-UX-001, PS-UX-013, PS-UX-015).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 against the Mastodon mock (case behind PS-ACC-072: intro screen → "Ja, verknüpfen" → server from the list → redirect → mock login → back → "Bestätigen" → card `@monstera_mona@plants.test`); vitest for `connection-intro`, `connection-instance-input`, `connection-confirm`, `connection-skip-to-link` — pending
- **acceptance-2** — vitest: one chip text per `connection-status-{status}` incl. the pause reasons; bot-flag dialog with the options in the specified order (`connection-botflag-{option}`), second consent step shown before the recommended option runs; E2E case behind PS-ACC-072, second half — pending
- **acceptance-3** — E2E TC-REQ-055 (case behind PS-ACC-076: confirm disconnect → card "Getrennt", earlier posts keep their links); until F-50 exists the second half runs against seeded posts — pending
- **acceptance-4** — vitest/E2E: return route with a foreign `connection_key` renders the not-found page; router test `GET …/connections/{key}` 404 for a foreign tenant — pending
- **acceptance-5** — integration test: confirm creates `social.connection_created` for every lead and for the connecting person, carrying account name and server — pending
- **acceptance-6** — vitest: module `social` hidden → no "Mit Mastodon verknüpfen", tabs "Profil" and "Verlauf" present; `GET /social/providers` with `enabled: false` → Mastodon part absent; i18n completeness DE/EN for `pages.social.*` and `enums.connectionStatus.*`; role-vocabulary check; `mkdocs build --strict` — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-47 (Ablauf im Hintergrund).
Letztes Feature von Sprint 16 und sein Nachweis: `acceptance-1` prüft den
Wertsatz bis zur bestätigten Verknüpfung; „kann es jederzeit trennen“ steht
in `acceptance-3`.

**Ort in der Oberfläche.** „Verknüpftes Mastodon-Konto“ steht im Tab „Profil“
(F-43), sichtbar nur mit dem Modul. Die gartenweite Liste der Konten liegt
unter `/social/konten`. Die Rückkehr vom Mastodon-Server landet auf einer
Route der App; sie ist eine vollständige Navigation des Browsers, keine
Antwort an die laufende Seite.

**Modulkatalog.** Der Eintrag `social` („Pflanzen-Posts: Mastodon & Co.“)
kommt mit diesem Feature in den Modulkatalog, Standardstufe „Fortgeschritten“,
kein Kernmodul (PS-UX-001). Im einfachen Betriebsmodus liegt die
Modul-Sichtbarkeit im Browser-Speicher, nicht am Konto; die E2E-Fälle müssen
das beachten.

**Wortlaute.** PS-UX-008 und PS-UX-007 geben Mindesttexte vor (Erklärung,
Rechte in Alltagssprache, Hinweis auf den eigenständigen Anbieter, Hinweis
beim Garten-Konto, dass alle Gärtner und die Leitung darüber veröffentlichen
können). Sie werden wörtlich übernommen.

**Gelesen, nicht geprüft.** Die Liste empfohlener Server: PS-UX-008 nennt
„aus der Betreiber-Liste oder 3–5 Standardvorschläge“, ohne die Vorschläge zu
benennen. Welche Server Kamerplanter von sich aus vorschlägt, ist eine
inhaltliche Wahl (siehe „Open questions“).

## Risks

- Der Ablauf verlässt die App und kehrt zurück; auf dem Telefon öffnet der Mastodon-Server unter Umständen die eigene App statt des Browsers, und die Rückkehr landet in einem anderen Browser-Kontext. Dann greift die Sitzungsbindung aus F-47, und der Versuch endet mit „bitte erneut verknüpfen“.
- Die Browser-Fälle laufen gegen einen nachgebauten Server im Testnetz; dessen Aufbau ist Teil dieses Features, die vollständige Fallsammlung folgt mit F-52.
- Der Nachweis des Wertsatzes deckt das Verknüpfen; das Trennen ist über `acceptance-3` und F-47 `acceptance-5` gedeckt.

## Open questions

- Welche Mastodon-Server schlägt Kamerplanter vor, wenn der Betreiber keine eigene Liste hinterlegt hat? Jeder Vorschlag ist eine Empfehlung für einen fremden Anbieter; eine leere Vorschlagsliste mit freiem Eingabefeld wäre die zurückhaltende Wahl.

## References

- REQ-055 v1.6 §19.2, §25.1, §25.2, §25.4, §26; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-25
