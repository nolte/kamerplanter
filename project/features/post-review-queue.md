---
id: F-52
title: Entwürfe freigeben — „Wartet auf dein OK“
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check: null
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

- [ ] **acceptance-1** Ein als Meilenstein festgehaltenes Ereignis erscheint als Karte mit Text, Bild, Bildbeschreibung, Zielkonto und verbleibender Zeit unter „Wartet auf dein OK“; nach „Freigeben“ steht der Beitrag auf dem verknüpften Konto und unter „Veröffentlicht“ (PS-UX-006).
- [ ] **acceptance-2** Ab zwei Karten gibt es „Alle freigeben“ und „Alle verwerfen“. Nach dem zehnten freigegebenen Beitrag einer Pflanze erscheint einmalig das Angebot, künftig ohne Rückfrage zu veröffentlichen — nur für Personen, die das einstellen dürfen (PS-UX-006).
- [ ] **acceptance-3** Auf dem Telefon sind alle Aktionen mit großen Flächen erreichbar, „Verwerfen“ fragt nach, und nichts scrollt seitwärts; alle Aktionen sind mit der Tastatur bedienbar, und kein Zustand ist nur an einer Farbe erkennbar (PS-UX-030, PS-UX-020).
- [ ] **acceptance-4** Entwürfe, die niemand freigibt, verfallen nach 14 Tagen; über wartende Entwürfe kommt höchstens eine gebündelte Benachrichtigung am Tag, die bald verfallende Entwürfe nennt (§12.2, PS-UX-032, PS-PRI-053).
- [ ] **acceptance-5** Beim Löschen eines Profils lässt sich wählen, ob die Beiträge auch auf dem Mastodon-Konto gelöscht werden; der Fortschritt ist sichtbar, das Löschen in Kamerplanter wartet nicht darauf, und was sich dort nicht löschen ließ, wird ehrlich gemeldet (PS-MAS-060, PS-SOC-062).
- [ ] **acceptance-6** Die Browser-Fälle aus `spec/e2e-testcases/TC-REQ-055.md` laufen gegen einen nachgebauten Mastodon-Server durch, und das Security-Review der Welle schließt ohne offenen kritischen Befund (§37, PS-SEC-015, PS-NFR-031).

## Test hooks

- **acceptance-1** — E2E TC-REQ-055 against the Mastodon mock (case behind PS-ACC-073: milestone "Neues Blatt" with photo → card under "Wartet auf dein OK" with text, image, alt-text field and remaining time → add alt text → "Freigeben" → "Veröffentlicht" with link, the mock shows the post); vitest for `review-card-{key}`, `review-approve`, `review-edit`, `review-reject` — pending
- **acceptance-2** — vitest: bulk actions from two cards (`review-approve-all`, `review-reject-all`); integration test: bulk approve runs the same approval path per post and is refused for a grower at `review_by = lead` (extends F-51 `acceptance-5`); one-time offer after the tenth approved post (PS-ACC-073, last case), absent for a role that may not set it — pending
- **acceptance-3** — E2E at 390 × 844 after PS-ACC-074 (approve and discard as targets of at least 48 px, discard confirms, no horizontal scroll); keyboard walk through approve, edit, discard; `aria-live` on status change; status chips carry text; axe check on the queue — pending
- **acceptance-4** — task test: a draft older than `SOCIAL_REVIEW_EXPIRY_DAYS` is marked expired and removed by retention R-29; notification test for `social.review_pending`: several drafts on one day → one notification that lists the cards expiring within two days — pending
- **acceptance-5** — integration tests after PS-ACC-007 (delete with `delete_remote_posts=true` → 202, the mock receives one `DELETE /api/v1/statuses/{id}` per post, the public profile is 404 at once) and PS-ACC-029 (remote 404 counts as deleted); a remote refusal is reported per post instead of being hidden; vitest for the progress display — pending
- **acceptance-6** — the full run of the E2E suite `req055` against the mock container in the e2e-nightly matrix; the security review report of the wave under `spec/analysis/`, findings of severity critical closed; mock contract test after PS-NFR-031 — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-51 (Entwürfe entstehen, die
Freigabe-Regel gilt). Letztes Feature von R-25 und von Sprint 18;
`acceptance-1` prüft dessen Wertsatz.

**Ort in der Oberfläche.** Die Liste steht im Tab „Veröffentlicht“ der
Pflanze (F-50) und gartenweit unter `/social/freigabe`; die
Benachrichtigung führt direkt zur Karte.

**Kein Meldeformular hier (Betreiberentscheidung 2026-12-26).** „Problem
melden“ liegt in F-42 (R-24).

**Zu `acceptance-6`.** Das Kriterium nennt zwei Abschlussbedingungen der
Welle aus REQ-055 §37 (Browser-Fälle gegen den nachgebauten Server,
Security-Review). Sie beschreiben keinen Zustand, den ein Nutzer sieht, und
stehen damit an der Grenze dessen, was ein Akzeptanzkriterium sein soll.
Sie sind hier gebündelt, weil dies das letzte Feature der Welle ist; der
Konsistenzlauf entscheidet, ob sie als Kriterium bleiben oder in die
Abschlussprüfung des Sprints wandern.

**Löschen bei Mastodon.** Die Wahl beim Löschen eines Profils ergänzt den
Löschdialog aus F-43. Ein Token, das dabei noch gebraucht wird, darf erst
vernichtet werden, wenn der Löschlauf fertig oder abgebrochen ist
(PS-MAS-060); Trennen und Kontolöschung warten nicht darauf.

**Gelesen, nicht geprüft.** Die Zuordnung der Fälle in
`spec/e2e-testcases/TC-REQ-055.md` zu den hier genannten Kriterien — die
Datei existiert, die Fälle sind nicht einzeln gegengelesen. Ob die
e2e-nightly-Matrix einen zusätzlichen Container für den nachgebauten Server
aufnehmen kann.

## Risks

- Der Nachweis des Wertsatzes hängt an einer ganzen Kette (Ereignis → Regel → Entwurf → Karte → Senden → Tab). Fällt ein Glied, ist im Browser-Test nicht sofort sichtbar, welches.
- „Alle freigeben“ ist ein zweiter Weg zur Freigabe und muss dieselbe Regel des Gartens durchsetzen wie die einzelne Freigabe.
- Das Löschen vieler Beiträge bei Mastodon ist durch die Grenzen des Servers gedrosselt und kann Stunden dauern; der sichtbare Fortschritt muss das aushalten.
- Das Security-Review kann Befunde liefern, die den Abschluss des Sprints verschieben.

## References

- REQ-055 v1.6 §12.2, §13.7, §18, §25.2–§25.4, §26, §33, §37; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-25
