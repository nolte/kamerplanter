---

ID: NFR-018
Titel: CI/CD-Pipeline-Integrität — Prüfungen müssen messen, was sie behaupten
Kategorie: Qualitätssicherung / Betrieb
Unterkategorie: Gate-Integrität, Reproduzierbarkeit, Auslieferungsgarantien
Fokus: Beides (Zierpflanze & Nutzpflanze)
Technologie: GitHub Actions, pre-commit, Docker, Helm, SLSA-Provenance
Status: Genehmigt
Priorität: Hoch
Version: 1.7 (Integrationsstufe in Shards mit Urteils-Job, 2026-12-29)
Autor: nolte
Datum: 2026-08-08
Tags: [ci, cd, pipeline, gate-integrity, reproducibility, provenance, supply-chain, vacuous-success]
Abhängigkeiten: [NFR-003, NFR-008, NFR-009, NFR-014, NFR-015]
Betroffene Module: [.github/workflows, .pre-commit-config.yaml, scripts/security, helm]
---

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.7 | 2026-12-29 | §4.1: `backend-guards.yml` entscheidet die Relevanz der Integrationsstufe nicht mehr im Job, sondern in einem Erkennungs-Job; vier Shards laufen parallel, und ein Urteils-Job mit `if: always()` trägt den required Kontext. Neue Regel für aufgeteilte required Kontexte. §4.3 nennt für die Bauform „Relevanz im Job“ jetzt `frontend.yml`. |
| 1.6 | 2026-11-22 | §4.3 „Stand“: die messungsfreien Lane-Input-Wächter sind in die required Lane `Write-route and tree guards` befördert (#1683, gemessene Historie im Absatz); die `lane_inputs_drift`-Regeln bleiben wöchentlich in `lane-inputs.yml`. |
| 1.5 | 2026-10-03 | **`strict` auf `develop` abgeschaltet (Betreiberentscheidung):** `required_status_checks.strict` steht in `.github/settings.yml` auf `false`. Gegeben wird die Zusicherung, dass ein Pull Request, der auf seinem eigenen Stand grün ist, auch auf dem gemergten Ergebnis grün ist; ausgeglichen wird das durch den Lauf auf `develop` nach jedem Merge (Rot wird sofort vorwärts repariert) und die weiter required Wächter. Die Messungen unter §4.3 und die Erwähnungen von `strict: true` beschreiben den Stand bis 2026-10-02. |
| 1.4 | 2026-09-25 | §4.3: die Messung verlässt die Feature-Pull-Requests (#1794). `lane-inputs.yml` läuft wöchentlich und per Dispatch auf `develop` und schlägt Drift als Bot-Pull-Request vor; die Regeln, die eingecheckte Manifeste gegen die aktuellen Workflows halten, laufen nur dort (Marker `lane_inputs_drift`). Der überholte Übergangszustand (Register, lokale Messung) ist durch den gemessenen Stand ersetzt. |
| 1.3 | 2026-09-23 | §4.3 (ein Relevanzfilter wird an dem gemessen, was sein Job liest — nicht an dem, was sein Workflow erwähnt, #1596) ergänzt; die Regel stand zuvor nur als Messung in den Pull-Request-Bodies von #1595 und als Kommentar über dem `guards`-Job in `backend-guards.yml`. |
| 1.2 | 2026-09-21 | §2.3 (ein Gate entscheidet nicht anhand von Prosa) kam mit #1642 und wird hier im Changelog nachgetragen; §2.4 (Skip-Obergrenze je Tier, #1434), §2.5 (ein Ausnahmeregister muss altern können), §4.1 (ein required Check darf nicht pfadgefiltert sein, #1432/#1578) und §4.2 (was eine advisory Lane dem Default-Branch schuldet, #1547/#1617) ergänzt. Alle fünf Regeln standen zuvor nur als Kommentar in einer Workflow-, Taskfile- oder Guard-Datei oder in einem Pull-Request-Body (#1581). |
| 1.1 | 2026-08-08 | §2.1 (Ratchet-Baselines werden berechnet, nicht versioniert — Herleitung #973, bis dahin nur ein `Taskfile.yaml`-Kommentar) und §2.2 (eine überwiegend abgebrochene Lane existiert nicht — Verallgemeinerung der Analyse aus NFR-014 §4.1, #993/#1013) ergänzt. Beide aus der Issue-Muster-Analyse vom 2026-08-08, Maßnahmen P5.6/P5.3. |
| 1.0 | 2026-08-01 | Erstversion. Entstanden aus dem CI/CD-Audit vom 2026-08-01, das 21 Befunde ergab — von denen die Mehrzahl derselben Fehlerklasse angehörte. Diese NFR hält die Klasse und die daraus abgeleiteten Regeln fest, damit sie nicht bei jedem Audit neu entdeckt werden muss. |

# NFR-018: CI/CD-Pipeline-Integrität

## Abgrenzung zu bestehenden Specs

| Quelle | Fokus | Definiert |
|---|---|---|
| NFR-003 | Ruff, ESLint, TypeScript | **Welche** statischen Prüfungen laufen |
| NFR-008 / NFR-008a | Testpyramide, Testprotokoll, E2E-Konventionen | **Was** die Tests prüfen |
| NFR-009 | Dependency-Lifecycle, CVE- und Lizenz-Scanning | **Welche** Supply-Chain-Pflichten bestehen |
| NFR-014 / NFR-015 | Nuclei, OWASP ZAP | **Welche** DAST-Prüfungen bestehen |
| **NFR-018 (dieses Dokument)** | Eigenschaften, die jede dieser Prüfungen als *Gate* erfüllen muss | **Ob** eine grüne Prüfung etwas bedeutet |

Die anderen NFRs beschreiben, *was* geprüft wird. Keine beschreibt, *unter welchen
Bedingungen ein grünes Ergebnis eine Aussage ist*. Genau in dieser Lücke sind alle
unten katalogisierten Defekte entstanden: Jeder einzelne war ein Gate, das seine
Anforderung formal erfüllte und inhaltlich nichts prüfte.

---

## 1. Die Fehlerklasse

> **Eine Prüfung, die Erfolg meldet ohne zu messen, ist von einer Prüfung, die
> gar nicht läuft, nicht zu unterscheiden — und schlimmer als deren Fehlen, weil
> sie Abdeckung vortäuscht.**

Das ist keine abstrakte Sorge. Das CI/CD-Audit vom 2026-08-01 fand die folgenden
Instanzen, alle gleichzeitig aktiv, alle über Monate unbemerkt:

| # | Ort | Konstruktion | Folge |
|---|---|---|---|
| 1 | `scripts/frontend_hook.sh` (vor #814) | `test -d node_modules \|\| exit 0` | pre-commit meldete `Passed`; nicht kompilierender Code erreichte `develop` |
| 2 | `.pre-commit-config.yaml`, Hook `nuclei-validate` | `command -v nuclei \|\| exit 0` | Auf dem **einzigen required Check** meldete die Template-Validierung Erfolg, ohne je zu validieren — nuclei ist im Python-only-Runner nie installiert |
| 3 | `security-zap-baseline.yml` | drei `test -f` statt eines Scans | NFR-015 galt als in Kraft; es lief nie ein ZAP |
| 4 | `skaffold-verify.yml` | `skaffold render … \|\| true` | Der Schritt scheiterte **jedes Mal** (`does the image exist remotely?`), verwarf den Fehler und lud ein leeres Artefakt hoch |
| 5 | `skaffold-verify.yml` | `if: steps.check.outputs.exists == 'true'` auf allen Schritten | Wäre `skaffold.yaml` je gefehlt, hätte der Job alles übersprungen und grün gemeldet |
| 6 | `frontend.yml`, Job `lint-test-build` | Steps gaten nur auf `needs.changes.outputs.frontend` | Bei fehlgeschlagenem `changes`-Job: alle Steps skipped → Job `success` → **required Check grün ohne tsc, ESLint, vitest, Build** |
| 7 | `security-nuclei-nightly.yml` | Ziel aus nie gesetzter `vars.STAGING_BASE_URL` | Jeder Nachtlauf scheiterte am ersten Schritt; der Melde-Step meldete dabei `success`, weil ohne `results.jsonl` nur eine Notice abgesetzt wird |
| 8 | `nuclei -validate` über ein leeres Verzeichnis | Exit 0 | Löschen des Template-Sets hätte das Gate grün gemacht |
| 9 | `docker-publish.yml` | `sed -i "s/tag: latest/…/"` ohne Verifikation | Ändert sich der Default in `values.yaml`, greift die Ersetzung nicht mehr, der Schritt bleibt Exit 0, und das Release liefert einen beweglichen Tag aus |

Die Klasse hat drei wiederkehrende Formen:

1. **Der wohlmeinende Skip.** `|| exit 0`, wenn ein Werkzeug fehlt. Lokal
   nachvollziehbar, in CI strukturell — und damit dauerhaft.
2. **Der verschluckte Fehler.** `|| true`, `continue-on-error`, ein `if: always()`
   nach einem gescheiterten Schritt.
3. **Der leere Erfolg.** Kein Input, kein Testfall, kein Treffer — und das
   Werkzeug beendet sich mit 0.

---

## 2. Regeln für Gates

**MUSS**: Jedes Gate MUSS fehlschlagen können. Ein Gate, dessen Fehlermodus
„grün" ist, gilt als Defekt, nicht als Konfiguration.

**MUSS**: Ein Gate, das seinen Prüfgegenstand nicht vorfindet — keine Datei, kein
Testfall, kein Template, ein leeres Verzeichnis — MUSS fehlschlagen. Ein leerer
Input ist kein bestandener Test.

**MUSS**: `|| true`, `continue-on-error: true` und gleichwertige Konstruktionen
sind in einem Gate verboten. Zulässig bleiben sie ausschließlich für
Diagnose-Schritte, die den Prüfgegenstand nicht berühren (Log-Ausgabe,
Aufräumarbeiten) — erkennbar daran, dass ihr Fehlschlag die Aussage des Jobs
nicht verändert.

**MUSS**: Wenn ein Gate in CI übersprungen wird, weil sein Werkzeug dort
strukturell nicht verfügbar ist, dann MUSS der Skip
1. angekündigt werden (sichtbare Ausgabe, nicht stilles Exit 0),
2. einen **namentlich benannten Backstop** nennen, der dieselbe Fläche abdeckt, und
3. die Bedingung nennen, unter der der Skip ungültig wird.

  Der Backstop MUSS existieren. Vor diesem Dokument nannte der `nuclei-validate`-Hook
  „den CI-Workflow" als autoritatives Gate — dieses Gate gab es nicht.
  `scripts/frontend_hook.sh` ist die Referenzimplementierung dieser Regel.

**MUSS**: Ein Job, dessen Schritte sämtlich übersprungen wurden, MUSS als
Fehlschlag gelten, wenn er ein required Check ist. Praktisch heißt das: Die
Bedingung, die Schritte überspringt, MUSS den Ausfall der Vorbedingung
mitbehandeln — in GitHub Actions über `needs.<job>.result != 'success'`, nicht
nur über dessen Outputs. Ein leerer Output einer fehlgeschlagenen Abhängigkeit
lässt jeden Vergleich falsch werden und macht das Gate lautlos grün.

**SOLL**: Die Prüfung, ob eine Prüfung wirkt, gehört zur Prüfung. Wo praktikabel,
MUSS ein Gate eine Negativkontrolle haben — ein Fall, in dem es nachweislich rot
wird. Für Skripte heißt das ein Test, für Workflows eine bewusst kaputte
Eingabe während der Entwicklung.

### 2.1 Ratchet-Baselines werden berechnet, nicht versioniert

**MUSS**: Eine Ratchet-Baseline — die Zahl, gegen die ein „no-growth"-Gate den
Ist-Zustand vergleicht — MUSS aus dem Ist-Zustand berechnet werden und DARF NICHT
als versionierte Konstante gepflegt werden.

Der Grund ist mechanisch. Eine eingecheckte Baseline verwandelt jedes
Aufräumen in einen Merge-Konflikt: Wer einen Verstoß beseitigt, muss die
Konstante senken, und zwei parallele Pull Requests, die beide aufräumen,
kollidieren an genau dieser Zeile. Der Effekt ist eine Prämie aufs Nichtstun.
Schlimmer ist der zweite Effekt — eine gesenkte Konstante macht **fremde**,
bereits geöffnete Pull Requests rot, ohne dass sich an ihnen etwas geändert
hätte. Das ist die Fehlerklasse aus §1, eine Ebene höher: Das Gate meldet einen
Defekt, den es selbst erzeugt hat.

Die geltende Bauform:

- Die Obergrenze wird zur Laufzeit aus dem Repository ermittelt (Zählung über
  denselben Scan, den das Gate ohnehin ausführt).
- **Rot nur bei Wachstum.** Ein Rückgang ist grün und wird als gewonnener
  Spielraum ausgegeben, nie als Fehler.
- Die Zahl kommt aus dem Prüf-Target selbst, nicht aus einer Datei, die man
  bearbeiten könnte. `task check:schema-examples` (`scripts/check_schema_examples.py`,
  #850/#973) ist die Referenzimplementierung; `scripts/check_utc_calendar_day.py`
  ist der Grenzfall am anderen Ende: eine Fläche ohne Altbestand bekommt gar
  keine Baseline, sondern die harte Null.

Hergeleitet aus #973. Die Lektion stand bis dahin nur als Kommentar im
`Taskfile.yaml` — also genau dort, wo sie niemand liest, der ein neues Gate baut.

### 2.3 Ein Gate entscheidet über Code nicht anhand von Prosa

**MUSS**: Ein Gate, das eine Aussage über den Quellbaum aus einem Dateitext
ableitet, MUSS den Text vorher auf seinen ausführbaren Anteil reduzieren —
Kommentare und Docstrings entfernen (`scripts/source_text.py`) oder ihn parsen
(`ast.parse`, `yaml.safe_load`, `json.loads`, `tomllib.loads`).

Der Grund ist, dass ein Dateitext zwei Inhalte trägt, den Code und die Prosa
daneben, und eine Suche, die beide nicht trennt, über den jeweils zuerst
getroffenen entscheidet. Beide Richtungen sind gemessen:

- **Vorhandensein.** `"fetchAllFertilizers" in slice_source` ist durch einen
  Kommentarkopf erfüllt, der den Loader nennt. Wird der echte Aufruf gelöscht,
  bleibt das Gate grün — zweimal in einer Woche (`fertilizersSlice.ts` und
  `activitiesSlice.ts`, #1610; die Katalogregistratur, #1624), dazu der eigene
  Kommentarkopf eines Guards in PR #1545.
- **Abwesenheit.** `"cec_meq_per_100g" not in migration_source` wird durch einen
  Docstring widerlegt, der festhält, dass das Feld absichtlich **nicht**
  migriert wird: rot wegen eines Satzes, grün über dem Defekt. Ein `grep` dieses
  Repositories meldete einmal einen behobenen Defekt als offen, weil die
  Erklärung der Reparatur den Namen weiterhin nannte.

**MUSS**: Ist die Prosa der Prüfgegenstand — dass ein `# renovate:`-Marker über
einer Pin-Zeile steht, dass eine Begründung im Artefakt selbst geschrieben steht,
oder dass die naive Form nachweislich hereinfällt —, dann trägt die Stelle eine
Begründung: `# prose-permeable: <Grund>`. Diese Marke verbirgt nichts: Die Stelle
wird weiterhin über den Parse-Baum gefunden, weiterhin gezählt und bei jedem Lauf
ausgegeben; eine Marke, die keine gefundene Stelle begründet, ist rot.

**MUSS**: Die Durchsetzung selbst DARF NICHT textuell sein.
`scripts/check_gate_text_assertions.py` findet die Stellen über den AST, in dem
Kommentare keine Knoten sind — kein Kommentar kann also eine Stelle erzeugen oder
entfernen. `src/backend/tests/unit/test_gate_text_assertions_check.py` weist beide
Richtungen nach: eine Datei, deren einziges Vorkommen des Musters Kommentar und
Docstring ist, ergibt keinen Befund; eine Datei mit echtem Prädikat ergibt einen,
den keine Prosa beseitigt.

Hergeleitet aus #1456. Die portable Fassung der Regel gehört in
`spec/project/defect-class-guards/` (claude-shared, EN-kanonisch, nolte/claude-shared#637);
hier steht die Lane.

### 2.2 Eine überwiegend abgebrochene Lane existiert nicht

**MUSS**: Für jede gatende **oder** berichtende Lane MUSS die Abbruchrate
beobachtet werden. Eine Lane, deren Läufe überwiegend als `cancelled` enden,
meldet nichts und ist wie eine **nicht existierende Lane** zu behandeln — sie
darf weder in einer DoD noch in einem Audit als vorhandene Abdeckung gezählt
werden.

**MUSS**: Das Mittel ist die **Umplatzierung des Triggers**, nicht
`cancel-in-progress: false`. Ein Lauf, der nie verdrängt wird, scannt jeden
Zwischenstand einer Commit-Serie in voller Laufzeit und verliert am Ende trotzdem
gegen den Merge seines eigenen Pull Requests; ein engerer `paths:`-Filter
bestimmt, wie **oft** die Lane startet, nicht, ob ein gestarteter Lauf sein
Urteil erreicht. Die Variable ist die Laufzeit im Verhältnis zum Merge-Takt —
unter `strict: true` plus `automerge` verliert jeder Job, der länger braucht als
die required Checks.

**Messgröße.** Die Rate wird über ein benanntes Fenster jüngster Läufe erhoben
(`gh run list --workflow <name> --json conclusion`), zusammen mit einer
Vergleichs-Lane ähnlicher Laufzeit im selben Merge-Train. Ohne diesen Vergleich
lässt sich nicht unterscheiden, ob die Concurrency-Form oder die Dauer das
Problem ist.

Diese Regel ist die Verallgemeinerung der Analyse in **NFR-014 §4.1**, die für
die Nuclei-Lane 85 % abgebrochene Läufe gemessen und den Trigger auf
`push`-nach-Merge verschoben hat (#993). #1013 ist dieselbe Form an der
ZAP-Lane (44 %) — der Beleg dafür, dass die Erkenntnis pro Lane angewandt statt
als Regel gehoben worden war. Eine bewusste Verringerung der Abdeckung durch
Umplatzierung ist nach §4 zu benennen, nicht als Reparatur auszugeben.

### 2.4 Skips sind der Messwert, nicht Grün

**MUSS**: Jede Test-Lane MUSS die Zahl der Fälle deklarieren, die sie
überspringen darf, und rot werden, sobald sie diese Zahl überschreitet. Der
Exit-Code eines Test-Runners behandelt einen übersprungenen Fall wie einen
bestandenen — eine Lane, deren Fälle still aufgehört haben zu laufen, meldet
daher Erfolg. Das ist §1 in der Test-Schicht: Erfolg ohne Messung.

**MUSS**: Die deklarierte Zahl ist **gemessen**, nicht geschätzt, und jeder
zugelassene Skip ist im selben Register benannt. Die Erhöhung der Zahl gehört in
denselben Commit wie der neue Skip, der sie nötig macht; der Fehlschlag listet
jede Skip-Begründung auf, damit die neue identifizierbar ist.

Die geltende Bauform ist `--max-skipped N` (#1434): `src/backend/tests/conftest.py`
registriert die Option, `tests/support/execution_guards.py::skip_floor_violation`
entscheidet, und die Zahl steht am Tier-Target selbst, nicht in einer Datei
daneben. Nachmessen:

```bash
grep -n 'max-skipped' .taskfiles/backend.yaml
```

Die vier Backend-Tiers tragen heute `1 / 0 / 0 / 0` (unit / contracts / api /
integration). Der eine zugelassene Skip ist eine parametrisierte Allowlist und
damit von Bauart permanent; die Null am Integrations-Tier ist die eigentliche
Aussage, weil derselbe Lauf ohne Datenbank 136 Skips hat (gemessen 2026-09-16)
und vorher lautlos grün war. Die Prosa „480 passed, 0 skipped" stand am
API-Tier monatelang, ohne dass irgendetwas sie prüfte.

**Bekannte Lücke.** `frontend` und `e2e` tragen keine Skip-Obergrenze
(`grep -c 'max-skipped' .taskfiles/frontend.yaml .taskfiles/e2e.yaml` → je `0`).
Das ist keine Ausnahme von der Regel, sondern eine unerfüllte Stelle: die
E2E-Matrix meldete einmal Grün bei 6 von 23 übersprungenen Fällen.

### 2.5 Ein Ausnahmeregister MUSS altern können

**MUSS**: Jedes Register, das Befunde eines Gates ausnimmt — Allowlist,
Exemption, Waiver, Suppression —, MUSS einen Mechanismus tragen, durch den ein
Eintrag **rot** wird, der nichts mehr ausnimmt. Ohne diesen Mechanismus altert
jede Ausnahme per Default in eine dauerhafte Befreiung, und ein Register, das
nur berichtet, ist von einer stillschweigenden Absenkung der Schwelle nicht zu
unterscheiden.

**MUSS**: Welche Form der Alterungsprüfung richtig ist, folgt daraus, **was der
Eintrag ist** — und nur diese beiden Formen sind zulässig:

| Der Eintrag ist … | Alterungsprüfung | Beleg im Repository |
|---|---|---|
| an eine Stelle gebunden (diese Route, dieser Import, dieses Prädikat) | **strukturell**: verschwindet die Stelle, ist der Eintrag rot | `check_layer_imports.py` (obsolete allowlist entry), `check_route_role_guards.py` (`obsolete-decision`), `check_route_consumers.py` (`stale_exemptions`), `check_skill_plugin_shadowing.py`, `check_gate_text_assertions.py` (`StaleWaiver`) |
| ein aufgeschobener Posten (diese Advisory heute nicht beheben) | **Ablaufdatum**, §6 | — |

Nachmessen, welche Register diese Form tragen:

```bash
grep -rln 'obsolete\|stale_exemptions\|StaleWaiver\|no longer' scripts/check_*.py
```

Ein Ablaufdatum an einem stellengebundenen Eintrag wäre falsch, nicht bloß
überflüssig: Dieser Eintrag hält eine dauerhaft richtige Entscheidung fest und
nicht einen Aufschub, und ein Datum würde ihn periodisch zur Neuverhandlung
zwingen, ohne dass sich an der Sache etwas geändert hätte. Entsprechend kennt
die Grammatik des Markers kein Datumsfeld:

```bash
grep -n 'WAIVER = ' scripts/check_gate_text_assertions.py
```

Die erste gebaute Fassung im Repository ist `# prose-permeable: <Grund>` aus
#1642 (§2.3): Die Marke verbirgt nichts, wird bei jedem Lauf ausgegeben — und
eine Marke, die keine gefundene Stelle begründet, lässt den Lauf fehlschlagen
(`StaleWaiver`). Die portable Fassung der Regel gehört nach
`spec/project/defect-class-guards/` (nolte/claude-shared#637).

---

## 3. Reproduzierbarkeit der Werkzeugkette

**MUSS**: Die Werkzeugkette wird **vollständig** gepinnt, nicht teilweise. Ein
halb gepinnter Toolchain ist nicht gepinnt.

> **Beleg.** `backend.yml` pinnte `pip-tools==7.5.3` unter einem ausführlichen
> Reproduzierbarkeits-Kommentar — und rief eine Zeile darüber
> `pip install --upgrade pip` ohne Pin auf. Am 2026-07-29 entfernte pip 26.2
> `pip._internal.utils.compat.stdlib_pkgs`, das pip-tools importiert.
> `pip-compile` starb daraufhin mit einem `ImportError`, bevor es Arbeit
> verrichtete, und das Lockfile-Gate war für jeden Backend-PR rot — ohne dass
> sich am Repository etwas geändert hätte. Die ungepinnte Hälfte zerbrach die
> gepinnte.

**MUSS**: Jede externe Referenz wird unveränderlich gepinnt: Third-Party-Actions
per Full-Length-Commit-Digest mit Versionskommentar, Reusable Workflows per
unveränderlicher Referenz, Container-Basis-Images per Digest, Abhängigkeiten per
committetem Lockfile.

**MUSS**: Ein Tag gilt **nicht** als unveränderlich, auch nicht bei einem
vertrauenswürdigen Herausgeber. Der `tj-actions/changed-files`-Vorfall vom
März 2025 verschob bestehende Tags auf bösartigen Code; digest-gepinnte
Konsumenten waren nicht betroffen.

**MUSS**: Jeder inline gepinnte Wert MUSS von der Update-Automatisierung erfasst
sein. Ein veralteter Pin und eine bewegliche Referenz verfehlen dasselbe
Reproduzierbarkeitsziel aus entgegengesetzten Richtungen; ohne Renovate-Anbindung
tauscht ein Pin nur das eine Problem gegen das andere.

**SOLL**: Ein Cache ist ein Beschleuniger. Ein Lauf mit kaltem und einer mit
warmem Cache MÜSSEN auf demselben Commit zum selben Urteil kommen. Build-Outputs
und Testergebnisse werden nicht gecacht — sie sind die Aussage der Pipeline über
den Commit.

---

## 4. Required Checks und advisory Checks

**MUSS**: Ein Check ist entweder required — dann blockiert er — oder advisory —
dann blockiert er nicht. Ein required Check, der nicht fehlschlagen kann, ist die
schlechteste der drei Möglichkeiten.

**MUSS**: Die Dokumentation MUSS beschreiben, was tatsächlich gilt. Steht in
`CLAUDE.md` oder einer NFR, ein Befund blockiere den Merge, dann MUSS der
zugehörige Kontext in `.github/settings.yml` required sein — oder die Aussage
wird korrigiert. Geprüft wird am Live-Zustand:

```bash
gh api repos/nolte/kamerplanter/branches/develop/protection \
  --jq '.required_status_checks.contexts'
```

**MUSS**: Die Promotion eines Checks zu required wird an **gemessener Historie**
begründet, nicht an Meinung: Anzahl der Läufe, Anzahl der Fehlschläge, und für
jeden Fehlschlag die Zuordnung zu einem echten Defekt oder zu Flakiness. Ein
flakiger required Check blockiert jeden PR im Repository und ist ein schlechterer
Fehlermodus als die Lücke, die er schließen soll. Die Kommentare in
`.github/settings.yml` sind die Referenz für diese Begründungsform.

**MUSS NICHT**: Ein langsamer Check wird nicht dadurch repariert, dass man ihn
aus dem required-Set entfernt und die Doku unverändert lässt. Entweder wird die
Abdeckung nachweislich anderswo erbracht — dann ist das zu benennen — oder die
Reduktion ist eine bewusste, dokumentierte Verringerung der Abdeckung.

### 4.1 Ein required Check DARF NICHT in einem pfadgefilterten Workflow liegen

**MUSS**: Für jeden required Kontext MUSS mindestens ein diff-getriebener
Trigger seines Workflows bei **jedem** Pull Request gegen `develop` feuern. Ein
`pull_request`-Trigger erfüllt das, wenn er keinen `paths:`-Filter trägt und
sein `branches:`-Filter fehlt oder `develop` nennt; ein `push`-Trigger nur, wenn
er weder `paths:` noch `branches:` trägt.

Der Grund ist, dass GitHub „nicht gemeldet" nicht als „bestanden" liest, sondern
als *Expected — waiting for status to be reported*: Der Pull Request hängt
dauerhaft. `Integration tests (ArangoDB)` wurde zum required Kontext befördert,
während sein Job in einem auf `src/backend/**` gefilterten Workflow saß; drei
offene Pull Requests, die keinen dieser Pfade berührten, waren damit unbefristet
blockiert (#1432, gemessen 2026-09-17 an #1470, #1475, #1410 über
`gh pr view <n> --json statusCheckRollup`).

Das ist der Zwilling des Fehlers, den §1 von der anderen Seite kennt — ein
pfadgefilterter Check, der **grün** meldet über eine Änderung, die er nie
angesehen hat. Dieselbe Ursache, das entgegengesetzte Symptom, und beide sind in
der Workflow-Datei allein unsichtbar: Der Filter steht dort, die Requiredness
steht im Branch-Protection-Zustand, und nichts verband die beiden.

**MUSS**: Die Verdrahtung wird maschinell gehalten, nicht als Kommentar.
`src/backend/tests/unit/guards/test_required_contexts_are_unfiltered.py` ist die
Referenzimplementierung. Der Live-Zustand:

```bash
gh api repos/nolte/kamerplanter/branches/develop/protection \
  --jq '.required_status_checks.contexts'
```

**MUSS**: Auswahl, die ohnehin stattfinden muss, gehört in ein Job-Level-`if:`,
**nicht** in den Trigger. Ein per `if:` übersprungener Job meldet ein Ergebnis,
das Branch Protection akzeptiert; ein per `paths:` übersprungener Workflow meldet
überhaupt nichts. Daraus folgt die Richtung des Fehlverhaltens, die §2 bereits
für den Fall „alle Schritte übersprungen" verlangt: Ein Erkennungsschritt, der
fehlschlägt, MUSS den teuren Job **laufen lassen**, nie überspringen — denn
Überspringen ist hier die grüne Richtung. `frontend.yml` (`RUN_FRONTEND`) und
`e2e-smoke.yml` sind die geltende Bauform.

**MUSS**: Wird die Arbeit eines required Kontexts auf mehrere Jobs verteilt, so
trägt **ein** nachgelagerter Urteils-Job den Kontextnamen. Er läuft unter
`if: always()` und ist nur grün, wenn alle Teil-Jobs `success` melden oder wenn
sie übersprungen wurden **und** eine erfolgreiche Erkennung die Änderung als
irrelevant eingestuft hat. Jede andere Kombination, auch `cancelled`, ist rot.
Die Aufteilung MUSS beweisbar vollständig sein. Geltende Bauform ist
`Integration tests (ArangoDB)` in `backend-guards.yml`;
`tests/unit/guards/test_integration_shards.py` hält Aufteilung und Urteil.

### 4.2 Was eine advisory Lane dem Default-Branch schuldet

**MUSS**: „Advisory" beschreibt, dass ein Check **nicht blockiert** — nicht,
dass er ignoriert werden darf. Ein roter advisory Check MUSS vor dem Merge
bewertet werden, und die Bewertung MUSS ein Ergebnis hinterlassen: entweder ist
der Befund behoben, oder er ist ein Issue.

**MUSS**: Das Merge-Kriterium lautet „jeder Check hat **gemeldet** und ist
grün", nicht „kein Check ist rot". Ein Re-Run setzt einen roten Check auf
`IN_PROGRESS` zurück; in genau diesem Moment ist „kein Rot" erfüllt und sagt
nichts aus. Gemessen an #1617: gemergt `2026-09-20T18:53:04Z`, während
`E2E smoke (compose, light)` erst `2026-09-20T19:00:34Z` abschloss — der Check,
auf den sich der Merge berief, lief zum Zeitpunkt des Merges noch.

```bash
gh pr view 1617 --json mergedAt,statusCheckRollup \
  --jq '.mergedAt, (.statusCheckRollup[] | select(.name|test("E2E smoke")) | .completedAt)'
```

**MUSS**: Eine Lane, deren einziger Trigger `pull_request` ist, hat auf dem
Default-Branch **keine Instanz**. Wird ihr roter Befund gemergt, existiert kein
Lauf, der den Schaden wiederfindet — die Lücke ist dann nicht advisory, sondern
unbeobachtet. Für jede solche Lane MUSS deshalb entweder ein `push`-Trigger auf
`develop` bestehen, oder der rote Befund wird vor dem Merge zu einem benannten
Posten.

Gemessen an `skaffold-verify.yml`: Sein einziger Trigger ist `pull_request`, und
unter den letzten 100 Läufen liegt **keiner** auf `develop`. #1547 wurde am
`2026-09-19T14:43:01Z` mit rotem `verify` gemergt; danach gab es nichts, was
diesen Zustand erneut gemessen hätte.

```bash
gh run list --workflow skaffold-verify.yml --limit 100 --json headBranch \
  --jq '[.[]|select(.headBranch=="develop")]|length'
gh pr view 1547 --json mergedAt,statusCheckRollup \
  --jq '.mergedAt, (.statusCheckRollup[] | select(.conclusion=="FAILURE") | .name)'
```

---

### 4.3 Ein Relevanzfilter wird an dem gemessen, was sein Job LIEST

**MUSS**: Ein Pfadfilter — `on.<event>.paths` eines Workflows oder ein
`dorny/paths-filter`-Schritt in einem Job — ist die Behauptung, dass keine
Änderung außerhalb der genannten Pfade das Urteil des Jobs verändern kann.
Diese Behauptung wird an der **gemessenen Lesemenge** des Jobs geprüft: an den
versionierten Dateien, die der Aufruf des Jobs tatsächlich öffnet, und an den
Verzeichnissen, die er auflistet — **nicht** an den Pfaden, die der Workflow-Text
erwähnt. Die beiden Mengen sind verschieden, und die Differenz ist die Lücke:
`Write-route and tree guards` sagt `pytest tests/unit/api tests/unit/guards`
und öffnet 57 Dateien unter `src/frontend/src/api/endpoints/`, jede
Workflow-Datei, `renovate.json5`, acht `pyproject.toml`/`uv.lock`-Paare
außerhalb seines Pakets und listet die Wurzel des Checkouts auf (gemessen
2026-09-20 und 2026-09-23). Nichts davon steht im Text des Workflows.

**MUSS**: Die Messung folgt Subprozessen. Ein `sys.addaudithook` sieht nur den
Interpreter, in dem er installiert ist; was `git`, `task`, `uv` oder `npx`
lesen, bleibt ihm verborgen, und ein Wächter, der aus dieser Messung gespeist
wird, bescheinigt die Klasse als geschlossen, während ein Subprozess außerhalb
des Filters liest. `scripts/ci/lane_inputs.py` misst darum mit `strace -f` an
der Syscall-Grenze und hält die gefolgten Subprozesse im Manifest fest. Wo ein
Job in einem Container liest, den der Daemon startet (`docker build`), wird die
Lesemenge aus dem Build-Kontext **abgeleitet** — Docker wendet dabei selbst die
`.dockerignore` an — und das Manifest sagt, dass es abgeleitet ist.

**MUSS**: Je gefiltertem Job liegt ein Manifest unter `.github/lane-inputs/`
mit dem Aufruf, dem Datum, der Lesemenge und einem Hash der **geparsten**
Job-Definition. Ein gefilterter Job ohne Manifest ist ein Fehler, keine
Auslassung — sonst ist das Register eine Opt-in-Liste, die Klasse aus #1402
und #1406. Weicht der Hash vom Job ab, ist das Manifest älter als der Job und
wird neu gemessen; ein Kommentar im Job ändert den Hash nicht, weil er den
Job nicht ändert. Der Hash und nicht ein Commit ist der Anker, weil `develop`
per Squash gemergt wird und der messende Commit den Merge nicht überlebt.

**MUSS**: Ein Lesepfad, den der Filter nicht auswählt, ist rot — es sei denn,
er steht als `accepted_gaps`-Eintrag mit Begründung im Manifest. Lautet die
Begründung „eine andere Lane läuft das ohnehin", nennt der Eintrag diese Lane
(`covered_by`), und der Wächter prüft die Nennung: Die Lane ist an keinem
diff-getriebenen Trigger gefiltert, entscheidet ihre Relevanz nicht selbst im
Job, und — trägt sie ein eigenes Manifest — liest sie die delegierten Pfade
tatsächlich. Ein Eintrag, der keinen ungedeckten Lesepfad mehr trifft, ist
veraltet und rot (§2.5).

**MUSS**: Die Delegation gilt dem **lesenden Test**, nicht nur dem Pfad
(#1749). Liest in der delegierenden Lane ein Test einen delegierten Pfad, muss
genau dieses Testmodul in der benannten Lane laufen; dass dort ein *anderer*
Test dieselbe Datei liest, prüft dessen Zusicherungen, nicht die des neuen.
Der Recorder ordnet darum jeden Lesezugriff eines pytest-Aufrufs dem Testmodul
zu, das gerade aktiv war — ein pytest-Plugin öffnet vor jeder Sammlung und
jedem Test eine Markerdatei, `strace -ttt` stellt Marker und Lesezugriffe
aller Prozesse (auch Subprozesse und Threads, die ein Test startet) auf
dieselbe Zeitachse — und hält `test_modules` (die Module, von denen mindestens
ein Test lief) und `readers` (je Modul die Lesepfade außerhalb des eigenen
Filters) im Manifest fest. Ein Modul, das einen delegierten Pfad liest und
nicht unter den `test_modules` der benannten Lane steht, ist rot — im Wächter
über die committeten Manifeste und in `compare` über die frische Aufzeichnung.
Ein Manifest ohne diese Felder ist rot, nicht grün: Es wurde vor der Zuordnung
aufgezeichnet, und „kein Leser bekannt" ist nicht „kein Leser". Lesezugriffe
außerhalb jedes Tests (pytest-Start, `conftest`-Sammlung, ein Aufruf ohne
pytest) haben keinen Leser und bleiben allein am Pfad gehalten. Zwei Grenzen
der Zuordnung, benannt statt versteckt: Sie ist **Erstzugriff** — was ein
Prozess einmal liest und danach aus einem Cache bedient (importiertes Modul,
Verzeichnisliste des Import-Systems, `functools.cache`, Session-Fixture), zählt
für das Modul, das zuerst zugriff; ein späteres Modul, das nur den Cache nutzt,
gilt nicht als Leser. Und sie ist **modulgenau**: Ein Modul, das in der
benannten Lane läuft, deckt alle seine Tests, auch einen, den diese Lane
abwählt. Beides zu schließen hieße ein Prozess je Testmodul in der
Aufzeichnung.

**MUSS**: Für einen required Kontext, dessen Relevanz **im Job** entschieden
wird (§4.1, die Bauform von `frontend.yml`), hält der Wächter zusätzlich
die drei Eigenschaften, die die Bauform tragen und bis dahin nur ein Kommentar
hielt (#1596, W-5): kein Job-Level-`if:` außer `always()`, kein
`continue-on-error` am Erkennungsschritt, und das Lauf-Flag steht **vor** der
Erkennung auf „laufen" und wird nur durch eine erfolgreiche, negative
Erkennung verengt.

Referenzimplementierung:
`src/backend/tests/unit/guards/test_lane_filters_cover_measured_inputs.py`;
Messinstrument: `scripts/ci/lane_inputs.py`. Shape 5 von
`scripts/check_workflow_gate_integrity.py` bleibt daneben bestehen: Es
beantwortet die Frage „erwähnt der Workflow einen Pfad, den sein Filter
ausschließt?" in der required `static`-Lane ohne Abhängigkeiten und ohne
Messung; diese Regel beantwortet die andere Frage. Beide sind billig, und keine
ersetzt die andere.

**MUSS (#1794)**: Die Regeln, die die eingecheckten Manifeste gegen die
**aktuellen** Workflows halten — Population, Wohlgeformtheit, Frische,
Abdeckung samt Delegations- und Leserregel (#1749), Aufruf-Kohärenz —, laufen in **keinem**
Pull-Request-Check. Ändert ein Pull Request einen Job, kann er sie nur mit einer
CI-Messung grün machen, und diese Messung auf Pull Requests kostete 74 Läufe in
zwei Tagen, davon 33 rot und 17 abgebrochen (gemessen 2026-09-24/25); unter
`strict: true` ließ jeder Merge die Manifeste der übrigen offenen Pull Requests
erneut veralten. Die Regeln tragen den pytest-Marker `lane_inputs_drift`;
`tests/conftest.py` wählt sie ab, solange nicht `--lane-inputs-drift` übergeben
wird, und nur `lane-inputs.yml` übergibt es. Was im Wächter keine Messung
braucht — die Entscheidungsform required Kontexte, die gepflanzten Bäume, der
Matcher —, läuft weiter, wo die Datei läuft. Gehalten von
`test_lane_inputs_drift_runs_only_in_its_lane.py` in der required Guards-Lane.

**MUSS (#1794)**: `lane-inputs.yml` läuft wöchentlich und per
`workflow_dispatch`, nicht auf `pull_request`. Der Lauf auf `develop` misst jedes
Manifest, vergleicht (`compare`), lässt die `lane_inputs_drift`-Regeln einmal
gegen die eingecheckten Manifeste und einmal mit der Messung darübergelegt
laufen (`guard`) und ist bei Drift **rot**. Bei Drift öffnet oder aktualisiert
`propose` genau einen Bot-Pull-Request (`bot/lane-inputs-refresh`), dessen
einzige Änderung die Messung ist, wie aufgezeichnet kopiert. Er trägt das Label
`automerge` nur, wenn der Wächter mit der Messung grün ist; sonst braucht der
Filter eine Hand-Änderung, die der Body benennt. Ohne Drift öffnet der Lauf
nichts und schließt einen noch offenen Bot-Pull-Request. Weil der Workflow
keinen Pull-Request-Code ausführt, hält kein Job ein Schreibrecht, während
Pull-Request-Code läuft (#1614): jedes `GITHUB_TOKEN` ist `contents: read`, und
`propose` schreibt mit einem kurzlebigen GitHub-App-Token, das nur auf
`refs/heads/develop` erzeugt wird. Ein Lauf auf einem anderen Branch meldet nur,
was er vorschlagen würde.

**Bekannte Grenze, benannt statt versteckt**: Das Manifest ist eine
Momentaufnahme, und die Messung läuft nicht mehr im Pull Request. Ändert ein
Pull Request einen Job oder das, was ein Job liest, sieht das erst der nächste
Lauf auf `develop` — bis zu einer Woche später, oder sofort per Dispatch —, und
bis der Bot-Pull-Request gemergt ist, ist `develop` gegenüber diesen Regeln rot.
Das ist der Preis dafür, Feature-Pull-Requests nicht an eine 30–50-minütige
Messung zu binden; er steht hier, statt versteckt zu sein.

**Stand, benannt (#1683, #1748)**: `backend-guards.yml/guards` hat ein in CI
aufgezeichnetes Manifest (`backend-guards--guards.yaml`, `gate.kind:
unfiltered`), gegen das die `covered_by`-Delegationen aus
`backend--lint-test.yaml` gemessen, nicht angenommen, gehalten werden;
`backend--coverage.yaml` gibt es seit #1748 nicht mehr. Seit 2026-11-22 (#1683)
laufen die Teile des Wächters, die keine Messung brauchen, samt
`test_record_legs_provide_the_measured_jobs_environment.py` in der required
Lane `Write-route and tree guards`; der Marker `advisory` und
`-m 'not advisory'` sind entfallen. Begründet nach §4 an gemessener Historie:
die letzten 200 `backend.yml`-Läufe auf `develop` seit 2026-11-02 ergaben 183
Erfolge, 6 Fehlschläge, 11 Abbrüche, und keiner der Fehlschläge stammte aus
einer der beiden Dateien. Die `lane_inputs_drift`-Regeln und die Lane
`lane-inputs.yml` bleiben **advisory** und wöchentlich: sie zeigten in sechs
aufeinanderfolgenden Wochen Drift (Bot-Pull-Requests #2459, #2554, #2633,
#2837, #2988, #3031) und würden als Pull-Request-Check jeden Feature-Pull-Request
blockieren (#1794). Ein Manifest mit einer Invocation, die nicht mit 0 endete, trägt eine
`allow_failure_reason`, die benennt, welche Lesepfade der Fehlerpfad
übersprungen haben kann; ein `run:`-Befehl des Jobs, den kein Manifest
aufgezeichnet hat, ist rot, es sei denn, er steht mit Begründung unter
`unrecorded_invocations`.

---

## 5. Auslieferungsgarantien

**MUSS**: Jedes veröffentlichte Artefakt trägt von der Plattform erzeugte,
signierte Build-Provenance (`actions/attest-build-provenance`). Erzeugt wird sie
**von der Plattform**, nicht von einem Schritt innerhalb des attestierten Builds:
Ein Build, der sich selbst attestiert, kann seine eigene Kompromittierung nicht
erkennen.

**MUSS**: Provenance belegt **Herkunft**, nicht Sicherheit. Ein attestiertes
Artefakt ist eines, dessen Bauweg bekannt ist — nicht eines, das als sicher
beurteilt wurde. Diese Unterscheidung MUSS überall dort stehen, wo Provenance
gegenüber Nutzern erwähnt wird.

**MUSS**: Für jede ausgelieferte Artefaktklasse existiert eine benannte Stage,
die sie absichert, mit mindestens einer benannten Garantie
(`built-from-source`, `integrity`, `provenance`, `policy-cleared`). Die Zuordnung
MUSS lesbar sein, ohne sie aus Workflow-Dateien zu rekonstruieren — sie steht in
`docs/<lang>/deployment/ci-cd.md`. Eine Artefaktklasse ohne sichernde Stage ist
ein Defekt im Pipeline-Entwurf, keine akzeptable Auslassung. Bekannte Lücken
MÜSSEN als solche verzeichnet sein.

**MUSS**: Eine veröffentlichte Versionsreferenz löst dauerhaft auf dieselben
Bytes auf. `latest` erfüllt das nicht und darf von keinem Deployment konsumiert
werden. Deployments pinnen einen Versions-Tag oder einen Digest.

**MUSS**: Eine Ersetzung, von der die Unveränderlichkeit eines Artefakts abhängt,
MUSS **verifiziert** werden. Ein `sed`, das still nichts tut, wenn sich der
Default ändert, ist keine Garantie. Die Pinning-Schritte in `docker-publish.yml`
adressieren die Images über ihren YAML-Pfad und prüfen anschließend nach, dass
kein Image der Ersetzung entkommen ist.

**MUSS NICHT**: Rollback wird nicht als Neubau eines älteren Commits definiert.
Ein Neubau löst Eingaben zur Bauzeit auf und erzeugt damit ein anderes Artefakt
als das bekannt gute.

---

## 6. Supply-Chain-Gates

**MUSS**: Beide Ökosysteme werden gleich behandelt. NFR-009 §4.1 und §4.3
forderten CVE- und Lizenz-Prüfung für Frontend **und** Backend; implementiert war
über lange Zeit nur das Backend, und Trivy erreichte `package-lock.json` nur auf
Stufe `CRITICAL`. Eine High-Severity-Advisory in ausgelieferter JavaScript-Ware
war dadurch für jedes Gate im Repository unsichtbar — und eine lag vor.

**MUSS**: Eine bewusst akzeptierte Advisory wird als Eintrag mit **Begründung und
Ablaufdatum** geführt, nicht durch Absenken der Schwelle. Die Begründung MUSS
einen Mechanismus nennen, warum der verwundbare Codepfad in dieser Anwendung
nicht existiert; „nicht ausnutzbar" ohne Mechanismus ist keine Begründung.

**MUSS**: Das Ablaufdatum ist verpflichtend. Ein Eintrag, der nie verfällt, ist
keine Entscheidung mehr, sondern Inventar — und eine veraltete Unterdrückung ist
von einer unbemerkten Schwachstelle nicht zu unterscheiden.

**SOLL**: Das Gate warnt über Einträge, die auf keine aktuelle Advisory mehr
passen, damit eine behobene Abhängigkeit keine Unterdrückung zurücklässt.

---

## 7. Definition of Done

- [ ] **Gate-Integrität**
    - [ ] Kein Gate im Repository enthält `|| true` oder `continue-on-error` auf einem Schritt, der seinen Prüfgegenstand berührt
    - [ ] Jedes Gate schlägt bei leerem Prüfgegenstand fehl
    - [ ] Jeder CI-Skip ist angekündigt und nennt einen **existierenden** Backstop
    - [ ] Jeder required Check behandelt den Ausfall seiner Vorbedingungen (`needs.<job>.result`)
    - [ ] Jede Test-Lane deklariert ihre Skip-Obergrenze und wird rot, wenn sie sie überschreitet
    - [ ] Jedes Ausnahmeregister lässt einen Eintrag rot werden, der nichts mehr ausnimmt
- [ ] **Reproduzierbarkeit**
    - [ ] Keine bewegliche Referenz in `.github/workflows/` — weder Action-Tag noch Branch noch unbeschränkte Toolversion
    - [ ] Jeder inline gepinnte Wert ist von Renovate erfasst
    - [ ] Die Werkzeugkette ist vollständig gepinnt, inklusive der Installer selbst (`pip`, `npm`)
- [ ] **Required Checks**
    - [ ] `gh api …/branches/develop/protection` deckt sich mit dem, was CLAUDE.md und die NFRs behaupten
    - [ ] Für jeden required Check existiert eine gemessene Begründung
    - [ ] Kein required Kontext liegt in einem Workflow, dessen diff-getriebene Trigger sämtlich `paths:`-gefiltert sind
    - [ ] Jede advisory Lane, deren einziger Trigger `pull_request` ist, hat einen `push`-Trigger auf `develop` — oder jeder rote Befund von ihr ist vor dem Merge ein benannter Posten
    - [ ] Jeder pfadgefilterte Job hat ein Manifest seiner gemessenen Lesemenge unter `.github/lane-inputs/`, und der Filter deckt sie — oder die Lücke steht mit Begründung im Manifest
- [ ] **Auslieferung**
    - [ ] Jedes Image und der Helm-Chart tragen signierte Provenance
    - [ ] Die Artefakt-zu-Stage-Matrix ist in `docs/<lang>/deployment/ci-cd.md` gepflegt, inklusive bekannter Lücken
    - [ ] Kein Deployment konsumiert `latest`
    - [ ] Jede unveränderlichkeitsrelevante Ersetzung wird verifiziert
- [ ] **Supply Chain**
    - [ ] CVE- und Lizenz-Gates existieren für beide Ökosysteme
    - [ ] Jede akzeptierte Advisory hat Begründung und Ablaufdatum

---

## 8. Offene Punkte

- Die Regel „kalter und warmer Cache liefern dasselbe Urteil" ist als Invariante
  formuliert, aber durch nichts verifiziert. Ob ein periodischer cache-freier
  Lauf die Kosten wert ist, ist offen.
- `nolte/gh-plumbing` liefert die Reusables, die den einzigen required Check
  tragen. Sie referenzierten intern `aquasecurity/trivy-action@master` sowie
  `hassfest@master` und `vale-action@reviewdog` — drei bewegliche Branches — und
  im Übrigen Tags statt Digests.

  **Upstream behoben** am 2026-08-01 (`nolte/gh-plumbing#389`, Issue #388):
  alle 30 Workflow-Dateien dort sind digest-gepinnt, verifiziert am Inhalt und
  nicht nur an der Commit-Meldung; keine bewegliche Referenz verbleibt.

  **Hier noch nicht wirksam.** Dieses Repository pinnt `v1.1.26`, und *diese*
  Fassung enthält weiterhin die ungepinnten Reusables. `v1.1.27` ist ein Draft,
  der Tag existiert noch nicht als Git-Ref. Bis der Bump erfolgt, ist §3 für
  diese Kette weiterhin nur auf der Consumer-Seite erfüllt — die Lücke ist
  gelöst, aber nicht geschlossen. Prüfen mit:

  ```bash
  gh api "repos/nolte/gh-plumbing/contents/.github/workflows/reusable-trivy.yaml?ref=v1.1.27" \
    --jq '.content' | base64 -d | grep 'trivy-action'
  ```
- Ein Linter, der die DoD dieses Dokuments maschinell prüft, existiert nicht.
  Derzeit trägt die Prüfung ein Audit, kein Gate — was auf ein Dokument über
  Gate-Integrität eine unangenehme, aber ehrliche Pointe ist.
