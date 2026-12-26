---
id: F-51
title: Was die Pflanze von selbst erzählt
status: ready
roadmap_item: R-25
sprint: 18
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
    - kind: overlap
      target: "F-26"
      resolution: proceed
      evidence: "plant-event-backfill.md:63 acceptance-5 (ready): backfilled, reconciled and imported events never trigger a post; F-51 acceptance-4: a restored event older than 24 hours becomes at most a draft; REQ-055:620 PS-SOC-025, :1812 PS-ACC-080"
      rationale: "F-26 marks the events, F-51 decides what a marked event may trigger; F-51 follows REQ-055. Paragraph in Consistency notes."
    - kind: overlap
      target: "F-52"
      resolution: proceed
      evidence: "F-51 hooks acceptance-1 (draft in GET /social/review) and acceptance-5 (approve by the grower refused); F-52 acceptance-1/-2 show the list and Freigeben; REQ-055:1766 PS-ACC-021"
      rationale: "The review API (list, approve, discard) is built here, F-52 delivers the UI, bulk actions, expiry and notification. Paragraph in Consistency notes."
    - kind: overlap
      target: "F-44"
      resolution: proceed
      evidence: "profile-event-visibility.md acceptance-3 (per event kind whether it appears on the profile, PS-SOC-004); F-51 acceptance-1 (PS-SOC-004)"
      rationale: "Same settings surface; F-44 delivers it with profile meaning, F-51 adds the outbound effect, the weekly mode, the trust phase and the disabled options."
    - kind: overlap
      target: "F-50"
      resolution: proceed
      evidence: "F-51 acceptance-5: a grower's immediate send yields a draft; F-50 acceptance-1; REQ-055:1807 PS-ACC-065 (c)"
      rationale: "F-51 restricts the path F-50 ships; mirrored on F-50."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SEC-035 / §21"
      resolution: proceed
      evidence: "REQ-055:1007 (a) also covers mentions, provider_visibility, hashtags.base, (c) auto rules set before a tightening act as review from then on; REQ-055:1129 resend: creator, lead"
      rationale: "The hook of acceptance-5 no longer refuses a grower's resend and now tests (c)."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SOC-022 / PS-SOC-011"
      resolution: proceed
      evidence: "REQ-055:616 a second post of one kind goes to the digest buffer or becomes a draft with reason cooldown; the rule 'at most one post per event' is REQ-055:606 (unique index) and :620 (compare-and-set)"
      rationale: "Nothing is skipped under the spec; hook and citation corrected."
    - kind: prior-art
      target: "src/backend/app/domain/services/step_up_service.py"
      resolution: proceed
      evidence: "step_up_service.py:152-169 StepUpAction literal; test_step_up_targets_are_bound.py:42 EXPECTED_CALL_SITES; frontend guard stepUpActionsHaveASurface.test.ts; StepUpConfirmDialog used in pages/tenants/TenantSettingsPage.tsx"
      rationale: "The governance change is one more step-up action; literal, call-site guard, frontend union and dialog exist and are extended."
---

## Description

Nach Sprint 17 kann ein Gärtner von Hand einen Beitrag veröffentlichen. Dass
eine Pflanze von selbst erzählt — „Ich habe ein neues Blatt“ —, gibt es noch
nicht, und in einem Gemeinschaftsgarten kann jeder Gärtner ohne Rückfrage
veröffentlichen.

Nach dieser Änderung legt der Gärtner je Art von Ereignis fest, ob die
Pflanze darüber nichts erzählt, erst fragt, gleich erzählt oder einmal pro
Woche zusammenfasst. Am Anfang fragt Kamerplanter immer erst; nach zehn
veröffentlichten Beiträgen lässt sich „gleich erzählen“ einschalten.
Automatische Beiträge gehen im nächsten erlaubten Zeitfenster hinaus,
Ruhezeiten werden eingehalten, und Gießvorgänge werden zu einem
Wochenrückblick. Nachgetragene Ereignisse lösen nie einen Beitrag aus. Die
Leitung eines Gartens legt fest, wer Beiträge freigeben darf. Fehlt das
Einverständnis oder stammt ein Foto von jemand anderem, entsteht ein Entwurf
statt eines Beitrags.

## Acceptance criteria

- [ ] **acceptance-1** Je Art von Ereignis legt der Gärtner fest: „nicht erzählen“, „erst fragen“, „gleich erzählen“ oder „einmal pro Woche“. Bis eine Pflanze zehn Beiträge veröffentlicht hat, fragt Kamerplanter immer erst, auch wenn „gleich erzählen“ gewählt ist (PS-SOC-003, PS-SOC-004).
- [ ] **acceptance-2** Automatische Beiträge gehen im nächsten Zeitfenster hinaus, nicht sofort; in der Ruhezeit entstandene Beiträge werden auf deren Ende verschoben, und für Beiträge gleicher Art gilt ein Mindestabstand. Fenster, Ruhezeit, Grenzen und Mindestabstand stellt der Gärtner je Pflanze ein und sieht dabei die Obergrenze des Betreibers (PS-PRI-021, PS-SOC-022, PS-UX-005).
- [ ] **acceptance-3** Gießvorgänge einer Woche werden zu einem Wochenrückblick zusammengefasst; eine Woche ohne Gießen erzeugt keinen (PS-SOC-021).
- [ ] **acceptance-4** Nachgetragene und importierte Ereignisse lösen nie einen Beitrag aus; ein nachträglich wiederhergestelltes Ereignis, das älter als 24 Stunden ist, wird höchstens zum Entwurf, nie zu einem automatischen Beitrag. Mehr als 20 Ereignisse einer Pflanze in zehn Minuten pausieren ihr Profil und benachrichtigen die Leitung, und ein Ereignis ergibt höchstens einen Beitrag (PS-SOC-023, PS-SOC-025, PS-SOC-011).
- [ ] **acceptance-5** Die Leitung legt für den Garten fest, wer Beiträge freigeben darf. Alle Mitglieder können die Einstellung lesen; ändern kann sie nur die Leitung nach erneuter Anmeldebestätigung. Gibt nur die Leitung frei, kann ein Gärtner weder „gleich erzählen“ einstellen noch einen Beitrag selbst veröffentlichen oder freigeben — auf keinem Weg; sein „sofort senden“ ergibt einen Entwurf (PS-SEC-035, PS-SEC-014; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-6** Eine Pflanze ohne eigenes Konto erscheint auf dem Konto des Gartens nur, wenn das für sie eingeschaltet ist — dann mit ihrem Namen in der ersten Zeile und einem eigenen Hashtag, damit Folgende filtern können (§12.9).
- [ ] **acceptance-7** Fehlt das Einverständnis der Person, die „gleich erzählen“ oder den Wochenrückblick eingestellt hat, oder stammt ein Foto von jemand anderem, entsteht ein Entwurf statt eines Beitrags (PS-PRI-054, PS-PRI-032).

## Test hooks

- **acceptance-1** — engine tests after PS-ACC-020 (`auto` with `review_required_until_posts = 0` → `queued`, text from the template with the released field) and PS-ACC-021 (trust phase: below ten published posts `auto` yields a draft in `GET /social/review`); modes `never` and `review` per event kind; vitest for the four choices and the disabled "gleich erzählen" during the trust phase — pending
- **acceptance-2** — engine tests after PS-ACC-083 (slots 12:00 and 18:00, event at 09:13 → `scheduled_for` between 11:45 and 12:15 in the profile's time zone, UI shows "geplant für ca. 12:00"; a manual post goes out at once); quiet-hours test (event at 23:30 → not before the end of the quiet hours); cooldown test for PS-SOC-022 (second post of one kind inside `type_cooldown_hours` goes to the digest buffer or becomes a draft with the reason `cooldown`; nothing is skipped); `limits.min_interval_minutes` honoured; vitest for the settings of window, quiet hours, limits and interval with the operator ceiling shown (TC-055-029, TC-055-036) — pending
- **acceptance-3** — task tests after PS-ACC-022 (three watering events of a week → exactly one digest event with `counts.watered = 3`, the sources carry `aggregated_into`, one post queued; a week without watering creates none); week boundary in the profile's time zone; with `SOCIAL_ENABLED=false` or without a connection the digest still runs as a task without a network call (REQ-055:1568, :1820) — pending
- **acceptance-4** — service tests after PS-ACC-025 (`origin = backfill/import` under `auto` → no post, `evaluated_at` set), PS-ACC-080 (reconciled events three days old under `auto` → no `queued` post, drafts only; two parallel evaluations of one event → exactly one post) and PS-ACC-024 (25 events in ten minutes → profile `paused(burst_detected)`, notification `social.identity_paused` to the lead) — pending
- **acceptance-5** — negative tests after PS-ACC-065 at `review_by = lead` and role grower: `PUT …/policy` with `auto` and with `review_required_until_posts: 0` → 403 `policy.requires_lead`; `POST …/social/posts {publish_now: true}` → 201 with `status = draft`; approve of a draft by the grower refused; PS-SEC-035 (c): an `auto` rule set before the tightening acts as `review` from then on; the mock receives no `POST /api/v1/statuses` in any case; governance change without step-up 403; `GET /social/settings` 200 for a viewer; vitest: disabled options with "Das legt die Leitung fest" — pending
- **acceptance-6** — engine tests after PS-ACC-051 (`use_tenant_connection = true` without an own connection → post over the tenant connection with the name line and the hashtag from the slug without hyphens; `false` → no post, draft with the reason "no connection") — pending
- **acceptance-7** — engine tests: rule author without the consent `social_publishing` → draft instead of a queued post (PS-PRI-054); photo whose `created_by` is another member under `auto` → draft showing "Foto von {Mitglied}" (PS-PRI-032) — pending

## Consistency notes

**Konsistenzlauf 2026-12-26** (`feature-consistency-reviewer`, nur lesend, kein Test und kein Build). **Verdikt: nichts blockiert `ready`.** Vier Überschneidungen, alle `proceed`:

**Überschneidung mit F-26 (proceed).** F-26 kennzeichnet nachgetragene, abgeglichene und importierte Ereignisse. Dieses Feature legt fest, was ein gekennzeichnetes Ereignis auslösen darf: nachgetragene und importierte nie einen Beitrag; abgeglichene, die älter als 24 Stunden sind, höchstens einen Entwurf, nie einen automatischen Beitrag (PS-SOC-025, PS-ACC-080). Festlegung der Planung, widerruflich: „nie einen Post auslösen“ in F-26 `acceptance-5` ist für abgeglichene Ereignisse als „nie automatisch“ zu lesen; F-26 (`ready`) wird dafür nicht geändert.

**Überschneidung mit F-52 (proceed).** Festlegung der Planung, widerruflich: Die Schnittstelle für wartende Entwürfe (Liste, Freigeben, Verwerfen) entsteht hier, weil die Freigabe-Regel sie durchsetzt und die Tests sie brauchen. F-52 liefert die Oberfläche, die Sammelaktionen, das Verfallen und die Benachrichtigung.

**Überschneidung mit F-44 (proceed).** F-44 liefert „Was soll {Name} erzählen?“ mit Modell, Routen und Zurücksetzen und der Bedeutung „auf dem Profil zeigen“ für „nicht erzählen / erst fragen / gleich erzählen“. Dieses Feature erweitert dieselbe Oberfläche um „einmal pro Woche“, die Wirkung nach außen, die Anfangsphase und die gesperrten Optionen. Es legt keine zweite Einstellung an.

**Überschneidung mit F-50 (proceed).** F-50 sendet „sofort“ für jeden Gärtner. `acceptance-5` hier macht daraus in Gärten mit Freigabe durch die Leitung einen Entwurf. Bis Sprint 18 geschlossen ist, bleibt Plant Social abgeschaltet (Betreiberentscheidung 2026-12-26, zweite Runde).

**Festlegung der Planung, widerruflich: eine Einstellung statt drei.** PS-SEC-035 (REQ-055:1007) nennt neben „wer darf freigeben“ zwei weitere Schalter (`grower_may_set_auto`, `grower_may_publish_now`). `acceptance-5` führt bewusst eine Einstellung, aus der beides folgt. Die Regel gilt laut (a) auch für Erwähnungen, Sichtbarkeit beim Anbieter und Basis-Hashtags.

**Erneut senden.** §21 (REQ-055:1129) erlaubt „Erneut senden“ dem Ersteller und der Leitung. Der Test verweigert einem Gärtner deshalb nur das Freigeben eines Entwurfs, nicht das erneute Senden eines eigenen, schon freigegebenen Beitrags.

**Zähler der zehn Beiträge.** Er gilt je Profil, unabhängig vom Konto (REQ-055:540 „Posts der Identität“).

**Prüftests, die greifen.** Die neue Step-up-Aktion erweitert das geschlossene `StepUpAction`-Literal, die gepinnte Zahl der Aufrufstellen (`test_step_up_targets_are_bound.py:42`) und die Frontend-Union samt Dialog (`stepUpActionsHaveASurface.test.ts`, `StepUpConfirmDialog`).

**Vom Lauf nicht geprüft.** `src/backend/app/core/permissions.py`; ob `Tenant.settings` ein freies Einstellungsfeld ist; PS-PRI-021 im Wortlaut (nur mittelbar über PS-ACC-083).

**Abhängigkeiten und Reihenfolge.** Nach F-50 (der eine Weg, auf dem ein
Beitrag hinausgeht) und F-26 (Kennzeichnung nachgetragener Ereignisse). Baut
auf den Erzähl-Einstellungen aus F-44 auf und erweitert sie um die Wirkung
nach außen. Erstes Feature von Sprint 18; F-52 liefert danach die Liste der
wartenden Entwürfe.

**Freigabe-Regel vollständig hier (Betreiberentscheidung 2026-12-26).** REQ-055
§37 teilte bis v1.5 das Feld (Welle 2) und die Durchsetzung (Welle 3). Beides
liegt jetzt in diesem Feature; REQ-055 ist in v1.6 angeglichen. Standard:
Im eigenen Garten gibt jeder Gärtner frei, in Gemeinschafts- und
Betriebsgärten die Leitung (PS-SEC-035). Die Einstellung liegt im
vorhandenen Einstellungsfeld des Gartens und wird beim Lesen wie beim
Schreiben geprüft.

**Festlegung der Planung, widerruflich: Wochenrückblick hier.** Das Sammeln
zum Wochenrückblick liegt in R-25, wie in REQ-055 §37 („Digest“ in Welle 3).
Der Rückblick erscheint damit ab diesem Feature auch auf dem Profil; R-24
hielt einzelne Gießvorgänge nur fern (F-44).

**Festlegung der Planung, widerruflich: Obergrenzen nur je Installation.**
Die Grenzen, an denen sich Mindestabstand und Tagesgrenze messen, kommen aus
F-49 und hängen nicht am Tarif eines Gartens.

**Ohne verknüpftes Konto.** Die vier Wahlmöglichkeiten wirken ohne Konto nur
auf das Profil (F-44); ein Entwurf oder Beitrag entsteht dann nicht
(PS-SOC-004a).

**Stoppbedingung vor der Umsetzung.** Die Freigabe-Regel macht Rechte von
einer Einstellung des Gartens abhängig und führt eine weitere Step-up-Aktion
ein (`src/backend/app/core/permissions.py`,
`src/backend/app/domain/services/step_up_service.py:152`). Das braucht das Go
des Betreibers vor der Umsetzung.

## Risks

- „Auf keinem Weg“ in `acceptance-5` hängt daran, dass der Test alle Wege kennt. Ein später ergänzter Weg (etwa „Alle freigeben“ in F-52) braucht denselben Negativtest; F-52 nennt ihn.
- Sieben Kriterien an der oberen Grenze; das Feature bündelt Regeln, die alle an derselben Entscheidung „entsteht ein Beitrag, und wann?“ hängen.
- Die Zeitfenster rechnen in der Zeitzone des Profils; ein Garten ohne gesetzte Zeitzone fällt auf UTC zurück, und Beiträge gingen dann zu unerwarteten Uhrzeiten hinaus.
- Bestehende Gärten, die zwischen Sprint 17 und 18 schon veröffentlicht haben, bekommen den Standard der Freigabe-Regel nachträglich; bereits veröffentlichte Beiträge bleiben.

## References

- REQ-055 v1.6 §12.2–§12.9, §17.3, §17.6, §18, §21, §22.3, §23.3, §37; Roadmap-Eintrag R-25
