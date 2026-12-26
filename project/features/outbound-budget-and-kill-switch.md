---
id: F-49
title: Obergrenzen für Beiträge und Anhalten durch den Betreiber
status: ready
roadmap_item: R-25
sprint: 17
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
    - kind: overlap
      target: "F-47"
      resolution: proceed
      evidence: "mastodon-connect.md acceptance-5 carried the clause 'auch dann, wenn der Betreiber das Veröffentlichen angehalten hat' with hook PS-ACC-084; F-49 acceptance-3 and its hook carry the same case"
      rationale: "PS-ACC-084 is carried by F-49 acceptance-3 alone; F-47 keeps the revoke itself. Paragraph in Consistency notes."
    - kind: overlap
      target: "F-46"
      resolution: proceed
      evidence: "social-credential-store.md acceptance-4: a server blocked by the operator is refused without a network call; F-49 acceptance-5 lets the operator block single servers; REQ-055:1576 SOCIAL_INSTANCE_ALLOWLIST/_DENYLIST"
      rationale: "F-46 enforces the deny list (from sprint 16, fed by the instance setting), F-49 adds the operator write path and the overview. Paragraph in Consistency notes."
    - kind: overlap
      target: "F-48"
      resolution: proceed
      evidence: "mastodon-connect-ui.md acceptance-6: with the function switched off the Mastodon part appears nowhere, hook reads GET /social/providers enabled:false; F-49 acceptance-6"
      rationale: "F-48 proves the UI is absent, F-49 proves routes and outbound calls are absent; GET /social/providers is owned by F-46. Paragraph in Consistency notes."
    - kind: prior-art
      target: "src/backend/app/domain/services/ai_call_budget.py"
      resolution: proceed
      evidence: "ai_call_budget.py:105 AiCallBudget, :151 charge, :202 usage, :178-182 fail-closed; :115-119 production limits come from EntitlementService.ai_budget_limits; guard test_quota_checks_reach_the_entitlement_service.py:40-51 CHECKS is a fixed list; entitlement_service.py:65-73 INSTANCE_SETTINGS"
      rationale: "Pattern is reusable; neither entitlement guard forces a post ceiling to be a dimension, so instance-only ceilings contradict nothing."
    - kind: prior-art
      target: "src/backend/app/domain/models/system_settings.py"
      resolution: proceed
      evidence: "system_settings.py:134-154 typed sections only, no generic runtime flag; api/v1/admin/settings/router.py:20,96-98 every route on require_platform_admin; system_settings_service.py has no audit write; AppRoutes.tsx:369-430 admin routes"
      rationale: "The halt switch, the server deny list and the ceilings are a new SystemSettings section plus a new audit write; gate and admin navigation exist and are reused."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SEC-012"
      resolution: proceed
      evidence: "REQ-055:1001 names require_admin_scope for operator writes; auth.py:838-853 require_admin_scope is the tenant scope gate; auth.py:665 require_platform_admin; REQ-055:1131 names the platform admin"
      rationale: "F-49 follows §21 and the code (platform admin); the REQ sentence names the wrong gate."
    - kind: drift
      target: "spec/req/REQ-055_Plant-Identity-Plant-Social.md §21/§25.2 (platform viewer)"
      resolution: revisit-after "#2179"
      evidence: "REQ-055:1001, :1131, :1506 a read-only platform viewer reads the operator area; no platform_viewer in src/backend/app"
      rationale: "acceptance-5 is worded for what exists; read access for the viewer is added when #2179 ships."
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
- [ ] **acceptance-5** Der Betreiber-Bereich zeigt Beiträge je Garten und je Zielserver, die Fehlerquote und pausierte Profile sowie die geltenden Obergrenzen und erlaubt, einzelne Server zu sperren; bis #2179 sehen und ändern ihn nur Plattform-Admins (§25.2, PS-SOC-065, §21).
- [ ] **acceptance-6** Ist die Funktion abgeschaltet, gibt es außer der Abfrage, ob sie eingeschaltet ist, und der Rückkehradresse des Verknüpfens keine Routen für verknüpfte Konten und Beiträge, und es geht kein Aufruf an einen fremden Dienst hinaus; Profil, Verlauf und öffentliche Seite arbeiten unverändert (§27, PS-MAS-001).

## Test hooks

- **acceptance-1** — service tests against the fake provider after PS-ACC-023 (fourth automatic post of a day queued with `scheduled_for` on the next day; manual post 429 `social.limit_reached` with `retry_after`); tests for the ceilings per tenant, per connection and per target domain (the latter defers instead of dropping, abuse case AB-27); count before and after: no post lost — pending
- **acceptance-2** — model/router test after PS-ACC-026, second half (`max_posts_per_day = 50` at ceiling 10 → 422 `policy.exceeds_operator_ceiling`) — pending
- **acceptance-3** — integration tests after PS-ACC-057 (queued post stays `queued(publishing_paused)`, goes out after release, both switches audited as `operator.kill_switch`) and PS-ACC-084 (delete and revoke reach the fake while `SOCIAL_PUBLISHING_PAUSED`, connect answers 503 — this hook carries the case alone, F-47 does not repeat it); erasure task runs while paused — pending
- **acceptance-4** — new guard: an AST/grep check that the provider port is called from the one publishing path only, and the vocabulary gate after PS-NFR-030 (`mastodon`, `toot`, `status_id`, `media_ids`, `activitypub` only under `data_access/external/social/**`, the connection model and tests); counter-probe inside the test — pending
- **acceptance-5** — router tests on the operator routes (platform admin 200, tenant lead 403; server deny-list write and ceilings need the platform admin and take effect without a restart; the page shows the ceilings in force); vitest for the operator page (`admin-social-pause`, `admin-social-denylist`), visible title without the word "Admin" — pending
- **acceptance-6** — startup test after PS-ACC-055 with `SOCIAL_ENABLED=false`; precondition: `GET /social/providers` (owned by F-46) reports `enabled: false`; the test reads the registered routes and tasks from the running application, not from a list: other `/social/*` routes 404, callback 302 `result=forbidden`, identity and timeline routes registered, no outbound call; "no provider task in the beat schedule" has no instance before F-50 creates the send task, so the test carries its own counter-probe — pending

## Consistency notes

**Konsistenzlauf 2026-12-26** (`feature-consistency-reviewer`, nur lesend, kein Test und kein Build). **Verdikt: nichts blockiert `ready`.** Im Code gibt es nichts zu Plant Social (`social|mastodon` in `src/backend/app`: kein Treffer), also keine Duplikation. Drei Überschneidungen mit Geschwistern, alle `proceed`:

**Überschneidung mit F-47 (proceed).** Dass Trennen auch bei angehaltenem Veröffentlichen den Mastodon-Server erreicht (PS-ACC-084), prüft allein `acceptance-3` hier. F-47 liefert das Trennen und Widerrufen selbst und führt den Fall weder im Kriterium noch im Test. Der Test hier ruft das Trennen aus F-47 auf.

**Überschneidung mit F-46 (proceed).** F-46 weist einen gesperrten Server ohne Netzwerkaufruf ab und liest die Sperrliste ab Sprint 16 aus der Einstellung der Installation. F-49 ergänzt den Weg, auf dem der Betreiber die Liste im laufenden Betrieb ändert, und die Übersicht. Die Prüfung selbst wird nicht neu gebaut; `GET /social/providers` gehört F-46.

**Überschneidung mit F-48 (proceed).** F-48 belegt, dass die Oberfläche den Mastodon-Teil bei abgeschalteter Funktion nicht zeigt. `acceptance-6` hier belegt die Serverseite: keine Routen, kein Aufruf nach außen. Der Routen-Test liest die registrierten Routen und Aufgaben aus der laufenden Anwendung, nicht aus einer Liste.

**Festlegung der Planung, widerruflich: zur Laufzeit änderbar.** Anhalte-Schalter, Server-Sperrliste und Obergrenzen liegen in einem neuen Abschnitt der `SystemSettings` (`system_settings.py:134-154` kennt nur typisierte Abschnitte, keinen freien Schalter) und sind ohne Neustart änderbar; die Umgebungsvariablen geben den Startwert. Die Routen hängen an `require_platform_admin` (`api/v1/admin/settings/router.py:20`). Das Protokollieren ist neu: `system_settings_service.py` schreibt heute keinen Audit-Eintrag.

**Zwei Sperrlisten.** „Server-Sperrliste“ meint hier gesperrte Zielserver (`SOCIAL_INSTANCE_DENYLIST`). Die Wort-Sperrliste für Beitragstexte (`SOCIAL_BLOCKLIST_FILE`) gehört zur Prüffolge in F-40 und F-50.

**Festlegung der Planung, widerruflich: Begriffs-Gate bleibt hier.** REQ-055:2180 ordnet das Begriffs-Gate dem Schnittstellen-Paket zu (Umfang von F-46). Es bleibt in `acceptance-4`, damit Aufruf-Gate und Begriffs-Gate zusammen vor dem ersten echten Senden stehen. Folge: In Sprint 16 kann Mastodon-Vokabular außerhalb des Anschlusses entstehen, ohne dass ein Test es meldet; das Gate räumt dann beim Einschalten auf (siehe „Risks“).

**Zähler.** Das Vorbild zählt je UTC-Tag. PS-SOC-020 braucht zusätzlich einen Stundenzähler je Zielserver über alle Gärten. Ob „am Tag“ einer Pflanze UTC oder `policy.timezone` meint, legt REQ-055:559 nicht ausdrücklich fest; bei der Umsetzung festzulegen.

**Prüftests, die greifen.** `test_quota_checks_reach_the_entitlement_service.py` pinnt nur die in `CHECKS`/`DOORS` benannten Funktionen, `test_quota_settings_are_read_by_the_entitlement_service.py:33` nur Namen aus `INSTANCE_SETTINGS`; eine Einstellung, die dort nicht steht, darf direkt gelesen werden. REQ-055:1584 stützt „Betreiber-Konfiguration, nicht Lizenzprüfung“, nennt aber auch „je Tarif“ für einen Managed Service.

**Spec-Nachzug offen.** REQ-055 PS-SEC-012 nennt `require_admin_scope` statt des Plattform-Admins.

**Vom Lauf nicht geprüft.** Sprint-Datei 17 und der Text von R-25; REQ-056 §7.2 nur über Treffer; die Guards nur dem Namen und den Testfunktionen nach; MT-013 nicht gelesen.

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
Beiträge von Hand ab; automatische werden verschoben. Im Betrieb kommen die
Grenzen des KI-Budgets aus dem Tarif (`ai_call_budget.py:115-119`); hier
bewusst nicht.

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
Senden in F-50. Die Obergrenze für Profile je Garten liegt in F-39
(Betreiberentscheidung 2026-12-26). Die Bedienung für Fenster, Ruhezeit,
Grenzen und Mindestabstand je Pflanze liegt in F-51 `acceptance-2`; hier
wird ein zu hoher Wert nur abgewiesen.

**Stoppbedingung vor der Umsetzung.** Neue schreibende Betreiberaktionen
(Anhalten, Server sperren) im Admin-Bereich; das Go des Betreibers gilt für
die ganze Welle, siehe Sprint 17.

## Risks

- **Lücke gegenüber der Spec:** Der nur lesende Plattform-Betrachter fehlt (#2179). Bis dahin sieht den Betreiber-Bereich nur, wer ihn auch ändern darf.
- Der Prüftest gegen direkte Aufrufe erkennt nur Schreibweisen, die er kennt. Ein Aufruf über eine Hilfsfunktion oder einen dynamisch gebildeten Namen fällt durch; der Test braucht eine Gegenprobe mit genau so einem Fall.
- Fällt der Zähler aus, wird nichts gesendet (abweisen statt durchlassen). Das ist die sichere Seite, hält aber bei einem Ausfall von Valkey alle Beiträge zurück.
- Vor F-50 lässt sich das Feature nur gegen den Test-Dienst prüfen.
- Das Begriffs-Gate greift erst ab Sprint 17. Mastodon-Vokabular, das in Sprint 16 außerhalb des Anschlusses entsteht, fällt erst hier auf.

## References

- REQ-055 v1.6 §12.5, §18, §19.3, §21, §25.2, §27, §32; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048, MT-013; Issue #2141; Roadmap-Eintrag R-25
