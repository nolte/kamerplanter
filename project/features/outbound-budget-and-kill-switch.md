---
id: F-49
title: Obergrenzen für Beiträge und Anhalten durch den Betreiber
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
---

## Description

Sobald Kamerplanter Beiträge an fremde Server sendet, kann ein Fehler oder
ein einzelner Garten einen fremden Server mit Beiträgen überfluten — und der
Betreiber der Installation stünde dafür ein. Heute gibt es dafür weder
Grenzen noch einen Schalter.

Nach dieser Änderung gelten Obergrenzen für Beiträge: je Garten am Tag, je
verknüpftem Konto, je Pflanze und je Zielserver. Wird eine Grenze erreicht,
geht nichts verloren: Automatische Beiträge werden verschoben, ein Beitrag
von Hand wird mit einer Wartezeit abgewiesen. Der Betreiber kann das
Veröffentlichen im laufenden Betrieb anhalten; Löschen, Trennen und die
Löschung von Konten laufen dabei weiter. Er sieht, wie viele Beiträge je
Garten und Zielserver hinausgehen, und kann einzelne Server sperren. Ein
Prüftest stellt sicher, dass kein Beitrag an diesen Grenzen vorbei gesendet
werden kann.

Das Feature ist der Budget- und Guard-Teil von Issue #2141 (MT-048). Es
liegt vor dem ersten echten Senden (F-50).

## Acceptance criteria

- [ ] **acceptance-1** Für Beiträge gelten Obergrenzen je Garten am Tag sowie je verknüpftem Konto, je Pflanze und je Zielserver. Beim Erreichen einer Grenze werden automatische Beiträge auf das nächste freie Fenster verschoben und Beiträge von Hand mit einer Wartezeit abgewiesen; kein Beitrag geht verloren (MT-048, PS-SOC-020).
- [ ] **acceptance-2** Die Grenzen, die ein Gärtner für eine Pflanze einstellt, können die Obergrenzen des Betreibers nicht überschreiten; ein höherer Wert wird beim Speichern abgewiesen (PS-SOC-020).
- [ ] **acceptance-3** Der Betreiber kann das Veröffentlichen im laufenden Betrieb anhalten: Wartende Beiträge bleiben liegen und gehen nach der Freigabe hinaus, neues Verknüpfen ist gesperrt, Löschen von Beiträgen, Trennen von Konten und die Löschung von Konten und Gärten laufen weiter. Anhalten und Freigeben stehen im Protokoll (PS-SEC-012).
- [ ] **acceptance-4** Ein Prüftest schlägt fehl, sobald ein Aufruf an einen fremden Dienst außerhalb des einen Veröffentlichungswegs entsteht oder ein Begriff eines bestimmten Dienstes außerhalb seines Anschlusses auftaucht (MT-048, PS-SOC-001, PS-NFR-030).
- [ ] **acceptance-5** Der Betreiber-Bereich zeigt Beiträge je Garten und je Zielserver, die Fehlerquote und pausierte Profile und erlaubt, einzelne Server zu sperren; schreibende Aktionen sind dem Plattform-Admin vorbehalten (§25.2, PS-SOC-065, §21).
- [ ] **acceptance-6** Ist die Funktion abgeschaltet, gibt es außer der Abfrage, ob sie eingeschaltet ist, und der Rückkehradresse des Verknüpfens keine Routen für verknüpfte Konten und Beiträge, und es geht kein Aufruf an einen fremden Dienst hinaus; Profil, Verlauf und öffentliche Seite arbeiten unverändert (§27, PS-MAS-001).

## Test hooks

- **acceptance-1** — service tests against the fake provider after PS-ACC-023 (fourth automatic post of a day queued with `scheduled_for` on the next day; manual post 429 `social.limit_reached` with `retry_after`); tests for the ceilings per tenant, per connection and per target domain (the latter defers instead of dropping, abuse case AB-27); count before and after: no post lost — pending
- **acceptance-2** — model/router test after PS-ACC-026, second half (`max_posts_per_day = 50` at ceiling 10 → 422 `policy.exceeds_operator_ceiling`) — pending
- **acceptance-3** — integration tests after PS-ACC-057 (queued post stays `queued(publishing_paused)`, goes out after release, both switches audited as `operator.kill_switch`) and PS-ACC-084 (delete and revoke reach the fake while paused, connect answers 503); erasure task runs while paused — pending
- **acceptance-4** — new guard: an AST/grep check that the provider port is called from the one publishing path only, and the vocabulary gate after PS-NFR-030 (`mastodon`, `toot`, `status_id`, `media_ids`, `activitypub` only under `data_access/external/social/**`, the connection model and tests); counter-probe inside the test — pending
- **acceptance-5** — router tests on the operator routes (platform admin 200, tenant lead 403; deny-list write needs the platform admin); vitest for the operator page (`admin-social-pause`, `admin-social-denylist`), visible title without the word "Admin" — pending
- **acceptance-6** — startup test after PS-ACC-055 (`SOCIAL_ENABLED=false`: `GET /social/providers` → `enabled: false`, other `/social/*` routes 404, callback 302 `result=forbidden`, no provider task in the beat schedule, identity and timeline routes registered); guard that no provider task is reachable — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-46 (Schnittstelle und
Test-Dienst). Vor F-50: Der erste Beitrag an einen echten Server geht erst
hinaus, wenn Grenzen, Anhalten und Prüftest stehen. Erstes Feature von
Sprint 17.

**Vorbild.** Das Muster ist das Tagesbudget für KI-Aufrufe
(`src/backend/app/domain/services/ai_call_budget.py:105`, `AiCallBudget`):
Zähler je Tag in Valkey, die Belastung vor dem Aufruf (`charge`, `:151`),
ablesbarer Verbrauch je Garten (`usage`, `:202`), und bei nicht erreichbarem
Zähler wird abgewiesen statt durchgelassen. MT-048 nennt dieses Muster
ausdrücklich (MT-013). Abweichung: Ein erreichtes Budget weist hier nur
Beiträge von Hand ab; automatische werden verschoben.

**Festlegung der Planung, widerruflich: Obergrenzen nur je Installation.**
Die Obergrenzen des Betreibers sind Einstellungen der Installation
(`SOCIAL_MAX_POSTS_PER_DAY`, `…_PER_WEEK`, `…_PER_TENANT_PER_DAY`,
`…_PER_CONNECTION_PER_DAY`, `…_PER_INSTANCE_DOMAIN_PER_HOUR`). Sie hängen
nicht am Tarif eines Gartens.

**Nur lesender Plattform-Betrachter.** REQ-055 §21 und §25.2 sehen vor, dass
ein nur lesender Plattform-Betrachter im Betreiber-Bereich alles sieht und
nichts ändert. Diese Rolle ist spezifiziert, aber nicht umgesetzt (#2179).
`acceptance-5` ist deshalb für das formuliert, was es gibt: Schreibende
Aktionen sind dem Plattform-Admin vorbehalten. Sobald #2179 die Rolle
liefert, bekommt sie hier Lesezugriff; das ist als Risiko vermerkt.

**Was hier nicht liegt.** Das Sperren eines einzelnen Profils liegt seit der
Betreiberentscheidung vom 2026-12-26 in F-42 (R-24). Abstand zwischen
Beiträgen gleicher Art, Ruhezeiten und Veröffentlichungsfenster gehören zu
F-51; die Grenzen je Mastodon-Konto, die der Server selbst vorgibt, zum
Senden in F-50. Die Obergrenze für Profile je Garten ist offen (F-39, „Open
questions“).

**Stoppbedingung vor der Umsetzung.** Neue schreibende Betreiberaktionen
(Anhalten, Server sperren) im Admin-Bereich; das Go des Betreibers gilt für
die ganze Welle, siehe Sprint 17.

## Risks

- **Lücke gegenüber der Spec:** Der nur lesende Plattform-Betrachter fehlt (#2179). Bis dahin sieht den Betreiber-Bereich nur, wer ihn auch ändern darf.
- Der Prüftest gegen direkte Aufrufe erkennt nur Schreibweisen, die er kennt. Ein Aufruf über eine Hilfsfunktion oder einen dynamisch gebildeten Namen fällt durch; der Test braucht eine Gegenprobe mit genau so einem Fall.
- Fällt der Zähler aus, wird nichts gesendet (abweisen statt durchlassen). Das ist die sichere Seite, hält aber bei einem Ausfall von Valkey alle Beiträge zurück.
- Vor F-50 lässt sich das Feature nur gegen den Test-Dienst prüfen.

## References

- REQ-055 v1.6 §12.5, §18, §19.3, §21, §25.2, §27, §32; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048, MT-013; Issue #2141; Roadmap-Eintrag R-25
