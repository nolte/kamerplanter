---
id: F-50
title: Beitrag von Hand veröffentlichen
status: ready
roadmap_item: R-25
sprint: 17
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
    - kind: overlap
      target: "F-46, F-47, F-48"
      resolution: proceed
      evidence: "The hook of F-46 acceptance-5 (queued posts fail with connection_revoked, PS-ACC-044), F-47 acceptance-6 (waiting posts stay queued, PS-SEC-036) and F-48 acceptance-3 (earlier posts stay visible with their link, PS-SOC-063) were removed there as untestable before social_posts exists"
      rationale: "The three post-side promises land here as acceptance-8. Paragraph in Consistency notes."
    - kind: overlap
      target: "F-40"
      resolution: proceed
      evidence: "public-projection-engine.md acceptance-5 and its paragraph on F-50; F-50 acceptance-3 and its hook"
      rationale: "F-40 builds the link, member-name and word-block-list steps; F-50 composes the fixed chain, adds the remaining steps and fail-closed, and reuses F-40's steps."
    - kind: overlap
      target: "F-41"
      resolution: proceed
      evidence: "public-media-delivery.md acceptance-2 (512/1280 renditions without EXIF/XMP/IPTC/GPS), acceptance-4 (no rendition, no delivery); F-50 acceptance-2"
      rationale: "Same invariant on two outlets; F-41 owns the cleaned renditions, F-50 the second strip on the bytes sent to the provider."
    - kind: overlap
      target: "F-51"
      resolution: proceed
      evidence: "F-51 acceptance-5: a grower's immediate send yields a draft where the lead approves; F-50 acceptance-1 publishes for every grower; REQ-055:608"
      rationale: "F-50 ships the path, F-51 restricts it; the operator decided on 2026-12-26 that the function stays switched off until sprint 18 is closed."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-PRI-054 / PS-SOC-070 step 7"
      resolution: proceed
      evidence: "REQ-055:962 consent checked at connect, approve and publish_now for the acting person, else draft(consent_missing); REQ-055:1060 step 7 limits and consent; consent_guard.py:50 require_consent(user_key, purpose)"
      rationale: "acceptance-3 now names limits and the consent of the sender."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md §25.2"
      resolution: proceed
      evidence: "REQ-055:1502 ?tab=social; frontend tabs live in the URL hash (useTabUrl)"
      rationale: "F-50 follows the code (#social); the REQ table needs the same correction as for F-27 and F-43."
    - kind: prior-art
      target: "src/backend/app/tasks/"
      resolution: proceed
      evidence: "actuator_tasks.py:69 max_retries/default_retry_delay; care_events_consistency.py:23-26 autoretry_for + retry_backoff; routing.py:183-187 acks_late only for the idempotent set; test_keyed_service_writes_take_the_tenant.py:33-36 a write reached only through a Celery task is not seen"
      rationale: "No existing task has a persisted attempt ladder or an outbox row; that part is new. The publish service is entered from Celery, so it must be pinned by name in the keyed-write guard."
    - kind: prior-art
      target: "src/backend/tests/unit/guards/test_tenant_erasure_inventory_is_complete.py"
      resolution: proceed
      evidence: "guards test_tenant_erasure_inventory_is_complete.py, test_tenant_export_covers_the_inventory.py, test_nfr011_task_table_matches_the_beat.py:55; social_audit_events is created and classified by F-39"
      rationale: "social_posts must be classified in the erasure and export inventories on creation."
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
- [ ] **acceptance-3** Vor jedem Senden läuft eine feste Folge von Prüfungen: Länge, Links, Erwähnungen, Namen von Gartenmitgliedern, Wort-Sperrliste des Betreibers, Cannabis-Sperre, Obergrenzen und das Einverständnis der Person, die sendet. Im Zweifel bleibt der Beitrag ein Entwurf mit Grund und wird nicht gesendet (PS-SOC-070, PS-PRI-054).
- [ ] **acceptance-4** Fällt der Mastodon-Server aus, versucht Kamerplanter es mit wachsendem Abstand erneut. Ein Beitrag wird nie doppelt gesendet; ist unklar, ob er angekommen ist, wiederholt Kamerplanter nur innerhalb einer halben Stunde und fragt danach den Gärtner „Ist der Beitrag auf Mastodon erschienen?“, statt neu zu senden (§13.6, PS-MAS-050, PS-MAS-051).
- [ ] **acceptance-5** „Veröffentlicht“ zeigt jeden Beitrag mit seinem Zustand in Alltagssprache und, wo nötig, einem Grund; ein fehlgeschlagener Beitrag lässt sich erneut senden, ein veröffentlichter löschen — auch auf dem Mastodon-Konto, mit ehrlicher Meldung, wenn das dort nicht gelingt (PS-UX-007, PS-SOC-062).
- [ ] **acceptance-6** Fotos, Entwürfe und verknüpfte Konten einer anderen Pflanze oder eines anderen Gartens lassen sich für einen Beitrag nicht verwenden; die Antwort unterscheidet nicht zwischen „fremd“ und „nicht vorhanden“ (PS-SEC-034, PS-SEC-008).
- [ ] **acceptance-7** Jede Veröffentlichung, jeder Fehlschlag und jede Löschung steht ohne Freitext im Protokoll, dessen Einträge nach 365 Tagen gelöscht werden. Beiträge sind in Datenauskunft, Kontolöschung und Löschung des Gartens eingebunden und werden nach den festgelegten Fristen gelöscht oder auf das Nötigste gekürzt (PS-SOC-080, PS-PRI-051, PS-PRI-052, PS-PRI-053).
- [ ] **acceptance-8** Über ein getrenntes oder pausiertes Konto geht nichts hinaus: Wartende Beiträge eines getrennten Kontos schlagen mit dem Grund „Verknüpfung aufgehoben“ fehl, die eines pausierten Kontos bleiben liegen, bis es wieder verknüpft ist. Früher veröffentlichte Beiträge bleiben mit ihrem Link sichtbar (PS-ACC-044, PS-SEC-036, PS-SOC-063).

## Test hooks

- **acceptance-1** — integration test against the Mastodon mock (media upload `POST /api/v2/media` with `description`, then `POST /api/v1/statuses` with `Idempotency-Key`; post `published` with `external_url`; audit `post.created` and `post.published` — the manual counterpart of PS-ACC-020) and PS-ACC-028 (five photos at a limit of four 422, missing alt text 422); E2E: compose → preview → publish → listed under "Veröffentlicht" with link (neither a PS-ACC case nor a TC-REQ-055 case names the manual path; a new TC case is to be written with this feature) — pending
- **acceptance-2** — byte test after PS-ACC-033, first half (GPS fixture with `storage_strip_exif = False`: uploaded bytes without EXIF/XMP/GPS, at most 1280 px); provider failure on an uncleanable image → `social.media_not_cleanable`, nothing sent — pending
- **acceptance-3** — unit tests on order and hold of the rule chain (the steps built in F-40 are reused, not tested again), one case per step in PS-SOC-070 (length and media count, links, mentions, member display names, word block list, regulated species, limits and the consent `social_publishing` of the sender → `draft(consent_missing)`), each ending in `moderation_hold` and no provider call; an exception inside a step holds the post (fail-closed); PS-ACC-028 for the alt-text requirement — pending
- **acceptance-4** — integration tests after PS-ACC-046 (503 five times → backoff 1/5/15/60/240 min, then `failed(temporary_exhausted)`, resend resets the attempt), PS-ACC-045 (429 with `X-RateLimit-Reset` → `queued(rate_limited)`, no attempt before the reset), PS-ACC-048 (asynchronous media, status only after the poll), PS-ACC-049 (worker abort after a successful send → same `Idempotency-Key`, exactly one remote post) and PS-ACC-069 (timeout after receipt, clock at +70 min → `draft(ambiguous_result)`, no second POST); reset header clamped after PS-ACC-081 — pending
- **acceptance-5** — vitest: one text per `post-status-{status}` with reason and action (PS-UX-007); integration tests after PS-ACC-029 (delete → mock receives `DELETE /api/v1/statuses/{id}`, remote 404 counts as deleted) and PS-ACC-047 (401 → connection `revoked_remote`, post `failed(connection_revoked)`); E2E TC-REQ-055 (case behind PS-ACC-075: failed row with "Nochmal senden", published after recovery) — pending
- **acceptance-6** — negative tests after PS-ACC-066 (connection of plant Y in a post of plant X 404, post of Y read through X 404, compose with an event of Y 404) and PS-ACC-028, third case (attachment of another plant 404 `post.attachment_not_of_plant`); AST guard that the routes use both path segments in a lookup; the send methods take `*, tenant_key` and are listed by name in `test_keyed_service_writes_take_the_tenant.py` (the guard does not see writes reached only from Celery) — pending
- **acceptance-7** — audit test (`post.created/published/failed/deleted`, `details` without free text); Art. 15 and Art. 17 tests after PS-ACC-036 (posts in the export, `created_by`/`approved_by` anonymised); tenant-erasure test (remote delete best effort while the token exists); retention tests after PS-ACC-037 (R-29 failed and discarded posts after 30 days, R-34 deleted posts emptied, R-31 audit after 365 days); `social_posts` classified in the erasure and export inventories — pending
- **acceptance-8** — integration tests after PS-ACC-044, last half sentence (queued posts of a disconnected connection fail with `connection_revoked`), PS-ACC-068 (a due post of a paused connection stays `queued` and is not sent) and PS-ACC-076 / TC-055-028, second half (after disconnect the earlier posts stay listed with their `external_url`) — pending

## Consistency notes

**Konsistenzlauf 2026-12-26** (`feature-consistency-reviewer`, nur lesend, kein Test und kein Build). **Verdikt: nichts blockiert `ready`**, nachdem die drei übernommenen Zusagen in `acceptance-8` stehen. Vier Überschneidungen, alle `proceed`:

**Überschneidung mit F-46, F-47 und F-48 (proceed).** Was mit Beiträgen geschieht, wenn ein Konto getrennt oder pausiert wird, gehört zum Senden und liegt hier (`acceptance-8`). F-46 überschreibt die Erlaubnis, F-47 pausiert und benachrichtigt, F-48 zeigt die Karte „Getrennt“; keines der drei führt einen Zustand von Beiträgen. Die drei Halbsätze sind dort gestrichen, weil es vor diesem Feature keine Beiträge gibt.

**Überschneidung mit F-40 (proceed).** Die Prüfschritte für Links, Namen von Gartenmitgliedern und die Wort-Sperrliste entstehen in F-40. Dieses Feature setzt sie in die feste Folge vor dem Senden, ergänzt Länge, Erwähnungen, Cannabis-Sperre, Grenzen und Einverständnis und hält bei jedem Fehler an. Die Tests hier prüfen Reihenfolge und Anhalten, nicht die Schritte aus F-40 noch einmal.

**Überschneidung mit F-41 (proceed).** F-41 erzeugt die bereinigten, verkleinerten Fassungen. Dieses Feature sendet nur sie und bereinigt die ausgehenden Bytes ein zweites Mal, unabhängig von der Einstellung der Installation (PS-SOC-030).

**Überschneidung mit F-51 (proceed).** „Sofort senden“ gilt hier für jeden Gärtner. F-51 macht daraus in Gärten, in denen die Leitung freigibt, einen Entwurf (PS-ACC-065). Bis dahin bleibt die Funktion abgeschaltet (Betreiberentscheidung, nächster Absatz).

**Betreiberentscheidung 2026-12-26 (zweite Runde): abgeschaltet bis Ende Sprint 18.** Plant Social bleibt je Installation abgeschaltet (`SOCIAL_ENABLED`), bis Sprint 18 geschlossen ist, weil das Veröffentlichen von Hand vor der Freigabe-Regel (F-51) landet. Die Frage unter „Open questions“ ist damit beantwortet.

**Festlegungen der Planung, widerruflich.** (1) Die drei übernommenen Zusagen stehen als eigenes `acceptance-8`; damit hat das Feature acht Kriterien, eines über dem Richtwert von drei bis sieben der Feature-Spec (ein Soll, ab zehn wäre zu teilen). In `acceptance-5` eingearbeitet, wäre jenes Kriterium vierteilig. (2) Die Frist für das Protokoll (R-31) wird hier geprüft, obwohl F-39 die Collection anlegt und F-49 schon vorher hineinschreibt. (3) Wiederholungen holt eine wiederkehrende Aufgabe über `next_attempt_at` ab, statt eine Wartezeit als ETA in die Warteschlange zu legen (siehe „Risks“).

**Zwei Sperrlisten.** „Wort-Sperrliste“ meint `SOCIAL_BLOCKLIST_FILE` (Begriffe in Texten). Die Sperrliste für Zielserver gehört F-46 und F-49.

**Prüftests, die greifen.** Neue Aufgaben müssen durch `test_every_task_has_a_queue`, `test_every_task_is_scheduled_or_dispatched`, `test_beats_read_per_tenant` und `test_beats_skip_inactive_tenants`; das letzte ist fachlich wichtig, weil ein suspendierter Garten nicht posten darf. `social_posts` braucht die Einstufung im Löschungs- und im Export-Inventar. Der Zweck `social_publishing` existiert im Code noch nicht und kommt mit F-47 `acceptance-4`.

**Fehlender Testfall.** Weder ein PS-ACC-Fall noch `TC-REQ-055.md` (§6: 038, 039, 040 und die Matrix) nennt den Weg „schreiben → Vorschau → veröffentlichen“. Das wertprüfende `acceptance-1` braucht einen neuen TC-Fall.

**Spec-Nachzug offen.** REQ-055 §25.2 nennt `?tab=social` statt des Fragments.

**Vom Lauf nicht geprüft.** Der Wert von `visibility_timeout`; die Guards nur dem Namen nach; NFR-011 nur als Trefferzahl für R-29/R-31/R-34; die Fallkörper von `TC-REQ-055.md`.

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

**Gelesen, nicht geprüft.** Das Verhalten echter Mastodon-Server bei
wiederholtem Idempotenz-Schlüssel und die Dauer, für die sie ihn kennen;
REQ-055 §13.6 begrenzt die Wiederholung deshalb auf 30 Minuten nach dem
ersten Versuch.

## Risks

- **Freigabe-Lücke zwischen Sprint 17 und 18:** In einem Garten, in dem später nur die Leitung freigeben soll, könnte ein Gärtner bis F-51 ohne Rückfrage veröffentlichen. Deshalb bleibt die Funktion bis zum Abschluss von Sprint 18 abgeschaltet (`SOCIAL_ENABLED`, Betreiberentscheidung 2026-12-26). Wer sie auf einer eigenen Installation vorher einschaltet, hat die Lücke.
- Eine Wartezeit von 240 Minuten als ETA über Redis kann über dem `visibility_timeout` liegen und doppelt zugestellt werden (`routing.py:39` nennt die Grenze; abgeleitet, Wert nicht gelesen). Der Idempotenz-Schlüssel schützt; die Wiederholung läuft deshalb über eine wiederkehrende Aufgabe und `next_attempt_at`.
- Acht Kriterien, eines über dem Richtwert. Die Zustandsfolge eines Beitrags (senden, wiederholen, unklar, löschen) ist der fehleranfälligste Teil der Welle.
- Ein Beitrag in der Sichtbarkeit „Nur für Folgende“ bietet keinen wirksamen Schutz, solange das Konto Folgende nicht einzeln bestätigt; der Hinweis darauf gehört in die Erklärung der Stufe (PS-PRI-001).
- Was einmal bei Mastodon steht, lässt sich nicht sicher zurückholen: Löschen ist ein Versuch, andere Server können Kopien behalten. Die Meldungen müssen das ehrlich sagen.

## Open questions

- **Beantwortet (Betreiberentscheidung 2026-12-26, zweite Runde):** Die Funktion bleibt bis zum Abschluss von Sprint 18 abgeschaltet.

## References

- REQ-055 v1.6 §12.1, §12.7, §13.4–§13.7, §19.4, §22.6, §23.4, §25.2, §33; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048; `spec/e2e-testcases/TC-REQ-055.md`; Roadmap-Eintrag R-25
