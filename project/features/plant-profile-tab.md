---
id: F-43
title: Tab „Profil“ und Profil in drei Schritten
status: in_progress
roadmap_item: R-24
sprint: 14
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: overlap
    target: F-48
    resolution: proceed
    evidence: F-43 acceptance-6 (tab independent of the publishing module) vs mastodon-connect-ui.md acceptance-6 (without the module the Mastodon part appears nowhere, profile and timeline unchanged)
    rationale: Same observable check from two sides; F-43 asserts independence before the module exists, F-48 after registering it. Paragraph in '## Consistency notes'.
  - kind: prior-art
    target: src/frontend/src/test/guards/moduleCatalogMatchesReq042.test.ts
    resolution: proceed
    evidence: guard :36-39 PLANNED_TODAY = ['social'] — the module is in REQ-042 as planned and not registered in code
    rationale: A hook 'with the module social hidden' would be vacuous in sprint 14; the module arrives with F-48. Hook reworded.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md §25.2
    resolution: proceed
    evidence: REQ-055:1500 '?tab=identity'; useTabUrl.ts:22-27, :33 read and write the hash; PlantInstanceDetailPage.tsx:207 ten entries, :1429/:1452 setTab(8); no 'tab=' in TC-REQ-055.md
    rationale: Following the existing mechanism (#identity, appended last) is right and matches F-27; the E2E cases do not depend on the query form.
  - kind: prior-art
    target: src/frontend/src/components/common/StepUpConfirmDialog.tsx
    resolution: proceed
    evidence: StepUpConfirmDialog.tsx exists; guard stepUpActionsHaveASurface.test.ts:4-22 requires a dialog for every action of the frontend union
    rationale: F-39 acceptance-4 demands a renewed sign-in confirmation for delete; acceptance-4 here reuses the dialog and says so.
  - kind: prior-art
    target: F-26
    resolution: proceed
    evidence: plant-event-backfill.md:60 a grower can see the count beforehand; a read-only member cannot trigger the run
    rationale: The empty-state line 'Dein Verlauf ist schon da' uses that count; what a Beobachter sees in the tab is now stated in acceptance-1.
---

## Description

Auf der Seite einer Pflanze gibt es heute keinen Ort, an dem man ihr ein
Profil geben oder einen Link zum Teilen bekommen könnte.

Nach dieser Änderung hat jede Pflanze einen Tab „Profil“. Ohne Profil zeigt
er, was ein Profil ist, eine Beispielkarte und was vom Verlauf der Pflanze
schon da ist. In drei Schritten entsteht daraus ein teilbarer Link: Name
bestätigen, wählen, wer das Profil sehen darf, Vorschau mit dem eigenen Foto
ansehen und den Link kopieren. Jede Stufe erklärt in einem Satz, wer was
sieht und was nie zu sehen ist. Auf dem ganzen Weg kommen keine Fachwörter
vor. Verbergen, Archivieren und Löschen sind drei getrennte, verständlich
beschriftete Aktionen; Löschen ist die seltene Ausnahme und der Leitung
vorbehalten. Der Tab ist für jede Pflanze und jede Erfahrungsstufe da.

## Acceptance criteria

- [ ] **acceptance-1** Vom leeren Zustand „Gib {Name} ein Profil“ führt ein zusammenhängender Ablauf in drei Schritten — Name bestätigen, „Wer darf das sehen?“, Vorschau — zum kopierten Link; die Vorschau zeigt die eigene Pflanze mit ihrem Foto, bevor gespeichert wird. Wer bei „Nur ich und mein Haushalt“ bleibt, speichert ohne Link. Ein Beobachter sieht ein vorhandenes Profil lesend; ohne Profil sieht er den leeren Zustand ohne „Profil anlegen“ (PS-UX-002, PS-UX-004, §21).
- [ ] **acceptance-2** Auf diesem Weg kommt keines der Wörter Mastodon, Provider, Policy, Timeline, Handle, Slug, Identität, unlisted, Allowlist, Admin, Mitglied, Nutzer vor; ein Prüftest über die deutschen Texte hält das fest (PS-UX-002, PS-ACC-078, §25.1, Anhang M).
- [ ] **acceptance-3** Jede Stufe erklärt in einem Satz, wer das Profil sieht, was andere sehen und was sie nie sehen; vor der ersten Stufe oberhalb von „Nur ich und mein Haushalt“ erscheint einmalig der Hinweis, die eigenen Fotos auf Fenster, Straßenschilder und Personen durchzusehen (PS-UX-003, PS-PRI-013).
- [ ] **acceptance-4** „Profil verbergen“, „Profil archivieren“ und „Profil löschen“ sind drei getrennte Aktionen; Verbergen ist der gut sichtbare, umkehrbare Weg, Löschen verlangt die erneute Anmeldebestätigung und die Eingabe der Adresse und ist nur für die Leitung verfügbar (PS-SOC-061, §25.2, PS-PI-015).
- [ ] **acceptance-5** Bei einer Cannabis-Pflanze sind die Stufen oberhalb von „Nur ich und mein Haushalt“ deaktiviert, mit dem Erklärtext zum Werbeverbot und „Wenn das ein Irrtum ist, melde es“ (PS-PRI-040).
- [ ] **acceptance-6** Der Tab „Profil“ ist für jede Pflanze und jede Erfahrungsstufe sichtbar und hängt nicht am Modul für Veröffentlichungen. Nach dem ersten Foto oder dem ersten Gießen einer Pflanze erscheint je Person und Pflanze ein abweisbarer Hinweis auf das Profil mit einem Vorschaubild der eigenen Pflanze, bis er abgewiesen ist oder die Pflanze ein Profil hat, und nur, wo sich das Profil teilen lässt (nicht bei Cannabis, abgeschalteten öffentlichen Profilen oder einer gesperrten Pflanze); das Abweisen wird am Konto gespeichert und gilt auf jedem Gerät (PS-UX-001, PS-UX-014; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-7** Alle Texte liegen in Deutsch und Englisch vor und verwenden die Rollennamen Beobachter, Gärtner, Leitung; die Nutzerdoku beschreibt Profil und Link (PS-UX-013, PS-UX-015).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 (case behind PS-ACC-070: empty state → create → confirm name → "Jeder mit dem Link" → preview with the own photo → copy link, clipboard holds `/p/…~…`); vitest on the three steps incl. the household default ("Speichern", no link); vitest as a viewer: existing profile read-only, empty state without the create action — pending
- **acceptance-2** — vocabulary guard after PS-ACC-078 over the German i18n values of every key the path renders (empty state, steps 1–3, who-sees-what, share dialog, the hint from F-40 `acceptance-5`, the Cannabis explanation from `acceptance-5`); the list of keys is part of the test — pending
- **acceptance-3** — vitest: normative who-sees-what sentences per level; photo hint shown once before the first level above `internal` (`identity-photo-hint`), not again; E2E case behind PS-ACC-071 — pending
- **acceptance-4** — vitest: three separate actions (`identity-hide`, archive, `identity-delete`); delete disabled for a grower, enabled for a lead only after the typed address matches (`identity-delete-confirm-input`) and through `StepUpConfirmDialog`; the new step-up action enters the frontend union here (`stepUpActionsHaveASurface.test.ts`) — pending
- **acceptance-5** — E2E TC-REQ-055 (case behind PS-ACC-077); vitest on the disabled levels with the explanation — pending
- **acceptance-6** — vitest in light mode and at beginner level: tab present, and the tab reads no module visibility (the module `social` is not registered before F-48); nudge after first photo or first watering (`identity-nudge`), gone after dismissal, also in a second browser session of the same account, still shown for another plant and for another person; `SOCIAL_NUDGE_ENABLED=false` → no nudge — pending
- **acceptance-7** — i18n completeness check DE/EN for `pages.plantIdentity.*`, `pages.publicProfile.*`, `enums.identityVisibility.*`; role-vocabulary check; the user docs page on profile and link exists in DE (canonical) and EN (mirror) per `spec/style-guides/DOCS.md` and is named in the test; `mkdocs build --strict` — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: eine Überschneidung, mit `proceed`
begründet (nächster Absatz); nichts blockiert `ready`. Die Betreiberfrage des
Laufs zum Hinweis ist am selben Tag entschieden: Das Abweisen wird am Konto
gespeichert (`acceptance-6`). Im einfachen Betriebsmodus gibt es nur das
System-Konto; dort gilt das Abweisen für die Installation.

**Überschneidung mit F-48 (proceed).** F-43 belegt, dass der Tab „Profil“ die
Modul-Sichtbarkeit gar nicht befragt: Er ist auf Anfänger-Stufe und im
einfachen Betriebsmodus da. F-48 registriert das Modul für den Mastodon-Teil
und belegt dann, dass dessen Ausblenden Profil und Verlauf unberührt lässt.
Die Prüfung ist dieselbe, die Seite eine andere. Das Modul `social` ist bis
F-48 nicht registriert
(`src/frontend/src/test/guards/moduleCatalogMatchesReq042.test.ts:36-39`); ein
Test „mit ausgeblendetem Modul“ wäre in Sprint 14 leer.

**Löschen.** Die erneute Anmeldebestätigung aus F-39 `acceptance-4` nutzt den
vorhandenen Dialog (`src/frontend/src/components/common/StepUpConfirmDialog.tsx`).
Der Prüftest `stepUpActionsHaveASurface.test.ts` verlangt zu jeder Aktion der
Frontend-Union eine Oberfläche; die neue Aktion kommt deshalb mit diesem
Feature in die Union, nicht mit F-39.

**Hinweis nach dem ersten Foto.** Ob der Hinweis eingeschaltet ist
(`SOCIAL_NUDGE_ENABLED`), muss die Oberfläche erfahren; der vorhandene Weg
dafür ist `runtime-config.js` (`src/frontend/nginx.conf:112`).

**Zwei oder drei Aktionen.** PS-SOC-061 spricht von zwei Aktionen, §25.2 von
drei; `acceptance-4` folgt §25.2.

**Abhängigkeiten und Reihenfolge.** Nach F-39 (Profil und seine Routen),
F-40 (Vorschau) und F-42 (die Seite, auf die der Link zeigt). Letztes Feature
von Sprint 14 und sein Nachweis: `acceptance-1` prüft den Wertsatz.

**Tab-Adresse und Tab-Index.** REQ-055 §25.2 nennt die Route
`…?tab=identity`. Die Pflanzenseite adressiert Tabs über das URL-Fragment
(`src/frontend/src/hooks/useTabUrl.ts`), der Tab heißt also `#identity` —
dieselbe Auflösung wie bei F-27 (`#timeline`); ein Query-Parameter wäre ein
zweiter Mechanismus für diesen einen Tab. Die Tabs sind über ihre Position
adressiert (`useTabUrl([...])` in
`src/frontend/src/pages/pflanzen/PlantInstanceDetailPage.tsx:207`, heute zehn
Einträge, `diary` zuletzt); ein vorn eingefügter Tab verschiebt feste
`setTab(n)`-Aufrufe unbemerkt. Der neue Tab wird deshalb ans Ende gehängt,
hinter den Tab „Verlauf“ aus F-27.

**Zuschnitt.** Der Ton-Umschalter in Schritt 1 (Ich-Ton / sachlich, PS-UX-002)
gehört zum Ablauf und speichert die Wahl; wirksam wird er erst mit den
Vorlagen für Beiträge in R-25. Der Hinweis „Dein Verlauf ist schon da: …“ im
leeren Zustand nutzt die Zählung aus F-26. Was auf dem Profil erscheint,
„Foto zum Profil“, Aufrufzähler, Jahresrückblick und Vorher/Nachher liegen in
Sprint 15 (F-44, F-45).

**Tab-Angaben bestätigt.** Der Lauf hat die Tab-Liste (`:207`) und die festen
Indizes (`:1429`, `:1452`, `:3057`) zeilengenau bestätigt; in
`TC-REQ-055.md` kommt `tab=` nicht vor, die E2E-Fälle hängen nicht an der
Query-Form.

**Vom Lauf nicht geprüft.** `config/moduleCatalog.ts` selbst (nur über den
Prüftest erschlossen); ob ein Prüftest die Step-up-Unions von Backend und
Frontend gleich hält; die Zeilennummern der festen Tab-Indizes nach der
Umsetzung von F-27; Web-Share im Zielbrowser der E2E-Läufe;
`spec/style-guides/FRONTEND.md` und `DOCS.md`.

**Nach der Umsetzung (2027-01-02).** Die unterste Stufe heißt in der Oberfläche
„Nur in diesem Garten“ (REQ-055 §25.1); die Kriterien oben nennen sie noch
„Nur ich und mein Haushalt“. Ob der Hinweis fällig ist, entscheidet der
Zustand, nicht das Ereignis: Er erscheint auch an Pflanzen, die schon vor dem
Update ein Foto hatten oder gegossen wurden, bis er abgewiesen ist oder die
Pflanze ein Profil hat (REQ-055 PS-UX-014). Er erscheint nur, wo sich das
Profil teilen lässt; das hat der Lauf im Review festgelegt, es ist umkehrbar. Die erlaubte Aufnahme in
Suchmaschinen wirkt seit diesem Feature auch ohne JavaScript (§23.6).

## Risks

- Der Prüftest über verbotene Wörter erfasst nur die Texte, die ihm als Teil des Wegs genannt sind; ein später ergänzter Text außerhalb dieser Liste fällt durch. Die Liste der Schlüssel gehört zum Test.
- Der Nachweis des Wertsatzes reicht bis zum kopierten Link. Dass unter dem Link wirklich nur Name, Art, „Seit …“, Beschreibung und Profilbild stehen und nie Standort, Sensorwerte oder der eigene Name, belegen F-40 `acceptance-1` und F-42 `acceptance-1`.
- Kopieren in die Zwischenablage und das Teilen über das Betriebssystem verhalten sich je Browser unterschiedlich; der Rückfall auf Kopieren muss getestet sein.

## References

- REQ-055 v1.6 §25.1–§25.4, Anhang M; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-24
