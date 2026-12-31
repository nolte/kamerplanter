# Requirements — Garten-Archiv in eine andere Installation umziehen (#3393)

<!--
Aufbau nach spec/project/requirements-elicitation/ und nach dem Muster von
project/requirements/dashboard-templates.md.

Kein Interview: Der Betreiber hat am 2026-12-28 die Richtung entschieden und am
2026-12-30 einen Entwurf mit Vorschlägen bestellt. Die drei offenen Fragen des
Entwurfs hat er am 2026-12-31 entschieden (Kommentare an Issue #3393) und am
selben Tag die Rückspiegelung des Gesamtbilds (teach-back) bestätigt.
`confirmed` ist nur, was dort steht; alles Übrige ist ein Vorschlag und
`assumed`.

`c_d` ist ein Unsicherheits-Proxy, aus der Beleglage geschätzt, nicht aus einem
Selbstkonsistenz-Lauf.

Code-Stand der Anker: develop `8a790b8a4`, gelesen am 2026-12-31. Kein Test und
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
  unverändert, in Feldern (`domain/engines/tenant_import_engine.py:479`,
  `:487`) wie in Kanten (`:504`). Gemessen: Der Import endet
  `completed`, und aus Tomate wird Hopfen.
- **Zwei frische Server überlappen sich.** Gemessen: 26 von 41
  Schädlings-Schlüsseln nannten eine andere Zeile, in einem anderen Paar 26 von
  28 Substraten. Ein vollständig stiller Fehlimport zwischen zwei echten Servern
  wurde nicht beobachtet.
- **Ein Phasen-Schlüssel ist nicht typisiert:** `current_phase_key` und
  `phase_histories.phase_key` zeigen auf eine von drei Collections
  (`domain/engines/tenant_export_engine.py:566`, `:625`).
- **Das Substrat am Standort lehnt nie ab** (`:598`): fehlt es, wird das Feld
  geleert; gehört der Schlüssel einem anderen Substrat, wird das übernommen.
- **`verified` beweist nicht dieselbe Installation.** Geprüft wird eine Signatur
  mit `TENANT_EXPORT_SIGNING_SECRET` oder dem JWT-Secret
  (`tenant_export_service.py:2697`). Zwei Installationen mit gleichem Secret oder
  eine neu aufgesetzte Datenbank bestehen sie auch. Unsignierte Archive werden
  als „nicht verifiziert“ angenommen. `source_instance_id` ist je Archiv zufällig
  (`:793`).
- **Alte Leser lehnen ein neues Format ab** (`tenant_export_engine.py:75`, `:1335`).
- **Eindeutig in der Datenbank** (`data_access/arango/collections.py`): Arten
  `:2460`, Pflanzenfamilien `:2468`, Dünger `:2521`, Schädlinge `:2535`,
  Krankheiten `:2538`, Behandlungen `:2541`, Arbeitsablauf-Vorlagen `:2591`,
  Aktivitäten `:2733`, Phasen `:2769`, Nützlinge `:2829`, Erntezeichen `:2355`
  (nur, solange keine Duplikate da sind, `:2384`).
- **Nicht eindeutig:** die neun Kataloge aus der Entscheidung. Bei
  Phasen-Einträgen ist nur die Position je Folge eindeutig (`:2772`).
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
- **Der Export liest sein Archiv zurück wie ein Import**
  (`tenant_export_service.py:728`). Ohne Ausnahme würde ein doppelter Name
  deshalb auch den Export scheitern lassen.
- **Lebenszyklus und Wachstumsphasen einer eigenen Art reisen nicht mit**
  (`domain/engines/tenant_erasure_engine.py:322-323`: Katalog). Anlegen kann sie
  nur ein Plattform-Admin; eigene Arten hängen sonst an einer gemeinsamen
  Phasenfolge (`domain/services/species_service.py`, `bind_default`).

## Understanding KPI

- Schwellen `τ_low = 0.4`, `τ_high = 0.8`. `U_gate` = **0.6** (`acceptance_criteria`),
  vor den Antworten vom 2026-12-31 0.5 (`edge_cases`).
- Abbruch: kein Sättigungs-Abbruch, sondern **Übersteuerung durch den Betreiber,
  2026-12-31**. Er hat die Zusammenfassung des Plans im Chat mit „passt“ bestätigt;
  festgehalten als „read-back confirmed“ im Kommentar an Issue #3393. Dort sind
  auch die abgeleiteten Punkte und die verbliebenen Lücken im Anforderungswert
  angenommen. `U_gate` bleibt unverändert unter `τ_high`.
- Zusammengefasst und bestätigt wurde: Das Archiv nennt Katalogeinträge beim
  Namen. Ein fehlender oder mehrdeutiger Eintrag lehnt den ganzen Import ab, mit
  einer Meldung, die ihn und den nächsten Schritt nennt. Eigene Arten eines
  Gartens und ihre Lebenszyklen reisen mit; eine eigene Art, deren Name im Ziel
  vergeben ist, wird abgelehnt. Plattform-Admins können doppelte Katalogeinträge
  umbenennen.
- Die Bestätigung gilt dem Plan im Ganzen. Einzelheiten, die darin nicht genannt
  waren, etwa Schwellen und Feldformate, bleiben in der Liste `assumed`.
- Zerlegung in F-55, F-56, F-57 und F-62; F-61 wird in einem eigenen Zweig bearbeitet; die vier sind `ready`.

### Gap matrix

| Dimension | Applicable | `c_d` | Uncertainty source | Evidence event |
|---|---|---|---|---|
| `functional` | yes | 0.75 | specification | Richtung (2026-12-28) und Ablehnungsfälle (2026-12-31) entschieden; Umbenennung und Ablehnungstext sind Vorschläge |
| `non_functional` | yes | 0.7 | specification | nicht gefragt; „nichts schreiben vor der Prüfung“ gilt heute |
| `constraints` | yes | 0.8 | specification | natürliche Schlüssel, keine festen Seed-Schlüssel, Regel zuerst: entschieden |
| `domain_objects` | yes | 0.65 | specification | Schlüssel je Katalog aus Indizes und Seed-Abgleich abgeleitet, nicht bestätigt |
| `actors` | yes | 0.8 | interpretation | Plattform-Admin, unverändert aus REQ-056 §8.4 |
| `acceptance_criteria` | yes | 0.6 | specification | Zieltest liegt vor (`tests/integration/test_tenant_import_foreign_installation.py:264`, `:276`, strikte xfails) |
| `edge_cases` | yes | 0.7 | specification | alte Archive, Duplikate und fehlende Einträge entschieden (D1–D3); eigene Arten am 2026-12-31 bestätigt (R17, R18, D4) |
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
- **R4** — WHEN beim Einführen der Regel Duplikate bestehen, SHALL das System nichts zusammenlegen oder löschen, sondern sie dem Plattform-Admin auflisten, der sie umbenennt oder, wo es keinen eigenen Namen gibt, entfernt. Ein umbenannter mitgelieferter Eintrag SHALL beim nächsten Start nicht neu entstehen. Die Installation startet in jedem Fall; die Regel gilt sofort für neue und geänderte Einträge.
  - _dimension_: `edge_cases` · _status_: `confirmed` (Admin klärt, nichts automatisch), `assumed` (Start, Liste) · _source_: D2; Muster `ensure_unique_index_when_clean`. Der erste Entwurf wollte gleiche Einträge automatisch zusammenführen; D2 schließt das aus.

### Import

- **R5** — Der Import SHALL jeden Verweis über den natürlichen Schlüssel gegen globale Einträge auflösen und auf den Schlüssel des Ziels umschreiben, in Feldern und Kanten. Ein gleicher alter Schlüssel allein zählt nie als Treffer.
  - _dimension_: `functional` · _status_: `confirmed` · _source_: Entscheidung 2026-12-28
- **R6** — IF ein Verweis keinen oder mehrere Treffer hat, THEN SHALL die Vorprüfung ablehnen, bevor ein Garten entsteht. Der Lauf prüft vor dem Schreiben noch einmal.
  - _dimension_: `edge_cases` · _status_: `confirmed` (Ablehnung), `assumed` (Zeitpunkt, wie heute) · _source_: Entscheidung 2026-12-28; REQ-056 §8.4
- **R7** — **Umbenannt, gleiche Installation:** WHEN der Name nicht gefunden wird, aber der alte Schlüssel im selben Katalog existiert und `created_at` übereinstimmt, SHALL der Import diese Zeile nehmen; es ist nachweislich derselbe Eintrag. Fehlt `created_at`, gilt R6.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: `created_at` wird beim Anlegen gesetzt und nie geändert (`base_repository.py:750`, `:827`)
- **R8** — **Umbenannt, andere Installation, vom Admin angelegt oder anderer Seed-Stand:** SHALL wie ein fehlender Eintrag abgelehnt und beim Namen genannt werden; der Admin legt ihn an. Der Import legt nie einen Katalogeintrag an und nimmt nie einen ähnlichen Namen.
  - _dimension_: `edge_cases` · _status_: `confirmed` (D3), `assumed` (kein ähnlicher Name) · _source_: D3
- **R9** — Herkunftsangaben, etwa das Substrat am Standort, SHALL genauso über den Namen aufgelöst werden. Ohne eindeutigen Treffer leert der Import sie und zählt sie im Bericht, statt abzulehnen.
  - _dimension_: `functional` · _status_: `assumed` · _source_: heutiges Verhalten bei fehlendem Eintrag (#2528)
- **R10** — WHEN der natürliche Schlüssel in der **Quelle** nicht eindeutig ist, SHALL der Export trotzdem gelingen, den Eintrag im Archiv als mehrdeutig kennzeichnen und die Person, die exportiert, darauf hinweisen. Der Import lehnt ein so gekennzeichnetes Archiv ab, auch wenn das Ziel nur einen Eintrag dieses Namens hat; sonst käme womöglich der mit den falschen Werten an.
  - _dimension_: `edge_cases` · _status_: `confirmed` (Export geht, Import nicht), `assumed` (Kennzeichnung, Hinweis) · _source_: D2; ersetzt den Vorschlag des ersten Entwurfs, den Export scheitern zu lassen
- **R11** — Das Archiv SHALL eine neue Formatkennung tragen. Ältere Installationen lehnen es mit der vorhandenen Formatmeldung ab. Jedes Archiv im alten Format SHALL abgelehnt werden, auch in der Installation, die es geschrieben hat, mit dem Hinweis, den Garten neu zu exportieren.
  - _dimension_: `constraints` · _status_: `confirmed` (Ablehnung), `assumed` (Formatkennung) · _source_: D1

### Verweise und eigene Arten (Konsistenzlauf 2026-12-31)

- **R16** — Jeder Verweis im Archiv SHALL erklärt sein, auch solche aus Art und Schlüssel wie Produkt und Quelle eines Pflegebuch-Eintrags. Ein Guard-Test SHALL bei einem nicht erklärten scheitern. (F-61)
  - _dimension_: `constraints` · _status_: `assumed` · _source_: `care_event.py:158,171`, `tenant_export_engine.py:559,786`
- **R17** — Lebenszyklen, Wachstumsphasen und deren Profile einer **eigenen** Art SHALL im Archiv mitreisen und mit dem Garten gelöscht werden. (F-62)
  - _dimension_: `edge_cases` · _status_: `confirmed` (Mitreisen), `assumed` (Löschen) · _source_: Rückspiegelung vom Betreiber bestätigt, 2026-12-31, #3393 (D4)
- **R18** — IF der wissenschaftliche Name einer eigenen Art im Ziel vergeben ist, THEN SHALL die Vorprüfung ablehnen und die Art nennen. (F-62)
  - _dimension_: `edge_cases` · _status_: `confirmed` · _source_: Rückspiegelung vom Betreiber bestätigt, 2026-12-31, #3393 (D4); `collections.py:2460`; #2063
- **R19** — Eine Art oder Sorte, die ein anderer Garten freigegeben hat, SHALL wie ein Katalogeintrag über den Namen im gemeinsamen Katalog des Ziels gesucht werden; ohne Treffer gilt R6. Eine Freigabe SHALL nie entstehen. (F-56)
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: `tenant_export_store.py:50`; `species_repository.py:210`; R6

### Was der Nutzer bei einer Ablehnung sieht

- **R12** — Die Ablehnung SHALL ohne interne Schlüssel sagen: dass nichts übernommen wurde; je Katalog die Einträge beim Namen mit Grund („fehlt hier“ oder „gibt es hier mehrfach“) und Zahl der betroffenen Datensätze; den nächsten Schritt. Beispiel: „Sorten: ‚Harzfeuer‘ (Tomate) fehlt hier, 3 Pflanzen betroffen. Lege die Sorte an oder aktualisiere die Installation, dann lade das Archiv erneut hoch.“
  - _dimension_: `acceptance_criteria` · _status_: `assumed` · _source_: heute erscheint `<Collection>/<Schlüssel>` (`TenantImportStatusCard.tsx:192`)
- **R13** — WHEN ein erzeugter Pflegeplan fehlt, SHALL der Hinweis dem Plattform-Admin anbieten, den gemeinsamen Plan erzeugen zu lassen. Den Plan nur zu öffnen genügt nicht, wenn sein Garten eine eigene Kopie hat (`activity_plan_service.py:215-235`).
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Code-Befund Pflegepläne

### Abnahme

- **R14** — Beide strikten xfails SHALL ohne Markierung bestehen: Umzug zwischen zwei getrennt befüllten Installationen ohne vertauschte Einträge, und kein `completed` bei fremder Bedeutung eines Schlüssels. Dazu je ein Test für jeden Katalog der Tabelle, für R7, für „mehrfach“ und für ein altes Archiv (D1).
  - _dimension_: `acceptance_criteria` · _status_: `assumed` · _source_: #3393
- **R15** — REQ-056 und das Runbook `docs/{de,en}/deployment/tenant-export-import.md` SHALL angepasst werden; die Warnung dort entfällt erst mit R14.
  - _dimension_: `scope_boundaries` · _status_: `assumed` · _source_: `tenant-export-import.md:5`

## Surviving assumptions / open risks

- **Gleicher Name heißt nicht gleicher Inhalt.** Hat das Ziel einen Nährstoffplan
  oder Dünger gleichen Namens mit anderen Werten, gelten nach dem Umzug die Werte
  des Ziels. Das Runbook muss das sagen.
- **Reihenfolge:** F-61 und F-55, dann F-56, F-62, F-57.
- **Nicht geprüft:** Duplikate in der Produktion; ob jeder Seed-Eintrag
  `created_at` trägt (fehlt es, greift nur R7 nicht); ob Admins heute schon
  doppelte Lebenszyklen angelegt haben; wie viele eigene Arten einen eigenen
  Lebenszyklus haben.
- **Verlust alter Sicherungen.** Mit D1 ist ein heruntergeladenes altes Archiv
  wertlos, wenn der Garten nicht mehr besteht. Das gehört in Versionshinweise und
  Runbook, bevor die Umstellung ausgeliefert wird.
- **Umbenannte Seed-Einträge** legt der Lader heute beim nächsten Start unter dem
  alten Namen neu an, weil er über den Namen abgleicht (gelesen, z. B.
  `migrations/seed_substrates.py:43-52`); F-55 behebt das.

## Entscheidungen

Betreiber, 2026-12-31, Kommentare an Issue #3393. Keine Betreiberfrage dieses
Artefakts ist mehr offen.

- **D1 — Alte Archive ohne Namen** werden abgelehnt, der Garten wird neu
  exportiert. Das gilt auch für dieselbe Installation. (R11)
- **D2 — Gleichnamige Katalogeinträge mit verschiedenem Inhalt** klärt der Admin.
  Der Export läuft weiter, nur der Import wird bis dahin abgelehnt. Nichts wird
  automatisch zusammengelegt oder verworfen. (R4, R10)
- **D3 — Fehlt ein Eintrag im Ziel,** wird der Import abgelehnt und nennt ihn; der
  Admin legt ihn an. Ein fremdes Archiv ändert den gemeinsamen Katalog nie. (R8)
- **D4 — Rückspiegelung bestätigt** („passt“). Eigene Arten und ihre
  Lebenszyklen reisen mit; ist der Name im Ziel vergeben, wird abgelehnt.
  Plattform-Admins können doppelte Katalogeinträge umbenennen. Verbliebene Lücken
  im Anforderungswert sind angenommen. (R17, R18)

Umsetzung: Roadmap R-29 mit F-55, F-56, F-57, F-61 und F-62.
