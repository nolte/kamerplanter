---
id: F-52
title: Entwürfe freigeben — „Wartet auf dein OK“
status: ready
roadmap_item: R-25
sprint: 18
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
    - kind: drift
      target: "claude-shared spec/project/feature/en.md §Acceptance-criteria contract"
      resolution: proceed
      evidence: "en.md:64 atomic (a single check); en.md:66 MUST NOT carry process-internal criteria, acceptance criteria are user-visible behaviour, not workflow gates; REQ-055:1004 PS-SEC-015 names the review a merge precondition of every wave"
      rationale: "The former acceptance-6 (suite run, security review) is removed; the E2E cases are hooks of the behavioural criteria and the review is the closing check of sprint 18."
    - kind: overlap
      target: "F-51"
      resolution: proceed
      evidence: "F-51 hooks acceptance-1 (GET /social/review) and acceptance-5 (no approval path for a grower where the lead approves); F-52 acceptance-1 Freigeben, acceptance-2 Alle freigeben and the one-time offer"
      rationale: "F-51 owns the review API and the rule; F-52 adds the UI, the bulk path and the offer, all through F-51's checked path."
    - kind: overlap
      target: "F-50"
      resolution: proceed
      evidence: "F-50 acceptance-5 deletes one published post at the provider (PS-SOC-062); F-52 acceptance-5 (PS-MAS-060, PS-SOC-062); the queue sits in F-50's tab"
      rationale: "F-50 deletes one post remotely; F-52 runs the same deletion for all posts of a profile as a throttled background run."
    - kind: overlap
      target: "F-39, F-43"
      resolution: proceed
      evidence: "plant-identity.md delete by the lead with hook PS-ACC-007 (identity part); plant-profile-tab.md acceptance-4 Profil löschen; F-52 acceptance-5 and hook PS-ACC-007"
      rationale: "Profile deletion and its dialog exist from R-24; F-52 adds only the choice to delete posts at Mastodon, the progress and the per-post result."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md §12.2 / §25.2 / PS-UX-012"
      resolution: proceed
      evidence: "SOCIAL_REVIEW_EXPIRY_DAYS has no match in REQ-055; REQ-055:536, :570 policy.review_ttl_days (per profile, default 14); REQ-055:1503 /social/freigaben; REQ-055:1542 test ids review-discard, review-approve-all"
      rationale: "Names in hooks and notes aligned with the spec."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-PRI-054"
      resolution: proceed
      evidence: "REQ-055:962 consent checked at approve for the acting person, else draft(consent_missing); REQ-055:1537 text for consent_missing"
      rationale: "acceptance-1 now says that approving without the consent keeps the draft."
    - kind: prior-art
      target: "src/backend/app/domain/services/notification_service.py"
      resolution: proceed
      evidence: "notification_service.py:70-100 send_notification(group_key=…), :215-221 one notification per (group_key, tenant); notification_propagation_service.py:93 daily_summary:<user_key>:…; frontend hooks/useOnlineStatus in ConfirmDialog.tsx:79 and FormActions.tsx:34"
      rationale: "At most one bundled notification a day maps onto the existing group_key idempotency; offline handling of confirm buttons exists."
---

## Description

Nach F-51 entstehen aus Ereignissen Entwürfe, die auf eine Freigabe warten.
Es fehlt der Ort, an dem man sie sieht und freigibt.

Nach dieser Änderung zeigt eine Liste „Wartet auf dein OK“ jeden Entwurf als
Karte mit Text, Bild, Bildbeschreibung, dem Konto, auf dem er erscheinen
würde, und der verbleibenden Zeit. Ein Tipp auf „Freigeben“ veröffentlicht
ihn; „Bearbeiten“ und „Verwerfen“ stehen daneben. Ab zwei Karten lassen sich
alle auf einmal freigeben oder verwerfen. Auf dem Telefon sind die Flächen
groß genug für einen Daumen, und alles lässt sich auch mit der Tastatur
bedienen. Entwürfe, auf die niemand reagiert, verfallen nach 14 Tagen. Wer
ein Profil löscht, kann wählen, ob die Beiträge auch bei Mastodon gelöscht
werden sollen.

## Acceptance criteria

- [ ] **acceptance-1** Ein als Meilenstein festgehaltenes Ereignis erscheint als Karte mit Text, Bild, Bildbeschreibung, Zielkonto und verbleibender Zeit unter „Wartet auf dein OK“; nach „Freigeben“ steht der Beitrag auf dem verknüpften Konto und unter „Veröffentlicht“. Fehlt das Einverständnis der Person, die freigibt, bleibt der Entwurf liegen und sagt, was fehlt (PS-UX-006, PS-PRI-054).
- [ ] **acceptance-2** Ab zwei Karten gibt es „Alle freigeben“ und „Alle verwerfen“. Nach dem zehnten freigegebenen Beitrag einer Pflanze erscheint einmalig das Angebot, künftig ohne Rückfrage zu veröffentlichen — nur für Personen, die das einstellen dürfen (PS-UX-006).
- [ ] **acceptance-3** Auf dem Telefon sind alle Aktionen mit großen Flächen erreichbar, „Verwerfen“ fragt nach, und nichts scrollt seitwärts; alle Aktionen sind mit der Tastatur bedienbar, und kein Zustand ist nur an einer Farbe erkennbar (PS-UX-030, PS-UX-020).
- [ ] **acceptance-4** Entwürfe, die niemand freigibt, verfallen nach 14 Tagen; über wartende Entwürfe kommt höchstens eine gebündelte Benachrichtigung am Tag, die bald verfallende Entwürfe nennt (§12.2, PS-UX-032, PS-PRI-053).
- [ ] **acceptance-5** Beim Löschen eines Profils lässt sich wählen, ob die Beiträge auch auf dem Mastodon-Konto gelöscht werden (vorbelegt mit „ja“); der Fortschritt ist sichtbar, das Löschen in Kamerplanter wartet nicht darauf, und was sich dort nicht löschen ließ, wird ehrlich gemeldet (PS-MAS-060, PS-SOC-062).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 against the Mastodon mock (case behind PS-ACC-073: milestone "Neues Blatt" with photo → card under "Wartet auf dein OK" with text, image, alt-text field and remaining time → add alt text → "Freigeben" → "Veröffentlicht" with link, the mock shows the post); vitest for `review-card-{key}`, `review-approve`, `review-edit`, `review-discard`; TC-055-030 and TC-055-034; approve without the consent `social_publishing` of the acting person → draft stays with `consent_missing` and its text — pending
- **acceptance-2** — vitest: bulk actions from two cards (`review-approve-all`, `review-discard-all`); integration test: bulk approve runs the same approval path per post and is refused for a grower at `review_by = lead` (extends F-51 `acceptance-5`); one-time offer after the tenth approved post (PS-ACC-073, last case), absent for a role that may not set it; accepting the offer below the garden minimum asks for the renewed sign-in confirmation (`StepUpConfirmDialog`, PS-UX-006); TC-055-033 — pending
- **acceptance-3** — E2E at 390 × 844 after PS-ACC-074 (approve and discard as targets of at least 48 px, discard confirms, no horizontal scroll); keyboard walk through approve, edit, discard; `aria-live` on status change; status chips carry text; axe check on the queue; TC-055-035 — pending
- **acceptance-4** — task test: a draft older than `policy.review_ttl_days` (per profile, default 14) becomes `discarded(expired)` and is removed by retention R-29; the expiry task passes the beat guards; notification test for `social.review_pending`: several drafts on one day → one notification that lists the cards expiring within two days — pending
- **acceptance-5** — integration tests after PS-ACC-007 (delete with `delete_remote_posts=true` → 202, the mock receives one `DELETE /api/v1/statuses/{id}` per post, the public profile is 404 at once) and PS-ACC-029 (remote 404 counts as deleted); a remote refusal is reported per post instead of being hidden; vitest for the progress display and the preselected choice; TC-055-020 — pending

## Consistency notes

**Konsistenzlauf 2026-12-26** (`feature-consistency-reviewer`, nur lesend, kein Test und kein Build). **Verdikt: nichts blockiert `ready`**, nachdem das frühere `acceptance-6` entfernt ist. Drei Überschneidungen, alle `proceed`:

**Überschneidung mit F-51 (proceed).** Die Freigabe-Regel des Gartens und die Schnittstelle für wartende Entwürfe (Liste, Freigeben, Verwerfen) gehören F-51. „Freigeben“, „Alle freigeben“ und das Angebot nach dem zehnten Beitrag laufen über denselben geprüften Weg. Der Negativtest für Gärtner in Gärten mit Freigabe durch die Leitung steht für die Sammelaktion hier (`acceptance-2`).

**Überschneidung mit F-50 (proceed).** F-50 liefert den Tab „Veröffentlicht“ und das Löschen eines einzelnen Beitrags bei Mastodon. Dieses Feature hängt die Liste der wartenden Entwürfe in denselben Tab und nutzt das Löschen aus F-50 für alle Beiträge eines Profils, gedrosselt und mit Fortschritt.

**Überschneidung mit F-39 und F-43 (proceed).** Das Löschen eines Profils (F-39) und sein Dialog (F-43) bestehen seit R-24. Dieses Feature ergänzt im Dialog die Wahl „Beiträge auch bei Mastodon löschen“, den Fortschritt und die Meldung je Beitrag; am Löschen des Profils ändert es nichts. Herauslösen wäre schlechter: Es bliebe ein Feature mit einem Kriterium, und F-50 hat schon acht.

**Früheres `acceptance-6` entfernt.** Die Feature-Spec verbietet Kriterien, die Abläufe statt sichtbaren Verhaltens prüfen (`en.md:66`), und verlangt eine Prüfung je Kriterium (`:64`). Die Browser-Fälle stehen jetzt als Test-Hooks an den Verhaltenskriterien (TC-055-030, -034, -033, -035, -020; die übrigen liegen bei F-48, F-50 und F-51). Das Security-Review der Welle und „alle `req055`-Fälle grün gegen den nachgebauten Server“ sind die Abschlussprüfung von Sprint 18 und stehen in dessen Datei. Der nachgebaute Server entsteht mit F-48, der Vertragstest (PS-NFR-031) gehört zu F-46.

**Prüftests und Vorhandenes.** „Höchstens eine gebündelte Benachrichtigung am Tag“ passt auf die vorhandene Idempotenz über `group_key` (`notification_service.py:215-221`). Die Verfalls-Aufgabe muss durch die Beat-Guards (siehe F-50). Die Karte zeigt laut PS-UX-006 auch Herkunftskennzeichen und „Wer sieht es“; beides gehört zur Umsetzung von `acceptance-1`.

**Vom Lauf nicht geprüft.** Die Fallkörper von `TC-REQ-055.md` (nur Überschriften und Matrix); Telefon-Muster und Push-Kanal im Frontend; ob die e2e-nightly-Matrix einen zusätzlichen Container aufnehmen kann.

**Abhängigkeiten und Reihenfolge.** Nach F-51 (Entwürfe entstehen, die
Freigabe-Regel gilt). Letztes Feature von R-25 und von Sprint 18;
`acceptance-1` prüft dessen Wertsatz.

**Ort in der Oberfläche.** Die Liste steht im Tab „Veröffentlicht“ der
Pflanze (F-50) und gartenweit unter `/social/freigaben`; die
Benachrichtigung führt direkt zur Karte.

**Kein Meldeformular hier (Betreiberentscheidung 2026-12-26).** „Problem
melden“ liegt in F-42 (R-24).

**Löschen bei Mastodon.** Die Wahl beim Löschen eines Profils ergänzt den
Löschdialog aus F-43. Ein Token, das dabei noch gebraucht wird, darf erst
vernichtet werden, wenn der Löschlauf fertig oder abgebrochen ist
(PS-MAS-060); Trennen und Kontolöschung warten nicht darauf.

## Risks

- Der Nachweis des Wertsatzes hängt an einer ganzen Kette (Ereignis → Regel → Entwurf → Karte → Senden → Tab). Fällt ein Glied, ist im Browser-Test nicht sofort sichtbar, welches.
- „Alle freigeben“ ist ein zweiter Weg zur Freigabe und muss dieselbe Regel des Gartens durchsetzen wie die einzelne Freigabe.
- Das Löschen vieler Beiträge bei Mastodon ist durch die Grenzen des Servers gedrosselt und kann Stunden dauern; der sichtbare Fortschritt muss das aushalten.
- Das Security-Review der Welle ist Abschlussprüfung von Sprint 18, kein Kriterium dieses Features; Befunde verschieben den Abschluss des Sprints, nicht dieses Feature.

## References

- REQ-055 v1.6 §12.2, §13.7, §18, §25.2–§25.4, §26, §33, §37; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-25
