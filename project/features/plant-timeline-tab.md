---
id: F-27
title: Verlauf-Tab an der Pflanze
status: in_progress
roadmap_item: R-23
sprint: 10
created: 2026-11-17
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: overlap
      target: F-26
      resolution: proceed
      evidence: "F-26 acceptance-2 (backfill route, gardener-only) and F-27 acceptance-4 named the same role boundary, and F-26's hook for acceptance-1 needs GET …/timeline, which no criterion assigned to either feature."
      rationale: "Operator decision 2026-12-25: F-26 owns the backfill route and its role boundary (incl. the test 'viewer backfill 403'); F-27 owns GET …/timeline and only shows the button; order F-25 → F-27 → F-26. Paragraph in '## Consistency notes'."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1500
      resolution: proceed
      evidence: "§25.2 names the route '…?tab=timeline' (:1499-1500); useTabUrl reads and writes the URL fragment (useTabUrl.ts:5-12, :23, :33), the tab would be '#timeline'."
    - kind: drift
      target: spec/e2e-testcases/TC-REQ-055.md:269
      resolution: proceed
      evidence: "TC-055-006 expects for existing data that watering and diary entries carry the symbol 'Mensch' (:258, :269); PS-EVT-006 (:392) and F-26 acceptance-1 give backfilled events the origin 'nachgetragen'."
    - kind: drift
      target: project/roadmap.md:400
      resolution: proceed
      evidence: "R-23 is titled 'Pflanzen-Timeline' (:388, :392) and says 'Jede Pflanze bekommt eine Timeline' (:400, :404); its F-27 line (:410) already reads 'Verlauf-Tab'. Not a visible UI text."
---

## Description

Wer wissen will, was mit einer Pflanze in den letzten Wochen passiert ist,
muss heute Tagebuch, Phasen und Fotos einzeln durchsehen.

Nach dieser Änderung hat jede Pflanze einen Tab „Verlauf“. Er zeigt alles,
was passiert ist, das Neueste zuerst: was es war, wann (relativ, mit genauem
Zeitpunkt beim Überfahren), woher es kommt (du selbst, Kamerplanter, ein
Sensor, ein Import …), wer es sehen kann und dass es nirgends gezeigt wird.
Ein Link führt zur Quelle, etwa zum Tagebucheintrag. Mehrere gleichartige
Ereignisse eines Tages erscheinen auf einer Karte. Filter grenzen nach Art,
Herkunft und Zeitraum ein. Der Verlauf selbst ist nur lesend — mit einer
Ausnahme: „Meilenstein festhalten“ legt einen Tagebucheintrag an, aus dem das
Ereignis entsteht. Der Tab ist für jede Pflanze da, auch im einfachen Modus.

## Acceptance criteria

- [x] **acceptance-1** Der Tab „Verlauf“ zeigt die Ereignisse einer Pflanze, das Neueste zuerst, je Zeile mit Symbol, Kurztext, relativem Datum (genauer Zeitpunkt als Tooltip), Herkunftskennzeichen, Sichtbarkeitssymbol, Status „nicht gezeigt“ und Link zur Quelle; die Liste lädt seitenweise nach und lässt sich nach Art, Herkunft und Zeitraum filtern.
- [x] **acceptance-2** „Meilenstein festhalten“ ist die einzige schreibende Aktion und legt einen Tagebucheintrag vom Typ Meilenstein an; einen zweiten Erfassungsweg gibt es nicht.
- [x] **acceptance-3** Ereignisse derselben Art innerhalb von 24 Stunden erscheinen auf einer gemeinsamen Karte; die Einzelereignisse bleiben erhalten.
- [x] **acceptance-4** Der Tab ist für jede Pflanze immer sichtbar — im einfachen und im vollen Modus, ohne Identität und ohne Verbindung zu einem Dienst — und hängt nicht am Modul für Veröffentlichungen; alle Mitglieder lesen.
- [x] **acceptance-5** Sichtbare Texte verwenden die Begriffsliste (DE „Verlauf“, nie „Timeline“) in DE und EN, und die Nutzerdoku beschreibt den Verlauf.

## Test hooks

- **acceptance-1** — `src/backend/tests/api/test_plant_timeline_router.py`, `src/backend/tests/integration/test_plant_timeline.py` (`TestScope`, `TestOrderAndPages`, `TestRecordedEvents`, `TestFilters`, `TestWhatIsSent`), `src/frontend/src/test/pages/PlantTimelineTab.test.tsx` ("a row", "pages and filters", "gaps are not silence"), `src/frontend/src/test/utils/relativeTime.test.ts`; E2E TC-055-006 in `tests/e2e/test_req055_plant_timeline.py`, written with this feature and not run yet, without the time-based phase change (no route makes one)
- **acceptance-2** — `PlantTimelineTab.test.tsx` ("the one writing action"), `test_plant_timeline_router.py::test_the_timeline_is_read_only`
- **acceptance-3** — `PlantTimelineTab.test.tsx` ("one card for a day")
- **acceptance-4** — `src/frontend/src/test/pages/PlantInstanceDetailPageTimelineTab.test.tsx` (light and full mode, last tab), `test_plant_timeline_router.py::test_every_member_reads`; F-27 ships no backfill button; button, count preview and the 403 test live in F-26
- **acceptance-5** — `PlantTimelineTab.test.tsx` ("words"), `src/frontend/src/test/i18n/keyCatalog.test.ts`; user guide `docs/{de,en}/user-guide/plant-timeline.md`, `mkdocs build --strict`

## Consistency notes

**Module gating (drift, proceed).** Established: PS-UX-001 (`REQ-055:1507`),
§25.2 (`:1500`) and Anhang K no. 18 put the tab in the core module `plants`,
always visible; `social` only gates the Mastodon part. Acceptance-4 follows
the spec.

**Vocabulary and keys (drift, proceed).** Established: §25.1 (`:1472`)
requires the visible label "Verlauf" and forbids "Timeline"; PS-UX-013
(`:1542`) fixes the i18n namespaces, PS-UX-012 the test ids
`timeline-item-{key}`, `timeline-filter-{type}` (acceptance-5).

**Row content (drift, proceed).** Established: PS-UX-010 (`:1539`) and
TC-055-006 (`TC-REQ-055.md:268-271`) require relative date with tooltip, a
who-sees-it icon and the status "nicht gezeigt"; added to acceptance-1.
Further publishing statuses follow with wave 3.

**Visibility change moved (decision).** Established: PS-EVT-005 (`:388`)
allows changing an event's visibility while PS-EVT-003 calls the milestone
the only write action. Operator decision 2026-11-17: the visibility change
moves to R-24, where a profile makes it effective; acceptance-2 holds as
written.

**Permissions (prior-art, proceed).** Established: there is no
`ResourceType.SOCIAL`/`PLANT_EVENT` (`permissions.py:32-61`); §21 (`:1124`)
lets every member read and growers backfill. Operator decision 2026-11-17: the
timeline routes use `ResourceType.PLANT`; `SOCIAL` arrives with wave 2.

**Tab index trap (prior-art, proceed).** Established: the plant detail tabs
are index-based (`PlantInstanceDetailPage.tsx:180-183`); inserting a tab
earlier silently repoints `setTab(8)` calls. The new tab is appended at the
end; the phase and diary tabs stay (§25.2).

### Re-run 2026-12-25

Run of `feature-consistency-reviewer@a4e1dca56` against `develop` (`a4e1dca56`), read-only, no test run. Agent verdict: formally blocked by the unrecorded overlap with F-26; resolved below.

**Fate of the findings of 2026-11-17.** (1) REQ-055 `:1507`: still holds. (2) REQ-055 `:1472`: still holds; `pages.plantTimeline` does not exist in the i18n files yet. (3) REQ-055 `:1539`: still holds. (4) REQ-055 `:388`: still holds; `roadmap.md:409` carries the move to R-24. (5) `permissions.py:32`: still holds. (6) `PlantInstanceDetailPage.tsx:180`: moved — the anchor is `:207` (`useTabUrl([... 'photos', 'diary'])`), `<Tabs>` `:1393-1411`, `setTab(8)` at `:1429` and `:1452`, last panel `tab === 9` at `:3073`; the list is unchanged (ten entries, `diary` last), "append at the end" still holds and the new tab gets index 10. Further fixed indices: `:257`, `:268` (`tab === 7`), `:704` (`tab === 6`). The risk below still holds (`check_auto_transitions` is not scheduled, `test_every_task_is_scheduled_or_dispatched.py:46-51`).

**Overlap F-26 / F-27 (proceed).** Established: F-26 acceptance-2 and F-27 acceptance-4 checked the same role boundary ("Nachtragen ab Gärtner", hook "viewer backfill 403"), and F-26's hook for acceptance-1 ("GET timeline enqueues without writing") needs the read route, which no criterion assigned to either feature. Operator decision 2026-12-25: F-26 owns the backfill route and its role boundary including the 403 test; F-27 owns `GET …/timeline` and only shows the button that calls F-26's route; the order is F-25 → F-27 → F-26, so F-26 acceptance-1 ("beim ersten Öffnen") is checkable against F-27's route. Merging F-26 into F-27 would be worse: F-26 has its own centre of gravity (migration, beat task, import rebuild). Until F-26 lands the button in F-27 is absent, not dead.

**Tab address (drift, proceed).** §25.2 writes `?tab=timeline`; the page uses the URL fragment (`useTabUrl`). The feature follows the existing mechanism (`#timeline`); the query parameter would be a second mechanism for this one tab. The spec wording is aligned with acceptance-5's doc work.

**TC-055-006 and origin (drift, proceed).** The case expects the symbol "Mensch" for watering and diary entries of existing data, while backfilled events carry "nachgetragen". It only turns green when the E2E seed creates the data through the API after the recorder exists; noted in the hook of acceptance-1.

**Roadmap wording (drift, proceed).** The roadmap's F-27 line reads "Verlauf-Tab" since 2026-12-25; the item title and body of R-23 still say "Timeline". Cosmetic, not a visible UI text.

**Follow-up check 2026-12-25 (after the criteria edits).** No gate blocker. acceptance-2 ("die einzige schreibende Aktion") means the only way to *record* something; the backfill button F-26 adds to this tab records nothing and is not touched by it. F-27 ships no backfill button: between F-27 and F-26 the history of plants that existed before the recorder stays empty — a known consequence of the order F-25 → F-27 → F-26.

**F-35.** Nothing changes for the tab: a row for bolting comes as an ordinary phase change with the label F-35 delivers.

**Not checked by the agent.** Anhang K no. 18; the line PS-UX-012 itself; frontend tests with tab indices; git history.

The block that stood in the frontmatter until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@4a3321288
  findings:
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1507
      resolution: proceed
      evidence: "PS-UX-001: tabs Profil/Verlauf belong to the core module plants and are always visible; social only gates the Mastodon part (§25.2:1500, Anhang K no. 18) — acceptance-4 follows."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1472
      resolution: proceed
      evidence: "§25.1: visible DE label 'Verlauf', 'Timeline' forbidden in visible texts; i18n pages.plantTimeline.*, enums.plantEventType.*, enums.eventOrigin.* (PS-UX-013:1542); testids timeline-item-{key}, timeline-filter-{type} (PS-UX-012) — acceptance-5."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1539
      resolution: proceed
      evidence: "PS-UX-010 / TC-055-006 (TC-REQ-055.md:268-271): relative date with absolute tooltip, who-sees-it icon, status 'nicht gezeigt' per row — added to acceptance-1."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:388
      resolution: proceed
      evidence: "PS-EVT-005 per-event visibility change vs. PS-EVT-003 'only write action'; operator decision: visibility change moves to R-24 (no effect without a profile)."
    - kind: prior-art
      target: src/backend/app/core/permissions.py:32
      resolution: proceed
      evidence: "No ResourceType.SOCIAL / PLANT_EVENT; §21:1124 roles viewer+ read, grower+ backfill; operator decision: timeline routes use ResourceType.PLANT, SOCIAL with wave 2."
    - kind: prior-art
      target: src/frontend/src/pages/pflanzen/PlantInstanceDetailPage.tsx:180
      resolution: proceed
      evidence: "Tabs are index-based via useTabUrl([...,'photos','diary']); inserting earlier repoints setTab(8) — append the new tab at the end; phase and diary tabs stay (§25.2:1500)."
```

## Risks

- TC-055-006 assumes a time-based phase change, but `check_auto_transitions` is intentionally not scheduled; the E2E seed has to create the case.

## References

- REQ-055 v1.5 §10, §25; roadmap item R-23; after F-25, before F-26 (order F-25 → F-27 → F-26, operator decision 2026-12-25)
- Requirement gate: operator override 2026-11-17 (REQ-055 v1.5 as basis)

## Betreiberentscheidungen 2026-11-27

- Der Verlauf zeigt die Herkunftsklasse eines Ereignisses und „du" für eigene Ereignisse. Den Namen einer anderen Person zeigt er nur, wenn die Sichtbarkeitsmatrix es erlaubt (`spec/privacy/05-access-and-visibility.md`). acceptance-4 („alle Mitglieder lesen") gilt für die Ereignisse, nicht für die Namen.
