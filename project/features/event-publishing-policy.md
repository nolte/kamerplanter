---
id: F-51
title: Was die Pflanze von selbst erzählt
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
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
- [ ] **acceptance-2** Automatische Beiträge gehen im nächsten Zeitfenster hinaus, nicht sofort; in der Ruhezeit entstandene Beiträge werden auf deren Ende verschoben, und für Beiträge gleicher Art gilt ein Mindestabstand (PS-PRI-021, PS-SOC-022).
- [ ] **acceptance-3** Gießvorgänge einer Woche werden zu einem Wochenrückblick zusammengefasst; eine Woche ohne Gießen erzeugt keinen. Ein Wochenrückblick, dessen Regelautor nicht eingewilligt hat, wartet als Entwurf (PS-SOC-021, PS-PRI-054).
- [ ] **acceptance-4** Nachgetragene und importierte Ereignisse lösen nie einen Beitrag aus; ein nachträglich wiederhergestelltes Ereignis, das älter als 24 Stunden ist, wird höchstens zum Entwurf. Mehr als 20 Ereignisse einer Pflanze in zehn Minuten pausieren ihr Profil und benachrichtigen die Leitung, und ein Ereignis ergibt höchstens einen Beitrag (PS-SOC-023, PS-SOC-025, PS-SOC-002).
- [ ] **acceptance-5** Die Leitung legt für den Garten fest, wer Beiträge freigeben darf. Alle Mitglieder können die Einstellung lesen; ändern kann sie nur die Leitung nach erneuter Anmeldebestätigung. Gibt nur die Leitung frei, kann ein Gärtner weder „gleich erzählen“ einstellen noch einen Beitrag selbst veröffentlichen oder freigeben — auf keinem Weg; sein „sofort senden“ ergibt einen Entwurf (PS-SEC-035, PS-SEC-014; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-6** Eine Pflanze ohne eigenes Konto erscheint auf dem Konto des Gartens nur, wenn das für sie eingeschaltet ist — dann mit ihrem Namen in der ersten Zeile und einem eigenen Hashtag, damit Folgende filtern können (§12.9).
- [ ] **acceptance-7** Fehlt das Einverständnis der Person, die „gleich erzählen“ oder den Wochenrückblick eingestellt hat, oder stammt ein Foto von jemand anderem, entsteht ein Entwurf statt eines Beitrags (PS-PRI-054, PS-PRI-032).

## Test hooks

- **acceptance-1** — engine tests after PS-ACC-020 (`auto` with `review_required_until_posts = 0` → `queued`, text from the template with the released field) and PS-ACC-021 (trust phase: below ten published posts `auto` yields a draft in `GET /social/review`); modes `never` and `review` per event kind; vitest for the four choices and the disabled "gleich erzählen" during the trust phase — pending
- **acceptance-2** — engine tests after PS-ACC-083 (slots 12:00 and 18:00, event at 09:13 → `scheduled_for` between 11:45 and 12:15 in the profile's time zone, UI shows "geplant für ca. 12:00"; a manual post goes out at once); quiet-hours test (event at 23:30 → not before the end of the quiet hours); cooldown test for PS-SOC-022 (second post of one kind inside `type_cooldown_hours` deferred or skipped with reason) — pending
- **acceptance-3** — task tests after PS-ACC-022 (three watering events of a week → exactly one digest event with `counts.watered = 3`, the sources carry `aggregated_into`, one post queued; a week without watering creates none); rule author without consent → digest post stays a draft (PS-PRI-054); week boundary in the profile's time zone — pending
- **acceptance-4** — service tests after PS-ACC-025 (`origin = backfill/import` under `auto` → no post, `evaluated_at` set), PS-ACC-080 (reconciled events three days old under `auto` → no `queued` post, drafts only; two parallel evaluations of one event → exactly one post) and PS-ACC-024 (25 events in ten minutes → profile `paused(burst_detected)`, notification `social.identity_paused` to the lead) — pending
- **acceptance-5** — negative tests after PS-ACC-065 at `review_by = lead` and role grower: `PUT …/policy` with `auto` and with `review_required_until_posts: 0` → 403 `policy.requires_lead`; `POST …/social/posts {publish_now: true}` → 201 with `status = draft`; approve and resend by the grower refused; the mock receives no `POST /api/v1/statuses` in any case; governance change without step-up 403; `GET /social/settings` 200 for a viewer; vitest: disabled options with "Das legt die Leitung fest" — pending
- **acceptance-6** — engine tests after PS-ACC-051 (`use_tenant_connection = true` without an own connection → post over the tenant connection with the name line and the hashtag from the slug without hyphens; `false` → no post, draft with the reason "no connection") — pending
- **acceptance-7** — engine tests: rule author without the consent `social_publishing` → draft instead of a queued post (PS-PRI-054); photo whose `created_by` is another member under `auto` → draft showing "Foto von {Mitglied}" (PS-PRI-032) — pending

## Consistency notes

Konsistenzlauf steht aus.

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

**Gelesen, nicht geprüft.** Ob der Zähler der veröffentlichten Beiträge je
Pflanze oder je Konto gilt, wenn eine Pflanze über das Garten-Konto postet
(PS-SOC-003 nennt „je Profil“).

## Risks

- „Auf keinem Weg“ in `acceptance-5` hängt daran, dass der Test alle Wege kennt. Ein später ergänzter Weg (etwa „Alle freigeben“ in F-52) braucht denselben Negativtest; F-52 nennt ihn.
- Sieben Kriterien an der oberen Grenze; das Feature bündelt Regeln, die alle an derselben Entscheidung „entsteht ein Beitrag, und wann?“ hängen.
- Die Zeitfenster rechnen in der Zeitzone des Profils; ein Garten ohne gesetzte Zeitzone fällt auf UTC zurück, und Beiträge gingen dann zu unerwarteten Uhrzeiten hinaus.
- Bestehende Gärten, die zwischen Sprint 17 und 18 schon veröffentlicht haben, bekommen den Standard der Freigabe-Regel nachträglich; bereits veröffentlichte Beiträge bleiben.

## References

- REQ-055 v1.6 §12.2–§12.9, §17.3, §17.6, §18, §21, §22.3, §23.3, §37; Roadmap-Eintrag R-25
