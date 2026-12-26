---
id: F-50
title: Beitrag von Hand veröffentlichen
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check: null
---

## Description

Nach Sprint 16 ist das Mastodon-Konto einer Pflanze verknüpft, aber es geht
noch nichts hinaus.

Nach dieser Änderung kann ein Gärtner im Namen seiner Pflanze einen Beitrag
schreiben, Fotos mit je einer Bildbeschreibung anhängen und ihn
veröffentlichen. Der Beitrag erscheint auf dem Mastodon-Konto und im neuen
Tab „Veröffentlicht“ der Pflanze, mit Link. An Mastodon geht nie das
Originalfoto, sondern eine verkleinerte Fassung ohne Aufnahmedaten. Vor jedem
Senden prüft Kamerplanter den Beitrag; im Zweifel bleibt er ein Entwurf.
Fällt der Server aus, versucht Kamerplanter es später erneut, ohne doppelt zu
senden. Der Tab zeigt jeden Zustand in Alltagssprache; ein fehlgeschlagener
Beitrag lässt sich erneut senden, ein veröffentlichter auch bei Mastodon
löschen.

## Acceptance criteria

- [ ] **acceptance-1** Ein Gärtner schreibt im Namen einer Pflanze mit verknüpftem Konto einen Beitrag, hängt Fotos mit je einer Bildbeschreibung an und veröffentlicht ihn; der Beitrag erscheint auf dem verknüpften Konto und unter „Veröffentlicht“ mit Link zum Beitrag (PS-SOC-012, PS-MAS-040, PS-MAS-041).
- [ ] **acceptance-2** An den Mastodon-Server geht nur die verkleinerte Fassung eines Fotos, vor dem Senden ein zweites Mal von Aufnahmedaten bereinigt — nie das Original. Lässt sich ein Foto nicht bereinigen, wird der Beitrag nicht gesendet (MT-048, PS-SOC-030).
- [ ] **acceptance-3** Vor jedem Senden läuft eine feste Folge von Prüfungen: Länge, Links, Erwähnungen, Namen von Gartenmitgliedern, Sperrliste des Betreibers und Cannabis-Sperre. Im Zweifel bleibt der Beitrag ein Entwurf mit Grund und wird nicht gesendet (PS-SOC-070).
- [ ] **acceptance-4** Fällt der Mastodon-Server aus, versucht Kamerplanter es mit wachsendem Abstand erneut. Ein Beitrag wird nie doppelt gesendet; ist unklar, ob er angekommen ist, wiederholt Kamerplanter nur innerhalb einer halben Stunde und fragt danach den Gärtner „Ist der Beitrag auf Mastodon erschienen?“, statt neu zu senden (§13.6, PS-MAS-050, PS-MAS-051).
- [ ] **acceptance-5** „Veröffentlicht“ zeigt jeden Beitrag mit seinem Zustand in Alltagssprache und, wo nötig, einem Grund; ein fehlgeschlagener Beitrag lässt sich erneut senden, ein veröffentlichter löschen — auch auf dem Mastodon-Konto, mit ehrlicher Meldung, wenn das dort nicht gelingt (PS-UX-007, PS-SOC-062).
- [ ] **acceptance-6** Fotos, Entwürfe und verknüpfte Konten einer anderen Pflanze oder eines anderen Gartens lassen sich für einen Beitrag nicht verwenden; die Antwort unterscheidet nicht zwischen „fremd“ und „nicht vorhanden“ (PS-SEC-034, PS-SEC-008).
- [ ] **acceptance-7** Jede Veröffentlichung, jeder Fehlschlag und jede Löschung steht ohne Freitext im Protokoll. Beiträge sind in Datenauskunft, Kontolöschung und Löschung des Gartens eingebunden und werden nach den festgelegten Fristen gelöscht oder auf das Nötigste gekürzt (PS-SOC-080, PS-PRI-051, PS-PRI-052, PS-PRI-053).

## Test hooks

- **acceptance-1** — integration test against the Mastodon mock (media upload `POST /api/v2/media` with `description`, then `POST /api/v1/statuses` with `Idempotency-Key`; post `published` with `external_url`; audit `post.created` and `post.published` — the manual counterpart of PS-ACC-020) and PS-ACC-028 (five photos at a limit of four 422, missing alt text 422); E2E: compose → preview → publish → listed under "Veröffentlicht" with link (no PS-ACC case names the manual path; the TC-REQ-055 case is to be confirmed) — pending
- **acceptance-2** — byte test after PS-ACC-033, first half (GPS fixture with `storage_strip_exif = False`: uploaded bytes without EXIF/XMP/GPS, at most 1280 px); provider failure on an uncleanable image → `social.media_not_cleanable`, nothing sent — pending
- **acceptance-3** — unit tests, one per step of the rule chain in PS-SOC-070 (length and media count, links, mentions, member display names, block list, regulated species), each ending in `moderation_hold` and no provider call; an exception inside a step holds the post (fail-closed); PS-ACC-028 for the alt-text requirement — pending
- **acceptance-4** — integration tests after PS-ACC-046 (503 five times → backoff 1/5/15/60/240 min, then `failed(temporary_exhausted)`, resend resets the attempt), PS-ACC-045 (429 with `X-RateLimit-Reset` → `queued(rate_limited)`, no attempt before the reset), PS-ACC-048 (asynchronous media, status only after the poll), PS-ACC-049 (worker abort after a successful send → same `Idempotency-Key`, exactly one remote post) and PS-ACC-069 (timeout after receipt, clock at +70 min → `draft(ambiguous_result)`, no second POST); reset header clamped after PS-ACC-081 — pending
- **acceptance-5** — vitest: one text per `post-status-{status}` with reason and action (PS-UX-007); integration tests after PS-ACC-029 (delete → mock receives `DELETE /api/v1/statuses/{id}`, remote 404 counts as deleted) and PS-ACC-047 (401 → connection `revoked_remote`, post `failed(connection_revoked)`); E2E TC-REQ-055 (case behind PS-ACC-075: failed row with "Nochmal senden", published after recovery) — pending
- **acceptance-6** — negative tests after PS-ACC-066 (connection of plant Y in a post of plant X 404, post of Y read through X 404, compose with an event of Y 404) and PS-ACC-028, third case (attachment of another plant 404 `post.attachment_not_of_plant`); AST guard that the routes use both path segments in a lookup — pending
- **acceptance-7** — audit test (`post.created/published/failed/deleted`, `details` without free text); Art. 15 and Art. 17 tests after PS-ACC-036 (posts in the export, `created_by`/`approved_by` anonymised); tenant-erasure test (remote delete best effort while the token exists); retention tests after PS-ACC-037 (R-29 failed and discarded posts after 30 days, R-34 deleted posts emptied, R-31 audit after 365 days) — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-47 (verknüpftes Konto), F-49
(Obergrenzen, Anhalten, Prüftest gegen direkte Aufrufe), F-40 (die
Projektion und die Prüfschritte) und F-41 (bereinigte Bildfassungen).
Letztes Feature von Sprint 17 und sein Nachweis: `acceptance-1` prüft den
Wertsatz; „sieht, ob er angekommen ist“ ist in `acceptance-5` vertieft.

**Tab-Adresse.** Der Tab „Veröffentlicht“ wird ans Ende der Tab-Liste der
Pflanzenseite gehängt und heißt `#social` (URL-Fragment, wie bei F-27 und
F-43; REQ-055 §25.2 schreibt `?tab=social`). Er ist nur mit dem Modul
sichtbar.

**Zuschnitt.** Dieses Feature liefert den Weg „von Hand“ vollständig: Entwurf
anlegen, Vorschau, sofort senden, Zustände, Löschen. Entwürfe, die aus
Ereignissen entstehen, die Liste „Wartet auf dein OK“ und das Freigeben
kommen mit F-51 und F-52; der Zustand „Wartet auf dein OK“ existiert hier
nur als Ausgang einer Prüfung, die im Zweifel zurückstellt. Zeitgesteuertes
Senden bleibt Kamerplanters eigene Sache (kein Planen beim Server).

**Freigabe-Regel und „sofort senden“.** REQ-055 PS-ACC-065 legt fest, dass
„sofort senden“ eines Gärtners in einem Garten, in dem nur die Leitung
freigibt, einen Entwurf ergibt statt eines Beitrags. Diese Regel kommt mit
F-51; bis dahin sendet „sofort senden“ für jeden Gärtner.

**Garten-Archiv (Betreiberentscheidung 2026-12-26).** Beiträge bleiben aus
dem Garten-Archiv; die Collection braucht einen Eintrag als ausgeschlossen
mit Grund im Export-Inventar.

**Lücke bis Sprint 18 (siehe „Open questions“).** Die Garten-Einstellung
„wer darf Beiträge freigeben“ kommt mit F-51. Bis dahin darf jeder Gärtner
eines Gartens von Hand veröffentlichen — auch in einem Gemeinschaftsgarten
und über ein Konto des ganzen Gartens.

**Gelesen, nicht geprüft.** Das Verhalten echter Mastodon-Server bei
wiederholtem Idempotenz-Schlüssel und die Dauer, für die sie ihn kennen;
REQ-055 §13.6 begrenzt die Wiederholung deshalb auf 30 Minuten nach dem
ersten Versuch.

## Risks

- **Freigabe-Lücke zwischen Sprint 17 und 18:** In einem Garten, in dem später nur die Leitung freigeben soll, kann ein Gärtner bis F-51 ohne Rückfrage veröffentlichen. Die Funktion ist je Installation abgeschaltet, bis der Betreiber sie einschaltet (`SOCIAL_ENABLED`); sie sollte es bis zum Abschluss von Sprint 18 bleiben.
- Sieben Kriterien an der oberen Grenze. Die Zustandsfolge eines Beitrags (senden, wiederholen, unklar, löschen) ist der fehleranfälligste Teil der Welle.
- Ein Beitrag in der Sichtbarkeit „Nur für Folgende“ bietet keinen wirksamen Schutz, solange das Konto Folgende nicht einzeln bestätigt; der Hinweis darauf gehört in die Erklärung der Stufe (PS-PRI-001).
- Was einmal bei Mastodon steht, lässt sich nicht sicher zurückholen: Löschen ist ein Versuch, andere Server können Kopien behalten. Die Meldungen müssen das ehrlich sagen.

## Open questions

- Darf die Funktion zwischen Sprint 17 und Sprint 18 auf einer Installation mit Gemeinschaftsgärten eingeschaltet werden, obwohl die Freigabe-Regel des Gartens (F-51) noch fehlt — oder bleibt sie bis zum Abschluss von Sprint 18 abgeschaltet?

## References

- REQ-055 v1.6 §12.1, §12.7, §13.4–§13.7, §19.4, §22.6, §23.4, §25.2, §33; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-25
