# Requirements — Garten-Archiv in eine andere Installation umziehen (#3393)

<!--
Aufbau nach spec/project/requirements-elicitation/ und nach dem Muster von
project/requirements/dashboard-templates.md.

Kein Interview: Der Betreiber hat am 2026-12-28 die Richtung entschieden und am
2026-12-30 einen Entwurf mit Vorschlägen bestellt, den er einmal bestätigt
(Kommentare an Issue #3393). `confirmed` ist nur, was dort steht; alles Übrige
ist ein Vorschlag und `assumed`. Eine Rückspiegelung (teach-back) steht aus.

`c_d` ist ein Unsicherheits-Proxy, aus der Beleglage geschätzt, nicht aus einem
Selbstkonsistenz-Lauf.

Code-Stand der Anker: develop `cde386476`, gelesen am 2026-12-31. Kein Test und
keine Installation gelaufen; „gemessen“ verweist auf die Messung in #3393 vom
2026-12-28. Pfade ohne Präfix liegen unter src/backend/app/.
-->

## Bounded context

- **Was:** Ein Garten-Archiv nennt jeden Katalogeintrag, auf den es verweist,
  beim Namen (natürlicher Schlüssel). Der Import sucht den Eintrag im Ziel über
  diesen Namen und lehnt ab, was er nicht eindeutig findet. Voraussetzung ist
  eine Eindeutigkeitsregel für neun Kataloge.
- **Für wen:** Plattform-Admins, die einen Garten umziehen oder wiederherstellen.
- **Nicht enthalten:** feste Schlüssel für Seed-Einträge (2026-12-28 verworfen);
  ein Dialog, in dem der Admin Einträge von Hand zuordnet; der Vergleich der
  Inhalte gleichnamiger Einträge; das Zusammenführen in einen bestehenden Garten.
- _source_: Issue #3393 (Text, Messung und Entscheidungen), REQ-056 §8.1–8.4.

### Code-Befund (gelesen 2026-12-31)

- **Die Prüfung fragt nur, ob ein Schlüssel existiert, nicht was er bezeichnet**
  (`domain/services/tenant_export_service.py:1430`,
  `data_access/arango/tenant_export_store.py:154`). Der Verweis bleibt danach
  unverändert, in Feldern (`domain/engines/tenant_import_engine.py:468-469`,
  `:476-484`) wie in Kanten (`:493-502`). Gemessen: Der Import endet
  `completed`, und aus Tomate wird Hopfen.
- **Zwei frische Server überlappen sich.** Gemessen: 26 von 41
  Schädlings-Schlüsseln nannten eine andere Zeile, in einem anderen Paar 26 von
  28 Substraten. Ein vollständig stiller Fehlimport zwischen zwei echten Servern
  wurde nicht beobachtet.
- **Ein Phasen-Schlüssel ist nicht typisiert:** `current_phase_key` und
  `phase_histories.phase_key` zeigen auf eine von drei Collections
  (`domain/engines/tenant_export_engine.py:557`, `:616`).
- **Das Substrat am Standort lehnt nie ab** (`:589`): fehlt es, wird das Feld
  geleert; gehört der Schlüssel einem anderen Substrat, wird das übernommen.
- **`verified` beweist nicht dieselbe Installation.** Geprüft wird eine Signatur
  mit `TENANT_EXPORT_SIGNING_SECRET` oder dem JWT-Secret
  (`tenant_export_service.py:2697`). Zwei Installationen mit gleichem Secret oder
  eine neu aufgesetzte Datenbank bestehen sie auch. Unsignierte Archive werden
  als „nicht verifiziert“ angenommen. `source_instance_id` ist je Archiv zufällig
  (`:793`).
- **Alte Leser lehnen ein neues Format ab** (`tenant_export_engine.py:75`, `:1326`).
- **Eindeutig in der Datenbank** (`data_access/arango/collections.py`): Arten
  `:2436`, Pflanzenfamilien `:2444`, Dünger `:2497`, Schädlinge `:2511`,
  Krankheiten `:2514`, Behandlungen `:2517`, Arbeitsablauf-Vorlagen `:2567`,
  Aktivitäten `:2709`, Phasen `:2745`, Nützlinge `:2805`, Erntezeichen `:2331`
  (nur, solange keine Duplikate da sind, `:2360`).
- **Nicht eindeutig:** die neun Kataloge aus der Entscheidung. Bei
  Phasen-Einträgen ist nur die Position je Folge eindeutig (`:2748`).
- **Zwei gleichnamige eigene Vorlagen eines Gartens sind erlaubt und kommen vor**
  („Gießen“ an Tag 3 und Tag 10, `migrations/seed_data.py:562`). Eine Regel über
  alle Zeilen würde sie verbieten.
- **Seed-Daten:** keine doppelten Nährstoffpläne (50), Substrate (28),
  Aufgabenvorlagen (25), Workflow-Phasen (4), Phasenfolgen (22) und keine Phase
  doppelt in einer Folge. Einige Sorten stehen in mehreren Seed-Dateien; der
  Lader gleicht sie über den Namen ab (`migrations/cultivar_seed.py`).
- **Pflegepläne entstehen erst bei Bedarf** und sind dann global
  (`domain/services/activity_plan_service.py:210-230`). Im Ziel fehlen sie, bis
  jemand den Plan der Art öffnet.

## Understanding KPI

- Schwellen `τ_low = 0.4`, `τ_high = 0.8`. `U_gate` = **0.5** (`edge_cases`).
- Abbruch: kein Sättigungs-Abbruch, der Betreiber hat statt des Interviews einen
  Entwurf bestellt. Seine Bestätigung ist die fehlende Rückspiegelung; vorher
  keine Zerlegung in Features.

### Gap matrix

| Dimension | Applicable | `c_d` | Uncertainty source | Evidence event |
|---|---|---|---|---|
| `functional` | yes | 0.75 | specification | Richtung entschieden (2026-12-28); Umbenennung und Ablehnungstext sind Vorschläge |
| `non_functional` | yes | 0.7 | specification | nicht gefragt; „nichts schreiben vor der Prüfung“ gilt heute |
| `constraints` | yes | 0.8 | specification | natürliche Schlüssel, keine festen Seed-Schlüssel, Regel zuerst: entschieden |
| `domain_objects` | yes | 0.65 | specification | Schlüssel je Katalog aus Indizes und Seed-Abgleich abgeleitet, nicht bestätigt |
| `actors` | yes | 0.8 | interpretation | Plattform-Admin, unverändert aus REQ-056 §8.4 |
| `acceptance_criteria` | yes | 0.6 | specification | Zieltest liegt vor (`tests/integration/test_tenant_import_foreign_installation.py:264`, `:276`, strikte xfails) |
| `edge_cases` | yes | 0.5 | specification | alte Archive, Duplikate und fehlende Einträge offen (E1–E3) |
| `scope_boundaries` | yes | 0.7 | specification | Handzuordnung und Inhaltsvergleich vom Entwurf ausgeschlossen |

## Requirements

### Natürliche Schlüssel und Eindeutigkeit

- **R1** — Das Archiv SHALL für jeden globalen Katalogeintrag, auf den ein Feld oder eine Kante verweist, Katalog, alten Schlüssel, natürlichen Schlüssel nach der Tabelle und `created_at` mitführen, von der Signatur gedeckt.
  - _dimension_: `functional` · _status_: `confirmed` (natürlicher Schlüssel), `assumed` (übrige Angaben) · _source_: Entscheidung 2026-12-28

| Katalog | Natürlicher Schlüssel | Eindeutigkeit |
|---|---|---|
| Arten | wissenschaftlicher Name (normalisiert) | vorhanden |
| Schädlinge, Krankheiten | wissenschaftlicher Name | vorhanden |
| Pflanzenfamilien, Behandlungen, Phasen | Name | vorhanden |
| Nützlinge | `slug` | vorhanden |
| Dünger | Produkt + Marke | vorhanden |
| Aktivitäten, Arbeitsablauf-Vorlagen | Name | vorhanden |
| Erntezeichen | Art + Typ + Einheit | vorhanden |
| **Sorten** | Art + Name | **neu** |
| **Substrate** | Typ + Marke + deutscher Name | **neu** |
| **Phasenfolgen** | Name | **neu** |
| **Einträge einer Phasenfolge** | Folge + Phase | **neu:** jede Phase höchstens einmal je Folge |
| **Lebenszyklen** | Art | **neu:** einer je Art |
| **Wachstumsphasen** | Art + Phasenname | **neu** |
| **Nährstoffpläne** | Name | **neu** |
| **Workflow-Phasen** | Vorlage + Name | **neu** |
| **Aufgabenvorlagen** | Vorlage + Workflow-Phase (falls gesetzt) + Name | **neu** |
| Beetvorlagen, Standorttypen, Fischarten, Überwinterungs-Vorlagen | fester Seed-Schlüssel | gilt heute (gemessen in #3393) |

- **R2** — Die neuen Regeln SHALL nur für globale Einträge gelten. Eigene Einträge eines Gartens reisen vollständig im Archiv mit und brauchen keinen natürlichen Schlüssel.
  - _dimension_: `domain_objects` · _status_: `assumed` · _source_: Code-Befund „Gießen“
- **R3** — WHEN ein Admin einen globalen Eintrag anlegt oder umbenennt und der natürliche Schlüssel vergeben ist, SHALL das System mit einer Meldung ablehnen, die den vorhandenen Eintrag nennt. Groß- und Kleinschreibung sowie Leerzeichen am Rand zählen nicht.
  - _dimension_: `functional` · _status_: `assumed` · _source_: abgeleitet aus der Entscheidung „Regel zuerst“
- **R4** — WHEN beim Einführen der Regel Duplikate bestehen, SHALL eine Migration inhaltlich gleiche zusammenführen und alle Verweise umhängen; abweichende behandelt E2. Die Installation startet in jedem Fall.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Muster `ensure_unique_index_when_clean`, Migrationen v0026 und v0076

### Import

- **R5** — Der Import SHALL jeden Verweis über den natürlichen Schlüssel gegen globale Einträge auflösen und auf den Schlüssel des Ziels umschreiben, in Feldern und Kanten. Ein gleicher alter Schlüssel allein zählt nie als Treffer.
  - _dimension_: `functional` · _status_: `confirmed` · _source_: Entscheidung 2026-12-28
- **R6** — IF ein Verweis keinen oder mehrere Treffer hat, THEN SHALL die Vorprüfung ablehnen, bevor ein Garten entsteht. Der Lauf prüft vor dem Schreiben noch einmal.
  - _dimension_: `edge_cases` · _status_: `confirmed` (Ablehnung), `assumed` (Zeitpunkt, wie heute) · _source_: Entscheidung 2026-12-28; REQ-056 §8.4
- **R7** — **Umbenannt, gleiche Installation:** WHEN der Name nicht gefunden wird, aber der alte Schlüssel im selben Katalog existiert und `created_at` übereinstimmt, SHALL der Import diese Zeile nehmen; es ist nachweislich derselbe Eintrag. Fehlt `created_at`, gilt R6.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: `created_at` wird beim Anlegen gesetzt und nie geändert (`base_repository.py:750`, `:827`)
- **R8** — **Umbenannt, andere Installation, vom Admin angelegt oder anderer Seed-Stand:** SHALL wie ein fehlender Eintrag behandelt werden (R6, E3). Es wird nie ein ähnlicher Name angenommen.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: abgeleitet aus R6
- **R9** — Herkunftsangaben, etwa das Substrat am Standort, SHALL genauso über den Namen aufgelöst werden. Ohne eindeutigen Treffer leert der Import sie und zählt sie im Bericht, statt abzulehnen.
  - _dimension_: `functional` · _status_: `assumed` · _source_: heutiges Verhalten bei fehlendem Eintrag (#2528)
- **R10** — Der Export SHALL scheitern und den Eintrag nennen, wenn sein natürlicher Schlüssel in der Quelle nicht eindeutig ist. So entsteht kein Archiv, das niemand einspielen kann.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Prüfung nach dem Export (`tenant_export_service.py:728`)
- **R11** — Das Archiv SHALL eine neue Formatkennung tragen. Ältere Installationen lehnen es mit der vorhandenen Formatmeldung ab. Für Archive im alten Format gilt E1.
  - _dimension_: `constraints` · _status_: `assumed` · _source_: Code-Befund Format

### Was der Nutzer bei einer Ablehnung sieht

- **R12** — Die Ablehnung SHALL ohne interne Schlüssel sagen: dass nichts übernommen wurde; je Katalog die Einträge beim Namen mit Grund („fehlt hier“ oder „gibt es hier mehrfach“) und Zahl der betroffenen Datensätze; den nächsten Schritt. Beispiel: „Sorten: ‚Harzfeuer‘ (Tomate) fehlt hier, 3 Pflanzen betroffen. Lege die Sorte an oder aktualisiere die Installation, dann lade das Archiv erneut hoch.“
  - _dimension_: `acceptance_criteria` · _status_: `assumed` · _source_: heute erscheint `<Collection>/<Schlüssel>` (`TenantImportStatusCard.tsx:192`)
- **R13** — WHEN ein erzeugter Pflegeplan fehlt, SHALL der Hinweis lauten, den Plan der Art im Ziel einmal zu öffnen.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Code-Befund Pflegepläne

### Abnahme

- **R14** — Beide strikten xfails SHALL bestehen: Umzug zwischen zwei getrennt befüllten Installationen ohne vertauschte Einträge, und kein `completed` bei fremder Bedeutung eines Schlüssels. Dazu je ein Test für jeden Katalog der Tabelle, für R7, für „mehrfach“ und für ein altes Archiv (E1).
  - _dimension_: `acceptance_criteria` · _status_: `assumed` · _source_: #3393
- **R15** — REQ-056 und das Runbook `docs/{de,en}/deployment/tenant-export-import.md` SHALL angepasst werden; die Warnung dort entfällt erst mit R14.
  - _dimension_: `scope_boundaries` · _status_: `assumed` · _source_: `tenant-export-import.md:5`

## Surviving assumptions / open risks

- **Gleicher Name heißt nicht gleicher Inhalt.** Hat das Ziel einen Nährstoffplan
  oder Dünger gleichen Namens mit anderen Werten, gelten nach dem Umzug die Werte
  des Ziels. Das Runbook muss das sagen.
- **Reihenfolge:** erst Eindeutigkeit (R2–R4), dann Export, dann Import.
- **Nicht geprüft:** Duplikate in der Produktion; ob jeder Seed-Eintrag
  `created_at` trägt (fehlt es, greift nur R7 nicht); ob Admins heute schon
  doppelte Lebenszyklen angelegt haben; Verweise auf Arten, die ein anderer
  Garten freigegeben hat.

## Offene Entscheidungen

- **E1 — Was geschieht mit Archiven, die schon heruntergeladen wurden?** Sie
  enthalten nur Nummern, keine Namen.
  - **Empfehlung:** ablehnen, sobald sie auf einen Katalogeintrag verweisen, mit
    dem Hinweis, den Garten in der Quelle neu zu exportieren.
  - **Folge:** Falsche Zuordnungen sind ausgeschlossen. Ein altes Archiv lässt
    sich aber auch in der eigenen Installation nicht mehr einspielen; existiert
    der Garten nicht mehr, hilft nur die Datenbank-Sicherung.
  - **Alternative:** alte Archive mit gültiger Signatur weiter annehmen. Bei zwei
    Installationen mit demselben Geheimnis oder einer neu aufgesetzten Datenbank
    bliebe die stille Verwechslung möglich.
- **E2 — Was geschieht mit gleichnamigen Katalogeinträgen, die sich inhaltlich
  unterscheiden?** (Ob es sie bei dir gibt, ist nicht geprüft.)
  - **Empfehlung:** nichts automatisch zusammenlegen. Das System listet sie dem
    Admin, der einen umbenennt oder löscht.
  - **Folge:** Es gehen keine Werte verloren. Bis dahin lassen sich Gärten, die
    einen solchen Eintrag nutzen, nicht exportieren oder importieren.
  - **Alternative:** den ältesten behalten und die übrigen automatisch
    zusammenlegen. Das ist sofort sauber, aber abweichende Werte sind weg.
- **E3 — Was geschieht, wenn ein Eintrag im Ziel fehlt, etwa eine selbst
  angelegte Sorte?**
  - **Empfehlung:** ablehnen und die fehlenden Einträge beim Namen nennen; der
    Admin legt sie an und startet neu.
  - **Folge:** Der gemeinsame Katalog des Ziels ändert sich nie durch ein fremdes
    Archiv. Bei vielen eigenen Einträgen ist das Handarbeit.
  - **Alternative:** fehlende Einträge als eigene Einträge des neuen Gartens
    mitbringen. Das ist bequemer, aber deutlich mehr Arbeit, und nicht jeder
    Katalog kennt Einträge, die nur einem Garten gehören (etwa Schädlinge).
