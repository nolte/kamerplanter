---
id: F-48
title: Mastodon-Konto in der Oberfläche verknüpfen und trennen
status: ready
roadmap_item: R-25
sprint: 16
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: overlap
    target: F-49
    resolution: proceed
    evidence: 'F-48 acceptance-6 (''bei abgeschalteter Funktion erscheint er nirgends'', hook GET /social/providers enabled: false) and F-49 acceptance-6 (hook: SOCIAL_ENABLED=false → GET /social/providers enabled: false) depend on one route (REQ-055:1380, ''immer registriert'') that no criterion assigned.'
    rationale: GET /social/providers is assigned to F-46 (acceptance-3); F-48 consumes it, F-49 keeps the route-absence test. Paragraph in '## Consistency notes'.
  - kind: overlap
    target: F-46
    resolution: proceed
    evidence: The hook of acceptance-4 ('router test GET …/connections/{key} 404 for a foreign tenant') repeated F-46 acceptance-3.
    rationale: F-48 owns the not-found page of the return route (PS-SEC-013); the router test belongs to F-46 alone. Hook corrected, paragraph in '## Consistency notes'.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1044
    resolution: proceed
    evidence: 'PS-SOC-063: ''external_url der Posts bleibt als Link erhalten''. acceptance-3 tested it ''against seeded posts''; collection, model and the tab ''Veröffentlicht'' arrive with F-50 (sprint 17).'
    rationale: The second half is not testable in sprint 16; moved to F-50.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:741
    resolution: proceed
    evidence: PS-MAS-025 lists eight statuses incl. error and revoked_remote; PS-UX-007 (:1537) gives seven chip texts, none for those two.
    rationale: Spec gap, not a feature error; both statuses are mapped to existing texts as a revocable planning default.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1382
    resolution: proceed
    evidence: The callback redirects to '…/social/connections/{key}?result=…' (:1382, :990); §25.2 names the app page '/social/konten' (:1503). F-47 lands before F-48 and sends the redirect.
    rationale: The exact return route is pinned in both features.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:2002
    resolution: proceed
    evidence: §37 lists 'Modulkatalog' in wave 2 (R-24); F-48 adds the entry in R-25. PS-UX-001 (:1508) says the entry controls the Mastodon part only.
    rationale: 'Consistent in substance: before R-25 there is nothing to gate.'
  - kind: prior-art
    target: src/frontend/src/config/moduleCatalog.ts:15
    resolution: proceed
    evidence: ModuleKey (:15-44) has no 'social'; entries are built with def(key, category, defaultLevel, core, navPaths) (:70, example :132); requiresSmartHome is the precedent for an extra gate (:60-67).
    rationale: 'The entry from PS-UX-001 fits the existing shape; hiding on enabled: false is a second gate next to the module.'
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
- [ ] **acceptance-3** Trennen ist nach einer Rückfrage jederzeit möglich; danach zeigt die Karte „Getrennt“ (PS-SOC-063).
- [ ] **acceptance-4** Eine von Hand veränderte Rückkehradresse, die auf ein Konto eines anderen Gartens oder einer anderen Person zeigt, führt auf die Nicht-gefunden-Seite (PS-SEC-013).
- [ ] **acceptance-5** Über ein neu verknüpftes Konto werden die Leitung und die Person, die verknüpft hat, benachrichtigt, mit Kontoname und Server (PS-SOC-081).
- [ ] **acceptance-6** Der Mastodon-Teil ist ein Modul, das sich ein- und ausblenden lässt; ohne das Modul und bei abgeschalteter Funktion erscheint er nirgends, Profil und Verlauf bleiben unverändert. Alle Texte liegen in Deutsch und Englisch vor und verwenden die Rollennamen Beobachter, Gärtner, Leitung; die Nutzerdoku erklärt Mastodon und das Verknüpfen (PS-UX-001, PS-UX-013, PS-UX-015).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 against the Mastodon mock (case behind PS-ACC-072: intro screen → "Ja, verknüpfen" → server from the list → redirect → mock login → back → "Bestätigen" → card `@monstera_mona@plants.test`); vitest for `connection-intro`, `connection-instance-input`, `connection-confirm`, `connection-skip-to-link` — pending
- **acceptance-2** — vitest: one chip text per status of PS-UX-007 (`connection-status-{status}`) incl. the pause reasons; `error` is shown as "Pausiert" with its reason and `revoked_remote` as "Getrennt"; bot-flag dialog with the options in the specified order (`connection-botflag-{option}`), second consent step shown before the recommended option runs; E2E case behind PS-ACC-072, second half — pending
- **acceptance-3** — E2E TC-REQ-055 (case behind PS-ACC-076: confirm disconnect → card "Getrennt"); the second half of the case — earlier posts keep their links — is tested in F-50 — pending
- **acceptance-4** — vitest/E2E: the return route `…/social/connections/{key}?result=…` with a foreign `connection_key` renders the not-found page (the router test for a foreign tenant is F-46 `acceptance-3`) — pending
- **acceptance-5** — integration test: confirm creates `social.connection_created` for every lead and for the connecting person, carrying account name and server — pending
- **acceptance-6** — vitest: module `social` hidden → no "Mit Mastodon verknüpfen", tabs "Profil" and "Verlauf" present; `GET /social/providers` with `enabled: false` → Mastodon part absent; i18n completeness DE/EN for `pages.social.*` and `enums.connectionStatus.*`; role-vocabulary check; `mkdocs build --strict` — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: zwei Überschneidungen, beide mit `proceed`
begründet (die zwei folgenden Absätze); nichts blockiert `ready`.

**Überschneidung mit F-49 (proceed).** Dass der Mastodon-Teil bei
abgeschalteter Funktion nirgends erscheint, hängt an der Abfrage, welche
Dienste verfügbar sind (`GET /social/providers`). Sie gehört zu F-46
(`acceptance-3`) und ist damit in Sprint 16 da. F-48 liest sie und blendet
aus; F-49 prüft in Sprint 17, dass bei abgeschalteter Funktion keine weiteren
Routen registriert sind. Jede Seite prüft ihren Teil.

**Überschneidung mit F-46 (proceed).** „Konto eines anderen Gartens antwortet
wie ein nicht vorhandenes“ prüft F-46 `acceptance-3` an der Route. F-48
besitzt nur die Nicht-gefunden-Seite, auf die eine veränderte Rückkehradresse
führt (PS-SEC-013); der Router-Test stand hier doppelt und ist gestrichen.

**Überschneidung mit F-43, von dort begründet.** F-43 belegt, dass der Tab
„Profil“ die Modul-Sichtbarkeit nicht befragt; dieses Feature registriert das
Modul und belegt, dass sein Ausblenden Profil und Verlauf unberührt lässt
(`acceptance-6`).

**Rückkehr-Route.** F-47 leitet nach der Rückkehr vom Mastodon-Server auf
`…/social/connections/{key}?result=…` (REQ-055 §23.5). Dieses Feature liefert
genau diese Route der App; `/social/konten` (§25.2) ist die Liste der Konten.

**Frühere Beiträge nach dem Trennen.** Dass sie mit ihrem Link sichtbar
bleiben (PS-SOC-063, zweite Hälfte), ist erst mit F-50 prüfbar, das Beiträge
und die Liste „Veröffentlicht“ liefert; der Halbsatz ist dorthin verschoben.

**Festlegung der Planung, widerruflich: zwei Zustände ohne eigenen Text.**
PS-MAS-025 kennt acht Zustände, PS-UX-007 sieben Anzeigetexte. `error` wird
als „Pausiert“ mit Grund gezeigt, `revoked_remote` als „Getrennt“.

**Modulkatalog, bestätigt.** `social` fehlt im Katalog
(`src/frontend/src/config/moduleCatalog.ts:15-44`); der Eintrag passt in die
vorhandene Form (`:70`). Das Ausblenden bei abgeschalteter Funktion ist eine
zweite Bedingung neben dem Modul; das Vorbild dafür ist `requiresSmartHome`
(`:60-67`). REQ-055 §37 führt den Modulkatalog unter Welle 2; vor R-25 gibt
es nichts auszublenden.

**Benachrichtigungen.** `acceptance-5` ist Arbeit im Backend und läge neben
den Benachrichtigungen aus F-47 passender; der Lauf nennt das, es blockiert
nicht. Der Zeitpunkt „bei Bestätigung“ ist eine Festlegung des Test-Hooks,
REQ-055 nennt keinen.

**Vom Lauf nicht geprüft.** Der Inhalt der TC-Fälle (nur Überschriften),
`useModuleVisibility.ts`, `Sidebar.tsx`, `AppRoutes.tsx`, die i18n-Dateien.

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
