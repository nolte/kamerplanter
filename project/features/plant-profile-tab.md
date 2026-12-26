---
id: F-43
title: Tab „Profil“ und Profil in drei Schritten
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check: null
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

- [ ] **acceptance-1** Vom leeren Zustand „Gib {Name} ein Profil“ führt ein zusammenhängender Ablauf in drei Schritten — Name bestätigen, „Wer darf das sehen?“, Vorschau — zum kopierten Link; die Vorschau zeigt die eigene Pflanze mit ihrem Foto, bevor gespeichert wird. Wer bei „Nur ich und mein Haushalt“ bleibt, speichert ohne Link (PS-UX-002, PS-UX-004).
- [ ] **acceptance-2** Auf diesem Weg kommt keines der Wörter Mastodon, Provider, Policy, Timeline, Handle, Slug, Identität, unlisted, Allowlist, Admin, Mitglied, Nutzer vor; ein Prüftest über die deutschen Texte hält das fest (PS-UX-002, §25.1, Anhang M).
- [ ] **acceptance-3** Jede Stufe erklärt in einem Satz, wer das Profil sieht, was andere sehen und was sie nie sehen; vor der ersten Stufe oberhalb von „Nur ich und mein Haushalt“ erscheint einmalig der Hinweis, die eigenen Fotos auf Fenster, Straßenschilder und Personen durchzusehen (PS-UX-003, PS-PRI-013).
- [ ] **acceptance-4** „Profil verbergen“, „Profil archivieren“ und „Profil löschen“ sind drei getrennte Aktionen; Verbergen ist der gut sichtbare, umkehrbare Weg, Löschen verlangt die Eingabe der Adresse und ist nur für die Leitung verfügbar (PS-SOC-061, §25.2, PS-PI-015).
- [ ] **acceptance-5** Bei einer Cannabis-Pflanze sind die Stufen oberhalb von „Nur ich und mein Haushalt“ deaktiviert, mit dem Erklärtext zum Werbeverbot und „Wenn das ein Irrtum ist, melde es“ (PS-PRI-040).
- [ ] **acceptance-6** Der Tab „Profil“ ist für jede Pflanze und jede Erfahrungsstufe sichtbar und hängt nicht am Modul für Veröffentlichungen. Nach dem ersten Foto oder dem ersten Gießen einer Pflanze erscheint einmalig ein abweisbarer Hinweis auf das Profil; nach dem Abweisen kommt er nicht wieder (PS-UX-001, PS-UX-014).
- [ ] **acceptance-7** Alle Texte liegen in Deutsch und Englisch vor und verwenden die Rollennamen Beobachter, Gärtner, Leitung; die Nutzerdoku beschreibt Profil und Link (PS-UX-013, PS-UX-015).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 (case behind PS-ACC-070: empty state → create → confirm name → "Jeder mit dem Link" → preview with the own photo → copy link, clipboard holds `/p/…~…`); vitest on the three steps incl. the household default ("Speichern", no link) — pending
- **acceptance-2** — vocabulary guard after PS-ACC-078 over the German i18n values of every key the path renders (empty state, steps 1–3, who-sees-what, share dialog) — pending
- **acceptance-3** — vitest: normative who-sees-what sentences per level; photo hint shown once before the first level above `internal` (`identity-photo-hint`), not again; E2E case behind PS-ACC-071 — pending
- **acceptance-4** — vitest: three separate actions (`identity-hide`, archive, `identity-delete`); delete disabled for a grower, enabled for a lead only after the typed address matches (`identity-delete-confirm-input`) — pending
- **acceptance-5** — E2E TC-REQ-055 (case behind PS-ACC-077); vitest on the disabled levels with the explanation — pending
- **acceptance-6** — vitest in light mode and at beginner level with the module `social` hidden: tab present; nudge after first photo or first watering (`identity-nudge`), gone after dismissal; `SOCIAL_NUDGE_ENABLED=false` → no nudge — pending
- **acceptance-7** — i18n completeness check DE/EN for `pages.plantIdentity.*`, `pages.publicProfile.*`, `enums.identityVisibility.*`; role-vocabulary check; `mkdocs build --strict` — pending

## Consistency notes

Konsistenzlauf steht aus.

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

**Gelesen, nicht geprüft.** Die Zeilennummern der festen Tab-Indizes nach
der Umsetzung von F-27; der Stand der Web-Share-Unterstützung im
Zielbrowser der E2E-Läufe.

## Risks

- Der Prüftest über verbotene Wörter erfasst nur die Texte, die ihm als Teil des Wegs genannt sind; ein später ergänzter Text außerhalb dieser Liste fällt durch. Die Liste der Schlüssel gehört zum Test.
- Der Nachweis des Wertsatzes reicht bis zum kopierten Link. Dass unter dem Link wirklich nur Name, Art, „Seit …“, Beschreibung und Profilbild stehen und nie Standort, Sensorwerte oder der eigene Name, belegen F-40 `acceptance-1` und F-42 `acceptance-1`.
- Kopieren in die Zwischenablage und das Teilen über das Betriebssystem verhalten sich je Browser unterschiedlich; der Rückfall auf Kopieren muss getestet sein.

## References

- REQ-055 v1.6 §25.1–§25.4, Anhang M; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-24
