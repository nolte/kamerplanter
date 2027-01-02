# API-Referenz

!!! note "Automatisch generiert"
    Diese Seite wird automatisch aus Google-Style Docstrings des Backend-Codes via `mkdocstrings` generiert. Aktuell ist `mkdocstrings` noch nicht vollständig konfiguriert.

Für interaktive API-Docs mit laufendem Backend:

- **Swagger UI**: `http://localhost:8000/api/v1/docs`
- **ReDoc**: `http://localhost:8000/api/v1/redoc`

---

## Print & Export (REQ-032)

Alle Print-Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{slug}/print/` und erfordern ein gültiges JWT-Token. Die Zugriffsrechte entsprechen den Berechtigungen der zugrundeliegenden Daten (REQ-024 RBAC) — wer einen Nährstoffplan lesen darf, darf ihn auch drucken.

**Gemeinsame Query-Parameter (alle Endpunkte):**

| Parameter | Typ | Standard | Werte |
|-----------|-----|---------|-------|
| `locale` | string | `de` | `de`, `en` |
| `format` | string | `pdf` | `pdf`, `csv` (nur bei tabellarischen Templates) |

### Nährstoffplan-PDF

Exportiert einen vollständigen Nährstoffplan als PDF inklusive Phasen-Tabelle, Mischanleitungen, Wasser-Konfiguration und CalMag/Flushing-Hinweisen.

```
GET /api/v1/t/{slug}/print/nutrient-plan/{plan_key}
```

**Pfad-Parameter:**

| Parameter | Beschreibung |
|-----------|-------------|
| `slug` | Mandanten-Slug |
| `plan_key` | ArangoDB-Key des NutrientPlan-Dokuments |

**Response:** `application/pdf` mit `Content-Disposition: attachment; filename="naehrstoffplan-{plan_key}.pdf"`

**Beispiel:**

```bash
curl -X GET \
  "https://api.example.com/api/v1/t/mein-garten/print/nutrient-plan/nutrient_plans/42?locale=de" \
  -H "Authorization: Bearer <token>" \
  --output naehrstoffplan.pdf
```

---

### Pflege-Checkliste-PDF

Exportiert alle fälligen Pflegeaufgaben für ein bestimmtes Datum als Checkliste mit Checkboxen, gruppiert nach Dringlichkeit (überfällig, heute fällig, demnächst).

```
GET /api/v1/t/{slug}/print/care-checklist
```

**Query-Parameter (zusätzlich zu `locale` und `format`):**

| Parameter | Typ | Standard | Beschreibung |
|-----------|-----|---------|-------------|
| `date` | string (ISO 8601) | Heutiges Datum | Stichtag für fällige Aufgaben, z.B. `2026-04-01` |

**Response:** `application/pdf` mit `Content-Disposition: attachment; filename="pflege-checkliste-{date}.pdf"`

**Beispiel:**

```bash
curl -X GET \
  "https://api.example.com/api/v1/t/mein-garten/print/care-checklist?date=2026-04-15&locale=de" \
  -H "Authorization: Bearer <token>" \
  --output pflege-checkliste.pdf
```

---

### Pflanzen-Infokarten / Etiketten-PDF

Druckt kompakte Infokarten mit QR-Code für eine oder mehrere Pflanzinstanzen. Der QR-Code enthält die Deep-Link-URL zur jeweiligen Pflanze in der App.

```
GET /api/v1/t/{slug}/print/plant-labels
```

**Query-Parameter (zusätzlich zu `locale`):**

| Parameter | Typ | Pflicht | Standard | Beschreibung |
|-----------|-----|---------|---------|-------------|
| `plant_keys` | string | Ja | — | Komma-separierte ArangoDB-Keys der Pflanzinstanzen (mind. 1) |
| `fields` | string | Nein | `name,scientific_name,planted_date` | Komma-separierte Felder auf der Karte |
| `layout` | string | Nein | `grid_2x4` | `single` (A6), `grid_2x4` (8×A4), `grid_3x3` (9×A4) |
| `qr_size_mm` | integer | Nein | `25` | QR-Code-Seitenlänge in mm (min: 20, max: 60) |

**Mögliche Werte für `fields`:**

`name`, `scientific_name`, `family`, `planted_date`, `current_phase`, `location`, `cultivar`, `note`

Der QR-Code ist immer enthalten und kann nicht über `fields` abgewählt werden.

**Response:** `application/pdf` mit `Content-Disposition: attachment; filename="pflanzen-etiketten.pdf"`

**Beispiel — 8 Karten pro A4-Seite mit Pflanzenname, wissenschaftlichem Namen und Pflanzdatum:**

```bash
curl -X GET \
  "https://api.example.com/api/v1/t/mein-garten/print/plant-labels\
?plant_keys=plant_instances/101,plant_instances/102,plant_instances/103\
&fields=name,scientific_name,planted_date,location\
&layout=grid_2x4\
&qr_size_mm=25\
&locale=de" \
  -H "Authorization: Bearer <token>" \
  --output etiketten.pdf
```

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `400` | Ungültige Parameter (z.B. `layout`-Wert unbekannt, `qr_size_mm` außerhalb des Bereichs) |
| `401` | Nicht authentifiziert |
| `403` | Keine Berechtigung für diesen Mandanten oder die Ressource |
| `404` | Plan-Key oder Pflanzinstanz-Key nicht gefunden |
| `422` | Pflichtparameter fehlt (z.B. `plant_keys` bei `/plant-labels`) |

---

### Beet-Historie und Pflegeprotokoll (REQ-053)

Lesende Endpunkte der Beet-Historie. Alle brauchen ein gültiges JWT und stehen jedem Mitglied des Mandanten offen; ein Beet oder Eintrag eines anderen Mandanten antwortet wie ein nicht vorhandener mit `404`.

```
GET    /api/v1/t/{slug}/locations/{key}/history                       # Pflegeeinträge + Pflanzungsereignisse
GET    /api/v1/t/{slug}/locations/{key}/rotation                      # Zeitstrahl je Jahr (Familie, Nährstoffbedarf, Rolle)
GET    /api/v1/t/{slug}/locations/{key}/succession-recommendation     # Folgekultur: nächster Schritt der Fruchtfolge
GET    /api/v1/t/{slug}/sites/{key}/rotation-matrix                   # Fruchtfolge-Matrix: Beete × Jahre eines Standorts
GET    /api/v1/t/{slug}/locations/{key}/soil-analyses                 # Bodenanalysen als Serien je Methode
GET    /api/v1/t/{slug}/locations/{key}/companion-edges               # Mischkultur-Ebene: bewertete Nachbarpaare
GET    /api/v1/t/{slug}/locations/{key}/summary                       # Beetkopf inkl. Nährstoff-Hinweis
POST   /api/v1/t/{slug}/locations/{key}/history/backfill              # Vorjahr nachtragen (ab Rolle grower)
DELETE /api/v1/t/{slug}/locations/{key}/history/backfill/{event_key}  # Nachtrag zurücknehmen
GET    /api/v1/t/{slug}/care-events                                   # Pflegeprotokoll des ganzen Mandanten
```

**`GET …/history`** liefert die gespeicherten Pflegeeinträge des Beets und die aus Pflanzen und Durchläufen **abgeleiteten** Pflanzungsereignisse in einer Liste, neueste zuerst. Jeder Eintrag trägt `kind` (`care_event`, `plant_planted`, `plant_removed`, `run_started`, `run_completed`), `at` und `category` (bei Pflanzungsereignissen `planting` oder `removal`). Bei `care_event` steht der ganze Eintrag in `care_event`. Ein Pflegeeintrag nennt hier wie in `GET /care-events` in `plant_names` die lesbaren Namen seiner Pflanzen (`plant_name`, sonst `instance_id`, in der Reihenfolge von `plant_keys`; eine gelöschte Pflanze fehlt), damit die Liste keine Anfrage je Zeile braucht. `summary` bleibt der gespeicherte Text; die App formuliert eine Positionskorrektur selbst mit dem Pflanzennamen.

| Parameter | Standard | Beschreibung |
|-----------|----------|--------------|
| `category` | – | Nur diese Kategorie (`422` bei unbekannter) |
| `plant_key` | – | Nur Einträge, die diese Pflanze nennen (Durchläufe entfallen) |
| `from`, `to` | – | Zeitraum, einschließlich; `to` vor `from` ergibt `422`. Ein Zeitpunkt ohne Zeitzone gilt als UTC |
| `performed_by` | – | Konto-Schlüssel eines Mitglieds. Rolle `viewer`/`grower`: nur das eigene Konto (`403` sonst); `lead` und der Bereich `management`: jedes Mitglied. Der Marker `_anonymized` ist nicht filterbar (`422`). Pflanzungsereignisse haben keine ausführende Person und entfallen |
| `include_corrections` | `false` | Auch ersetzte Einträge und `position_corrected` |
| `offset`, `limit` | `0`, `50` | Seite; `limit` höchstens 200 |

**`GET …/soil-analyses`** liefert die Messwerte der `soil_analysis`-Pflegeeinträge des Beetes als **Serien je Parameter und Methode** (`ec` nach `ec_method`, `ph` nach `ph_method`, sonst nach `extraction_method`; `unknown` ist eine eigene Methode). Ein Methodenwechsel steht in `method_changes`. Werte verschiedener Methoden werden nie zusammengeführt, verglichen oder umgerechnet. Filter: `parameter`, `from`, `to`; `limit` (1 bis 500, Standard 200) begrenzt die Zahl der Analysen, `truncated` sagt, ob ältere ausgelassen wurden. Eine Gehaltsklasse (`content_class`, A bis E) erscheint nur, wenn sie ein Labor nach der CAL-Methode angegeben hat; sie wird nie berechnet. Beim Anlegen einer `soil_analysis` schreibt der Server die neuesten Werte (`ph`, `ec_ms_cm`, `humus_percent`, `caco3_percent`, jeweils mit Methode, und `last_analysis_at`) in derselben Transaktion ins Bodenprofil, aber nur, wenn die Analyse neuer ist als `last_analysis_at`; Werte in einer anderen als der Profileinheit (`pH`, `mS/cm` = `dS/m`, `%`) werden nicht übernommen und nie umgerechnet. Ein Leitfähigkeitswert verlangt seine `ec_method` (`422` ohne). `liming_hint` (`status` = `likely`, `not_indicated` oder `not_assessable`, dazu `reason`) ist der Hinweis „Kalkung wahrscheinlich sinnvoll“ aus dem aktuellen Bodenprofil: `likely` nur bei `growing_medium_kind = native_soil`, bekannter `soil_texture`, `ph_method = cacl2` und `ph` unter dem angegebenen `target_ph`; sonst nennt `reason` die erste fehlende Voraussetzung (`no_ph`, `not_native_soil`, `ph_method_not_cacl2`, `texture_unknown`, `no_target_ph`). Eine Kalkmenge gibt es nicht. <!-- REQ-053 GP-FR-122 -->

**`GET …/summary`** liefert den Kopf der Beetansicht (Fläche, Status, Zähler, letzte Pflege). Für ein Beet (`is_bed = true`) trägt er `nutrient_hint`, sonst `null`: `state` (`ok`, `check`, `likely_deficit` oder `insufficient_data`), `confidence` (`low`, `medium`, `high`), `reasons[]` (Begründungscodes, entscheidende zuerst, z. B. `thresholds_without_source`, `feeding_overdue`, `k_class_low`, `preceding_nitrogen_fixer`, `standing_nitrogen_fixer`, `bark_mulch_n_binding`, `p_or_k_class_high`, `species_not_readable`, `check_salt_content`), `compost_and_p_withheld`, `withheld_source` und `sources[]`. Der Hinweis enthält nie eine Zahl oder Düngemenge. Jede Schwelle wirkt nur mit Wert und Quelle; ausgeliefert hat keine eine, deshalb antwortet jedes Beet mit `insufficient_data` und `thresholds_without_source`. Einzige ausgelieferte aktive Regel: Steht P oder K laut Labor (CAL) in Klasse D/E, ist `compost_and_p_withheld = true` (Kompost dient dann nicht der Nährstoffversorgung, bleibt aber als Bodenverbesserung möglich) und `withheld_source` nennt die Quelle (R-006). Als N-Gabe zählen `feeding` und `soil_amendment` mit Mist oder Hornspänen, nicht Kompost. `check_salt_content` („Salzgehalt prüfen") erscheint, wenn die Boden-Leitfähigkeit (`ec_ms_cm`) über einem konfigurierten, belegten Salzgrenzwert liegt und mit derselben `ec_method` gemessen wurde, für die der Grenzwert gilt (keine Umrechnung zwischen Methoden, nicht bei mineralischem Substrat). Der Code ändert weder `state` noch eine Menge. Ausgeliefert ist kein Grenzwert hinterlegt, der Code erscheint also erst, wenn jemand einen Wert mit Quelle konfiguriert. Lesbar für jedes Mitglied. <!-- REQ-053 GP-FR-125 -->

### Bodengefahren eines Beets (REQ-054)

Ein Beet trägt seine bestätigten Bodengefahren in `soil_hazards[]`; gelesen werden sie mit dem Standort (`GET …/locations/{key}` und `GET …/locations/{key}/summary`), es gibt keinen eigenen Lese-Endpunkt. `GET …/locations/{key}/summary` sagt in `soil_hazard_scope`, welche Bodengefahren der Standort annimmt: `all` (Beet), `juglone_only` (Fläche ohne Beettyp), `container` (Gefäß) oder `hydroponic` (eigene oder geerbte Hydrokultur). <!-- REQ-054 §5.2, AP-API-012 -->

```
POST   /api/v1/t/{slug}/locations/{key}/soil-hazards                  # Bodengefahr eintragen oder aus einem Ausfall übernehmen (ab Rolle grower)
DELETE /api/v1/t/{slug}/locations/{key}/soil-hazards/{hazard}         # Bodengefahr entfernen (nur Rolle lead)
```

Jeder Eintrag in `soil_hazards[]` trägt `hazard` (`clubroot`, `cyst_nematode`, `root_knot_nematode`, `white_rot`, `pea_root_rot`, `sclerotinia`, `verticillium`, `juglone`), `confirmed_at` (Datum), `source` (`lab_test`, `advisory_service`, `clear_symptoms` – eine Kategorie, keine Person) und, beim Lesen aus der Wissenstabelle aufgelöst, `pathogens`, `soft`, `hosts[]` und `non_hosts[]` (je `level` = `family`/`genus`/`species`, `name`, `evidence_status`). Gespeichert wird nur der Schlüssel, Datum und Quelle.

**`POST …/soil-hazards`** nimmt entweder `hazard`, `confirmed_at` und `source` (von Hand) oder `plant_key` allein (die bestätigte Ursache einer eingegangenen Pflanze dieses Beets; Erreger, Tag des Ausfalls und Quelle liest der Server aus dem gespeicherten Ausfall). Antwort `201` mit `location_key`, `changed: true` und `soil_hazards[]`; ändert der Eintrag nichts, `200` mit `changed: false`. `confirmed_at` liegt zwischen 1900-01-01 und heute (`soil_hazard.confirmed_too_early` bzw. `soil_hazard.confirmed_in_future`). Ein Beet trägt jede Bodengefahr einmal: Eine spätere Bestätigung ersetzt die gespeicherte, eine frühere ändert nichts. `juglone` steht an jedem Standort, der kein Gefäß ist (auch Garten, Zone, Gewächshaus), alle übrigen Hazards nur an einem Beet. `422` mit `soil_hazard.container` (Kübel, Zelt, Regal, Topfgruppe), `soil_hazard.not_a_bed` (ein anderer Hazard als `juglone` an einem Standort ohne Beettyp), `soil_hazard.hydroponic` (wirksames `irrigation_system` `hydro`, `nft`, `ebb_flow`: das eigene, bei `manual` das des nächsten übergeordneten Standorts mit einem anderen Wert; an einem Beettyp zählt nur der eigene Wert), `soil_hazard.confirmed_in_future`, `soil_hazard.plant_not_in_bed` oder `soil_hazard.loss_not_confirmed` (kein bodenbürtiger Ausfall, kein oder kein bestätigter Erreger, oder `juglone`, das nur von Hand eingetragen wird). **`DELETE …/soil-hazards/{hazard}`** antwortet `204` und schreibt in derselben Transaktion eine Zeile ins Plan-Änderungsprotokoll (`GET /sites/{key}/plan/audit`: `op` `delete`, `entity` `soil_hazard`, `key` = Standort, `summary` = `"{hazard} confirmed {confirmed_at}"`, Bearbeiter als Anzeigename); `404`, wenn das Beet die Bodengefahr nicht trägt (dann keine Zeile). Ein Beet eines anderen Mandanten antwortet in beiden Fällen wie ein nicht vorhandenes mit `404`.

**`POST …/plant-instances/{key}/remove`** antwortet nach einem bodenbürtigen Ausfall zusätzlich mit `soil_hazard_follow_up`: `kind = offer` mit `location_key`, `hazard`, `confirmed_at` und `source`, wenn der Erreger bestätigt und übernehmbar ist (geschrieben wird erst mit `POST …/soil-hazards` und `plant_key`), oder `kind = clean_system` an einem Hydrokultur-Standort; sonst `null`. <!-- REQ-053 §11.3a Nr. 5 -->

**`GET …/companion-edges`** liefert die Mischkultur-Ebene des Beetes: je benachbartem Paar von Pflanzplätzen (`adjacent_to`), in dem **beide** Plätze eine Art tragen, eine bewertete Verbindung. Eine Art zählt, wenn dort eine Pflanze steht oder ein laufender Pflanzdurchlauf sie dort plant, also dieselbe Menge wie bei `POST …/validate-planting`. `status` ist `compatible`, `incompatible` oder `unknown` und folgt derselben Regel wie der Pflanzdialog: Eine Unverträglichkeit gewinnt, sonst gilt eine Verträglichkeit mit ihrem `score`, sonst ist die Beziehung unbekannt. Stehen mehrere Arten auf einem Platz, gewinnt die stärkste Aussage. `reason_code` (`companion.incompatible`, `companion.compatible`, `companion.unknown`) ist der Schlüssel für die Anzeige, `reason` der hinterlegte Grund einer Unverträglichkeit, `deciding` nennt die beiden ausschlaggebenden Arten. `slot_a` und `slot_b` tragen `slot_key`, `species_keys` und `position` (`{x, y}` in Plankoordinaten in Metern, `null` ohne Geometrie). Die Arbeit ist begrenzt: Bewertet werden höchstens 2000 Paare (die ersten nach Platz-Schlüsseln) und höchstens 8 Arten je Platz (`species_truncated` ist `true`, wenn ein Platz mehr trägt). Von den bewerteten Paaren kommen höchstens 500 zurück, zuerst `incompatible`, dann `compatible`, dann `unknown`, jeweils nach Platz-Schlüsseln. `total` nennt alle Paare genau, `truncated` ist `true`, wenn Paare fehlen. Hat ein Beet mehr als 2000 belegte Paare, werden die Paare jenseits dieses Fensters nicht bewertet, gleich welchen Status sie hätten. <!-- REQ-053 GP-FR-134 -->

**`GET …/rotation`** liefert je Jahr die Familien, die im Beet standen (`family_key`, `family_name`, `nutrient_demand`, `plan_role`, `source` = `plant` oder `backfill`). `years` ist standardmäßig `max(Anbaupause der beteiligten Familien, 5)`, höchstens 10 (`422` darüber).

**`GET /sites/{key}/rotation-matrix`** legt diese Zeitstrahlen aller Beete eines Standorts nebeneinander: `columns` sind die Jahre, je Beet steht in `cells` für jedes Jahr dieselbe Liste wie in `GET …/rotation` desselben Beetes (Familie, `nutrient_demand`, `plan_role`, Saison). `years` wie oben (1 bis 10); der Standard wird aus den Beeten der Seite gelesen, sende beim Weiterblättern das `years` der ersten Antwort mit. Die Beete stehen nach Name, höchstens 500, seitenweise über `offset`/`limit` (`limit` höchstens 200); `total` ist die Zahl der gelesenen Beete (nach der Grenze von 500, die Basis zum Blättern), `truncated` ist `true`, wenn der Standort mehr als 500 Beete hat und der Rest fehlt. Ein Beet ohne Fruchtfolge-Prüfung steht mit `rotation_applicable: false` und dem Grund in `not_applicable_reason` darin, Jahre vor `rotation_reset_at` fehlen. Nach dem laufenden Jahr folgen zwei künftige Jahre: Dort und im laufenden Jahr stehen die noch geplanten Pflanzdurchläufe am Beet mit `source: planned` (nach ihrem Zeitfenster `planned_from`/`planned_until`), aber nie in einem Jahr, in dem in derselben Saison schon etwas stand. `GET …/rotation` zeigt keine Pläne. Lesbar für jedes Mitglied; das Budget ist `RATE_LIMIT_PLAN_EXPORT` je Konto. <!-- REQ-053 GP-FR-135 -->

**`POST …/locations/{key}/validate-planting` beim Nachpflanzen.** Optional nimmt der Aufruf `replant_of_plant_key`, den Schlüssel der Pflanze, die ersetzt wird. Dann zählt diese Pflanze nicht mehr als „Familie stand dieses Jahr hier", und ein Restbefund hängt an ihrer Ausfallursache: `rotation.replant_after_biotic_failure` (Warnung) bei Krankheit oder Schädlingen, `rotation.replant_cause_unknown` (Info) bei unbekannter oder fehlender Ursache, nichts bei Frost, Hitze, Trockenheit, Staunässe, Vernachlässigung oder mechanischem Schaden. Die Einträge in `rotation[]` tragen `termination_cause`. Ein Schlüssel, der unbekannt ist, zu einem anderen Beet oder Mandanten gehört oder zu einer Pflanze, die dieses Jahr nicht eingegangen ist, wird ohne Fehler ignoriert; nach einem erfassten Bodenwechsel (`rotation_reset_at`) entfällt der Befund. <!-- REQ-053 §11.3, GP-FR-131 -->

**Anbaufenster und Ursachenklasse beim Nachpflanzen** (#2888 F-21). Liegt der Aufruf innerhalb des Anbaufensters der ersetzten Pflanze (`planted_on` plus `days_to_maturity` ihrer Sorte), zählt sie in keinem Jahr als Vorkultur; ohne Sorte mit Kulturdauer gilt das Kalenderjahr ihres Ausfalls, und eine Pflanze, die länger als ihr Fenster stand, lässt nur das Jahr des Ausfalls aus. Trägt der Ausfall eine Ursachenklasse, folgt der Restbefund ihr: `rotation.replant_foliar_disease` (Info) bei `disease_foliar`, `rotation.replant_soil_borne` (Warnung) bei `pest_soil`/`disease_soil` ohne bestätigten Erreger am Beet und ohne erneuertes Substrat nach dem Ausfall, `rotation.replant_cause_unknown` (Info) bei `unknown`, nichts bei `abiotic`, `mechanical`, `pest_foliar`; der Befund trägt `failure_cause_class`. <!-- REQ-053 §11.3a Nr. 3–4 -->

**Bodengefahren in `validate-planting`** (#2888 F-21). Je Bodengefahr des Beets und der übergeordneten Standorte derselben Site (bis zum ersten Gefäß), deren Wirt die Art ist (feinste Ebene: Art vor Gattung vor Familie, Nichtwirte ausgenommen), steht in `rotation[]` ein Befund: `soil_hazard.pause` (Warnung, `hazard_until` = Ende der 3/3-belegten Anbaupause), `soil_hazard.no_evidenced_pause` (Warnung ohne Zeitangabe), `soil_hazard.residual` (Info, `hazard_until` = Ende der belegten Überdauerung oder `null`), `soil_hazard.soft` (Info, weiche Gefahr) und `soil_hazard.uncertain_host` (Info, Wirt unter 3/3). Felder: `hazard`, `hazard_confirmed_at`, `hazard_stage` (`pause`, `no_evidenced_pause`, `residual`), `hazard_until`, `host_level`, `host_name`, bei einer geerbten Gefahr `hazard_location_key` und `hazard_location_name` (sonst `null`). Ein Beet mit eigenem `manual` unter Hydrokultur prüft seine eigenen und die geerbten Gefahren (REQ-053 v1.63); `juglone` hebt `substrate_replaced_on` nie auf. Die Befunde kommen auch bei `rotation_applicable: false` und heben dann `severity`; für `planter`, `tent`, `shelf`, `container` und Standorte mit eigenem Hydro-Wert gibt es keine; ein Beet, das Hydrokultur nur erbt, meldet eigene und geerbte Gefahren. Eine Bodengefahr, die vor `soil_profile.substrate_replaced_on` bestätigt wurde, meldet nichts. `substrate_replaced_on` setzt du mit `PATCH …/locations/{key}` im `soil_profile` (ein Tag nach heute ist `422`). <!-- REQ-053 §11.3a Nr. 6–7, GP-FR-193 -->

**`GET …/succession-recommendation`** schlägt Familien und Arten für das nächste Jahr vor, **nur die Reihenfolge, nie eine Menge**. Der Schritt nach dem letzten erfassten Jahr folgt dem Kreis Starkzehrer → Mittelzehrer → Schwachzehrer → Gründüngung oder Brache → Starkzehrer (`target`); Kandidaten sind die in der Fruchtfolge hinterlegten Nachfolger der Familien dieses Jahres (`families[]` mit Arten, höchstens 20), ohne die Familien, deren Anbaupause im Beet noch läuft (`held_back[]`). Eine Art erscheint nur, wenn ihr Nährstoffbedarf gespeichert ist; es gibt keinen Standardwert. `status` erklärt eine leere Liste: `no_history`, `demand_unknown`, `no_successor_data`, `no_matching_species` oder `not_applicable` (Fruchtfolge-Prüfung aus, Grund in `not_applicable_reason`). `previous` nennt das Jahr, auf dem die Empfehlung beruht. Lesbar für jedes Mitglied. <!-- REQ-053 GP-FR-133 -->

**`POST …/history/backfill`** nimmt `{year, season?, species_key?, family_key?, plan_role}`. `year` liegt zwischen dem laufenden Jahr minus 10 und minus 1 (`422 backfill.year_out_of_range`). Eine Art bestimmt ihre Familie; eine abweichende `family_key` ergibt `422 backfill.family_mismatch`. Nur eine Brache (`plan_role: fallow`) braucht keine Familie. Der Server schreibt den Pflegeeintrag selbst; den `trigger` kann der Client nicht setzen.

**`GET /care-events`** ist das Pflegeprotokoll des ganzen Mandanten mit denselben Filtern plus `location_key` und `include_superseded`. Ohne Zeitraum, Beet- und Pflanzenfilter zeigt es die letzten 90 Tage.

**`GET /care-events?format=csv`** liefert dieselben Einträge (mit denselben Filtern und denselben Rollenregeln) als Datei statt als eine Seite JSON: UTF-8 mit BOM, RFC-4180-Quoting, ein Anzeigename statt eines Konto-Schlüssels. Zellen, die mit `=`, `+`, `-`, `@`, Tab oder CR beginnen, bekommen ein vorangestelltes `'`, damit eine Tabellenkalkulation sie nicht als Formel ausführt. `delimiter=semicolon` ist die Excel-Variante für Sprachen mit Dezimalkomma. `offset` und `limit` gelten nicht; mehr als 50 000 Zeilen sind `422 export.too_many_rows` (grenze nach Beet, Pflanze, Kategorie oder Zeitraum ein). Das Budget ist `RATE_LIMIT_CARE_EVENTS_EXPORT` je Konto; die JSON-Liste zählt nicht dagegen. <!-- REQ-053 GP-FR-104 -->

**`GET /api/v1/t/{slug}/locations?site_key=…&format=csv`** liefert die Beetliste eines Standorts als Datei statt als JSON (nur Beete, sortiert nach Name; `is_bed=false` ist `422 export.beds_only`; UTF-8 mit BOM, Zellen mit Formelzeichen am Anfang werden wie beim Pflegeprotokoll entschärft). Wie beim Pflegeprotokoll stehen in der Kopfzeile die Spalten-IDs (`name`, `area_m2`, `assigned_to` …) und in Aufzählungsfeldern die Werte der API (`active`, `loam`, `full_sun` …); nur Typ und Bewässerungszone erscheinen mit ihrem Namen. `columns` ist eine kommagetrennte Auswahl (Standard: `name,type,area_m2,status,soil_texture,irrigation_zone,active_plants`; dazu wählbar die Standortmerkmale); ein unbekannter Name ist `422 export.unknown_column`, eine leere Auswahl `422 export.no_columns`. `include_assignment=true` (Standard `false`) hängt die Spalte `assigned_to` mit den Anzeigenamen der zugewiesenen Mitglieder an. `delimiter=semicolon` ist die Excel-Variante (Semikolon, Dezimalkomma), `locale=de|en` wählt die Sprache der Typnamen. Mehr als 2 000 Beete sind `422 export.too_many_rows`. Es gelten die Budgets der Gartenplan-Exporte, `RATE_LIMIT_PLAN_EXPORT` je Konto und `RATE_LIMIT_PLAN_EXPORT_TENANT` je Mandant, beide nur für `format=csv`; die JSON-Liste zählt nicht dagegen. <!-- REQ-053 GP-FR-145, GP-FR-175 -->

---

### Beetfotos (REQ-053)

Fotos eines Beetes mit einem Titelbild. Ein Foto ist eine Datei der Kategorie `location`, die du vorher mit `POST /api/v1/t/{slug}/attachments` (`category=location`) hochlädst; beim Hochladen werden EXIF- und GPS-Daten entfernt. Ein Beet oder Foto eines anderen Mandanten antwortet wie ein nicht vorhandenes mit `404`.

```
GET    /api/v1/t/{slug}/locations/{key}/photos                   # Fotos des Beetes, neueste zuerst (jedes Mitglied)
POST   /api/v1/t/{slug}/locations/{key}/photos                   # Foto verknüpfen (ab Rolle grower)
PUT    /api/v1/t/{slug}/locations/{key}/photos/cover             # Titelbild wählen oder mit null entfernen (ab grower)
DELETE /api/v1/t/{slug}/locations/{key}/photos/{attachment_id}   # Foto entfernen (eigenes ab grower, fremdes nur lead)
```

Alle vier antworten mit `{location_key, cover_photo_ref, photos[], max_photos}`. Ein Eintrag in `photos` trägt `attachment_id`, `uri`, `thumbnail_uris`, `mime_type`, `byte_size`, `caption`, `taken_on`, `created_at`, `is_cover` und `can_remove` (ob du dieses Foto entfernen darfst). Ein Beet hat höchstens 50 Fotos (`max_photos`).

| Fehler | Bedeutung |
|--------|-----------|
| `422 reference.not_found` | `attachment_id` ist kein Beetfoto deines Gartens (fremder Mandant, andere Kategorie oder nicht vorhanden) |
| `422 location.photo_limit_reached` | Das Beet hat schon 50 Fotos |
| `422 location.cover_not_a_photo` | Das Titelbild ist keins der Fotos dieses Beetes |
| `403` | Rolle zu niedrig, oder das Foto eines anderen Mitglieds ohne Rolle `lead` |

Das erste Foto wird automatisch Titelbild; entfernst du das Titelbild, wird das neueste verbliebene Foto zum Titelbild (beim letzten Foto ist danach keins gesetzt). `GET /locations/{key}` und die Beetliste nennen das Titelbild in `cover_photo_ref`. Ein entferntes Foto wird gelöscht, sofern kein anderes Beet, keine Galerie und keine Aufgabe es noch zeigt. Löschst du ein Beet oder einen Standort, gehen seine Fotos auf dieselbe Weise mit. Fotos sind nie Teil der JSON-Sicherung des Gartenplans; eine Datei, deren Beete `photo_refs` oder `cover_photo_ref` enthalten, lehnt der Import mit `422 import.unknown_keys` ab. <!-- REQ-053 GP-FR-051 -->

---

### Vorgeschlagene Aufgaben annehmen oder verwerfen (REQ-053)

Eine vorgeschlagene Aufgabe ist eine offene Aufgabe mit `suggested = true`; `suggestion_reason` nennt den Grund. Beide Endpunkte brauchen ab Rolle `grower` (`viewer` → `403`), schreiben nichts außer der Aufgabe selbst und antworten mit der geänderten Aufgabe (`TaskResponse`).

```
POST /api/v1/t/{slug}/tasks/{key}/accept-suggestion    # wird zur normalen offenen Aufgabe
POST /api/v1/t/{slug}/tasks/{key}/dismiss-suggestion   # schließt den Vorschlag als skipped
```

**`accept-suggestion`** setzt `suggested = false` und leert `suggestion_reason`; Status, Fälligkeit und alles andere bleiben. Wer den Vorschlag gemacht hat, steht weiter in `origin` und `source`.

**`dismiss-suggestion`** nimmt den optionalen Body `{"reason": "…"}` (höchstens 500 Zeichen, weitere Felder → `422`) und setzt `status = skipped`, `completed_at` auf den Zeitpunkt des Schließens und `completion_notes` auf den Grund. `suggested` bleibt `true`: Der Vorschlag wurde nie angenommen, und alle Ansichten, die Vorschläge ausblenden, blenden ihn weiter aus. Es entsteht kein Pflegeeintrag, keine Benachrichtigung, und die Aufgabe zählt nicht als erledigt. `POST …/tasks/{key}/reopen` holt einen verworfenen Vorschlag zurück.

Die Prüfung und das Schreiben sind eine Anweisung: Haben zwei Personen gleichzeitig entschieden, gewinnt eine, die andere bekommt `409`.

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `403` | `FORBIDDEN` | Rolle `viewer` |
| `404` | `ENTITY_NOT_FOUND` | Aufgabe nicht gefunden (oder nicht in diesem Mandanten) |
| `409` | `task.not_a_suggestion` | Die Aufgabe ist kein Vorschlag (mehr), etwa weil sie schon angenommen wurde |
| `409` | `task.suggestion_closed` | Nur beim Verwerfen: Der Vorschlag ist schon geschlossen (erledigt, übersprungen oder verworfen) |
| `409` | `WRITE_CONFLICT` | Ein gleichzeitiger Schreibvorgang auf dieselbe Aufgabe; erneut versuchen |

### Gepufferte Schreibvorgänge: `client_event_id`

Ein Client, der Schreibvorgänge offline zwischenspeichert, schickt jeden mit einer eigenen `client_event_id` (UUID), damit eine Wiederholung nie ein zweites Objekt anlegt. Fünf Routen nehmen sie an: `POST /care-events` und `POST /tasks/{key}/complete` im Body, `POST /tasks/batch/status` einmal für den ganzen Stapel (jede Aufgabe bekommt daraus eine eigene ID) und die Foto-Uploads `POST /attachments` und `POST /plant-instances/{key}/photos` als Formularfeld. Die ID ist je Mandant eindeutig.

Auch das Bestätigen eines ganzen Durchlaufs nimmt sie im Body an: `POST /watering-events/confirm`, `POST /watering-events/quick-confirm` und die Gegenstücke unter `/watering-logs`. Dort antwortet die Wiederholung mit `201` und demselben Inhalt wie die erste Anfrage. Durchlauf, Datum oder Aufgabe, Kanal, Mengen, Messwerte, Dünger und Route gehören zur Anfrage: Weicht davon etwas ab, gibt es `409 client_event.payload_mismatch`, und nichts wird gespeichert. `confirm` ohne weitere Angaben und `quick-confirm` sind dieselbe Anfrage. Die Kennung gilt, solange das Gießen gespeichert ist; nach dem Löschen eines Gießprotokolls noch 395 Tage (`404 client_event.deleted`).

Die erste Anfrage antwortet wie bisher (`201` für einen neuen Pflegeeintrag). Schickst du dieselbe ID noch einmal, antwortet die API mit `200` und dem Objekt der ersten Anfrage und schreibt nichts; eine erledigte Aufgabe bleibt erledigt, auch wenn sie zwischendurch wieder geöffnet wurde. Zwei gleichzeitige Anfragen mit derselben ID legen genau ein Objekt an. Ein Pflegeeintrag zeigt seine `client_event_id` nur dem Mitglied, das ihn geschrieben hat. Hast du gelöscht, was eine Anfrage angelegt hat (ein Foto, eine Aufgabe), legt eine spätere Wiederholung mit derselben ID nichts an und antwortet mit `404 client_event.deleted`; verwirf dann den gepufferten Eintrag.

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `409` | `client_event.payload_mismatch` | Die ID wurde schon für eine andere Anfrage verwendet (andere Aufgabe, Pflanze, Datei, Kategorie, anderes Gießen oder anderes Mitglied) |
| `409` | `task.already_closed` | Die Aufgabe ist schon erledigt oder übersprungen (vorher: `422 VALIDATION_ERROR`) |
| `404` | `task.missing` | Die Aufgabe wurde gelöscht oder gehört nicht zu diesem Mandanten (vorher: `404 ENTITY_NOT_FOUND`) |
| `404` | `client_event.deleted` | Was diese ID angelegt hat, wurde inzwischen gelöscht; nichts wurde geschrieben |

Im Stapel steht eine schon geschlossene Aufgabe unter `failed` mit ihrem `code`, ebenso eine Aufgabe, die dieser Stapel erledigt hat und die seitdem gelöscht wurde (`client_event.deleted`, nie ein `404` für den ganzen Stapel); eine wiederholte steht unter `succeeded`.

!!! warning "Noch nicht implementiert: Vorschläge erzeugen"
    Bisher legt Kamerplanter selbst keine Aufgaben mit `suggested = true` an. Die Endpunkte sind bereit, haben in einer laufenden Installation aber erst etwas zu entscheiden, wenn eine spätere Version Vorschläge erzeugt. <!-- REQ-053 GP-FR-086, GP-API-040 -->

---

### Mischkultur in einem Schritt anlegen (REQ-053)

`POST /api/v1/t/{slug}/planting-runs/mixed-culture` legt für jede Art einer Mischkultur einen eigenen Durchlauf auf demselben Beet an, alle in einem Schritt (ab Rolle `grower`). Jeder Eintrag in `runs[]` trägt in `entry.row_assignment` die Reihen (ab 0 gezählt), die seine Art belegt. Jede Reihe gehört genau einer Art: Überschneiden sich die Reihen zweier Einträge, antwortet die API mit `422`, bevor etwas gespeichert wird. Es zählen nur Einträge mit einer Reihen-Anordnung (`grid`, `rows`, `triangular`) und einem `row_assignment`; Fläche (`zone`), freie Positionen (`free`) und Einträge ohne Anordnung belegen keine Reihen. Der Fehler nennt in `details[0].conflicts` die Paare als `{"runs": [i, j], "rows": [...], "rows_total": n}` (Positionen in `runs[]`, die gemeinsamen Reihen aufsteigend und ihre Zahl), höchstens 20 Paare mit je höchstens 50 Reihen; `details[0].pairs_total` nennt die Zahl aller Paare, `details[0].truncated` ist `true`, wenn etwas gekürzt wurde. `details[0].field` zeigt auf den späteren Eintrag des ersten Paars.

!!! note "Grenze der Prüfung"
    Der Reihenindex bezieht sich auf das Reihenraster des jeweiligen Eintrags (`row_spacing_cm`, `row_direction`, Randabstände). Haben zwei Einträge verschiedene Raster, können ihre Pflanzen trotz disjunkter Indizes an derselben Stelle stehen. Der Pflanzdialog legt alle Arten auf ein gemeinsames Raster; wer die API direkt nutzt, sendet für alle Einträge dieselben Reiheneinstellungen.

**Fehlercodes:**

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `403` | `FORBIDDEN` | Rolle `viewer` |
| `404` | `ENTITY_NOT_FOUND` | Beet nicht gefunden (oder nicht in diesem Mandanten) |
| `422` | `layout.row_assignment_overlap` | Zwei Einträge mit Reihen-Anordnung beanspruchen denselben Reihenindex (gleiches Raster vorausgesetzt, siehe oben) |
| `422` | `layout.spacing_required`, `layout.too_many_positions`, `plan.quota_exceeded` | Die Anordnung einer Art lässt sich nicht berechnen oder sprengt eine Grenze |
| `422` | `VALIDATION_ERROR` mit `reference.not_found` | Eine Art oder Sorte gibt es nicht oder sie gehört einem anderen Mandanten |

---

### Fruchtfolge-Prüfung je Beet schalten (REQ-053)

`PATCH /api/v1/t/{slug}/locations/{key}` (ab Rolle `grower`) nimmt zwei Felder für die Fruchtfolge-Prüfung, die `POST …/locations/{key}/validate-planting` und `GET …/locations/{key}/rotation` auswerten:

| Feld | Werte | Bedeutung |
|------|-------|-----------|
| `rotation_enabled` | `true`, `false`, `null` | `true` schaltet die Prüfung für dieses Beet ein, auch für Töpfe (`planter`), Zelte (`tent`) und Regale (`shelf`), bei denen sie sonst aus ist. `false` schaltet sie aus. `null` (Standard) folgt dem Standorttyp |
| `rotation_exempt` | `true`, `false` | Dauerkultur (Spargel, Beerensträucher): die Prüfung ist aus, was immer `rotation_enabled` sagt. `null` ist nicht erlaubt |

Ist die Prüfung aus, antworten beide Routen mit `rotation_applicable: false` und dem Grund in `not_applicable_reason`: `rotation.not_applicable.rotation_exempt`, `rotation.not_applicable.disabled` (vom Beet ausgeschaltet) oder `rotation.not_applicable.container` (Topf, Zelt, Regal ohne Schalter). Beide Felder stehen auch in der JSON-Sicherung des Gartenplans; eine ältere Datei ohne sie ergibt ein Beet, das nicht ausgenommen ist und dem Standorttyp folgt. Beide müssen in der Datei JSON-Booleans sein (`"yes"` oder `1` ergibt `validation.invalid`), und ein Beet mit beiden auf `true` weist der Import mit `import.rotation_exempt_and_enabled` zurück.

Der Schalter gilt auch für die Prüfung je Pflanzplatz: Ist die Prüfung für ein Beet aus, lehnen `POST …/plant-instances` mit `slot_key` und `POST …/planting-runs/{key}/create-plants` eine Pflanzung in diesem Beet nicht mehr mit `ROTATION_VIOLATION` ab, und `POST …/plant-instances/slots/{slot_key}/validate-planting` meldet sie als zulässig.

**Ein Pflanzplatz, eine Pflanze.** `POST …/plant-instances` mit dem `slot_key` eines Pflanzplatzes der Rolle `position` lehnt eine zweite Pflanze mit **409** ab: `slot.occupied`, wenn dort schon eine Pflanze des Mandanten steht (`removed_on` leer), und `slot.already_planned` mit `conflicting_run_key`, `overlap_from` und `overlap_until`, wenn ein laufender oder geplanter Pflanzlauf den Platz für ein Zeitfenster reserviert, das noch nicht vorbei ist. Beide stehen in `details[0]` mit `field: "slot_key"`. Reihen und Flächen (`row`, `zone`) nehmen weiter mehrere Pflanzen auf. Die Prüfung liest vor dem Schreiben; zwei gleichzeitige Anfragen auf denselben Platz können sie beide passieren, wie beim Anlegen der Pflanzen eines Pflanzlaufs. <!-- REQ-053 V-25, GP-UX-071 -->

**Fehlercodes:**

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `403` | `FORBIDDEN` | Rolle `viewer` |
| `404` | `ENTITY_NOT_FOUND` | Beet nicht gefunden (oder nicht in diesem Mandanten) |
| `422` | `patch.rotation_exempt_and_enabled` | Nach der Änderung wären `rotation_exempt` und `rotation_enabled` beide `true`; zum Ausnehmen eines eingeschalteten Beets `rotation_enabled: null` mitsenden |
| `422` | `VALIDATION_ERROR` | `rotation_exempt: null` oder ein Wert, der kein Boolean ist |

---

### Sonnen- und Erreichbarkeitsschwellen eines Standorts (REQ-053)

`POST /api/v1/t/{slug}/sites` und `PUT /api/v1/t/{slug}/sites/{key}` nehmen zwei optionale Objekte, die festlegen, wo die Sonnenklassen beginnen und wie breit ein Beet sein darf, bevor der Hinweis „schwer erreichbar“ (`bed.reach_too_wide`) erscheint. `GET` liefert immer die wirksamen Werte: die gespeicherten, sonst die Standards. Weggelassen oder `null` heißt beim Ändern „gespeicherten Wert behalten“.

| Feld | Standard | Bedeutung |
|------|----------|-----------|
| `sun_class_thresholds.full_sun_min_hours` | `6` | Volle Sonne ab mehr als so vielen Stunden direkter Sonne am Referenztag |
| `sun_class_thresholds.partial_shade_min_hours` | `3` | Untergrenze Halbschatten |
| `sun_class_thresholds.shade_min_hours` | `2` | Untergrenze Schatten; darunter tiefer Schatten |
| `sun_class_thresholds.reference_month`, `reference_day` | `6`, `21` | Referenztag (21. Juni) |
| `reach_thresholds.both_sides_m` | `1.2` | Höchste Beetbreite bei Zugang von zwei gegenüberliegenden Seiten |
| `reach_thresholds.one_side_m` | `0.6` | Höchste Beetbreite bei Zugang von einer Seite oder unbekanntem Zugang |

Die Stundengrenzen müssen größer als 0 und streng absteigend sein, `one_side_m` darf `both_sides_m` nicht übersteigen; sonst `422`. Kamerplanter berechnet aus den Sonnengrenzen noch nichts, sie bestimmen die Hilfetexte der Sonnenkacheln. Den Zugang eines Beetes liest der Hinweis nur aus seinen Zugangsseiten (`site_conditions.access_sides`), nicht aus angrenzenden Wegen. <!-- REQ-053 GP-FR-164, GP-FR-166 -->

---

### Gartenplan lesen: Bereiche (REQ-053)

`GET /api/v1/t/{slug}/sites/{key}/plan` liefert den ganzen Plan eines Standorts. Zwei Felder sagen, welche Orte **Bereiche** sind (ein Garten, eine Terrasse, ein Balkon, ein Gewächshaus oder ein Zimmer) und welche Beete:

| Feld | Bedeutung |
|------|-----------|
| `area_type_keys` | Alle Ortstypen, die der Plan als Bereich zeichnet, sortiert, auch solche, die auf diesem Plan noch nicht vorkommen. Ein Typ ist ein Bereichstyp, wenn er weder ein Beet ist (`is_bed`) noch ein Pflanzraster trägt (`supports_layout`); Zelt und Regal zählen deshalb nicht dazu. |
| `locations[].is_area` | `true` bei einem Bereich. Bei allen anderen Orten fehlt das Feld. Für einen Bereich hat `bed_status` keine Bedeutung. |
| `bed_type_keys` | Alle Ortstypen mit `is_bed`, sortiert. Damit prüft ein Client die Regel „zwei Beete desselben Elternorts überlappen sich nicht“ (`bed.overlap`) schon vor dem Speichern; der Server prüft sie weiterhin. |
| `locations[].parcel_label` | Feste Parzellennummer des Beets (eine Zeile, höchstens 40 Zeichen). Fehlt, wenn keine gesetzt ist. |

Ein Beet, das ganz in einem Bereich liegt, nennt ihn in `parent_location_key` nur, wenn es nach dem Bereich darin angelegt wurde; ein Endpunkt zum Umhängen bestehender Beete fehlt. Beides sind Ergänzungen, ältere Clients lesen die Antwort unverändert. <!-- REQ-053 §9.5, GP-UX-071, #2913 -->

**Parzellennummer schreiben.** `parcel_label` setzt du mit `PATCH /api/v1/t/{slug}/locations/{key}` oder im Plan-Batch mit `update_fields`; `null` oder ein leerer Text entfernt sie, Leerraum außen wird entfernt. Mehr als 40 Zeichen, ein Zeilenumbruch, ein Steuer- oder Bidi-Zeichen ergeben `422`. `PUT /locations/{key}` lässt den Wert unverändert. Die Beetliste als CSV hat die wählbare Spalte `parcel_label`, die JSON-Sicherung trägt das Feld. <!-- REQ-053 GP-FR-176 -->

**Zwischenspeichern.** `GET …/sites`, `GET …/sites/{key}/plan` und `GET …/locations/{key}/summary` antworten mit `Cache-Control: private, no-cache`: Der Browser darf sie für die Offline-Ansicht behalten, muss aber vor jeder Wiederverwendung beim Server nachfragen. Alle anderen Antworten unter `/api/v1/` tragen `Cache-Control: no-store`, auch eine Fehlerantwort dieser drei. Die App ruft die drei Pfade mit dem Request-Cache-Modus `no-store` ab, damit nur ihr eigener, nach Konto und Garten getrennter Offline-Speicher sie hält und nicht der allgemeine Browser-Cache; `POST /auth/logout` und `/auth/logout-all` antworten zusätzlich mit `Clear-Site-Data: "cache"`. Eigene Clients sollten die drei Pfade ebenso abrufen. <!-- REQ-053 §32.6 Pkt. 13 -->

---

### Gartenplan (PDF, SVG, JSON-Sicherung)

Drei Exporte des Gartenplans eines Standorts (REQ-053). Alle brauchen ein gültiges JWT und stehen jedem Mitglied des Mandanten offen. Ein Standort eines anderen Mandanten antwortet wie ein nicht vorhandener mit `404`. Je Route gelten `RATE_LIMIT_PLAN_EXPORT` Anfragen je Konto (Standard 10 pro Minute) und `RATE_LIMIT_PLAN_EXPORT_TENANT` je Mandant (Standard 30 pro Minute); darüber antwortet die API mit `429` und `Retry-After`.

```
GET /api/v1/t/{slug}/print/garden-plan/{site_key}        # PDF
GET /api/v1/t/{slug}/sites/{key}/plan/render.svg         # SVG-Download
GET /api/v1/t/{slug}/sites/{key}/plan/export             # JSON-Sicherung
```

**Teil-Export der JSON-Sicherung** (GP-FR-172): `scope` ist `site` (Standard), `selection` (genau die in `keys` genannten Beete; ein Gartenobjekt als `object:<key>`) oder `subtree` (die genannten Beete mit allem darunter). `keys` ist eine kommagetrennte Liste, höchstens 100, bei `site` nicht erlaubt. Eine Teil-Datei hat keine Plan-Einstellungen, enthält nur die Zonen ihrer Beete, und Verweise aus der Datei hinaus sind `null`. Ein Schlüssel, den der Standort nicht kennt, ist `404`; `422` bei fehlenden, zu vielen oder ungültigen Schlüsseln (`export.keys_required`, `export.too_many_keys`, `export.keys_not_allowed`, `export.object_key_in_subtree`).

**Query-Parameter von PDF und SVG:**

| Parameter | Standard | Beschreibung |
|-----------|----------|--------------|
| `scale` | `auto` | `auto` oder `1:20`, `1:25`, `1:50`, `1:75`, `1:100`, `1:125`, `1:150`, `1:200`, `1:250`, `1:300`, `1:400`, `1:500`. `auto` nimmt den feinsten Maßstab, bei dem der Plan auf die Seite passt |
| `paper` | `a4` | `a4` oder `a3` |
| `orientation` | `landscape` | `landscape` oder `portrait` |
| `layers` | `beds,objects,plants,labels` | Kommagetrennt: `grid`, `beds`, `objects`, `slots`, `plants`, `labels`. Grenze, Maßstabsleiste, Nordpfeil und Legende werden immer gezeichnet |
| `locale` | `de` | `de` oder `en` |
| `color` | `#2e7d32` | Akzentfarbe der Gartengrenze als `#rrggbb` (das `#` als `%23` senden) |
| `bed_list` | `false` | Nur PDF: zweite Seite mit der Beetliste (Name, Fläche, Status, Sonne) |

Die Antwort trägt `X-Plan-Scale` (zum Beispiel `1:50`). `X-Plan-Suggested-Paper: a3` erscheint, wenn A4 einen gröberen Maßstab als 1:200 bräuchte.

Das PDF enthält keine Mitgliedsnamen, Zuweisungen, Notizen oder Koordinaten. Das SVG nutzt Millimeter im `viewBox` (1 m = 1 000 Einheiten) und kommt als Anhang mit `X-Content-Type-Options: nosniff` und `Content-Security-Policy: default-src 'none'` (das SVG trägt kein `style`-Element und kein `style`-Attribut). Die JSON-Sicherung trägt `schema_version: "1"` mit Planeinstellungen, Standorten, Pflanzplätzen und Gartenobjekten, aber ohne Pflanzen, Aufgaben, Ereignisse oder Kontoverweise.

**Fehlercodes:**

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `404` | `ENTITY_NOT_FOUND` | Standort nicht gefunden (oder nicht in diesem Mandanten) |
| `422` | `plan.empty` | Der Plan hat weder eine Grenze noch etwas Platziertes |
| `422` | `plan.does_not_fit` | Nur PDF: der feste `scale` passt nicht auf das Papier; gröberen Maßstab oder A3 wählen |
| `422` | `VALIDATION_ERROR` | Ein Query-Wert außerhalb der obigen Listen |

---

### Gartenplan importieren (JSON-Sicherung)

Spielt einen Plan aus der obigen JSON-Sicherung zurück (REQ-053). **Nur die Leitung** darf importieren; Gärtner und Betrachter bekommen `403`, bevor die Datei gelesen wird. Ein Standort eines anderen Mandanten antwortet `404`. Die Route erlaubt `RATE_LIMIT_PLAN_IMPORT` Anfragen je Mandant (Standard 3 pro Minute) und einen Body bis 5 MB.

```
POST /api/v1/t/{slug}/sites/{key}/plan/import
```

```json
{
  "mode": "replace",
  "dry_run": true,
  "force": false,
  "confirm_site_name": null,
  "document": { "schema_version": "1", "...": "die Datei aus GET …/plan/export" }
}
```

| Feld | Beschreibung |
|------|--------------|
| `mode` | `replace` ersetzt Standorte und Gartenobjekte der Site durch die der Datei und schreibt vorher den Stand, den es überschreibt, ins Änderungsprotokoll (Snapshot); `merge` fügt nur hinzu |
| `dry_run` | `true` prüft die Datei und antwortet mit dem Bericht; nichts wird geschrieben |
| `force` | Hebt nur die Bedingung auf, dass kein Beet eine aktive Pflanze trägt. Diese Beete und die Standorte darüber bleiben dann stehen |
| `confirm_site_name` | `replace` (kein Dry-Run) verlangt den genauen Namen der Site |
| `target` | `same_site` (Standard), `other_site` oder `other_tenant`: wohin die Datei geht. Schlüssel sind immer neu. Bei den beiden letzten wird ein Verweis, der nicht in der Datei steht, nie gegen den Standort aufgelöst (`null` und `dropped_references[]` mit Grund `outside_file`/`not_found`). `other_tenant` braucht die Leitungsrolle im Ziel-Konto; aus einem anderen Konto wird nichts gelesen |
| `offset_m` | Nur `merge`: `[dx, dy]` in Metern (endlich, höchstens ±1000), auf jede Form der Datei addiert; bei `replace` `422` `import.offset_requires_merge`, bei einem ungültigen Wert `422` |
| `document` | Die Sicherungsdatei |

Die Antwort ist für Dry-Run und ausgeführten Import derselbe Bericht: `would_create`, `would_update` und `would_delete` (Zähler für `locations`, `garden_objects`, `slots`, `plan_settings`; `would_delete.bed_photos` nennt die Fotos der gelöschten Beete, die nach dem Import gelöscht werden, sofern nichts anderes sie noch nennt), `kept_locations`, `dropped_references[]` (`entity`, `key`, `field`, `reason`), `errors[]` (`field`, `code`, `key`), `applied`, `plan_revision`, `snapshot_written`. Ein Dry-Run listet Geometrie- und Grenzverletzungen in `errors[]` mit Status `200`; ein ausgeführter Import mit Fehlern antwortet `422`.

Schlüssel der Datei werden nie übernommen: Jeder Standort, jedes Gartenobjekt und jeder Pflanzplatz bekommt einen neuen Schlüssel. Ein Verweis, der die Datei verlässt, wird nur gegen die Ziel-Site aufgelöst, sonst geleert und in `dropped_references[]` gemeldet. Verknüpfungen zu Home-Assistant-Entitäten und Aktoren werden nie importiert.

Die Frostexposition eines Beets (`frost_exposed` in `locations[]`) steht in der Datei und wird so übernommen, wie sie dort steht; `null` heißt „vom Standorttyp erben“. Fehlt das Feld (eine Datei aus einer älteren Version), leitet der Import es aus `site_conditions.microclimate.frost_risk` ab: `high` wird `true`, `low` wird `false`, alles andere erbt.

Die Regen-Überschreibung eines Beets (`rain_exposed` in `locations[]`) steht ebenfalls in der Datei: `true` oder `false` wird übernommen, `null` heißt „Vorgabe des Standorttyps“. Fehlt das Feld (eine Datei aus einer älteren Version), folgt das Beet nach dem Import seinem Standorttyp. Der Standardwert der Speicherfähigkeit am Standort gehört nicht zur Sicherung.

**Fehlercodes:**

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `403` | `import.forbidden` | Keine Leitung |
| `404` | `ENTITY_NOT_FOUND` | Standort nicht gefunden (oder nicht in diesem Mandanten) |
| `409` | `import.not_empty` | `replace`, solange ein Beet eine aktive Pflanze trägt; Pflanzen entfernen oder `force` senden |
| `409` | `plan.revision_conflict` | Jemand hat den Plan während des Imports gespeichert |
| `413` | `REQUEST_BODY_TOO_LARGE` | Mehr als 5 MB |
| `422` | `import.schema_version_missing`, `import.schema_version_unsupported` | Die Datei ist keine Sicherung einer Version, die diese Installation liest |
| `422` | `import.schema_migration_failed` | Eine ältere Sicherung ließ sich nicht auf die aktuelle Version umwandeln |
| `422` | `import.unknown_keys` | Die Datei enthält Teile auf oberster Ebene, die diese Version nicht kennt (neuere Datei) |
| `422` | `import.site_name_mismatch` | `replace` ohne den genauen Site-Namen |
| `422` | `import.offset_invalid`, `import.offset_requires_merge` | `offset_m` ist nicht endlich oder außerhalb von ±1000 m / gehört nur zu `merge` |
| `422` | `plan.quota_exceeded`, `import.too_deep`, `import.parent_cycle`, `import.duplicate_key`, `import.duplicate_slot_id`, `geometry.invalid`, `geometry.outside_parent`, `bed.overlap`, `slot.outside_bed` | Die Datei verletzt eine Grenze oder Geometrieregel |
| `422` | `import.rotation_exempt_and_enabled` | Ein Beet der Datei ist Dauerkultur (`rotation_exempt: true`) und hat zugleich `rotation_enabled: true`; `details[].field` nennt `locations[i].rotation_enabled` |
| `429` | | Importbudget des Mandanten aufgebraucht; `Retry-After` nennt die Wartezeit |

---

### Frosttermine eines Standorts (REQ-015-A)

`POST /api/v1/t/{slug}/sites` und `PUT /api/v1/t/{slug}/sites/{key}` nehmen `last_frost_date_avg`, `first_frost_date_avg` und `eisheilige_date` als Datum. Nur Tag und Monat zählen, das Jahr ist beliebig. Beim Ändern gilt:

- Schlüssel weggelassen: Der gespeicherte Termin bleibt.
- Datum: Der Termin wird gespeichert, bei geändertem Tag oder Monat mit der Herkunft `manual`.
- `null`: Der Termin wird gelöscht. Letzter und erster Frost fallen auf den Richtwert der Winterhärtezone zurück (Herkunft `zone`), sofern es einen gibt und der Standort vom Typ `outdoor`, `greenhouse` oder `balcony` ist und nicht auf der Südhalbkugel liegt. Bisher behielt `null` den gespeicherten Termin.

Die Antwort nennt die Herkunft in `last_frost_date_source` und `first_frost_date_source`: `manual`, `zone` oder `null` (kein Termin oder unbekannte Herkunft). Im Body wird sie ignoriert.

`GET /api/v1/t/{slug}/calendar/sowing` liefert in `frost_config` zusätzlich `last_frost_source` (`manual`, `zone`, `unknown`, `default` = angenommen), `eisheilige_assumed` und `protected_site`. Ein Eintrag mit `notes: ["sowing_months_before_frost_end"]` hat keinen Auspflanz-Balken, weil seine Direktsaat-Monate vor dem frostsicheren Tag enden.

### Winterhärtezone wählen oder leeren (REQ-039) {#winterhaertezone-waehlen-oder-leeren}

`POST /api/v1/t/{slug}/sites` und `PUT /api/v1/t/{slug}/sites/{key}` nehmen die Zone in `hardiness_zone` oder in `climate_zone`. Beim Anlegen gilt eine Zone in einem der beiden Felder als gewählt: Beide Felder tragen sie, die Herkunft ist `manual`. Beim Ändern gilt:

| Body | Wirkung |
|------|---------|
| `hardiness_zone` mit einer anderen Zone als gespeichert | Diese Zone, Herkunft `manual` |
| `hardiness_zone` wie gespeichert | Zählt als nicht geändert: Zone und Herkunft bleiben, außer `climate_zone` nennt eine neue Zone. Ein leeres `climate_zone` daneben wird nicht beachtet |
| `climate_zone` mit einer anderen Zone (`1a`–`13b`) als gespeichert | Diese Zone, Herkunft `manual` |
| `climate_zone: ""`, bisher nicht leer | Keine Zone mehr |
| `climate_zone: ""` und `hardiness_zone: null` | Keine Zone mehr, auch wenn `climate_zone` schon leer war |
| Beide weggelassen oder wie gespeichert | Zone und Herkunft bleiben. Eine Zone, die bisher nur in `climate_zone` steht, wird als `hardiness_zone` mit der Herkunft `manual` übernommen |
| Ermittelte Zone mit demselben Wert als `manual` festhalten | Zwei Aufrufe: zuerst `climate_zone: ""` mit `hardiness_zone: null`, dann `hardiness_zone` mit der Zone |
| `climate_zone` mit anderem Text | Der Text wird gespeichert und nie zu `hardiness_zone`; die gespeicherte Zone bleibt |

`hardiness_zone` nimmt nur `1a` bis `13b` an, sonst antwortet die API mit `422`. Das gilt auch, wenn ein anderer Wert von früher gespeichert ist und du ihn zurückschickst: Lass das Feld dann weg. Groß- und Kleinschreibung und Leerzeichen am Rand zählen in beiden Feldern nicht.

Ausnahme: Hat der Standort keine `hardiness_zone`, liest die Winterhärte-Ampel den Text in `climate_zone` und erkennt darin auch eine Zonenzahl wie `7` oder `USDA 7b`. Frosttermine verwenden solchen Text nicht.

Eine gewählte Zone füllt leere Frosttermine mit ihrem Richtwert (nur `outdoor`, `greenhouse` und `balcony` auf der Nordhalbkugel) und ersetzt frühere Richtwerte; eingetragene Termine bleiben.

### Bodenwasser-Bilanz: Standardwert und Regen-Überschreibung (REQ-037)

Zwei Felder steuern die Bodenwasser-Bilanz des Gießbedarfs; beide ändert nur die Rolle `lead`. Der Gießbedarf selbst hat keinen eigenen Endpunkt, er fließt über die Pflegeerinnerungen und den Gießmengen-Vorschlag ein.

| Feld | Ressource | Werte | Bedeutung |
|------|-----------|-------|-----------|
| `soil_water_capacity_default_mm_per_dm` | Site (`PUT /api/v1/t/{slug}/sites/{key}`) | Zahl von 1 bis 30 (mm je dm Wurzelraum) oder `null` | Standardwert der nutzbaren Feldkapazität für Beete, deren Substrat und Bodenart keinen Wert liefern. Keine Vorgabe: `null`, bis ein Lead ihn setzt |
| `rain_exposed` | Location | `true`, `false` oder `null` | `null` = es gilt die Vorgabe des Standorttyps (Freiland ja, Gewächshaus und Balkon nein) |

Lässt du den Schlüssel im Body weg, behält die Ressource den gespeicherten Wert. `null` löscht ihn. Eine Anfrage ohne Lead-Rolle, die den Wert ändert, setzt oder löscht, antwortet mit `403`; sendest du den gespeicherten Wert unverändert zurück, bleibt sie erlaubt. Wert außerhalb von 1 bis 30 ist `422`.

### Beetliste aus CSV importieren

Legt Beete aus einer CSV-Datei an. <!-- REQ-053 GP-FR-174 --> **Nur die Leitung** darf importieren; Gärtner und Betrachter bekommen `403`, bevor die Datei gelesen wird. Ein Standort eines anderen Mandanten antwortet `404`, ebenfalls vor dem Lesen. Je Konto gelten `RATE_LIMIT_PLAN_CSV_IMPORT` Anfragen (Standard 10 pro Minute) und gemeinsam je Mandant `RATE_LIMIT_PLAN_CSV_IMPORT_TENANT` (Standard 30 pro Minute).

```
POST /api/v1/t/{slug}/sites/{key}/beds/import-csv?dry_run=true
Content-Type: text/csv
```

Der Body ist die Datei selbst (roh, kein Multipart). Erlaubt sind die Content-Types `text/csv`, `text/plain` und `application/vnd.ms-excel`; jeder andere antwortet `415`. Die Datei ist UTF-8 (ein BOM ist erlaubt), hat `;` als Trenner und höchstens 1 MiB, 500 Zeilen und 100 Spalten. Kopfzeile: `Name;Typ;Breite_m;Länge_m` (auch `Laenge_m`; englisch `name;type;width_m;length_m`), optional `Sonne`/`sun`, `Bodenart`/`soil_texture` und `Zone`/`irrigation_zone`. Zahlen nehmen Dezimalkomma oder -punkt. Ein führendes Formelzeichen (`=`, `+`, `-`, `@`, Tabulator, CR) einer Textzelle wird entfernt und als Warnung gemeldet.

| Query-Parameter | Standard | Beschreibung |
|-----------------|----------|--------------|
| `dry_run` | `true` | `true` prüft die Datei und antwortet mit dem Bericht, nichts wird geschrieben. `false` schreibt die gültigen Zeilen in einer Transaktion und überspringt die fehlerhaften |
| `expected_revision` | – | Die `plan_revision` des Dry-Runs; hat sich der Plan seitdem geändert, antwortet die Route mit `409` |

Die Beete werden als Rechtecke in Reihen von der oberen linken Ecke der Gartengrenze gesetzt, 0,5 m auseinander, mit Umbruch an der Breite der Grenze und an bestehenden Beeten vorbei. Das Schreiben läuft über denselben Weg wie ein Stapel (Containment, Überlappung, Standort-Quote, Revision, Änderungsprotokoll mit einem Eintrag `import_csv`).

**Antwort (Dry-Run und Import gleich):**

| Feld | Beschreibung |
|------|--------------|
| `dry_run` | Wie angefragt |
| `rows_total`, `rows_valid`, `rows_skipped` | Datenzeilen der Datei (leere Zeilen zählen nicht), gültige und übersprungene Zeilen |
| `rows[]` | Die gültigen Zeilen in Dateireihenfolge: `line`, `name`, `location_type_key`, `width_m`, `length_m`, `origin` (linke untere Ecke, `[x, y]`), `sun_exposure`, `soil_texture`, `irrigation_zone_key`, `location_key` (erst nach dem Schreiben gesetzt) |
| `errors[]`, `errors_total` | Fehler je Zeile: `line` (die Kopfzeile ist Zeile 1), `column` (wie die Datei sie schreibt, `null` bei der Platzierung) und `code`. Höchstens 500 aufgelistet, der Zähler bleibt genau. Der Zellwert steht nie in der Antwort |
| `warnings[]`, `warnings_total` | Wie `errors[]`, für Hinweise |
| `ignored_columns[]`, `ignored_columns_total` | Unbekannte Spalten der Kopfzeile (auf 64 Zeichen gekürzt, höchstens 50 aufgelistet) |
| `applied` | `true`, sobald die gültigen Zeilen geschrieben wurden; bei Dry-Run oder ohne gültige Zeile `false` |
| `plan_revision` | Die Plan-Revision, gegen die geprüft wurde, bzw. die, die das Schreiben erzeugt hat |

**Fehlercodes der ganzen Datei:**

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `403` | `import.forbidden` | Nicht die Leitung |
| `404` | `ENTITY_NOT_FOUND` | Standort nicht gefunden (oder nicht in diesem Mandanten) |
| `409` | `plan.revision_conflict` | Der Plan hat sich seit dem Dry-Run (`expected_revision`) geändert |
| `413` | `REQUEST_BODY_TOO_LARGE` | Mehr als 1 MiB |
| `415` | `UNSUPPORTED_MEDIA_TYPE` | Content-Type ist keiner der oben genannten |
| `422` | `csv.invalid_encoding`, `csv.invalid_delimiter`, `csv.empty`, `csv.malformed`, `csv.too_many_columns` | Die Datei lässt sich nicht lesen: kein UTF-8, kein `;` als Trenner, leer oder ohne Kopfzeile, nicht als CSV lesbar, mehr als 100 Spalten |
| `422` | `csv.missing_column`, `csv.duplicate_column` | Eine Pflichtspalte fehlt oder eine Spalte steht zweimal in der Kopfzeile |
| `422` | `plan.quota_exceeded` | Mehr als 500 Zeilen oder der Standort käme über 500 Beete und Gartenobjekte |
| `422` | `batch.too_complex` | Die Platzierung hat das Zeitbudget überschritten; nichts wurde geschrieben |
| `429` | | Budget je Konto oder je Mandant aufgebraucht; `Retry-After` nennt die Wartezeit |

**Fehlercodes einer Zeile** (stehen in `errors[]`, die Zeile wird übersprungen):

| Code | Bedeutung |
|------|-----------|
| `csv.required` | Ein Pflichtwert fehlt |
| `csv.too_long` | Der Text ist zu lang |
| `csv.invalid_number` | Keine gültige Zahl (Tausendertrenner und Einheiten sind nicht erlaubt) |
| `csv.out_of_range` | Der Wert liegt außerhalb des erlaubten Bereichs |
| `csv.unknown_type` | Der Typ ist unbekannt |
| `csv.not_a_bed_type` | Der Typ existiert, ist aber kein Beettyp |
| `csv.unknown_value` | `Sonne` oder `Bodenart` ist unbekannt |
| `csv.unknown_zone` | Keine Bewässerungszone dieses Namens am Standort |
| `csv.ambiguous_zone` | Mehrere Bewässerungszonen tragen den Namen |
| `csv.does_not_fit` | Das Beet findet innerhalb der Gartengrenze keinen Platz |
| `geometry.outside_parent`, `bed.overlap`, `geometry.invalid` | Die Planregeln lehnen das Beet nach der Platzierung ab (außerhalb einer nicht rechteckigen Grenze, überlappend, ungültige Form) |

Als Hinweis in `warnings[]` steht `csv.formula_stripped`: Das führende Formelzeichen einer Zelle wurde entfernt.

---

### Gartenplan speichern: Geometriefehler

`PUT /api/v1/t/{slug}/sites/{key}/plan/boundary` (die Grenze) und `POST …/plan/batch` (ein Stapel von Operationen) lehnen eine Form, die eine Geometrieregel verletzt, mit `422` `VALIDATION_ERROR` ab (REQ-053). Auf der Grenz-Route trägt ein Eckpunkt oder Ursprung außerhalb des Koordinatenbereichs des Plans (0 bis 1000 m) `code: "geometry.invalid"`; bei einem Eckpunkt eines Polygons oder einer Polylinie trägt der Eintrag zusätzlich `point_index`, die Position des ersten solchen Eckpunkts in `points` (ab 0 gezählt). Die übrigen Formregeln dort (Maße, Anzahl der Eckpunkte, Drehung) antworten mit dem allgemeinen `code: "value_error"`. Im Stapel trägt jeder Geometriefehler `code: "geometry.invalid"`, dazu `op_index` für die Operation und bei einem Eckpunkt `point_index`. Stellplätze und Beetvorlagen speicherst du über eigene Endpunkte im Rahmen des Beets (−1000 bis 1000 m); einen Eckpunkt außerhalb dieses Bereichs melden sie genauso.

---

### Frühere Stände des Plans (Snapshots)

Ein `replace`-Import schreibt den überschriebenen Plan als `import_snapshot` ins Änderungsprotokoll (Aufbewahrung wie das Protokoll, ein Jahr; ein Standort behält höchstens seine 20 neuesten Snapshots, ein `replace` oder eine Wiederherstellung, die einen 21. schreibt, entfernt den ältesten). Beide Routen sind **nur für die Leitung**; ein Standort eines anderen Mandanten antwortet `404`, ein Snapshot eines anderen Standorts oder Mandanten ebenso.

```
GET  /api/v1/t/{slug}/sites/{key}/plan/snapshots                        # Liste, neueste zuerst, seitenweise (limit/offset)
POST /api/v1/t/{slug}/sites/{key}/plan/snapshots/{audit_key}/restore    # { "dry_run": true, "force": false, "confirm_site_name": null }
```

Die Liste nennt je Snapshot `audit_key`, `revision`, `at`, `summary`, `changed_by_name` und die Zahl der Standorte, Gartenobjekte, Pflanzplätze und Zonen, nie den Plan selbst. Die Wiederherstellung ist ein `replace` mit dem gespeicherten Plan (gleiche Prüfungen, gleicher Bericht wie der Import, `confirm_site_name` ist Pflicht, wenn nicht `dry_run`); der Plan, den sie überschreibt, wird vorher als eigener Snapshot gespeichert. Zonen des Standorts, die der Snapshot nicht nennt, entfallen. `409` `import.not_empty` bei Beeten mit aktiven Pflanzen (`force` hebt das auf). Ein `merge`-Import legt keinen Snapshot an.

---

### Vereinzeln einer Zone: Zonen-Bestand (REQ-053)

**`GET /slots/{key}/thinning`** liefert den Vereinzel-Plan eines gesäten Platzes. `max_count` ist die größte Zahl Einzelpflanzen je Vorgang (500). Bei einer Zone nennt `max_stand_count` zusätzlich die größte Zahl, die als Bestand erfasst werden darf (100 000); bei einer Reihe ist sie `null`.

**`POST /slots/{key}/thinning`** vereinzelt den Platz. Bis `max_count` entstehen Einzelpflanzen wie bisher. Liegt die Zahl bei einer **Zone** darüber, entstehen keine Pflanzen und die Antwort trägt `stand_quantity` mit der erfassten Zahl (sonst `null`). Der Bestand kommt zur `actual_quantity` des Durchlaufs hinzu, der Pflegeeintrag hat keine `plant_keys` (ganzes Beet), und der Platz behält `sown_at` und erhält `thinned_at`. Eine Reihe über 500 und eine Zone über `max_stand_count` antworten weiter mit `422` `plan.quota_exceeded`. Säen oder Vereinzeln eines Platzes mit Bestand antwortet `409` `slot.occupied`; das Räumen des Beetes beendet den Bestand.

| Antwort | Neues Feld | Bedeutung |
|---------|------------|-----------|
| Platz (`GET /slots/{key}`) und Pflanzung (`GET /locations/{key}/plantings`) | `thinned_at` | Tag des Vereinzelns einer Zone als Bestand, sonst `null` |
| Pflanzenzustand (`GET /locations/{key}/plant-states`) | `kind = "stand"`, `sown_on` | `planted_on` ist der Vereinzel-Tag, `sown_on` der Saattag, der Lebenszyklus `active`, `plant_key` ist `null` |

### Bewässerungszonen, Gießrunde und Zonen-Quote (REQ-053)

Bewässerungszonen gehören zu einem Standort. Lesen darf jedes Mitglied, anlegen, ändern und Beete zuordnen ab „grower", löschen nur die Leitung. Eine Zone oder ein Standort eines anderen Mandanten antwortet wie eine nicht vorhandene mit `404`.

```
GET|POST         /api/v1/t/{slug}/sites/{key}/irrigation-zones         # Liste seitenweise (limit/offset) | anlegen
GET|PATCH|DELETE /api/v1/t/{slug}/irrigation-zones/{key}
PUT              /api/v1/t/{slug}/irrigation-zones/{key}/locations     # { "location_keys": [...] } ersetzt die Beete
GET              /api/v1/t/{slug}/irrigation-zones/{key}/status        # letzter Vorgang, nächster, Bedarf, Verbrauch, Hinweise
POST             /api/v1/t/{slug}/irrigation-zones/{key}/log-watering  # Gießrunde
```

**Beete zuordnen:** Ein Beet gehört zu höchstens einer Zone. Liegt es schon in einer anderen Zone desselben Standorts, verschiebt `PUT …/locations` es ohne Rückfrage; die Antwort nennt das in `moved_from`. Ein Beet außerhalb des Standorts ist `422` `reference.not_found` mit seiner Position.

**Gießrunde:** Body `{ "volume_liters": 60, "allocation": "by_area", "performed_at": null, "summary": "Morgenrunde" }`. `volume_liters` größer als 0 und höchstens 100 000; `allocation` ist `by_area` (nach `area_m2` der Beete) oder `equal`; `summary` höchstens 500 Zeichen. Die Antwort (`201`) nennt `event_keys`, `shares` (Liter je Beet), `allocation`, `performed_at` und `skipped_location_keys` (bei `by_area` die Beete ohne Fläche). Jedes Beet bekommt einen Gießeintrag, alle in einer Transaktion, jeder mit `allocation` gekennzeichnet: Die Menge ist verteilt, nicht gemessen. Je Konto gelten `RATE_LIMIT_ZONE_LOG_WATERING` Runden (Standard 20 pro Minute). Eine Verteilung `by_demand` und eine Runde „Regen — übersprungen" gibt es nicht.

**Zonen-Quote:** Ein Standort hält höchstens 500 Zonen. Wer eine 501. anlegt, bekommt `422` `irrigation_zone.quota_exceeded`; ebenso ein `merge`- oder `replace`-Import, nach dem der Standort mehr als 500 Zonen hätte. Eine Zone der Datei hat keine feste Identität: Spielst du dieselbe Datei zweimal mit `merge` ein, entstehen ihre Zonen zweimal. Hat ein Standort trotzdem mehr als 500 Zonen, antworten `GET /sites/{key}/plan` (mit Zonen), der Export und ein `replace`-Import mit `422` `irrigation_zone.quota_exceeded`, statt die Liste stillschweigend zu kürzen.

| HTTP-Status | Code | Bedeutung |
|-------------|------|-----------|
| `403` | `FORBIDDEN` | Rolle zu niedrig (Betrachter schreibt, Gärtner löscht) oder technische Kopplung ohne Verwaltungsbereich `technical` |
| `404` | `ENTITY_NOT_FOUND` | Zone oder Standort nicht gefunden (oder nicht in diesem Mandanten) |
| `422` | `irrigation_zone.no_beds`, `irrigation_zone.no_bed_area` | Die Gießrunde hat nichts zu verteilen (keine Beete; bei `by_area` kein Beet mit Fläche) |
| `422` | `irrigation_zone.quota_exceeded` | Mehr als 500 Zonen am Standort |
| `422` | `reference.not_found` | Beet, Wasserquelle oder Aktor gehört nicht zum Standort oder Mandanten |

---

### Beetvorlagen und Beet aus Vorlage (REQ-053)

```
GET|POST     /api/v1/t/{slug}/bed-templates                    # System-Vorlagen und eigene, nach Name, seitenweise
PATCH|DELETE /api/v1/t/{slug}/bed-templates/{key}
POST         /api/v1/t/{slug}/sites/{key}/plan/place-template  # { "template_key", "origin": [x, y], "rotation_deg": 0, "expected_revision" }
```

Vorlagen anlegen und ändern ab „grower", löschen nur die Leitung; System-Vorlagen ändern und löschen nur Plattform-Admins. Ein Mandant hat höchstens 200 eigene Vorlagen (`422` `bed_template.quota_exceeded`). Löschen entfernt den Herkunftsverweis `template_key` an den daraus platzierten Beeten.

`place-template` legt ein Beet über denselben Weg wie ein Stapel mit `create_location` an (eine Transaktion, eine Revision) und antwortet wie der Stapel; `key_map.template_bed` nennt das neue Beet. `origin` ist der Ankerpunkt der Vorlage im Plan (Rechteck: linke untere Ecke, Kreis: Mittelpunkt, Polygon: erster Punkt), `rotation_deg` (0 bis unter 360) wird zur Drehung der Vorlage addiert. Prüfreihenfolge: Vorlage (`422` `reference.not_found`, eine fremde wie eine fehlende), Geometrie (`422` `geometry.invalid`), Lage (`422` `geometry.outside_parent`, `bed.overlap`), zuletzt die Revision (`409` `plan.revision_conflict`). Wiederkehrende Aufgaben einer Vorlage werden nicht angelegt.

---

### Neue Saison aus dem Vorjahr (REQ-053)

```
POST /api/v1/t/{slug}/sites/{key}/plan/new-season    # { "year": 2027, "dry_run": true, "expected_revision": null }
```

**Nur die Leitung.** Je Beet ohne aktive Pflanze legt die Route die Plätze der Anbaudurchläufe, die im Jahr `year − 1` endeten, als freie Pflanzplätze an. Übersprungen und im Bericht genannt werden Beete mit aktiver Pflanze, stillgelegte Beete und Beete, die über 2 000 Plätze kämen. Zonen, Pflanzen, Durchläufe und Historie bleiben unverändert. `dry_run` ist der Standard und schreibt nichts; ohne `dry_run` läuft alles in einer Transaktion mit Eintrag im Änderungsprotokoll. `year` ist eine ganze Zahl und höchstens das nächste Jahr (`422` `season.invalid_year`); ein Plan, der sich seit `expected_revision` geändert hat, ist `409` `plan.revision_conflict`. Es gilt das Importbudget des Mandanten (`RATE_LIMIT_PLAN_IMPORT`). Die Antwort nennt `year`, `source_year`, `dry_run`, `applied`, `plan_revision`, `beds_copied`, `beds_skipped`, `slots_to_create` und je Beet `status` (`copied`, `skipped_active_plants`, `skipped_retired`, `skipped_slot_quota`, `nothing_to_copy`) mit der Zahl der Plätze.

---

### Verfügbare Templates auflisten

Gibt eine Liste aller registrierten Print-Templates zurück.

```
GET /api/v1/print/templates
```

Dieser Endpunkt ist nicht mandantenspezifisch und erfordert lediglich eine gültige Authentifizierung.

**Response-Beispiel:**

```json
[
  {
    "type": "nutrient_plan",
    "label_de": "Nährstoffplan",
    "label_en": "Nutrient Plan",
    "formats": ["pdf"],
    "locales": ["de", "en"]
  },
  {
    "type": "care_checklist",
    "label_de": "Pflege-Checkliste",
    "label_en": "Care Checklist",
    "formats": ["pdf"],
    "locales": ["de", "en"]
  },
  {
    "type": "plant_label",
    "label_de": "Pflanzen-Infokarte",
    "label_en": "Plant Info Card",
    "formats": ["pdf"],
    "locales": ["de", "en"]
  }
]
```

---

---

## Benachrichtigungen und Erinnerungstyp

```
POST /api/v1/t/{slug}/notifications/{key}/act?action_id=confirm&task_key={task_key}   # Aktion einer eigenen Benachrichtigung ausführen
```

Die Antwort ist die Benachrichtigung; `acted_action_id` nennt die ausgeführte Aktion. Erlaubt sind die Aktionen aus `actions`, immer `dismiss` (schließen, ohne etwas zu tun) und bei `care.*` auch `confirm`, `confirm_watering` und `done`. Jede andere Aktion ergibt `422`, ebenso eine Bestätigung auf einer Erinnerung ohne bekannten Typ (`care.reminder`). `action_id` ist höchstens 64 Zeichen lang. Eine Bestätigung braucht die Rolle `grower` oder `lead` (sonst `403`).

Bei einer Pflegeerinnerung nennt `data.task_key` die zugehörige Aufgabe. Sende diesen Wert als `task_key` mit: Nach dem Bestätigen bleibt die Benachrichtigung gelesen und nennt weiter die erledigte Aufgabe. Ist das nächste Gießen fällig, kündigt sie dieses an und ist wieder ungelesen. Nur mit `task_key` ist eine verspätete Wiederholung dann davon zu unterscheiden. Eine offene Erinnerung, die noch nicht fällig ist, lässt sich hier nicht bestätigen: Die Antwort ist `422` mit dem Code `reminder_not_due`, und `details[].due_date` nennt den Tag, ab dem es geht. Vorgezogene Pflege trägst du mit `POST /api/v1/care-reminders/plants/{plant_key}/confirm` ein.

| Anfrage | Was bei Wiederholung gilt |
|---------|---------------------------|
| mit `task_key` | Die Pflege wird je Aufgabe höchstens einmal angelegt, auch bei gleichzeitigen Anfragen und über zwei deiner Benachrichtigungen zur selben Aufgabe. Kündigt die Benachrichtigung inzwischen eine andere Aufgabe an, ändert die Anfrage nichts und antwortet mit `200` und dem aktuellen Stand. |
| ohne `task_key` | Gleichzeitige Anfragen legen die Pflege ebenfalls nur einmal an. Eine Bestätigung innerhalb von 5 Minuten nach der letzten für dieselbe Pflanze und denselben Typ gilt als Wiederholung. Danach bestätigt sie, was die Benachrichtigung dann ankündigt, also womöglich das nächste Gießen. |

Nicht abgedeckt: Bestätigst du zur selben Zeit über einen anderen Weg (Pflege-Endpunkt, Aufgabe abschließen), kann die Pflege doppelt entstehen. Wird der Server mitten in einer Bestätigung beendet, kann die Benachrichtigung als bestätigt gelten, ohne dass die Pflege angelegt ist; die Aufgabe bleibt dann offen.

Eine Aufgabe (`TaskResponse`) der Kategorie `care_reminder` trägt in `reminder_type`, woran sie erinnert, zum Beispiel `watering`; bei allen anderen Aufgaben ist das Feld `null`. Lies den Typ aus diesem Feld und nicht aus dem Namen: Namen lassen sich ändern.

---

## Browser Push / PWA-Benachrichtigungen

Alle drei Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/notifications/pwa/` und erfordern ein gültiges JWT-Token.

### VAPID-Public-Key abrufen

Gibt den VAPID-Public-Key der Instanz zurück. Der Browser benötigt diesen Schlüssel, um eine Push-Subscription zu erstellen.

```
GET /api/v1/t/{tenant_slug}/notifications/pwa/vapid-public-key
```

**Response (200):**

```json
{
  "vapid_public_key": "BNm..."
}
```

Ist kein VAPID-Schlüsselpaar konfiguriert, antwortet der Endpunkt mit `503 Service Unavailable`.

---

### Push-Subscription registrieren

Registriert das aktuelle Gerät für Browser-Push-Benachrichtigungen. Die Subscription-Daten werden vom Browser nach dem Aufruf von `PushManager.subscribe()` bereitgestellt.

```
POST /api/v1/t/{tenant_slug}/notifications/pwa/subscribe
```

**Request-Body:**

```json
{
  "endpoint": "https://fcm.googleapis.com/fcm/send/...",
  "keys": {
    "p256dh": "...",
    "auth": "..."
  }
}
```

**Response:** `201 Created` bei Erfolg, `409 Conflict` wenn die Subscription für dieses Gerät bereits registriert ist.

---

### Push-Subscription deregistrieren

Entfernt die Subscription des aktuellen Geräts. Danach werden keine Browser-Push-Benachrichtigungen mehr an dieses Gerät gesendet.

```
POST /api/v1/t/{tenant_slug}/notifications/pwa/unsubscribe
```

**Request-Body:**

```json
{
  "endpoint": "https://fcm.googleapis.com/fcm/send/..."
}
```

**Response:** `204 No Content` bei Erfolg, `404 Not Found` wenn die Subscription nicht gefunden wurde.

---

### Siehe auch

- [Druckansichten & Export — Benutzerhandbuch](../user-guide/print-export.md)
- [Dünge-Logik](../user-guide/fertilization.md)
- [Pflegeerinnerungen](../user-guide/care-reminders.md)
- [Umgebungsvariablen — Browser Push (VAPID)](environment-variables.md#browser-push-pwa-vapid)

---

## Standort-Wettervorhersage & Frost-Frühwarnung <!-- REQ-046 / Issue #392 -->

Beide Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/` und erfordern ein gültiges JWT-Token. Es gibt keine gesonderte Rollen-Einschränkung — jedes aktive Mandanten-Mitglied (auch die Rolle **Beobachter**) darf lesen. Beide Endpunkte sind **graceful**: Fehlt eine Wetterquelle, fehlen GPS-Koordinaten am Standort, oder ist die Wettervorhersage-Funktion betreiberseitig deaktiviert (`WEATHER_ENABLED=false`), liefern sie leere/`null`-Vorhersagefelder statt eines Fehlers.

### Wetter-Tagesvorhersage eines Standorts abrufen

Liefert die im Vorhersage-Zeitraum liegenden Tagesvorhersagen eines Standorts (aus der [Wetterquellen-Infrastruktur](../user-guide/weather-sources.md)) plus die zusammengefasste proaktive Frost-Frühwarnung. Speist das Dashboard-Widget „Wettervorhersage".

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/weather-forecast
```

**Response (200):** `SiteWeatherForecastResponse`

```json
{
  "site_key": "sites/42",
  "forecasts": [
    {
      "forecast_date": "2026-07-07",
      "temp_min_c": -1.5,
      "temp_max_c": 6.0,
      "precipitation_mm": 0.0,
      "wind_speed_kmh": 10.0,
      "humidity_percent": 80.0,
      "weather_code": "clear",
      "source": "open-meteo",
      "data_kind": "forecast"
    }
  ],
  "forecast_frost_warning": true,
  "forecast_min_temperature": -1.5,
  "forecast_expected_date": "2026-07-07",
  "forecast_source": "open-meteo"
}
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `forecasts` | Liste | Tagesvorhersagen innerhalb des konfigurierten Vorhersage-Zeitraums (Standard: heute + 1 Tag), je Tag mit Herkunfts-Kennzeichnung (`source`, `data_kind`) |
| `forecast_frost_warning` | boolean \| null | `true`, wenn mindestens ein Tag im Zeitraum eine Minimaltemperatur auf oder unter dem Frost-Vorhersage-Schwellwert erreicht; `null`, wenn keine verwertbare Vorhersage vorliegt |
| `forecast_min_temperature` | number \| null | Minimaltemperatur des frühesten erwarteten Frosttages |
| `forecast_expected_date` | string \| null | Datum des frühesten erwarteten Frosttages |
| `forecast_source` | string \| null | Wetterquelle, aus der dieser Frosttag stammt |

### Zusätzliche Felder in der Frost-Warnung eines Standorts (`Location`)

Die bestehende reaktive Frost-Warnung liefert seit dieser Erweiterung zusätzlich die proaktive Vorhersage für die Site, zu der dieser Standort gehört. Das reaktive Feld `frost_warning` bleibt unverändert, damit der Home-Assistant-Koordinator kompatibel bleibt.

```
GET /api/v1/t/{tenant_slug}/locations/{key}/frost-warning
```

**Response (200):** `FrostWarningResponse` — zusätzlich zu den bestehenden Feldern (`location_key`, `frost_warning`, `temperature_celsius`, `threshold_celsius`, `source`, `entity_id`):

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `forecast_frost_warning` | boolean \| null | Proaktive Vorhersage für die zugehörige Site (additiv, siehe oben) |
| `forecast_min_temperature` | number \| null | Voraussichtliche Minimaltemperatur des frühesten Frosttages |
| `forecast_expected_date` | string \| null | Datum des frühesten erwarteten Frosttages |
| `forecast_source` | string \| null | Herkunft der zugrundeliegenden Vorhersage |

### Siehe auch

- [Dashboard: Wettervorhersage und Frost-Frühwarnung — Benutzerhandbuch](../user-guide/dashboard.md#wettervorhersage-und-frost-fruehwarnung)
- [Benachrichtigungen: Frost-Frühwarnung — Benutzerhandbuch](../user-guide/notifications.md#frost-fruehwarnung)
- [Wetterquellen je Standort — Benutzerhandbuch](../user-guide/weather-sources.md)
- [Umgebungsvariablen — Wettervorhersage & Frost-Frühwarnung](environment-variables.md#wettervorhersage-frost-fruehwarnung)

---

## Wasserbilanz eines Standorts <!-- REQ-037 / Issue #3002 -->

Liefert den gespeicherten Gießbedarf eines Standorts je Pflanzdurchlauf und Tag und den Regen des letzten abgeschlossenen Tages. Speist den Abschnitt „Wasserbilanz“ der Standort-Detailseite. Jedes aktive Mandanten-Mitglied (auch die Rolle **Beobachter**) darf lesen; ein unbekannter Standort und der eines anderen Mandanten antworten gleich mit `404`.

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/water-balance
```

**Response (200):** `SiteWaterBalanceResponse`

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `timezone` | string | Zeitzone des Standorts (IANA) |
| `today` | string | Bilanztag, ein UTC-Kalendertag |
| `runs[]` | Liste | Je Durchlauf mit einer Berechnung von heute: `run_key`, `run_name`, `run_status`, `location_key`, `location_name`, `balance_tier`, `fallback_reason`, `capacity_mm`, `days[]`. Leer ohne Durchlauf oder solange heute nicht gerechnet ist |
| `balance_tier` | string \| null | `substrate_volume`, `soil_texture`, `site_default` oder `fallback` (kein Speicher) |
| `fallback_reason` | string \| null | Nur bei `fallback`: `vessel`, `soilless` oder `no_capacity` |
| `days[]` | Liste | Heute zuerst, dann die Folgetage (`is_lookahead: true`); bei `fallback` nur heute. Je Tag `demand_date`, `et0_mm`, `etc_mm`, `et_method`, `quality`, `rain_inputs[]`, `store_start_mm`, `store_end_mm`, `net_demand_mm`, `recommended_volume_liters`, `computed_at` |
| `rain_inputs[]` | Liste | `day`, `amount_mm`, `origin` (`measured`, `forecast` oder `gap` = ohne Wetterwert, 0 mm) und `credited` (zählt Regen an diesem Ort) |
| `previous_day` | Objekt | Der lokale Vortag des Standorts, auch ohne Durchlauf: `day`, `measured_mm`, `measured_source`, `forecast_mm`, `forecast_source`, `forecast_fetched_at` (UTC). Ein fehlender Wert ist `null` |

Der Vorhersagewert des Vortags ist der zuletzt gespeicherte Stand der aktiven Quelle mit der höchsten Priorität; Reanalyse-Daten zählen nicht.

---

## Live-Sensorwerte eines Standorts, einer Site oder eines Tanks <!-- REQ-005 / Issue #977 -->

Liest die aktuellen Zustände aller Home-Assistant-Sensoren, die an dem jeweiligen Element hängen — ohne dabei etwas zu speichern. Die Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/` und erfordern ein gültiges JWT-Token; jedes aktive Mandanten-Mitglied (auch die Rolle **Beobachter**) darf lesen.

```
GET /api/v1/t/{tenant_slug}/locations/{key}/sensors/live
GET /api/v1/t/{tenant_slug}/sites/{key}/sensors/live
GET /api/v1/t/{tenant_slug}/tanks/{key}/states/live
```

**Response (200):** `LiveStateResponse`

```json
{
  "readings": {
    "884210": {
      "sensor_key": "884210",
      "sensor_name": "Zelt vorne",
      "metric_type": "temperature_celsius",
      "value": 21.4,
      "last_changed": "2026-08-06T05:12:44Z",
      "last_updated": "2026-08-06T05:12:44Z",
      "last_reported": "2026-08-06T06:03:01Z",
      "entity_id": "sensor.zelt_vorne_temperatur",
      "unit": "°C"
    },
    "884211": {
      "sensor_key": "884211",
      "sensor_name": "Zelt hinten",
      "metric_type": "temperature_celsius",
      "value": 23.9,
      "last_changed": "2026-08-06T06:01:10Z",
      "last_updated": "2026-08-06T06:01:10Z",
      "last_reported": "2026-08-06T06:04:55Z",
      "entity_id": "sensor.zelt_hinten_temperatur",
      "unit": "°C"
    }
  },
  "values": {
    "temperature_celsius": {
      "sensor_key": "884211",
      "sensor_name": "Zelt hinten",
      "metric_type": "temperature_celsius",
      "value": 23.9,
      "last_changed": "2026-08-06T06:01:10Z",
      "last_updated": "2026-08-06T06:01:10Z",
      "last_reported": "2026-08-06T06:04:55Z",
      "entity_id": "sensor.zelt_hinten_temperatur",
      "unit": "°C",
      "sensor_count": 2,
      "superseded_sensor_keys": ["884210"]
    }
  },
  "errors": [],
  "source": "ha_live"
}
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `readings` | Objekt | **Die vollständige Antwort**, nach Sensor-Schlüssel. Ein Eintrag je Sensor, der geantwortet hat — zwei Sensoren mit derselben Messgröße sind zwei Einträge |
| `values` | Objekt | **Abgeleitete** Einzelwert-Ansicht, nach Messgröße. Nie vollständiger als `readings` |
| `errors` | Liste | Ein Eintrag je Entity, die nicht gelesen werden konnte (`entity_id`, `error`) |
| `source` | string | `ha_live`, oder `unavailable`, wenn Home Assistant gar nicht eingerichtet ist |
| `message` | string \| null | Erklärung zu `source: "unavailable"` |

**Felder eines Eintrags in `readings`:**

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `sensor_key` | string \| null | Dokumentschlüssel des Sensors — der Schlüssel, unter dem der Eintrag steht |
| `sensor_name` | string \| null | Anzeigename des Sensors |
| `metric_type` | string \| null | Was der Sensor misst, wortgleich wie am Sensor hinterlegt |
| `value` | number | Der aktuelle Messwert |
| `last_changed` / `last_updated` / `last_reported` | string \| null | Zeitstempel aus Home Assistant. `last_reported` (ab Home Assistant 2024.6) ist der verlässlichste: er bewegt sich bei jeder Meldung, `last_changed` nur bei einem Wertwechsel |
| `entity_id` | string \| null | Die Home-Assistant-Entity, aus der der Wert stammt |
| `unit` | string \| null | Einheit des Messwerts |

**Zusätzliche Felder eines Eintrags in `values`:**

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `sensor_count` | integer | Wie viele Sensoren diese Messgröße beantwortet haben. `1` heißt: nichts wurde weggelassen |
| `superseded_sensor_keys` | Liste | Schlüssel der Messungen, die diese Ansicht **nicht** zeigt — nachschlagbar in `readings` |

### Auswahlregel der Einzelwert-Ansicht

Messen mehrere Sensoren dieselbe Größe, zeigt `values` **die frischeste Messung**. Der Messzeitpunkt wird in der Reihenfolge `last_reported` → `last_updated` → `last_changed` gelesen; eine Messung ohne jeden Zeitstempel steht hinten an, und bei Gleichstand entscheidet der kleinere Sensor-Schlüssel. Die Ansicht ist damit unabhängig von der Reihenfolge, in der die Sensoren aus der Datenbank kommen.

Wer eine andere Antwort braucht, liest `readings` und entscheidet selbst. Die Frostwarnung tut genau das: sie wertet **die kälteste** Lufttemperatur des Standorts aus, denn eine Warnung, die den warmen Zeltrand meldet, wäre am kalten Ende still.

!!! info "Nur über API: `values` ist abgeleitet, nicht maßgeblich"
    Bestehende Integrationen, die `values` lesen, funktionieren unverändert weiter — die Karte behält Schlüssel und Feldnamen. Sie ist aber ausdrücklich eine Zusammenfassung: Solange `sensor_count` grösser als `1` ist, gibt es mehr zu sehen, und `readings` zeigt es. <!-- Issue #977 -->

---

## Standort-Klimanormalen (NASA POWER) <!-- REQ-041 -->

Liefert die langjährigen monatlichen Klima-Normalwerte eines Standorts für den Abschnitt „Klima am Standort" der Standort-Detailseite. Der Endpunkt liegt unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/` und erfordert ein gültiges JWT-Token; jedes aktive Mandanten-Mitglied (auch die Rolle **Beobachter**) darf lesen. Standort-Besitz wird serverseitig geprüft (404 unbekannt / 403 fremd). Der Endpunkt ist **graceful**: Liegen für einen berechtigten Standort noch keine Klimanormalen vor (Hintergrund-Abholung noch nicht gelaufen), liefert er eine leere `normals`-Liste statt eines Fehlers.

### Klima-Normalwerte eines Standorts abrufen

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/climate-normals
```

**Response (200):** `SiteClimateResponse`

```json
{
  "site_key": "sites/42",
  "normals": [
    {
      "source": "nasa-power",
      "attribution": "Klima- und Strahlungsdaten: NASA POWER (power.larc.nasa.gov)",
      "period_start_year": 1991,
      "period_end_year": 2020,
      "monthly_temp_min_c": [-3.1, -2.6, 0.4, 3.8, 8.2, 11.4, 13.1, 12.8, 9.6, 5.7, 1.3, -1.9],
      "monthly_temp_max_c": [2.4, 3.9, 8.1, 13.2, 18.0, 21.3, 23.6, 23.2, 18.9, 13.1, 7.0, 3.2],
      "monthly_temp_avg_c": [-0.4, 0.6, 4.2, 8.5, 13.1, 16.4, 18.4, 18.0, 14.2, 9.4, 4.1, 0.6],
      "monthly_precip_mm": [42.0, 33.0, 40.0, 37.0, 55.0, 68.0, 62.0, 58.0, 45.0, 39.0, 48.0, 47.0],
      "monthly_solar_mj_m2": [4.1, 7.2, 11.5, 16.3, 19.8, 21.0, 20.4, 17.6, 12.5, 7.4, 4.0, 3.1],
      "coldest_month_min_c": -3.1,
      "annual_temp_avg_c": 8.9,
      "annual_precip_mm": 574.0,
      "fetched_at": "2026-07-01T03:12:00Z"
    }
  ]
}
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `normals` | Liste | Ein Eintrag je liefernder Quelle; aktuell nur `nasa-power`. Leer, solange die monatliche Hintergrund-Abholung für diesen Standort noch nicht gelaufen ist. |
| `source` | string | Herkunfts-Kennung des Eintrags (`nasa-power`) |
| `attribution` | string | Lizenz-/Herkunftshinweis der Quelle (CC-BY-Pflichtangabe), zur direkten Anzeige neben den Daten bestimmt |
| `period_start_year` / `period_end_year` | number \| null | Bezugszeitraum der Normalperiode (z. B. `1991`–`2020`) |
| `monthly_temp_min_c` / `monthly_temp_max_c` / `monthly_temp_avg_c` | Liste[12] | Monatliche Tiefst-, Höchst- und Durchschnittstemperatur, Index 0 = Januar |
| `monthly_precip_mm` | Liste[12] | Monatlicher Niederschlag in mm |
| `monthly_solar_mj_m2` | Liste[12] | Monatliche Solarstrahlung in MJ/m² |
| `coldest_month_min_c` | number \| null | Tiefstwert des kältesten Monats — Eingabe für die [automatische Winterhärtezonen-Ableitung](#winterhaertezonen-usda) |
| `annual_temp_avg_c` / `annual_precip_mm` | number \| null | Jahresmittel bzw. Jahressumme |
| `fetched_at` | datetime | Zeitpunkt der letzten Abholung von der Quelle |

!!! info "Nur über API: Klimanormalen manuell auslösen"
    Es gibt keinen dedizierten Endpunkt, um die Abholung für einen einzelnen Standort manuell anzustoßen. Die Befüllung läuft ausschließlich über den monatlichen Celery-Task `app.tasks.climate_tasks.fetch_climate_normals` (Betreiber-Konfiguration, siehe [Umgebungsvariablen — Klimanormalen](environment-variables.md#klimanormalen-nasa-power)). <!-- REQ-041 -->

### Siehe auch

- [Klima am Standort — Benutzerhandbuch](../user-guide/weather-sources.md#klima-am-standort)
- [Umgebungsvariablen — Klimanormalen (NASA POWER)](environment-variables.md#klimanormalen-nasa-power)

---

## Winterhärtezonen (USDA) <!-- REQ-039 --> {#winterhaertezonen-usda}

Automatische Ableitung der USDA-Winterhärtezone eines Standorts aus seinen [Klimanormalen](#standort-klimanormalen-nasa-power) (kälteste Monats-Tiefsttemperatur), nach dem lizenzfreien USDA-Zonenschema (26 Halbzonen `1a`–`13b`, keine proprietären USDA-/PHZM-/PRISM-Kartendaten). Ersetzt für den Ampel-Vergleich das freie Textfeld `Site.climate_zone`, das aus Kompatibilitätsgründen weiterhin mitgepflegt und beim Schreiben synchron gehalten wird (siehe [Zone wählen oder leeren](#winterhaertezone-waehlen-oder-leeren)). Speist die [Winterhärte-Ampel](../user-guide/overwintering.md) mehrjähriger Pflanzen. <!-- REQ-039 -->

Der globale Katalog ist Referenzdaten (wie botanische Familien) und liegt ohne Mandanten-Präfix unter `/api/v1/hardiness-zones`; die Ableitung und der Lesezugriff pro Standort sind mandantenscoped unter `/api/v1/t/{tenant_slug}/sites/{site_key}/`. Alle Endpunkte erfordern ein gültiges JWT-Token.

### Globalen Zonen-Katalog auflisten

```
GET /api/v1/hardiness-zones
```

**Response (200):** Liste von `HardinessZoneResponse`, sortiert von der kältesten zur wärmsten Zone.

```json
[
  {
    "zone": "7a",
    "zone_number": 7,
    "subzone": "a",
    "temp_min_c": -17.7,
    "temp_max_c": -15.0,
    "temp_min_f": 0.0,
    "temp_max_f": 5.0,
    "description_de": "Mild-gemäßigtes Klima weiter Tieflandregionen. Günstige Zone für die Freilandkultur der meisten winterharten Stauden und Gehölze.",
    "representative_regions_de": ["Norddeutsches Tiefland", "Wiener Becken", "Genferseeregion"],
    "typical_last_frost_md": "05-08",
    "typical_first_frost_md": "10-20"
  }
]
```

Nur die DACH-relevanten Zonen `5a`–`9a` tragen kuratierte deutsche Beschreibungen und Regionsbeispiele; alle übrigen Zonen des weltweiten Spektrums `1a`–`13b` besitzen eine generische Beschreibung ohne `representative_regions_de`.

### Einzelne Zone abrufen

```
GET /api/v1/hardiness-zones/{zone}
```

**Pfad-Parameter:** `zone` — Zonen-Label im Format `<Zahl><a|b>`, z. B. `7a`.

**Fehlercodes:** `404`, wenn `zone` kein gültiges Label im Katalog ist.

### Winterhärtezone eines Standorts lesen

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/hardiness
```

Jedes aktive Mandanten-Mitglied (auch die Rolle **Beobachter**) darf lesen. Standort-Besitz wird serverseitig geprüft (404 bei unbekanntem/fremdem Standort).

**Response (200):** `SiteHardinessResponse`

```json
{
  "site_key": "sites/42",
  "hardiness_zone": "7a",
  "hardiness_zone_source": "derived_gps",
  "hardiness_zone_resolved_at": "2026-07-01T05:00:00Z",
  "mean_annual_minimum_c": -17.2,
  "last_frost_date_avg": "2026-05-08",
  "first_frost_date_avg": "2026-10-20",
  "zone": { "zone": "7a", "...": "vollständiger Katalog-Eintrag wie oben" }
}
```

`hardiness_zone_source` ∈ `manual` (nie automatisch überschrieben), `derived_gps` (aus Klimanormalen abgeleitet). Die Werte `derived_postal` und `frostline_us` sind für künftige, bislang nicht umgesetzte Ableitungswege reserviert.

### Winterhärtezone eines Standorts (neu) ableiten

```
POST /api/v1/t/{tenant_slug}/sites/{site_key}/resolve-hardiness-zone
```

**Query-Parameter:**

| Parameter | Typ | Standard | Beschreibung |
|-----------|-----|---------|-------------|
| `force` | boolean | `false` | Bei `true` wird auch eine bereits **manuell** gesetzte Zone verworfen und neu aus den Klimanormalen abgeleitet. |

Ohne `force=true` bleibt eine manuell gesetzte Zone (`hardiness_zone_source: manual`) unangetastet — der Endpunkt liefert dann unverändert die vorhandene Zone zurück. Befüllt zusätzlich, sofern noch nicht gesetzt, die Frost-Richtwerte des Standorts (`last_frost_date_avg`, `first_frost_date_avg`) aus dem Katalog-Eintrag der ermittelten Zone. Steht eine gewählte Zone bisher nur in `climate_zone`, wird sie dabei als `hardiness_zone` mit der Herkunft `manual` übernommen. Text in `climate_zone`, der keine Zone ist, bleibt bei einer Ableitung stehen.

**Response (200):** `SiteHardinessResponse` (siehe oben).

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `404` | Standort nicht gefunden oder gehört nicht zum Mandanten |
| `422` | Für den Standort liegen noch keine Klimanormalen mit verwertbarer Minimaltemperatur vor (`VALIDATION_ERROR`) — zuerst müssen die [Klimanormalen](#standort-klimanormalen-nasa-power) für diesen Standort vorliegen |

!!! info "Nur über API: Winterhärtezonen-Bedienung"
    Weder ein Button zum sofortigen Auslösen noch die Anzeige der ermittelten Zone samt Herkunft sind bislang im Standort-Formular der Weboberfläche verankert. Unabhängig davon läuft die automatische Ableitung bereits vollautomatisch im Hintergrund über einen vierteljährlichen Celery-Task (siehe [Umgebungsvariablen — Winterhärtezonen](environment-variables.md#winterhaertezonen-usda)); der hier dokumentierte Endpunkt dient dem sofortigen manuellen Neuberechnen. <!-- REQ-039 -->

### Siehe auch

- [Klimazonen & Winterhärte — Benutzerhandbuch](../guides/climate-zones.md)
- [Überwinterung — Benutzerhandbuch](../user-guide/overwintering.md)
- [Standort-Klimanormalen (NASA POWER)](#standort-klimanormalen-nasa-power)
- [Umgebungsvariablen — Winterhärtezonen](environment-variables.md#winterhaertezonen-usda)

---

## Pflanzdurchläufe: Letzten Phasenwechsel rückgängig machen

`POST /api/v1/t/{tenant_slug}/planting-runs/{key}/phase-transitions/undo` macht den letzten Phasenwechsel eines Durchlaufs rückgängig, innerhalb von 24 Stunden und nur mit der Rolle `lead`. Die Anfrage hat keinen Body. Durchlauf und mitbewegte Pflanzen setzen die vorherige Phase mit ihrem ursprünglichen Beginn fort. <!-- REQ-013 §4.3b / Issue #3420 -->

```json
{
  "run_key": "815",
  "undone_phase_name": "flowering",
  "restored_phase_key": "2301",
  "restored_phase_name": "vegetative",
  "restored_phase_started_at": "2026-05-01T09:00:00+00:00",
  "undone_at": "2026-06-01T11:30:00+00:00",
  "restored_plant_keys": ["4709", "4710"],
  "returned_task_keys": ["9021"]
}
```

`returned_task_keys` nennt die Aufgaben, die der Wechsel gestartet hatte und die jetzt wieder warten.

| Status | Bedeutung |
|--------|-----------|
| `403` | Die Rolle ist nicht `lead` |
| `404` | Der Durchlauf existiert in diesem Mandanten nicht |
| `409` | Der Durchlauf wurde gleichzeitig geändert |
| `422` | `run.undo_<Grund>`, es wurde nichts geändert. Gründe: `run_ended`, `already_undone`, `nothing_to_undo`, `not_recorded`, `expired`, `phase_changed`, `plant_left`, `data_recorded`, `task_changed` |

Bei `run.undo_data_recorded` nennt `details[0].records`, was seit dem Wechsel erfasst wurde: `harvest_batch`, `harvest_observation`, `treatment`, `measurement`.

`GET /api/v1/t/{tenant_slug}/planting-runs/{key}` liefert dazu das Feld `phase_undo` (bei geplanten Durchläufen und in der Liste `null`):

| Feld | Bedeutung |
|------|-----------|
| `available` | Ob der Wechsel jetzt rückgängig zu machen ist, unabhängig von der eigenen Rolle |
| `available_until` | Ende der Frist, sonst `null` |
| `unavailable_reason` | Grund wie oben, ohne `run.undo_` |
| `undoes_phase_name`, `restores_phase_name`, `moved_plant_count` | Was das Rückgängigmachen täte |
| `last_undo` | Letztes Rückgängigmachen: `undone_at`, `undone_by` (Anzeigename), `undone_phase_name` |

`GET /api/v1/plant-instances/{plant_key}/phases/history` lässt rückgängig gemachte Einträge weg. Mit `include_undone=true` erscheinen sie mit gesetztem `undone_at`.

Ändert jemand den Durchlauf oder eine seiner Pflanzen gleichzeitig, antworten auch `transition`, `detach` und das Bearbeiten oder Löschen eines Verlaufseintrags mit `409`. Lies den Stand neu und wiederhole die Anfrage. `create-plants`, `adopt-plants` und `batch-remove` antworten mit `409`, wenn der Status des Durchlaufs sie nicht mehr zulässt. <!-- REQ-013 §4.3c / Issue #3440 -->

`create-plants` speichert alle Pflanzen und den Start des Durchlaufs zusammen. Bei einem Fehler ist nichts gespeichert, der Durchlauf bleibt `planned`, und du kannst die Anfrage wiederholen. Schicken zwei Personen sie gleichzeitig, entstehen die Pflanzen einmal; die zweite Anfrage endet mit `409`. <!-- REQ-013 §4.3c / Issue #3444 -->

`adopt-plants` nimmt auch Pflanzen auf, die von einem noch laufenden Durchlauf abgetrennt wurden. Kommt eine Pflanze in den Durchlauf zurück, von dem sie abgetrennt wurde, gilt sie dort nicht mehr als abgetrennt und erhöht `actual_quantity` nicht noch einmal.

Diese Anfragen bearbeiten eine Pflanze nach der anderen. Bei `409` kann ein Teil schon gespeichert sein:

| Anfrage | Was schon gespeichert sein kann | Vor dem Wiederholen |
|---------|---------------------------------|---------------------|
| `PATCH …/planting-runs/{key}/batch-update-phase-dates` | Die neuen Daten der ersten Pflanzen | Nichts, du kannst dieselbe Anfrage wiederholen. |
| `POST …/harvest/runs/{run_key}/complete` | Der Ernteabschluss der ersten Pflanzen | Nichts, abgeschlossene Pflanzen werden übersprungen. |

`POST …/harvest/plants/{plant_key}/complete` antwortet ebenfalls mit `409`, wenn sich die Phase der Pflanze gleichzeitig ändert.

---

## Pflanzinstanzen: Verlauf {#pflanzen-verlauf}

```
GET  /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline            # Ereignisse einer Pflanze, neueste zuerst (alle Mitglieder)
POST /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline/backfill   # Früheres nachtragen (ab Rolle grower)
GET   /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline/events/{event_key}   # ein Ereignis (alle Mitglieder)
PATCH /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline/events/{event_key}   # wer es sehen darf (ab Rolle grower)
```

Das `GET` schreibt nichts. Hat die Pflanze noch keinen vollständigen Verlauf, reiht der Aufruf der ersten Seite höchstens einmal am Tag einen Hintergrundlauf ein; die nachgetragenen Ereignisse (`origin = backfill`) erscheinen danach.

`POST …/backfill?dry_run=true` antwortet `200` mit `total`, `by_type` und `left_out` (Einträge, die sich der Pflanze nicht sicher zuordnen lassen) und startet nichts. Ohne `dry_run` antwortet es `202`, sobald der Lauf eingereiht ist.

| Status | `error_code` | Bedeutung |
|--------|--------------|-----------|
| `403` | `FORBIDDEN` | Rolle Betrachter |
| `404` | `ENTITY_NOT_FOUND` | Pflanze unbekannt oder in einem anderen Garten |
| `409` | `timeline.backfill_running` | Für diese Pflanze läuft schon ein Lauf |
| `429` | – | Mehr als `RATE_LIMIT_TIMELINE_BACKFILL` Läufe im Garten (Standard 20 pro Stunde); Vorschauen zählen nicht |
| `503` | `timeline.backfill_unavailable` | Der Lauf ließ sich nicht einreihen oder das Zählen dauerte zu lange |

## Pflanzinstanzen: Profil {#pflanzen-profil}

Ein Garten kann einer Pflanze ein Profil mit eigenem Namen, Text und eigener Adresse geben. <!-- REQ-055 §9, F-39 --> Alle Routen brauchen eine Anmeldung und liegen unter `/api/v1/t/{tenant_slug}`.

| Methode | Pfad | Wirkung | Ab Rolle |
|---------|------|---------|----------|
| `GET` | `/identities` | Profile des Gartens nach Name; Filter `status` und `visibility`, dazu `offset` und `limit` | Betrachter |
| `GET` | `/identities/slug-suggestions?display_name=&species_key=` | drei freie Adressen | Gärtner |
| `GET` | `/plant-instances/{key}/identity` | Profil der Pflanze | Betrachter |
| `GET` | `/plant-instances/{key}/identity/preview` | zeigen, was die öffentliche Seite zeigen würde; `visibility` wählt die Stufe (ohne Angabe `unlisted`). Mit `display_name` auch, bevor die Pflanze ein Profil hat | Betrachter |
| `GET` | `/plant-instances/{key}/identity/preview/events` | zeigen, welche Ereignisse die öffentliche Seite auf der Stufe `visibility` zeigen würde | Betrachter |
| `GET` | `/plant-instances/{key}/identity/views` | wie oft das Profil angesehen wurde: `{"total": 128, "days": [{"day": "2026-10-04", "count": 4}]}` | Gärtner |
| `GET` | `/plant-instances/{key}/identity/year-review?year=` | ein Jahr der Pflanze in Zahlen; ohne `year` das laufende | Betrachter |
| `GET` | `/plant-instances/{key}/identity/before-after` | das älteste und das neueste Foto, das das Profil zeigt | Betrachter |
| `GET` | `/plant-instances/{key}/identity/policy` | die Regeln: was das Profil je Art von Ereignis von allein zeigt | Betrachter |
| `PUT` | `/plant-instances/{key}/identity/policy` | alle Regeln setzen; `show_own_actions_immediately` ist Pflicht; eine Art, die du weglässt, bekommt `none`; schicke als `base_revision` die gelesene `revision` mit, `409 WRITE_CONFLICT`, wenn inzwischen jemand die Regeln geändert hat | Gärtner |
| `POST` | `/plant-instances/{key}/identity/policy/reset` | zurück zu den Standard-Regeln; einzeln gewählte Stufen bleiben; verlangt ebenfalls `base_revision` | Gärtner |
| `GET` | `/plant-instances/{key}/identity/start` | womit ein neues Profil beginnt: Name, „Seit“, Zahl der Fotos und Gießvorgänge (`null`, wenn das Zählen zu lange dauert) und mit `visibility_restriction`, warum keine Stufe über dem Garten möglich ist: wie unten, dazu `operator_blocked`, wenn ein früheres Profil der Pflanze gesperrt wurde. Höchstens 30 Abrufe je Minute | Betrachter |
| `GET` | `/plant-instances/{key}/identity/nudge` | ob die App die Person auf das Profil hinweisen soll (`is_due`); nur, wo sich das Profil teilen lässt | Betrachter |
| `POST` | `/plant-instances/{key}/identity/nudge/dismiss` | nicht mehr hinweisen (`204`); gilt für das Konto und diese Pflanze. Ein API-Schlüssel, der auf einen Garten beschränkt ist, bekommt `403` | Gärtner |
| `POST` | `/plant-instances/{key}/identity` | Profil anlegen (`201`); jedes Feld ist freiwillig | Gärtner |
| `PATCH` | `/plant-instances/{key}/identity` | nur die gesendeten Felder ändern; `null` leert ein Feld, das leer sein darf | Gärtner |
| `PUT` | `/plant-instances/{key}/identity/slug` | Adresse ändern: `{"public_slug": "…", "old_slug_mode": "redirect"}`. `redirect` leitet die alte ein Jahr lang weiter, `invalidate` sperrt sie sofort für 90 Tage | Gärtner |
| `PUT` | `/plant-instances/{key}/identity/visibility` | Stufe wählen: `{"visibility": "internal", "allow_indexing": false}` | Gärtner |
| `POST` | `/plant-instances/{key}/identity/status` | `paused`, `active` oder `archived` | Gärtner |
| `GET` | `/plant-instances/{key}/identity/share-link` | den Link zum Weitergeben zeigen und ob das Profil gerade zu sehen ist | Gärtner |
| `POST` | `/plant-instances/{key}/identity/link/rotate` | den geheimen Teil des Links erneuern (nur bei `unlisted`); der alte Link und die alten Bildadressen enden sofort | Gärtner |
| `DELETE` | `/plant-instances/{key}/identity` | endgültig löschen (`204`): `confirm_slug` und die Bestätigung `plant_identity_deletion`, siehe [Authentifizierung](../api/authentication.md) | Leitung |

Ein neues Profil ist aktiv und nur im eigenen Garten sichtbar. Ohne `display_name` heißt es wie die Pflanze, sonst wie ihre Art; ohne `public_slug` entsteht die Adresse aus beiden Namen (das zählt wie eine Antwort „vergeben“, siehe `429`). Eine Adresse hat 3 bis 40 Zeichen: Kleinbuchstaben, Ziffern und einzelne Bindestriche. Sie ist in der ganzen Installation einmalig.

Texte enthalten keine Steuerzeichen und keine Zeichen, die die Leserichtung umkehren; nur `bio` darf Zeilenumbrüche haben. Der Name des Profils und der eines Links zeigen mindestens ein sichtbares Zeichen. Ein Link muss mit `https://` auf eine Website zeigen. Leerzeichen, `\`, `"`, `<`, `>`, ein Benutzername, IP-Adressen und Namen in einem lokalen Netz (`localhost`, `.local`, `.internal`, `.lan`, `fritz.box` und ähnliche) werden abgelehnt.

Die Antwort nennt die gewählte Stufe (`visibility`), die geltende (`effective_visibility`) und mit `visibility_restriction`, warum beide sich unterscheiden: `regulated_species` bei Cannabis, `public_profiles_disabled`, wenn die Installation keine Profile zeigt, und `not_confirmed`, wenn die Stufe gewählt wurde, bevor der Betreiber öffentliche Profile zuletzt eingeschaltet hat. Im letzten Fall wähle dieselbe Stufe noch einmal.

In der App findest du das alles im [Tab „Profil“](../user-guide/plant-profiles.md).

**Profil- und Titelbild.** `avatar_attachment_id` und `header_attachment_id` nehmen den Schlüssel eines Fotos dieser Pflanze: eines aus ihrer Galerie oder aus ihrem Tagebuch. Jedes andere Bild, auch das einer anderen Pflanze oder eines anderen Gartens, bekommt `404 attachment.not_found`. Legst du ein Profil ohne `avatar_attachment_id` an, nimmt es das Titelfoto der Pflanze; `null` lässt das Profilbild leer. Löschst du das Foto, wird das Feld geleert. Schickst du beim Ändern das Bild mit, das schon gesetzt ist, prüft die API es nicht erneut.

**Öffentliche Bilder.** `GET /api/v1/public/media/{opaque}` liefert ohne Anmeldung ein Bild eines Profils, sobald dessen Seite öffentlich ist. Die Adresse steht als `avatar_url` oder `header_url` in `profile`. Sie ist verschlüsselt und verrät weder Garten noch Foto oder Person. Ausgeliefert wird nur die verkleinerte Fassung (Profilbild 512, Titelbild 1280 Pixel, WebP) ohne Aufnahmedaten wie GPS, nie das Original. Gibt es noch keine verkleinerte Fassung, antwortet die Route mit `404`; bei HEIC-Fotos entsteht keine, sie haben deshalb keine öffentliche Adresse. Machst du das Profil wieder intern, pausierst oder löschst du es, wechselst du seine Adresse oder sperrt es der Betreiber, gilt die alte Bildadresse sofort nicht mehr. Ein Browser darf ein schon geladenes Bild noch fünf Minuten zeigen (`Cache-Control: public, max-age=300`). Jede Adresse, hinter der nichts zu sehen ist, bekommt dieselbe Antwort `404 public_media.not_found`, auch bei einer Störung im Server. `HEAD` antwortet wie `GET`, ohne das Bild.

**Vorschau.** `GET …/identity/preview` ändert nichts und trägt `is_preview: true`. `profile` enthält nur, was für Leute außerhalb des Gartens bestimmt ist: Namen, Texte, „Seit“ und Lebenszeit so genau, wie du es mit `since_precision` gewählt hast, den Ort nur mit deiner eigenen Bezeichnung und nur, wenn `location_disclosure` nicht `none` ist, und die Links. Schlüssel, Garten, Standort, Messwerte und Personen stehen nie darin. Die Vorschau funktioniert auch, wenn die Installation keine öffentlichen Profile zeigt. Würde die Seite nichts zeigen, ist `profile` `null` und `hidden_because` nennt den Grund: `internal`, `suspended` oder `regulated_species`. Ob die Stufe schon gilt, sagt dagegen `visibility_restriction` am Profil. `withheld_names` nennt Namen deiner eigenen Art oder Sorte, die auf der Seite fehlen, weil sie einen Hinweis auslösen, den niemand bestätigt hat; wähle die Stufe noch einmal, dann fragt die Anwendung danach. Ist ein Bild gesetzt, steht neben `profile` zusätzlich `member_avatar_url` oder `member_header_url`: Diese Adressen brauchen deine Anmeldung, weil die öffentlichen erst gelten, wenn das Profil zu sehen ist.

**Aufrufe, Jahresrückblick, Vorher/Nachher.** <!-- REQ-055 PS-UX-016 bis -018, F-45 --> `views` zählt Aufrufe, nicht Menschen: Auch wenn du selbst deinen Link öffnest, zählt das. Die Link-Vorschau im Messenger zählt nicht. Gespeichert sind nur Tag (UTC) und Anzahl, nie etwas darüber, wer das Profil geöffnet hat. Die letzten 30 Tage stehen einzeln in `days` (kürzer, wenn es der Betreiber so einstellt), ältere nur noch in `total`.

`year-review` zählt, wie oft du gegossen hast (`watering_count`), wie viele neue Blätter (`new_leaf_count`) und wie viele Fotos der Galerie (`photo_count`) dazukamen. Ein Gießen mit Dünger zählt nicht mit. `review` ist `null`, wenn in dem Jahr nichts davon geschah. Die öffentliche Seite zeigt nur das letzte ganze Jahr (`public_year`): An den Zahlen eines laufenden Jahres könnten Fremde ablesen, an welchen Tagen du gießt.

`before-after` nimmt nur Fotos von Ereignissen, die das Profil zeigt. `pair` ist `null`, wenn es keine zwei solchen Fotos von verschiedenen Tagen gibt oder nur dein Garten das Profil sieht.

Die öffentliche Seite zeigt Rückblick und Vergleich erst, wenn du sie mit `PATCH …/identity` einschaltest: `show_year_review` und `show_before_after`, beide sonst `false`. Solange ein Profil pausiert, gesperrt oder archiviert ist, zählt es keine Aufrufe und hat weder Rückblick noch Vergleich.

**Foto zum Profil.** `POST …/plant-instances/{key}/photos` antwortet auch mit `profile_event`. Ist `effective_visibility` darin `public`, steht das Foto schon auf dem geteilten Profil. Sonst gibst du es mit `PATCH …/timeline/events/{event_key}` frei. `profile_event` ist `null`, solange das Foto nicht im Verlauf steht. Die Bildbeschreibung, die das Profil dafür verwendet, nennt `photo_alt_text` in der Vorschau.

**Was auf dem Profil erscheint.** Jedes Ereignis im Verlauf trägt `visibility`, `visibility_set_by_hand`, `effective_visibility` und `hidden_because`. Es erscheint, wenn eines davon zutrifft:

1. Du hast es einzeln freigegeben: `PATCH …/timeline/events/{event_key}` mit `{"visibility": "public"}`. Deine Wahl geht jeder Regel vor, auch mit `internal`; `null` überlässt das Ereignis wieder der Regel. Nachgetragene und importierte Ereignisse erscheinen nur auf diesem Weg. Die Freigabe gilt für die Fotos, die das Ereignis gerade hat: Kommt später eines dazu, gib es erneut frei.
2. Es ist ein Foto oder ein Meilenstein, den jemand angemeldet selbst angelegt hat, nur mit eigenen Fotos und während das Profil wirklich zu sehen war, also zum Beispiel nicht gesperrt. `"show_own_actions_immediately": false` in den Regeln schaltet das ab. Ein Foto über einen API-Schlüssel zählt nicht dazu.
3. Die Regel für seine Art steht auf `auto`. Bei `review` und `none` erscheint es nicht.

Was entsteht, während das Profil pausiert, gesperrt oder archiviert ist, wartet: Keine Regel zeigt es, auch nach dem Fortsetzen nicht, bis du es einzeln freigibst. Dann steht bei `hidden_because` der Wert `waiting`. Was vorher zu sehen war, bleibt zu sehen. Entfernst du die Pflanze aus dem Bestand, wandert das Profil ins Archiv, und auch dieses letzte Ereignis wartet.

Ein Ereignis ist nie sichtbarer als das Profil. Hat das Profil eine niedrigere Stufe, ist das kein Fehler: Deine Wahl bleibt gespeichert und gilt, sobald du das Profil teilst. Gibt es noch kein Profil oder ändert sich gerade etwas daran, antwortet die Freigabe mit `409` und speichert nichts. `followers` wirkt bis zur Anbindung eines Kontos wie `internal`.

```json
{
  "rules": {"new_leaf": {"mode": "auto", "disclose": ["leaf_length_cm", "title"]}},
  "show_own_actions_immediately": true,
  "base_revision": 3
}
```

`disclose` gibt Angaben einer Art frei; welche möglich sind, steht in `disclosable`. Klingt ein freigegebener Text nach einer Adresse oder nennt er ein Mitglied, lässt das Profil ihn weg und `withheld_texts` nennt ihn. Mit `PATCH` auf `public` bekommst du dann `409 identity.text_hints` und kannst ihn mit `confirm_hints` bestätigen. Das bleibt so, wenn das Mitglied den Garten verlässt, sein Konto löscht oder sich umbenennt: Der Text fehlt, bis ihn jemand bestätigt. Was schon bestätigt ist, bleibt zu sehen. Löschst du das Profil, fragt das nächste nach allen diesen Texten neu. Auch die Texte des Profils selbst, etwa `bio`, fragen vor dem Teilen nach. Ein Konto kann seinen Anzeigenamen höchstens zehnmal am Tag ändern (`RATE_LIMIT_DISPLAY_NAME_CHANGES`), danach antwortet `PATCH /api/v1/users/me` mit `429 RATE_LIMIT_EXCEEDED`.

| Status | `error_code` | Bedeutung |
|--------|--------------|-----------|
| `404` | `event.not_found` | Diese Pflanze in diesem Garten hat kein solches Ereignis |
| `409` | `identity.text_hints` | Ein freigegebener Text verrät vielleicht zu viel |
| `409` | `WRITE_CONFLICT` | Die Pflanze hat kein Profil, oder Profil oder Fotos des Ereignisses haben sich gerade geändert; nichts wurde gespeichert |
| `422` | `policy.unknown_event_type` | Diese Art von Ereignis gibt es nicht |
| `422` | `policy.field_not_disclosable` | Diese Angabe lässt sich nicht freigeben |

**Hinweise auf Texte.** Bevor mehr Leute ein Profil sehen und wenn du einen Text eines Profils änderst, das schon außerhalb des Gartens sichtbar ist, prüft die Anwendung Name, Beschreibung, Umgebung, Herkunft, die Namen der Links, den Ort, sobald das Profil ihn zeigt, und die Namen, die dein Garten der Art oder Sorte selbst gegeben hat (`scientific_name`, `common_name`, `cultivar`). Namen aus dem gemeinsamen Katalog prüft sie nicht. Findet sie etwas, antwortet sie mit `409 identity.text_hints`. `details` nennt je Treffer das Feld, in `digest` eine Prüfsumme des ganzen Textes und in `hint` die Art: `address` (sieht wie eine Adresse aus), `person_name` (Name einer Person aus dem Garten), `outside_link` (Web- oder E-Mail-Adresse, die kein Link des Profils ist) oder `blocked_term` (Begriff aus der Liste des Betreibers). Welches Wort gemeint ist, steht nicht in der Antwort. Willst du den Text behalten, sende dieselbe Anfrage mit `confirm_hints` und `field`, `hint` und `digest` aller Treffer, zum Beispiel `"confirm_hints": [{"field": "bio", "hint": "person_name", "digest": "9f86d081884c7d65"}]`. Bestätigt ist damit genau dieser Text: Hat ihn jemand inzwischen geändert oder kommt ein Treffer dazu, fragt die Anwendung mit der ganzen Liste erneut.

Die Prüfung kann sich irren und übersieht manches; lies deine Texte selbst noch einmal. Nicht erkannt werden zum Beispiel:

- `8001 Zürich` ohne Länderkürzel, `Straße des 17. Juni 135`, `Alter Markt 5`, Hausnummern in Worten und Koordinaten,
- Namen mit weniger als drei Buchstaben, Spitznamen und Kurzformen, und Namen von Leuten, die kein Konto im Garten haben,
- Namen, die auch ein Alltagswort sind („Klein“, „Grün“, „Rosa“), wenn sie allein und kleingeschrieben stehen; am Satzanfang fragt die Anwendung dagegen auch nach dem Alltagswort,
- Kontonamen ohne Server (`@mona`) und Web-Adressen mit seltener Endung ohne `https://`.

Ändert jemand den Namen deiner eigenen Art oder Sorte, während das Profil sichtbar ist, und löst der neue Name einen Hinweis aus, fehlt er auf der Seite, bis du ihn bestätigst.

Entfernst du die Pflanze aus dem Garten, wird ihr Profil archiviert. Löschst du die Pflanze oder das Profil, bleibt nur die gesperrte Adresse. Alle Freigaben einzelner Ereignisse enden mit dem Profil: Ein neues Profil derselben Pflanze zeigt nichts davon, bis du es erneut freigibst.

Im Light-Modus meldet sich niemand an. Dort genügt zum Löschen die eingetippte Adresse (`confirm_slug`), weil es keine Anmeldung gibt, die du bestätigen könntest.

Hat der Betreiber ein Profil gesperrt (`suspended`), kannst du seine Texte ändern, seine Stufe senken und es löschen, aber nicht seine Adresse wechseln. Nach dem Löschen bleibt die Pflanze gesperrt: Ein neues Profil beginnt wieder als `suspended`.

| Status | `error_code` | Bedeutung |
|--------|--------------|-----------|
| `404` | `identity.not_found` | Die Pflanze hat kein Profil |
| `404` | `ENTITY_NOT_FOUND` | Pflanze unbekannt oder in einem anderen Garten |
| `409` | `identity.already_exists` | Die Pflanze hat schon ein Profil |
| `409` | `identity.slug_taken` | Die Adresse ist vergeben oder gesperrt; `details` nennt drei freie. Wer sie hat, steht nicht in der Antwort |
| `409` | `identity.text_hints` | Ein Text, den andere lesen könnten, sagt vielleicht zu viel; mit `confirm_hints` bleibt er, wie er ist |
| `422` | `identity.slug_invalid`, `identity.slug_reserved` | Die Adresse hat die falsche Form oder ist reserviert |
| `422` | `PLANT_IDENTITY_LIMIT_REACHED` | Der Garten hat so viele Profile, wie sein Plan erlaubt |
| `422` | `PLANT_IDENTITY_ADDRESS_LIMIT_REACHED` | Gelöschte Profile des Gartens halten noch so viele Adressen, wie er Profile haben darf. 90 Tage nach einer Löschung werden welche frei |
| `422` | `identity.plant_removed` | Die Pflanze ist nicht mehr im Garten |
| `422` | `identity.invalid_transition` | Diesen Wechsel des Status gibt es nicht, oder der Betreiber hat das Profil gesperrt |
| `422` | `identity.regulated_species`, `identity.public_profiles_disabled` | Diese Stufe ist nicht erlaubt |
| `422` | `identity.not_unlisted` | Nur der Link eines Profils mit der Stufe `unlisted` hat einen geheimen Teil |
| `422` | `identity.confirm_slug_mismatch` | Die eingetippte Adresse ist nicht die des Profils |
| `429` | `identity.slug_check_limit` | 30-mal in einer Stunde war eine Adresse vergeben oder wurde eine vorgeschlagene übernommen (`RATE_LIMIT_IDENTITY_SLUG_TAKEN`) |
| `429` | | Mehr als 120 Mal in einer Stunde ein Profil angelegt oder geändert (`RATE_LIMIT_IDENTITY_CHANGES`) |
| `429` | `identity.slug_change_limit` | Mehr als drei Adresswechsel in 30 Tagen |

### Öffentliche Seite {#oeffentliches-pflanzenprofil}

Diese Routen brauchen keine Anmeldung, lesen keine Cookies und setzen keine. <!-- REQ-055 §23.6, F-42 -->

| Methode | Pfad | Wirkung |
|---------|------|---------|
| `GET` | `/api/v1/public/plants/{address}` | das Profil, so wie es die Vorschau zeigt; dazu `year_review` und `before_after`, wenn der Garten sie eingeschaltet hat und es etwas zu zeigen gibt, sonst fehlen die Felder |
| `GET` | `/api/v1/public/plants/{address}/events` | die freigegebenen Ereignisse, neuester Tag zuerst: Satz, Tag, Fotos und ob es automatisch geschah. Nie eine Uhrzeit oder ein Name. `limit` (1-50, sonst 20), `cursor`, `lang` (`de`, `en`); höchstens die jüngsten 1000 |
| `POST` | `/api/v1/public/plants/{address}/report` | dem Betreiber ein Problem melden: `{"reason": "spam", "message": "…"}` (`202`) |
| `GET` | `/p/{address}` | die Seite, die du weitergibst; ein Messenger liest daraus Name und Bild. Suchmaschinen werden abgewiesen, außer der Garten hat sie für ein Profil der Stufe `public` mit `allow_indexing` zugelassen |

`{address}` ist die Adresse des Profils, bei der Stufe `unlisted` mit dem geheimen Teil: `mona-monstera~3f0c…`. Eine frühere Adresse leitet mit `301` weiter, solange das Ziel zu sehen ist. Ist das Profil `unlisted`, braucht auch sie den gültigen geheimen Teil.

In jedem anderen Fall kommt dieselbe Antwort `404 public_profile.not_found` mit denselben Kopfzeilen: unbekannte Adresse, nur im Garten sichtbar, gesperrt, gelöscht, Cannabis, falscher geheimer Teil oder öffentliche Profile ausgeschaltet. Auch eine Störung im Server sieht so aus, ebenso eine längere Adresse wie `/p/mona/`.

Eine Meldung bekommt für jede Adresse dieselbe Antwort. Eine Mail geht nur hinaus, wenn die meldende Person das Profil sehen kann. Gründe sind `illegal_content`, `personal_data`, `harassment`, `spam`, `copyright` und `other`; der Text hat höchstens 1 000 Zeichen. Die Mail nennt Adresse, Grund und Text. Über die meldende Person speichert Kamerplanter nichts.

| Status | `error_code` | Bedeutung |
|--------|--------------|-----------|
| `429` | `public.rate_limited` | Zu viele Abrufe von dir oder von allen zusammen. Das sagt nichts darüber, ob es das Profil gibt |
| `429` | `public.report_limited` | Zu viele Meldungen an einem Tag |
| `503` | `public.reports_unavailable` | Die Installation nimmt keine Meldungen an |

### Profil sperren (Betreiber)

Nur für Plattform-Admins, im Full- und im Light-Modus. <!-- REQ-055 §9.5, F-42 -->

| Methode | Pfad | Wirkung |
|---------|------|---------|
| `GET` | `/api/v1/admin/plant-profiles` | gesperrte Profile; mit `?address=` das Profil an einer Adresse, Großbuchstaben zählen wie kleine |
| `POST` | `/api/v1/admin/plant-profiles/{key}/block` | sperren; `reason` wie bei einer Meldung |
| `POST` | `/api/v1/admin/plant-profiles/{key}/release` | Sperre aufheben, das Profil ist wieder im Zustand davor; `reason`: `resolved`, `mistake` oder `other` |

Sperren und Aufheben brauchen die Bestätigung `plant_identity_moderation`, siehe [Authentifizierung](../api/authentication.md); im Light-Modus entfällt sie. Die Antwort nennt Schlüssel, Adresse und Zustand, aber weder Texte noch Garten.

## Verknüpfte Konten {#verknuepfte-konten}

Konten bei anderen Diensten, die ein Garten für eine Pflanze (`scope: identity`) oder für sich selbst (`scope: tenant`) verknüpft hat. Pfad: `/api/v1/t/{tenant_slug}/social/`. <!-- REQ-055 §23.5, F-46 -->

!!! warning "Noch nicht implementiert"
    Ein Konto zu verknüpfen geht noch nicht; der Weg über die Anmeldung beim Dienst folgt. Bis dahin sind die Listen leer.

| Methode | Pfad | Wirkung | Rolle |
|---------|------|---------|-------|
| `GET` | `/providers` | `{"enabled": false, "providers": []}`: ob sich Konten verknüpfen lassen und bei welchen Diensten. Antwortet immer, auch ausgeschaltet | Betrachter |
| `GET` | `/connections` | alle Verknüpfungen des Gartens mit Kontoname, Server und Zustand, auch die der letzten 30 Tage getrennten | Betrachter |
| `GET` | `/connections/{key}` | eine davon | Betrachter |
| `POST` | `/connections/{key}/pause` und `/resume` | pausieren und fortsetzen; ein zweites Mal ändert nichts | Gärtner; `tenant`: Leitung |
| `POST` | `/{provider}/disconnect` | trennen: `{"connection_key": "…"}` | wer das Konto verknüpft hat (solange Gärtner) und die Leitung; `tenant`: nur die Leitung, mit der Bestätigung `social_connection_disconnect`, siehe [Authentifizierung](../api/authentication.md) |

Die Erlaubnis, die der Dienst erteilt hat, steht in keiner Antwort. Beim Trennen vernichtet Kamerplanter sie sofort und bittet dann den Dienst, sie zurückzunehmen. Bestätigt er das nicht, steht in der Antwort `"status_reason": "remote_revoke_failed"`: Nimm sie dann in den Einstellungen deines Kontos dort selbst zurück. Ist der gespeicherte Eintrag beschädigt, fehlt er in der Liste; trennen kannst du ihn trotzdem, die Antwort ist dann `204` ohne Inhalt.

Mit `SOCIAL_ENABLED=false` antworten alle Pfade außer `/providers` mit `404`, im Light-Modus die schreibenden mit `403`. Fehlercodes: `connection.not_found` (`404`, auch für ein Konto eines anderen Gartens), `connection.revoked` (`409`, schon getrennt), `connection.invalid_transition` (`422`, zum Beispiel Fortsetzen einer Pause, die niemand von Hand begonnen hat).

## Pflanzinstanzen: Entfernen mit Abschlussart & Überlebens-Statistik

Alle Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/plant-instances/` und erfordern ein gültiges JWT-Token. <!-- REQ-003 E5/G1 -->

### Pflanze entfernen (mit optionaler Abschlussklassifizierung)

Entfernt eine Pflanzinstanz. Der Request-Body ist optional und abwärtskompatibel: ein leerer Body (bzw. gar kein Body) entspricht dem bisherigen einfachen Entfernen ohne Klassifizierung.

```
POST /api/v1/t/{tenant_slug}/plant-instances/{key}/remove
```

**Request-Body (optional):**

```json
{
  "termination_type": "died",
  "termination_cause": "pest"
}
```

| Feld | Typ | Pflicht | Werte |
|------|-----|---------|-------|
| `termination_type` | string \| null | Nein | `harvested`, `senesced`, `died`, `cancelled` |
| `termination_cause` | string \| null | Nein — nur zusammen mit `termination_type: "died"` gültig | `disease`, `pest`, `frost`, `heat`, `drought`, `waterlogging`, `neglect`, `mechanical`, `unknown` |

**Verhalten:**

- Ohne Body oder mit `termination_type: null`: reines Entfernen, wie vor der Einführung dieser Felder — `removed_on` wird gesetzt, keine weitere Klassifizierung.
- Mit `termination_type: "died"`: Die aktuelle Wachstumsphase wird über die Phasenübergangs-Engine **eingefroren** (der offene Phasenhistorie-Eintrag wird geschlossen, ohne eine Seneszenz-Transition auszulösen), und `termination_cause` wird für die Verlustursachen-Auswertung übernommen.
- Bei jedem Wert von `termination_type`: Offene Aufgaben und Pflegeerinnerungen der Pflanze werden aus der Warteschlange entfernt; abgeschlossene/übersprungene Aufgaben bleiben als Historie erhalten.

**Response (200):** `PlantResponse` — enthält jetzt zusätzlich die Felder `termination_type` und `termination_cause` (beide `null`, wenn nicht klassifiziert).

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `404` | Pflanzinstanz nicht gefunden oder gehört nicht zum Mandanten |
| `409` | Die Phase der Pflanze wurde gleichzeitig geändert; lies den Stand neu und wiederhole die Anfrage |
| `422` | `termination_cause` gesetzt, aber `termination_type` ungleich `died` (`VALIDATION_ERROR`) |

**Beispiel — Verlust durch Schädlingsbefall:**

```bash
curl -X POST \
  "https://api.example.com/api/v1/t/mein-garten/plant-instances/plant_instances/101/remove" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"termination_type": "died", "termination_cause": "pest"}'
```

### Überlebens-Statistik abrufen

Liefert eine mandantenweite Auswertung aller Pflanzinstanzen: Überlebensrate, Aufschlüsselung nach Abschlussart, nach Wachstumsphase (nur ungeplante Verluste) und nach Verlustursache.

```
GET /api/v1/t/{tenant_slug}/plant-instances/survival-stats
```

**Response (200):**

```json
{
  "total": 42,
  "terminated": 18,
  "active": 24,
  "died": 3,
  "survived": 39,
  "survival_rate": 0.9286,
  "by_termination_type": [
    { "termination_type": "harvested", "count": 12 },
    { "termination_type": "died", "count": 3 },
    { "termination_type": "cancelled", "count": 2 },
    { "termination_type": "senesced", "count": 1 }
  ],
  "by_termination_cause": [
    { "termination_cause": "pest", "count": 2 },
    { "termination_cause": "frost", "count": 1 }
  ],
  "loss_by_phase": [
    { "phase_name": "seedling", "count": 2 },
    { "phase_name": "vegetative", "count": 1 }
  ]
}
```

`survived` zählt jede Pflanze, die **kein** ungeplanter Verlust war — geerntete, natürlich abgestorbene, abgebrochene und noch aktive Pflanzen zählen alle als überlebt; nur `termination_type: "died"` zählt als Verlust. `loss_by_phase` ist nach dem aufgelösten Phasen-**Namen** aggregiert (nicht nach Phasen-Key), damit dieselbe kanonische Phase über mehrere Arten hinweg zusammengefasst wird, und absteigend nach Anzahl sortiert.

!!! note "Reihenfolge der Routen"
    `/survival-stats` ist im Router **vor** `/{key}` deklariert, damit der literale Pfad nicht versehentlich als Pflanzen-Key interpretiert wird.

### Siehe auch

- [Wachstumsphasen — Benutzerhandbuch: Eine Pflanze entfernen](../user-guide/growth-phases.md#pflanze-entfernen)
- [Wachstumsphasen — Benutzerhandbuch: Überlebensrate und Verlustursachen auswerten](../user-guide/growth-phases.md#ueberlebensrate-verlustursachen)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Pflanzinstanzen: Kindel-Abstammung (`mother_key`)

Wenn eine monokarpische Mutterpflanze automatisch in ihre letzte Blühphase wechselt, erzeugt Kamerplanter automatisch eine neue Pflanzinstanz (das Kindel) und verknüpft sie mit der Mutterpflanze. <!-- REQ-003 D10 / REQ-017 -->

### Zusätzliches Feld in der Pflanzinstanz-Antwort

```
GET /api/v1/t/{tenant_slug}/plant-instances/{key}
```

Die `PlantResponse` enthält seit dieser Erweiterung zusätzlich:

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `mother_key` | string \| null | Schlüssel der Mutterpflanze, aus der diese Instanz als Kindel hervorgegangen ist. `null` für direkt angelegte Pflanzen. |

Die maßgebliche Abstammungsbeziehung ist zusätzlich als Graph-Kante `descended_from` (Kindel → Mutter) hinterlegt; `mother_key` spiegelt sie für einen günstigen Zugriff aus dem Frontend, ohne dass dafür eine Graph-Traversal-Abfrage nötig ist.

### Auslöser und Verhalten

- Der automatische Kindel-Spawn wird ausgelöst, sobald eine als monokarpisch konfigurierte Pflanzenart (`flowering_strategy: "monocarpic"`) automatisch in eine ihrer terminalen reproduktiven Phasen (Blüte, Fruchtentwicklung oder Reife) übergeht.
- Genau eine neue Pflanzinstanz wird angelegt; ein erneutes Auswerten desselben Übergangs erzeugt **kein** zweites Kindel (idempotent — geprüft über die `descended_from`-Kante des Kindels; von Hand erfasste Stecklinge der Mutter zählen nicht).
- Das Kindel übernimmt `tenant_key`, `species_key`, `cultivar_key` und den Standort der Mutter, **aber keinen Platz** (`slot_key: null`) — die Mutterpflanze behält ihren Platz, während sie seneszent auswelkt. Als `planted_on` wird das Datum des Übergangs übernommen.
- Zusätzlich zur Kante wird ein `PropagationEvent` mit `method: "clone"` persistiert (Mutter → Kindel).

!!! note "Kein eigener Endpunkt, kein manuelles Auslösen"
    Der Kindel-Spawn ist ein Seiteneffekt des automatischen Phasenübergangs (siehe [Wachstumsphasen — Automatische Phasenübergänge](../user-guide/growth-phases.md#automatische-phasenuebergaenge)) und besitzt **keinen** eigenen REST-Endpunkt zum manuellen Auslösen oder zum Abfragen der Vermehrungshistorie. Die volle Vermehrungs-API (Abstammungs-Traversal, Auflistung von Vermehrungsereignissen je Pflanze) bleibt REQ-017-Folgearbeit. <!-- REQ-017 -->

### Siehe auch

- [Wachstumsphasen — Benutzerhandbuch: Monokarpische Pflanzen](../user-guide/growth-phases.md#monokarpische-pflanzen)
- [Vermehrungsmanagement — Benutzerhandbuch](../user-guide/propagation.md#automatische-kindel-fortfuehrung)
- [Datenbankschema — Pflanzinstanz-Graph](database-schema.md#pflanzinstanz-graph)

---

## Lebenszyklus-Konfiguration: Abgeleitetes Feld `grown_as_annual`

Botanisch mehrjährige Arten, die in der Praxis wie einjährige Pflanzen kultiviert werden (klassisches Beispiel: die Tomate), erhalten in der Lebenszyklus-Antwort ein abgeleitetes, rein lesendes Flag. <!-- REQ-001 / REQ-003 -->

### Zusätzliches Feld in der Lebenszyklus-Antwort

```
GET /api/v1/species/{species_key}/lifecycle
```

Die `LifecycleResponse` enthält zusätzlich:

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `grown_as_annual` | boolean | `true`, wenn `cultivation_cycle_type == "annual"` und gleichzeitig `cycle_type != "annual"` — die Art wird also praktisch einjährig kultiviert, obwohl sie botanisch nicht einjährig ist. |

!!! note "Abgeleitet, nicht persistiert, kein Request-Feld"
    `grown_as_annual` ist ein serverseitig berechnetes Antwortfeld (`computed_field`): Es wird bei jeder Anfrage neu aus `cycle_type` und `cultivation_cycle_type` ermittelt, ist niemals eigenständig in der Datenbank gespeichert und lässt sich nicht per `POST`/`PUT` setzen — ein im Request-Body mitgesendeter Wert wird ignoriert.

### Siehe auch

- [Wachstumsphasen — Benutzerhandbuch: Botanischer Lebenszyklus vs. Anbau-Zyklustyp](../user-guide/growth-phases.md#botanischer-lebenszyklus-vs-anbau-zyklustyp)

---

## Anforderungsprofile: Herkunft der Lichtdauer (`photoperiod_source`)

Ein Anforderungsprofil einer Phase hält fest, woher seine Lichtdauer `photoperiod_hours` stammt. Nur eine belegte Lichtdauer sagt etwas über die Pflanze; der Zelt-Hinweis vergleicht nur solche. <!-- REQ-003, REQ-053 §9.2a, #2857 -->

| Wert | Bedeutung |
|------|-----------|
| `sourced` | Aus einem Steckbrief der Saatdaten oder von einer Person über `POST`/`PUT /api/v1/profiles/requirements` gespeichert |
| `generated` | Vom Profil-Generator aus seiner Phasenvorlage genommen, die für alle Arten gleich ist (auch `POST /api/v1/profiles/generate-defaults/{phase_key}`) |
| `default` | Niemand hat sie gewählt: Die Vorlage kennt die Phase nicht, es gilt der Rückfallwert 18,0 h |
| `null` | Profil aus der Zeit vor dem Feld, Herkunft unbekannt |

- `GET /api/v1/profiles/requirements/{phase_key}` liefert das Feld mit.
- `POST /api/v1/profiles/requirements` und `PUT /api/v1/profiles/requirements/{key}` setzen es immer auf `sourced`. Ein `photoperiod_source` im Request-Body wird ignoriert; ein Client kann keine andere Herkunft angeben.
- Bestehende Installationen brauchen keine Migration: Beim Start schreiben die Saat-Loader `sourced` in jedes Profil, dessen Lichtdauer ein Steckbrief nennt. Andere Profile behalten ihre Herkunft.

**Zelt-Hinweis in `GET /api/v1/t/{slug}/locations/{key}/summary`.** `tent_hints[]` bildet Gruppen (`groups[]`) nur aus Lichtdauern mit `sourced`. Pflanzen mit `generated`, `default`, `null` oder ohne Profil zählen als unbekannt (`unknown_plant_count`, die ersten fünf in `unknown_plant_names`). Zwei Gruppen, mindestens eine Stunde auseinander, ergeben `tent.photoperiod_conflict` (`warning`); sonst ergeben mindestens zwei Pflanzen mit mindestens einer unbekannten `tent.photoperiod_unknown` (`info`). Pflanzen in einer Jungpflanzen-Phase zählen nicht mit.

---

## Anforderungsprofile: Phase ohne VPD-Ziel oder ohne Gießen

Zwei Felder eines Anforderungsprofils dürfen leer (`null`) sein. <!-- REQ-003, #3417 -->

| Feld | `null` bedeutet |
|------|-----------------|
| `vpd_target_kpa` | Der Steckbrief der Art nennt für diese Phase kein VPD-Ziel, zum Beispiel für eine ruhende Knolle |
| `irrigation_frequency_days` | In dieser Phase wird nicht gegossen, zum Beispiel im Trockenlager |

- `GET /api/v1/profiles/requirements/{phase_key}` liefert das leere Feld als `null`. Lies es nicht als `0`.
- `POST /api/v1/profiles/requirements` nimmt `null` an. Fehlt das Feld im Request-Body, gilt die Vorgabe `1.0`.
- `PUT /api/v1/profiles/requirements/{key}` leert ein Feld nur, wenn du `null` ausdrücklich sendest. Das geht bei `vpd_target_kpa`, `irrigation_frequency_days` und `co2_ppm`:

| Feld | `null` gesendet | Feld weggelassen |
|------|-----------------|------------------|
| `vpd_target_kpa` | leer | `1.0` |
| `irrigation_frequency_days` | leer | `1.0` |
| `co2_ppm` | leer | gespeicherter Wert bleibt |

---

## Arten: Sprachgetaggte Volksnamen (`common_names_i18n`)

Arten tragen ihre gebräuchlichen Namen zusätzlich nach Sprache sortiert. So lässt sich später pro Oberflächensprache der passende Name wählen. <!-- REQ-001 / UI-NFR-007 R-009a -->

### Felder

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `common_names` | Liste[string] | Flache Liste aller Namen in allen Sprachen — Grundlage für Suche, Formulare und CSV-Import. Bleibt unverändert bestehen. |
| `common_names_i18n` | Objekt (Sprachcode → Liste[string]) | Namen je Sprache in Präferenzreihenfolge, der erste Name ist der bevorzugte. Heute belegte Schlüssel: `de`, `en`. Standardwert `{}`. |

```json
{
  "scientific_name": "Solanum lycopersicum",
  "common_names": ["Tomate", "Tomato"],
  "common_names_i18n": { "de": ["Tomate"], "en": ["Tomato"] }
}
```

### Regeln

- Jeder Name in `common_names_i18n` muss auch in `common_names` stehen. Die Map ordnet vorhandene Namen einer Sprache zu und führt keinen eigenen Namen ein. Verstößt eine Anfrage dagegen, antwortet die API mit `422`; der Name wird nie stillschweigend ergänzt.
- Schlüssel sind kleingeschriebene Sprachcodes mit 2–3 Buchstaben (`de`, `en`, `fil`); andere Schlüssel führen zu `422`.
- Namen werden von Leerzeichen am Rand befreit, ein leerer Name führt zu `422`. Doppelte Namen innerhalb einer Sprache werden entfernt, eine Sprache ohne Namen wird weggelassen.

### Schreiben

`POST /api/v1/species` und `PUT /api/v1/species/{key}` akzeptieren `common_names_i18n` als optionales Feld:

| Anfrage | Wirkung |
|---------|---------|
| `POST` ohne das Feld | Die Art wird mit `{}` angelegt. |
| `PUT` ohne das Feld | Die gespeicherte Map bleibt erhalten. Namen, die du in diesem `PUT` aus `common_names` entfernst, verschwinden auch aus der Map. |
| `PUT` mit `{}` | Die Map wird geleert. |
| `PUT` mit einer Map | Die Map wird durch die gesendete ersetzt (Regeln siehe oben). |

### Lesen

`GET /api/v1/species` (und die Detailabfrage einer Art) liefert `common_names_i18n`. Dasselbe Feld enthalten die Art-Kurzinfos in Pflanzinstanzen (dort als `species_common_names_i18n` bzw. `common_names_i18n` im Art-Objekt), Pflanzdurchläufen, der Mischkultur-Verträglichkeit und den Arten-Listen der Phasenabläufe und Phasendefinitionen.

### Katalogdaten

Der mitgelieferte globale Katalog (213 Arten) enthält deutsche und englische Namen, abgeleitet aus den Pflanzen-Steckbriefen. Bestehende Installationen erhalten sie beim Start über den Seed-Abgleich, es ist keine Migration nötig. Der Abgleich betrifft nur Zeilen des globalen Katalogs; Arten, die einem Mandanten gehören, werden nie angefasst.

### Anzeigeregel

Angezeigt wird der Name in der Oberflächensprache, sonst der deutsche, sonst der wissenschaftliche Name. Hat eine Art keine Zuordnung (`{}`, zum Beispiel eine selbst angelegte oder per CSV importierte Art), steht der erste Eintrag von `common_names`. Für Arten mit Zuordnung ist der erste Eintrag keine zulässige Grundlage, weil die Reihenfolge der Liste keine Sprache trägt.

Die Web-Oberfläche und der Server folgen derselben Regel. Felder, in denen der Server einen einzelnen Anzeigenamen liefert, folgen der Sprache der Anfrage:

| Antwort | Feld |
|---------|------|
| `GET /api/v1/t/{slug}/care-reminders/dashboard` | `species_name` |
| `GET /api/v1/t/{slug}/dashboard/aggregated` (Widget `plant_grid`) | `species_common_name` |
| `GET /api/v1/t/{slug}/calendar/sowing` | `common_name` |
| `GET /api/v1/t/{slug}/locations/{key}/plant-states` | `species_name` |
| `GET /api/v1/t/{slug}/locations/{key}/succession-recommendation` | `common_name` |
| `GET /api/v1/t/{slug}/overwintering-profiles/hardiness-overview` | `species_common_name` |
| `GET /api/v1/t/{slug}/tasks/workflows` und `…/workflows/{key}/executions` | `species_name` |
| `GET /api/v1/t/{slug}/diary` | `species_name` (nur wenn der wissenschaftliche Name fehlt) |

Die Sprache kommt aus dem Header `Accept-Language`, den die Web-Oberfläche bei jeder Anfrage mit ihrer aktiven Sprache sendet. Der Server wertet ihn nach Gewicht (`q`) aus und unterstützt `de` und `en`. Ein anderer oder fehlender Header ergibt `de`. Die Druck-Endpunkte nehmen stattdessen ihren Parameter `locale`.

```bash
curl -H "Authorization: Bearer $TOKEN" -H "Accept-Language: en" \
  https://kamerplanter.example/api/v1/t/mein-garten/calendar/sowing
```

!!! note "Texte ohne Anfrage bleiben deutsch"
    Was der Server ohne Anfrage schreibt, entsteht in der kanonischen Sprache Deutsch: Erinnerungen, Benachrichtigungen, Zusammenfassungen der MCP-Werkzeuge und die Namen automatisch erzeugter Workflow-Vorlagen. Gespeicherte Namen behalten die Sprache, in der sie entstanden sind.

### Siehe auch

- [Stammdaten: Pflanzenarten — Benutzerhandbuch](../user-guide/plant-management.md)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Saison- & Überwinterungs-Automatik

Diese Endpunkte lesen den automatisch berechneten Saison-Zustand eines Standorts und das automatisch materialisierte Überwinterungsprofil einer Pflanze. Beides entsteht ohne Nutzerinteraktion, sobald eine Pflanze an einer frostexponierten Location zugeordnet wird — standardmäßig einer Location auf einem Freiland-, Gewächshaus- oder Balkon-Standort (`OVERWINTERING_SITE_TYPES`), oder einer Location mit einer manuellen Frostexpositions-Übersteuerung auf einem andersartigen Standort (siehe [Frostexposition einer Location festlegen](../user-guide/locations-substrates.md#frostexposition-einer-location-festlegen)) — beim Anlegen der Pflanze, bei einem Standortwechsel, sowie zusätzlich als Sicherheitsnetz aus der täglichen Saison-Auswertung — siehe [Saison-Automatik](../user-guide/season-automation.md) und [Überwinterung](../user-guide/overwintering.md) im Benutzerhandbuch. <!-- REQ-047 -->

Alle Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/` und erfordern ein gültiges JWT-Token.

### Saison-Zustand eines Standorts lesen

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/season-state
```

**Response (200):**

```json
{
  "site_key": "sites/12",
  "season_state_id": "season-4f2a9c1b3d0e",
  "phase": "pre_winter",
  "trigger_tier": "live",
  "trigger_reason_i18n_key": "pages.season.trigger.frostForecast",
  "season_year": 2026,
  "entered_phase_at": "2026-10-18T06:30:00Z",
  "last_min_temp_c": 3.5,
  "forecast_first_frost_date": "2026-10-24",
  "estimated_first_frost_md": "10-20",
  "estimated_last_frost_md": "04-15",
  "evaluated_at": "2026-10-19T06:30:00Z"
}
```

`phase` ∈ `growing`, `pre_winter`, `winter_dormancy`, `pre_spring`. `trigger_tier` ∈ `live`, `climatological`, `calendar` — welche Kaskadenstufe (siehe [Saison-Automatik](../user-guide/season-automation.md#woher-die-einschatzung-kommt-die-drei-datenquellen)) den Zustand aktuell bestimmt.

Existiert für den Standort noch kein Saison-Zustand, wertet der Endpunkt ihn lazy aus und persistiert das Ergebnis, statt `404` zurückzugeben.

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `404` | Standort nicht gefunden oder gehört nicht zum Mandanten |
| `409` | Standort hat keine Frostexposition: Weder ist sein Typ `outdoor`, `greenhouse` oder `balcony`, noch ist mindestens eine seiner Locations manuell als frostexponiert markiert — nur frostexponierte Standorte führen einen Saison-Zustand |

### Saison-Übersicht über alle Standorte

```
GET /api/v1/t/{tenant_slug}/season/overview
```

Liefert `{"states": [ ... ]}` mit einem `SeasonStateResponse`-Objekt (siehe oben) je frostexponiertem Standort des Mandanten — das sind Standorte vom Typ Freiland, Gewächshaus oder Balkon sowie andersartige Standorte mit mindestens einer manuell als frostexponiert markierten Location. Speist das Dashboard-Widget „Winterschutz" (siehe [Dashboard personalisieren](../user-guide/dashboard-personalization.md)).

### Überwinterungsprofil einer Pflanze lesen

```
GET /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering
```

**Response (200):** das `OverwinteringProfile`-Objekt inklusive `auto_generated`, `user_overridden`, `derived_path` (`A` = in-situ, `B` = verlagert) und `materialized_at`.

**Fehlercodes:** `404` wenn die Pflanze kein (materialisiertes) Profil hat — z. B. weil sie winterhart ist, an keinem frostexponierten Standort steht, oder noch kein Übergang in „Winter kündigt sich an" stattgefunden hat.

### Überwinterungsstatus einer Pflanze lesen

```
GET /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering/status
```

Additiver, rein lesender Begleit-Endpunkt zu `GET .../overwintering`: liefert **immer** `200`, auch ganz ohne Profil — praktisch für die Pflanzen-Detailseite, um zwischen „winterhart", „Schutz nötig, Plan folgt" und „Standort nicht frostexponiert" zu unterscheiden, ohne den 404-Fall des Profil-Endpunkts dafür zu missbrauchen.

**Response (200):** `PlantOverwinteringStatus`-Objekt:

```json
{
  "has_profile": false,
  "hardiness_light": "yellow",
  "will_materialize": true,
  "site_overwinterable": true
}
```

| Feld | Bedeutung |
|------|----------|
| `has_profile` | Ob bereits ein Überwinterungsprofil materialisiert ist. |
| `hardiness_light` | Winterhärte-Ampel (`green`, `yellow`, `red`) oder `null`, wenn sie sich nicht bestimmen lässt (z. B. fehlende Art- oder Standortzuordnung). |
| `will_materialize` | Ob (noch) automatisch ein Profil angelegt wird — `true` nur, wenn `site_overwinterable` und die Ampel nicht `green` ist. |
| `site_overwinterable` | Ob der Standort-Typ überhaupt frostexponiert ist (`outdoor`, `greenhouse`, `balcony`). `false` bei Innenbereich, Fensterbrett, Growzelt oder unauflösbarem Standort. |

**Fehlercodes:** keine — der Endpunkt antwortet immer mit `200`, auch für eine fremde oder unauflösbare Pflanze (Schutz vor einem Cross-Tenant-Existence-Oracle über den 404-Unterschied).

### Überwinterungsprofil übersteuern

```
PATCH /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering
```

Setzt einzelne Felder des Profils und markiert es als `user_overridden: true`. Danach ergänzt die Automatik nur noch fehlende Felder, überschreibt aber keine gesetzten Werte mehr.

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `404` | Pflanze bzw. Profil nicht gefunden oder gehört nicht zum Mandanten |
| `422` | Ungültiger Wert, oder die gewählte Schutzmaßnahme widerspricht der Winterhärte-Ampel (Invariante D5 — z. B. „Ausgraben & lagern" bei winterharter Einstufung) |

### Überwinterungsprofil auf Automatik zurücksetzen

```
POST /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering/reset
```

Setzt `user_overridden` auf `false` zurück und materialisiert das Profil erneut vollständig aus dem Art-Steckbrief und der Winterhärte-Ampel des Standorts.

**Fehlercodes:** `404` wenn Pflanze oder Profil nicht gefunden werden bzw. nicht zum Mandanten gehören.

### Siehe auch

- [Saison-Automatik — Benutzerhandbuch](../user-guide/season-automation.md)
- [Überwinterung — Benutzerhandbuch](../user-guide/overwintering.md)
- [Umgebungsvariablen — Saison- & Überwinterungs-Automatik](environment-variables.md#saison-uberwinterungs-automatik)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Pflanzenerkennung: Referenzbild-Beitrag (Self-Hosted-Erkennung)

Beim Anlegen einer Pflanze aus einer Foto-Identifikation heraus kann ein Nutzer das Identifikationsfoto optional als Trainingsreferenz für die selbst-gehostete DINOv2-Erkennung beitragen (siehe [Foto der neuen Pflanze zuordnen — Benutzerhandbuch](../user-guide/plant-identification.md#foto-der-neuen-pflanze-zuordnen)). <!-- Issue #447 -->

```
POST /api/v1/t/{tenant_slug}/identification/reference
```

Erfordert ein gültiges JWT-Token und mindestens die Mandanten-Rolle **grower**. Nur verfügbar, wenn die selbst-gehostete DINOv2-Erkennung aktiv ist (`INFERENCE_SERVICE_ENABLED=true`) — der externe Pl@ntNet-Pfad besitzt keinen lokalen Referenz-Index.

**Request-Body:** `multipart/form-data`

| Feld | Typ | Pflicht | Beschreibung |
|------|-----|---------|-------------|
| `image` | file | Ja | JPEG- oder PNG-Bild, maximal `IDENTIFICATION_MAX_IMAGE_SIZE_MB` |
| `species_key` | string | Ja | Aufgelöster Art-Schlüssel, dem das Referenzbild zugeordnet wird |

!!! note "Kein `scientific_name`-Feld"
    Der Endpunkt erwartet **kein** Formularfeld `scientific_name`. Der wissenschaftliche Name wird serverseitig aus dem `species_key`-Datensatz abgeleitet; ein trotzdem mitgesendeter Wert wird ignoriert.

**Response (202 Accepted):** `ReferenceContributionResponse`

```json
{
  "accepted": true,
  "pending_review": true,
  "species_key": "species/123",
  "dim": 768
}
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `accepted` | boolean | Ob der Beitrag angenommen und indexiert wurde |
| `pending_review` | boolean | `true`, solange der Beitrag **quarantiert** ist (`is_active=false`) und noch nicht in die aktive Erkennung anderer Nutzer einfließt. Wird erst nach Freigabe durch einen Platform-Admin `false`. |
| `species_key` | string | Der Art-Schlüssel, dem das Referenzbild zugeordnet wurde |
| `dim` | integer \| null | Dimensionalität des berechneten Embedding-Vektors |

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `403` | Aktive Mandanten-Rolle unterhalb **grower** (z. B. **viewer**) |
| `403` | Einwilligung `reference_contribution` fehlt oder wurde widerrufen (`CONSENT_REQUIRED`) |
| `404` | `species_key` verweist auf keine bekannte Art |
| `409` | Selbst-gehostete Erkennung ist nicht aktiviert (`INFERENCE_SERVICE_ENABLED=false`) |
| `409` | Im Light-Modus ist der Beitrag abgeschaltet (REQ-034 §4.1) |
| `413` | Bild überschreitet `IDENTIFICATION_MAX_IMAGE_SIZE_MB` |
| `415` | `Content-Type` ist weder `image/jpeg` noch `image/png` |
| `422` | Bild lässt sich nicht dekodieren (beschädigt oder kein gültiges Bildformat) |
| `429` | Tages-Kontingent für Beiträge (`REFERENCE_CONTRIBUTION_RATE_LIMIT_PER_USER_DAY`) ausgeschöpft |

!!! note "Sicherheitsmodell (Quarantäne, Provenienz, Dedup)"
    Jeder Beitrag wird mit `source="user_contributed"`, `is_active=false` sowie beitragendem Nutzer und Mandant als Provenienz gespeichert — er beeinflusst die Erkennung anderer Mandanten daher nicht, bevor ein Platform-Admin ihn geprüft hat. Der Dedup-Schlüssel (`source_record_id`) wird aus Mandant, beitragendem Nutzer und dem SHA-256-Hash des normalisierten Bilds gebildet: Reichst du dasselbe Foto erneut ein, aktualisiert das deinen eigenen Eintrag statt einen weiteren anzulegen. Trägt eine andere Person dasselbe Bild bei — auch mandantenübergreifend —, bekommt sie seit Issue #1770 eine eigene Zeile; davor führte ein reiner Bild-Hash als Schlüssel dazu, dass ein solcher Beitrag auf der Zeile der zuerst beitragenden Person landete, wodurch deren Löschung auch den fremden Beitrag entfernte und die Löschung der zweiten Person ins Leere lief. Das Originalbild selbst wird nie persistiert — nur das Embedding.

### Siehe auch

- [Pflanze per Foto identifizieren — Benutzerhandbuch: Foto der neuen Pflanze zuordnen](../user-guide/plant-identification.md#foto-der-neuen-pflanze-zuordnen)
- [Referenzbilder kuratieren — Benutzerhandbuch](../user-guide/reference-image-curation.md)
- [Umgebungsvariablen — Foto-Identifikation](environment-variables.md#foto-identifikation-req-029)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Dashboards <!-- REQ-045 --> {#dashboards}

Jedes Mitglied hat in jedem Mandanten eigene Dashboards. Ein Dashboard besteht aus Ansichten, jede Ansicht hat ihr eigenes Layout. Eine Mindestrolle gibt es nicht, auch Beobachter schreiben ihre eigenen. API-Schlüssel werden mit `403` abgelehnt.

| Methode | Pfad | Zweck |
|---------|------|-------|
| `GET` | `/api/v1/t/{slug}/dashboards` | Deine Dashboards in diesem Mandanten |
| `GET` | `/api/v1/t/{slug}/dashboards/{key}` | Eines davon |
| `PATCH` | `/api/v1/t/{slug}/dashboards/{key}/views/{view_id}` | Layout einer Ansicht schreiben |
| `POST` | `/api/v1/t/{slug}/dashboards` | Dashboard anlegen oder duplizieren (`201`) |
| `PATCH` | `/api/v1/t/{slug}/dashboards/{key}` | Umbenennen, zum Standard machen, Ansichten benennen und ordnen |
| `PUT` | `/api/v1/t/{slug}/dashboards/order` | Dashboards ordnen |
| `POST` | `/api/v1/t/{slug}/dashboards/{key}/reset` | Erste Ansicht auf die Grundauswahl setzen, die übrigen löschen |
| `DELETE` | `/api/v1/t/{slug}/dashboards/{key}` | Dashboard löschen (`204`) |
| `POST` | `/api/v1/t/{slug}/dashboards/{key}/views` | Ansicht anlegen oder duplizieren (`201`) |
| `DELETE` | `/api/v1/t/{slug}/dashboards/{key}/views/{view_id}` | Ansicht löschen |

Solange du nichts gespeichert hast, liefert der Server ein abgeleitetes erstes Dashboard: mit deinem bisherigen `dashboard_layout` aus den Einstellungen oder mit `layout: null`, wenn du nie etwas angepasst hast (dann gilt die Grundauswahl deiner Erfahrungsstufe). Erst deine erste Änderung legt es an, auch das Anlegen eines zweiten Dashboards; der `key` bleibt dabei gleich.

```json title="PATCH …/views/view-1"
{
  "base_revision": 0,
  "layout": {
    "schema_version": 2,
    "widgets": [
      {"instance_id": "w-1", "widget_key": "harvest_forecast", "config": {"timeframe_days": 30}}
    ],
    "placements": {"lg": [{"instance_id": "w-1", "x": 0, "y": 0, "w": 4, "h": 4}]}
  }
}
```

`base_revision` ist die `revision` der Ansicht, auf der deine Änderung beruht. `layout: null` stellt die Grundauswahl wieder her. Die Antwort ist das ganze Dashboard mit der neuen Revision.

### Lesen für die Pflege-Widgets {#dashboard-widget-reads}

Jedes Widget lädt seine Daten selbst, mit seinen Einstellungen als Parametern. Lesen darf jedes Mitglied. <!-- REQ-009 §1.8 -->

| Methode | Pfad | Parameter |
|---------|------|-----------|
| `GET` | `/api/v1/t/{slug}/dashboard/tasks-due` | `location_key`, `limit` (1–20, Vorgabe 5), `include_overdue` (Vorgabe `true`) |
| `GET` | `/api/v1/t/{slug}/dashboard/plants-overview` | `group_by`: `phase` (Vorgabe) oder `location` |
| `GET` | `/api/v1/t/{slug}/tanks/overview` | `only_conspicuous` (Vorgabe `false`), `limit` (1–50, Vorgabe 10) |
| `GET` | `/api/v1/t/{slug}/care-reminders/dashboard` | `location_key`, `reminder_type` (mehrfach möglich), `range_days` (0–7) |

- `location_key` schließt die Bereiche darunter ein. Gibt es den Standort nicht mehr, ist die Antwort `404`.
- `tasks-due` enthält keine Pflege-Aufgaben und keine blockierten; `has_more` sagt, ob es mehr als `limit` gibt. Bei einem Gießen nach Plan (`is_planned_watering`) ist `name` ein technischer Schlüssel; `planned_run` und `planned_channel` nennen Durchlauf und Kanal. Steht ein Durchlauf an mehreren Standorten, zählt `location_name` sie auf und `location_key` ist `null`.
- `tanks/overview` nennt je Tank den jüngsten Füllstand in Prozent und in Litern, jeweils mit eigenem Zeitpunkt, `is_low` und den dringendsten Wartungsschritt (`next_step`). `total` zählt die passenden Tanks, `tanks_total` alle.
- Eine noch nie ausgeführte Wartung hat dort und in `…/tanks/maintenance/due` den Status `never_performed`; `next_due` und `days_until` sind dann `null`.
- `care-reminders/dashboard` ohne Parameter antwortet wie bisher. Neue Felder je Eintrag: `location_key`, `location_name`, `photo_uri`, `rain_deferred`, `task_key` und `occurrence`.
- `POST /api/v1/care-reminders/plants/{plant_key}/confirm` und `…/snooze` nehmen dieses `occurrence` entgegen. Wurde die Erinnerung inzwischen beantwortet, ist die Antwort `409` mit dem Code `care_reminder.already_answered`, und nichts wird doppelt eingetragen.

### Dashboards und Ansichten verwalten

Je Mandant sind höchstens 10 Dashboards möglich, je Dashboard höchstens 10 Ansichten. Namen haben 1 bis 60 Zeichen und dürfen doppelt vorkommen; `null` heißt „nicht benannt".

```json title="POST …/dashboards"
{
  "name": "Gewächshaus",
  "views": [{"name": "Übersicht", "layout": null}]
}
```

- **Anlegen:** Du schickst die Ansichten mit ihren Layouts mit. `layout: null` ist die Grundauswahl deiner Erfahrungsstufe, ein Layout ohne Widgets eine leere Ansicht. Für eine Kopie schickst du statt `views` das Feld `copy_of` mit dem `key`. Bei einer Ansicht gilt dasselbe mit `layout` oder `copy_of` (der `view_id`).
- **`replace_untouched: true`** ersetzt dein einziges Dashboard, falls du es nie geändert hast. Die Oberfläche nutzt das, wenn sie Dashboards aus dem Light-Modus übernimmt.
- **Ändern (`PATCH`):** Nur mitgeschickte Felder ändern sich. `is_default: true` macht das Dashboard zum Standard. `views` nennt alle Ansichten mit `view_id` und `name` in der neuen Reihenfolge.
- **Ordnen:** `{"keys": [...]}` nennt alle deine Dashboards in der neuen Reihenfolge.
- **Löschen:** War es das Standard-Dashboard, wird das erste verbleibende zum Standard.

| Status | Bedeutung |
|--------|-----------|
| `403` | Aufruf mit einem API-Schlüssel, oder kein Mitglied des Mandanten |
| `404` | Dashboard oder Ansicht gibt es für dich in diesem Mandanten nicht |
| `409` `DASHBOARD_REVISION_CONFLICT` | Die Ansicht wurde inzwischen geändert; es wurde nichts geschrieben. Lies neu und entscheide |
| `409` `DASHBOARD_STRUCTURE_CONFLICT` | Deine Liste nennt nicht genau die gespeicherten Dashboards oder Ansichten. Lies neu |
| `422` `DASHBOARD_LIMIT_REACHED`, `DASHBOARD_VIEW_LIMIT_REACHED` | Es gibt schon 10 Dashboards oder 10 Ansichten |
| `422` `LAST_DASHBOARD`, `LAST_DASHBOARD_VIEW` | Das letzte Dashboard und die letzte Ansicht lassen sich nur zurücksetzen |
| `422` | Ungültige Einstellung eines bekannten Widgets oder ein zu großes Layout. Ein unbekanntes Widget ist kein Fehler, es bleibt erhalten |

!!! note "Das Feld `dashboard_layout` der Einstellungen"
    `GET`/`PATCH /api/v1/t/{slug}/user-preferences` kennt `dashboard_layout` für ältere Clients weiter. Die Oberfläche schreibt es nicht mehr. Nach deinem ersten Speichern in einem Mandanten wirkt eine Änderung an diesem Feld dort nicht mehr.

### Siehe auch

- [Dashboard personalisieren — Benutzerhandbuch](../user-guide/dashboard-personalization.md)
- [Fehlerbehandlung](../api/error-handling.md)

---

## KI-Assistent <!-- REQ-031 --> {#ki-assistent}

!!! note "Teilweise verfügbar"
    Die hier dokumentierten Endpunkte sind implementiert und aktiv. Vom vollständigen Spezifikations-Umfang (u. a. Tipp-Karten-Erzeugung im Hintergrund, Tenant-Settings-Endpunkt, Provider-Verwaltung per API) sind bislang nur die unten aufgeführten Endpunkte umgesetzt — siehe die Hinweise je Abschnitt.

Alle Endpunkte antworten mit `404 Not Found`, wenn der Plattformbetreiber KI-Funktionen instanzweit deaktiviert hat (`AI_FEATURES_ENABLED=false`) — die KI-API existiert dann faktisch nicht. Details zur dreistufigen Freischaltung: [KI-Assistent — Benutzerhandbuch](../user-guide/ai-assistant.md#so-ist-der-ki-assistent-aufgebaut-drei-stufen-freischaltung).

### Wissensfrage im Light-Modus

!!! warning "Nur im Light-Modus"
    `/api/v1/public/ai/ask` und `/api/v1/public/ai/health` gibt es nur bei `KAMERPLANTER_MODE=light`. Im Full-Modus antworten beide Pfade mit `404`; die Wissensfrage ist dort `POST /api/v1/t/{tenant_slug}/ai/knowledge/ask` (siehe [Mandantenbezogene Endpunkte](#mandantenbezogene-endpunkte)).

Die Routen verlangen einen angemeldeten Principal (`get_current_user`); im Light-Modus ist das ohne Login immer der System-User, die Light-Oberfläche braucht also keine Anmeldung. IP-ratenbegrenzt (`AI_PUBLIC_RATE_LIMIT_PER_MIN`, Standard 10/Minute). Es wird **kein** Mandanten- oder Pflanzenkontext an die Wissensbasis übergeben.

```
POST /api/v1/public/ai/ask
```

**Request-Body:**

| Feld | Typ | Pflicht | Beschreibung |
|------|-----|---------|-------------|
| `question` | string | Ja | 3–2000 Zeichen |
| `language` | `de` \| `en` | Nein | Standard: `de` |

**Response (200):** `AiResponseSchema`

```json
{
  "answer_text": "VPD (Dampfdruckdefizit) beschreibt den Unterschied ...",
  "sources": [
    { "source_key": "vpd-basics", "source_type": "guide", "title": "VPD-Grundlagen", "score": 0.87, "language": "de" }
  ],
  "language": "de",
  "language_mismatch_warning": false,
  "uses_tenant_data": false,
  "uses_cloud_provider": false,
  "confidence": "high",
  "fallback_species": null,
  "cultivar_hint": null,
  "model_name": "gemma3:12b",
  "provider_type": "ollama",
  "kb_version": "ks-1.4.2-idx-20260420",
  "generated_at": "2026-07-11T10:15:00Z"
}
```

`confidence` ist einer von `high` | `medium` | `low` | `none` (ADR-002 — sinkt, wenn die Frage auf eine mandanteneigene Art/Sorte referenziert, die nicht in der Wissensbasis vorhanden ist).

```
GET /api/v1/public/ai/health
```

**Response (200):** `{ "healthy": true }`

### Mandantenbezogene Endpunkte

Alle folgenden Endpunkte liegen unter `/api/v1/t/{tenant_slug}/ai/` und erfordern ein gültiges JWT-Token sowie eine aktive Mandanten-Mitgliedschaft. Lesen (`GET`) und das Anlegen oder Löschen eigener Unterhaltungen darf jedes Mitglied; Tipps erneuern, verwerfen und als umgesetzt markieren, `/explain` und das Senden einer Nachricht verlangen mindestens die Rolle Gärtner (`grower`).

| Methode | Pfad | Beschreibung |
|---------|------|-------------|
| `GET` | `/ai/tips?context_type=&context_key=&language=` | Tipp-Karten für einen Kontext (cache-first) |
| `POST` | `/ai/tips/refresh?context_type=&context_key=&language=` | Tipp-Karten neu erzeugen (erzwingt Cache-Miss) |
| `POST` | `/ai/tips/{tip_key}/dismiss` | Tipp wegklicken |
| `POST` | `/ai/tips/{tip_key}/acted-on` | Tipp als umgesetzt markieren |
| `GET` | `/ai/daily-tip?language=` | Ein einzelner Tagestipp (kann `null` sein) |
| `POST` | `/ai/daily-tip/dismiss` | Heutigen Tagestipp wegklicken |
| `POST` | `/ai/explain` | „Warum?"-Erklärung für ein konkretes Element |
| `GET` | `/ai/conversations` | Konversationen auflisten |
| `POST` | `/ai/conversations` | Neue Konversation anlegen |
| `POST` | `/ai/conversations/{conversation_key}/messages` | Nachricht senden — Antwort als SSE-Stream |
| `DELETE` | `/ai/conversations/{conversation_key}` | Konversation sofort löschen (DSGVO Art. 17) |
| `GET` | `/ai/providers` | Verfügbare Provider auflisten (nur lesend) |
| `POST` | `/ai/knowledge/ask` | Freie Wissensfrage (ab Gärtner); Einwilligung `ai_knowledge_question`, mit Pflanzenwerten im `context` zusätzlich `ai_tenant_data_access`. Antwort `{ answer, question_type, model, usage, sources[], provider_type, uses_cloud_provider }` — die Cloud-Kennzeichnung stammt vom System-Standard-Provider der Plattform, weil der Knowledge Service mit seinem eigenen Modell antwortet. Ist dieses Modell ein Cloud-Modell, verlangt die Route zusätzlich `ai_cloud_processing` und `ai_allow_cloud_providers` des Gartens (sonst `403 AI_DISABLED_FOR_TENANT`); der Provider des Gartens zählt hier nicht |

!!! info "Nur über API / Betreiber-Konfiguration: Tenant-Freischaltung"
    Jeder dieser Endpunkte erfordert zusätzlich `tenant.settings.ai_features_enabled=true` — dafür gibt es aktuell weder eine Oberfläche noch einen eigenen `GET`/`PUT`-Endpunkt; das Feld lässt sich nur direkt am Mandanten-Dokument setzen. Ohne diese Freischaltung antworten alle mandantenbezogenen Endpunkte mit `403` und `{ "detail": "ai.disabled_for_tenant" }` (Fehlercode `AI_DISABLED_FOR_TENANT`).

`POST /ai/explain` erwartet folgenden Request-Body:

| Feld | Typ | Beschreibung |
|------|-----|-------------|
| `subject_type` | `task` \| `reminder` \| `phase_transition` \| `feeding_event` | Art des zu erklärenden Elements |
| `subject_key` | string | Schlüssel des Elements |
| `question_template_id` | string | ID der kuratierten Frage-Vorlage |
| `language` | `de` \| `en` | Optional, Standard: `de` |

`POST /ai/conversations/{conversation_key}/messages` liefert die Antwort als `text/event-stream` (SSE) mit den Event-Typen `token` (einzelnes Antwort-Token), `done` (finale `AiResponseSchema` als JSON) und `error`.

**Fehlercodes (alle mandantenbezogenen Endpunkte):**

| HTTP-Status | Fehlercode | Bedeutung |
|-------------|-----------|----------|
| `404` | — | KI-Funktionen instanzweit deaktiviert (Stufe 1) |
| `403` | `AI_DISABLED_FOR_TENANT` | KI-Funktionen für diesen Mandanten deaktiviert (Stufe 2) |
| `403` | `CONSENT_REQUIRED` | Erforderliche Einwilligung fehlt (Stufe 3; der fehlende Zweck steht maschinenlesbar in `details[0].purpose`: `ai_knowledge_question`, `ai_tenant_data_access` oder `ai_cloud_processing`) |

### Globale Endpunkte (Platform-Admin)

```
GET /api/v1/ai/knowledge-service/health
```

Erfordert Platform-Admin-Rechte. Nur im Vollmodus gemountet (`KAMERPLANTER_MODE=full`). Liefert `{ "healthy": true|false }`.

### Siehe auch

- [KI-Assistent — Benutzerhandbuch](../user-guide/ai-assistant.md)
- [Datenschutz & DSGVO — Benutzerhandbuch](../user-guide/privacy.md)
- [Umgebungsvariablen — KI-Assistent](environment-variables.md#ki-assistent)
- [Fehlerbehandlung](../api/error-handling.md)

---

## CV-Krankheitsdiagnose <!-- REQ-038 -->

Bildbasierte **Zustandsdiagnose** (Krankheit, Nährstoffmangel, ergänzend Schädling) aus einem Blattfoto — abgegrenzt von der Artbestimmung ([Pflanzenerkennung](#pflanzenerkennung-referenzbild-beitrag-self-hosted-erkennung)) und von der spezialisierten [Schädlingserkennung](../user-guide/pest-detection.md): Diese Diagnose beantwortet „was fehlt der Pflanze?", nicht „welche Art/welcher Schädling ist das?". Die Erkennung läuft self-hosted im Inference-Service; das hochgeladene Foto wird serverseitig von EXIF-Metadaten bereinigt und **nicht dauerhaft gespeichert** — nur ein SHA-256-Fingerabdruck bleibt erhalten (`image_deleted_at` ist bei jeder Antwort gesetzt).

Alle Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/cv-diagnosis/` und erfordern ein gültiges JWT-Token. Lesende Endpunkte (`/status`, `/history`) benötigen keine besondere Mandanten-Rolle; schreibende Endpunkte (`/diagnose`, `/diagnose/{request_key}/confirm`) erfordern mindestens die Rolle **grower**.

!!! danger "Immer nur eine Hypothese — nie automatisch behandelt"
    Jede Antwort enthält ein nie-leeres Feld `disclaimer`. Eine CV-Diagnose erzeugt **niemals** automatisch eine Behandlung und umgeht **kein** Karenz-Gate (siehe [Pflanzenschutz (IPM)](../user-guide/pest-management.md)) — `POST .../confirm` legt höchstens eine IPM-Inspektions-**Vorlage** an, die du selbst prüfst und bestätigst.

### Verfügbarkeit prüfen

```
GET /api/v1/t/{tenant_slug}/cv-diagnosis/status
```

**Response (200):** `CvDiagnosisStatusResponse`

```json
{
  "available": false,
  "feature_enabled": false,
  "adapter_key": "local_cv_diagnosis",
  "phenotype_available": false,
  "class_count": 0
}
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `available` | boolean | Ob die Funktion nutzbar ist (`feature_enabled` **und** ein geladenes Klassifikator-Modell). Steuert, ob eine künftige Foto-Diagnose-Schaltfläche im Frontend eingeblendet wird. |
| `feature_enabled` | boolean | Betreiber-Schalter (`CV_DIAGNOSIS_ENABLED`), unabhängig davon, ob bereits ein Modell geladen ist. |
| `adapter_key` | string | Kennung des aktiven Adapters. Aktuell nur `local_cv_diagnosis` (self-hosted, keine Bilddaten verlassen die Instanz). |
| `phenotype_available` | boolean | Ob die PlantCV-Phänotyp-Pipeline im Inference-Service verfügbar ist. |
| `class_count` | integer | Anzahl der vom geladenen Klassifikator unterstützten Krankheits-/Mangel-/Schädlingsklassen. |

### Foto-Diagnose durchführen

```
POST /api/v1/t/{tenant_slug}/cv-diagnosis/diagnose
```

Erfordert mindestens die Mandanten-Rolle **grower** — die Rolle **viewer** erhält `403`. Die Einwilligung `plant_diagnosis` ist im **Voll-Modus** Pflicht und wird serverseitig geprüft (`403 CONSENT_REQUIRED` ohne erteilte Einwilligung); im [Light-Modus](../user-guide/light-mode.md) entfällt die serverseitige Prüfung, da dort kein Consent-Subsystem existiert (siehe [Datenschutz & DSGVO](../user-guide/privacy.md)).

**Request-Body:** `multipart/form-data`

| Feld | Typ | Pflicht | Beschreibung |
|------|-----|---------|-------------|
| `image` | file | Ja | JPEG- oder PNG-Bild, maximal `CV_DIAGNOSIS_MAX_IMAGE_SIZE_MB` (Standard 5 MB) |
| `plant_key` | string | Nein | Pflanzinstanz, der die Diagnose zugeordnet wird |

**Query-Parameter:**

| Parameter | Typ | Standard | Beschreibung |
|-----------|-----|---------|-------------|
| `phenotype` | boolean | `false` | Zusätzlich PlantCV-Phänotyp-Kennzahlen berechnen (Blattfläche, Grün-Index, Anteil verfärbter/nekrotischer Fläche) — nur wirksam, wenn `phenotype_available == true` |

**Response (200):** `CvDiagnosisResponse`

```json
{
  "key": "plant_diagnosis_requests/abc123",
  "plant_instance_key": "plant_instances/101",
  "inspection_key": null,
  "classifications": [
    {
      "label": "septoria_leaf_spot",
      "category": "disease",
      "scientific_name": null,
      "probability": 0.74,
      "highlight": false,
      "matched_disease_key": "diseases/septoria",
      "matched_pest_key": null,
      "matched_symptom_slug": null
    }
  ],
  "phenotype": null,
  "model_meta": {
    "model_name": "kamerplanter-leaf-disease-v1",
    "training_base": "imagenet-dinov2-backbone",
    "fine_tuned_on": ["plantdoc-ccby4"],
    "onnx_checksum": "sha256:...",
    "model_version": "20260601",
    "class_count": 17
  },
  "adapter_key": "local_cv_diagnosis",
  "is_confident": false,
  "disclaimer": "Nur eine Einschätzung der Bilderkennung — keine gesicherte Diagnose. Bitte den Verdacht fachlich prüfen, bevor du behandelst; bei Unsicherheit einen zweiten Blick einholen.",
  "confirmed_labels": [],
  "image_hash": "sha256:9f86d0...",
  "image_deleted_at": "2026-07-11T14:30:02Z",
  "created_at": "2026-07-11T14:30:00Z"
}
```

| Feld | Bedeutung |
|------|----------|
| `classifications[].category` | `disease`, `deficiency`, `pest` oder `healthy` (keine Auffälligkeit erkannt) |
| `classifications[].probability` | Konfidenz 0.0–1.0. Treffer unterhalb der Anzeige-Schwelle (`CV_CLASSIFIER_CONFIDENCE_SHOW`) werden verworfen und erscheinen nicht in der Liste. |
| `classifications[].highlight` | `true` ab der Hervorhebungs-Schwelle (`CV_CLASSIFIER_CONFIDENCE_HIGHLIGHT`) — reine UI-Betonung, **kein** Auto-Accept |
| `classifications[].matched_disease_key` / `matched_pest_key` | Gegen die IPM-Stammdaten ([Pflanzenschutz](../user-guide/pest-management.md)) gematchter Schlüssel, nur bei `category` `disease` bzw. `pest` |
| `classifications[].matched_symptom_slug` | Nur bei `category == "deficiency"` gesetzt — REQ-010 kennt (noch) keine eigene Mangel-Stammdaten-Collection, das Matching läuft stattdessen über Symptom-Slugs |
| `is_confident` | `true`, wenn mindestens ein aktionabler Treffer (`disease`/`deficiency`/`pest`) hervorgehoben ist. Bedeutet **nicht** „bestätigt" — nur eine UI-Einstufung |
| `model_meta` | Modellkarte/Provenienz: `fine_tuned_on` listet die Trainingsquelle (`plantdoc-ccby4` — CC-BY-4.0; **PlantVillage wird nicht verwendet**, siehe [Lizenzhinweise](#lizenzhinweise-req-038)) |
| `image_hash` / `image_deleted_at` | Beleg, dass **kein** Originalbild gespeichert wird — nur der Fingerabdruck bleibt erhalten |

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `403` | Aktive Mandanten-Rolle unterhalb **grower**, oder Einwilligung `plant_diagnosis` fehlt (Voll-Modus) |
| `413` | Bild überschreitet `CV_DIAGNOSIS_MAX_IMAGE_SIZE_MB` bzw. die interne Pixel-Bombe-Grenze |
| `415` | `Content-Type` ist weder `image/jpeg` noch `image/png` |
| `422` | Bild lässt sich nicht dekodieren (beschädigt oder kein gültiges Bildformat) |
| `503` | Der self-hosted Klassifikator ist nicht aktiviert oder nicht erreichbar (`CV_DIAGNOSIS_ENABLED=false` oder kein geladenes Modell) |

### Diagnose zu einer IPM-Inspektionsvorlage bestätigen

```
POST /api/v1/t/{tenant_slug}/cv-diagnosis/diagnose/{request_key}/confirm
```

Erfordert mindestens die Mandanten-Rolle **grower**. Legt aus den bestätigten Klassen eine [IPM-Inspektion](../user-guide/pest-management.md) als **Vorschlag** an — **niemals** automatisch eine Behandlung; das Karenz-Gate bleibt in jedem Fall aktiv.

**Request-Body:**

```json
{
  "plant_key": "plant_instances/101",
  "confirmed_labels": ["septoria_leaf_spot"]
}
```

| Feld | Typ | Pflicht | Beschreibung |
|------|-----|---------|-------------|
| `plant_key` | string | Ja | Pflanzinstanz, der die angelegte Inspektion zugeordnet wird |
| `confirmed_labels` | Liste[string] | Nein | Zu bestätigende Klassen-Labels; ohne Angabe werden die hervorgehobenen (`highlight == true`) Klassen übernommen |

**Response (201):** `ConfirmDiagnosisResponse`

```json
{
  "inspection_key": "inspections/42",
  "detected_disease_keys": ["diseases/septoria"],
  "detected_pest_keys": [],
  "confirmed_labels": ["septoria_leaf_spot"]
}
```

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `403` | Aktive Mandanten-Rolle unterhalb **grower** |
| `404` | `request_key` unbekannt oder gehört nicht zum Mandanten (Cross-Tenant-Zugriff schlägt ohne Unterscheidung fehl — kein Existence-Oracle) |

### Diagnose-Historie abrufen

```
GET /api/v1/t/{tenant_slug}/cv-diagnosis/history
```

**Query-Parameter:**

| Parameter | Typ | Standard | Beschreibung |
|-----------|-----|---------|-------------|
| `limit` | integer | `20` | Maximale Anzahl Einträge (1–100) |

**Response (200):** Liste von `CvDiagnosisResponse` (siehe oben), sortiert nach Erstellungsdatum absteigend, beschränkt auf die eigenen Diagnosen des angemeldeten Nutzers im aktuellen Mandanten.

### Lizenzhinweise {#lizenzhinweise-req-038}

Der Klassifikator ist auf dem **PlantDoc**-Datensatz (CC-BY-4.0, Attribution) plus eigenen kuratierten Realdaten fine-getunt; die Phänotyp-Pipeline nutzt **PlantCV** (MPL-2.0, unverändert als Bibliothek). **PlantVillage wird nicht verwendet** (Lizenz ungeklärt). Vollständige Attributionstexte: [`NOTICE.md`](https://github.com/nolte/kamerplanter/blob/main/NOTICE.md#cv-disease-diagnosis-req-038).

### Siehe auch

- [Meiner Pflanze geht es schlecht — Symptom-Diagnose](../user-guide/plant-health-troubleshooting.md)
- [Schädlingserkennung per Foto](../user-guide/pest-detection.md)
- [Pflanzenschutz (IPM)](../user-guide/pest-management.md)
- [Datenschutz & DSGVO — KI-Krankheitsdiagnose](../user-guide/privacy.md#ki-krankheitsdiagnose-plant_diagnosis)
- [Umgebungsvariablen — CV-Krankheitsdiagnose](environment-variables.md#cv-krankheitsdiagnose-req-038)

---

## Aquaponik <!-- REQ-026 -->

Aquaponik führt Fisch-Pflanzen-Kreislaufsysteme ein: Fischbestand, Wassertests mit automatisch berechnetem freiem Ammoniak, Biofilter-Cycling-Erkennung, Fütterung und Nährstoff-Supplementierung. Das Frontend deckt bislang nur einen Teil der API ab (Systeme anlegen/auflisten, Wassertest erfassen, Einfahrfortschritt und Wasserqualität lesen) — siehe [Aquaponik — Benutzerhandbuch: Für technische Nutzer / Self-Hoster](../user-guide/aquaponics.md#fur-technische-nutzer-self-hoster) für die vollständige, noch UI-lose Restfläche der API.

**Mandantenspezifisch** unter `/api/v1/t/{tenant_slug}/aquaponics/` (28 Endpunkte, schreibende Aufrufe erfordern mindestens die Rolle **grower**, Systeme löschen erfordert **admin**):

| Ressourcengruppe | Endpunkte (Auswahl) |
|-------------------|---------------------|
| Systeme | `GET`/`POST /systems`, `GET`/`PATCH`/`DELETE /systems/{key}`, `POST /systems/{key}/cycling-status` |
| Fischbestand | `GET`/`POST /systems/{key}/fish-stocks`, `PATCH`/`DELETE /systems/{key}/fish-stocks/{stock_key}`, `POST .../mortality`, `GET .../biomass-history`, `GET .../mortality-rate` |
| Wassertests & Stickstoffkreislauf | `GET`/`POST /systems/{key}/water-tests`, `GET /systems/{key}/water-quality-status`, `GET /systems/{key}/nitrogen-cycle-chart`, `GET /systems/{key}/cycling-progress` |
| Fütterung | `GET`/`POST /systems/{key}/feeding-events`, `GET /systems/{key}/feeding-recommendation`, `GET /systems/{key}/fcr-analysis` |
| Supplementierung & Defizite | `GET`/`POST /systems/{key}/supplementation`, `GET /systems/{key}/deficiency-check` |
| Sicherheit & Gesundheit | `GET /systems/{key}/safety-status`, `GET /systems/{key}/alerts`, `GET /systems/{key}/fish-health` |

**Global** (nicht mandantenspezifisch, keine Schreibrechte nötig) unter `/api/v1/fish-species/`:

| Endpunkt | Beschreibung |
|----------|-------------|
| `GET /fish-species` | Alle 8 Seed-Fischarten mit Temperaturzonen und artspezifischen Grenzwerten |
| `GET /fish-species/by-temperature-zone/{zone}` | Fischarten gefiltert nach Temperaturzone (`coldwater`, `temperate`, `warmwater`) |
| `GET /fish-species/{species_key}` | Einzelne Fischart |
| `GET /fish-species/{species_key}/compatible-plants` | Fisch-Pflanzen-Kompatibilität via Graph-Kanten (Temperatur- und Nährstoff-Match) |

### Siehe auch

- [Aquaponik — Benutzerhandbuch](../user-guide/aquaponics.md)
- [Tankmanagement — Benutzerhandbuch](../user-guide/tanks.md)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Nacherntebehandlung (Post-Harvest)

Alle Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/post-harvest/` und erfordern ein gültiges JWT-Token. Lesende Endpunkte akzeptieren jede aktive Mitgliedschaft; schreibende Endpunkte erfordern mindestens die Rolle **grower**; das Löschen einer Charge ist **admin**-only. <!-- REQ-008 -->

| Methode & Pfad | Beschreibung | Mindestrolle |
|-----------------|-------------|--------------|
| `GET /post-harvest` | Chargen des Mandanten auflisten (optional gefiltert nach `harvest_batch`) | jede Mitgliedschaft |
| `POST /post-harvest/start-drying` | Erntecharge in die Nacherntebehandlung übernehmen (Stufe „Trocknung") | grower |
| `GET /post-harvest/{key}` | Chargendetails inkl. letzter Trocknungsmessung und Anzahl offener Schimmel-Warnungen | jede Mitgliedschaft |
| `POST /post-harvest/{key}/advance` | Charge in die nächste Stufe überführen (vorwärts, ein Schritt) | grower |
| `POST /post-harvest/{key}/drying-progress` | Gewichtsmessung erfassen (optional zusätzlich Wasseraktivität, CO₂, Knacktest-Ergebnis) | grower |
| `GET /post-harvest/{key}/drying-progress` | Alle Trocknungsmessungen der Charge auflisten | jede Mitgliedschaft |
| `POST /post-harvest/{key}/observations` | Umgebungsmessung erfassen (löst ggf. automatisch eine Schimmel-Warnung aus) | grower |
| `GET /post-harvest/{key}/observations` | Alle Umgebungsmessungen der Charge auflisten | jede Mitgliedschaft |
| `GET /post-harvest/{key}/mold-alerts` | Schimmel-Warnungen der Charge auflisten | jede Mitgliedschaft |
| `DELETE /post-harvest/{key}` | Charge löschen | admin |

**Stufen-Zustandsmaschine:** `drying → curing → stored → released` — ausschließlich vorwärts, ein Schritt je Aufruf. Der Übergang `drying → curing` erfordert zusätzlich `dryness_progress_percent >= 95`.

**Fehlercodes:**

| HTTP-Status | Bedeutung |
|-------------|----------|
| `403` | Aktive Mandanten-Rolle unterhalb der geforderten Mindestrolle |
| `404` | Charge nicht gefunden oder gehört nicht zum Mandanten |
| `422` | Ungültiger Stufenwechsel (Rückschritt, Sprung oder Trocknungsfortschritt < 95 % bei `drying → curing`), oder `current_weight_g` größer als das Startgewicht der Charge |

### Beispiel — Trocknung starten

```bash
curl -X POST \
  "https://api.example.com/api/v1/t/mein-garten/post-harvest/start-drying" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "harvest_batch_key": "harvest_batches/42",
    "species_type": "flower",
    "drying_method": "hang_dry",
    "target_moisture_percent": 10
  }'
```

### Siehe auch

- [Nacherntebehandlung — Benutzerhandbuch](../user-guide/post-harvest.md)
- [Ernte — Benutzerhandbuch](../user-guide/harvest.md)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Umgebungssteuerung & Aktorik <!-- REQ-018 --> {#umgebungssteuerung-aktorik}

Alle Endpunkte liegen unter dem mandantenspezifischen Pfad `/api/v1/t/{tenant_slug}/` und erfordern ein gültiges JWT-Token. Lesende Aufrufe akzeptieren jede aktive Mitgliedschaft; schreibende Aufrufe (Anlegen, Befehl, Override, Regeln, Zeitpläne, Notabschaltung) erfordern mindestens die Rolle **grower**; das Löschen eines Aktors erfordert **admin**. Die Oberfläche deckt bislang nur einen Teil der API ab (Aktor anlegen/auflisten/löschen, direkter Ein-/Aus-Befehl, Notabschaltung mit dem Szenario `fire_alarm`) — siehe [Umgebungssteuerung & Aktorik — Benutzerhandbuch: Für technische Nutzer / Self-Hoster](../user-guide/actuator-control.md#fuer-technische-nutzer-self-hoster) für die vollständige, noch UI-lose Restfläche der API (Zeitpläne, Regeln, phasengebundene Profile, Wertebereich-Konfiguration).

| Ressourcengruppe | Endpunkte (Auswahl) |
|-------------------|---------------------|
| Aktoren | `GET`/`POST /locations/{location_key}/actuators`, `GET /actuators`, `GET`/`PUT`/`DELETE /actuators/{key}` |
| Befehl & Override | `POST /actuators/{key}/command`, `POST`/`DELETE /actuators/{key}/override`, `GET /actuators/{key}/state` |
| Zeitpläne | `GET`/`POST /actuators/{key}/schedules`, `PUT`/`DELETE /actuators/{key}/schedules/{schedule_key}`, `POST .../toggle` |
| Regeln | `GET`/`POST /actuators/{key}/rules`, `GET /rules`, `PUT`/`DELETE /actuators/{key}/rules/{rule_key}`, `POST .../toggle`, `POST /rules/{rule_key}/test` |
| Steuerungs-Chronik | `GET /actuators/{key}/events`, `GET /actuators/{key}/events/stats`, `GET /locations/{location_key}/control-events`, `GET /locations/{location_key}/control-status`, `GET /locations/{location_key}/energy` |
| Phasengebundene Profile | `GET`/`POST /phase-control-profiles`, `GET`/`PUT`/`DELETE /phase-control-profiles/{key}`, `POST .../apply`, siehe [Phasengebundene Profile](#phasengebundene-profile) |
| Notabschaltung | `GET`/`POST /emergency-stop`, `POST /emergency-stop/lift` |

### Phasengebundene Profile {#phasengebundene-profile}

Ein Steuerprofil nennt eine Art und eine Phase und nimmt seine Ziele aus den [Phasenzielen des Gartens](#eigene-phasenziele). <!-- REQ-018 §2, #3460 -->

!!! warning "Änderung für Skripte"
    `POST` verlangt `species_key` und `phase_name` und lehnt Zielwerte mit `422` ab. `PUT` lehnt Zielwerte ab, sobald ein Profil zugeordnet ist, auch als `null`. Setze Ziele mit `PATCH /species/{species_key}/phase-targets/phase`.

```json
POST /api/v1/t/mein-garten/phase-control-profiles
{"name": "Zelt vegetativ", "species_key": "4711", "phase_name": "vegetative", "target_light_dimmer_percent": 75}
```

| Zielfeld des Profils | Phasenziel des Gartens | Vom Profil zugelassen |
|----------------------|------------------------|-----------------------|
| `target_photoperiod_hours` | `photoperiod_hours` | 0–24 h |
| `target_light_ppfd` | `light_ppfd_target` | 0–2000 µmol/m²/s |
| `target_temperature_day_c`, `target_temperature_night_c` | `temperature_day_c`, `temperature_night_c` | 5–45 °C; der Tag höchstens 12 °C wärmer, die Nacht höchstens 4 °C wärmer |
| `target_humidity_day_percent`, `target_humidity_night_percent` | `humidity_day_percent`, `humidity_night_percent` | 0–100 % |
| `target_vpd_kpa` | `vpd_target_kpa` | 0–5 kPa oder `null` (kein VPD-Ziel) |
| `co2_enrichment_ppm` | `co2_ppm` | 0–2000 ppm oder `null` (keine Dosierung) |

Alle übrigen Felder sind Einstellungen des Geräts und bleiben am Profil: `target_light_dimmer_percent`, `co2_only_during_lights_on`, `co2_min_ppfd_threshold`, `target_dli_mol`, `photoperiod_is_critical`, `dif_target_c`, `irrigation_frequency_per_day`, `irrigation_duration_seconds`, `transition_days`, `is_template`, `notes`. `PUT` ändert nur gesendete Felder; `null` lässt eine Geräteeinstellung, wie sie ist.

Die Antwort enthält die geltenden Ziele und zusätzlich:

| Feld | Bedeutung |
|------|-----------|
| `is_linked` | `false`: nicht zugeordnet, ein Profil von vor der Umstellung mit eigenen Zielen |
| `problems` | Warum das Profil gerade nicht anwendbar ist, je Eintrag `code`, `field`, `reason` und `value`. Leer heißt anwendbar |

| `problems[].code` | Bedeutung |
|-------------------|-----------|
| `target_missing` | Weder Garten noch Katalog nennen dieses Ziel |
| `phase_doubled` | Der Katalog hat mehrere Wachstumsphasen dieses Namens. Darum gilt keiner seiner Werte, und dein Garten nennt für dieses Ziel keinen eigenen |
| `target_out_of_range` | Das Profil lässt den Wert nicht zu |
| `day_too_warm`, `night_too_warm` | Der Abstand zwischen Tag und Nacht ist zu groß |
| `phase_not_found` | Die Art hat keine Phase dieses Namens mehr; alle Ziele sind `null` |
| `species_not_available` | Die Art ist gelöscht, oder dein Garten darf sie nicht mehr sehen; alle Ziele sind `null` |
| `targets_unreadable` | Ein gespeicherter Datensatz hinter den Zielen ist fehlerhaft; `reason` nennt ihn und die Felder. Alle Ziele sind `null`. Ist es dein eigener Datensatz, behebt ihn jede Änderung an den [Zielen der Phase](#eigene-phasenziele): Der ungültige Wert wird zurückgesetzt. Wäre die Nacht dadurch nicht kühler als der Tag, antwortet die Änderung mit `422`; setze dann eine der beiden Temperaturen mit |

Ein nicht zugeordnetes Profil nimmt mit `PUT` weiter Zielwerte an; ein Zielwert `null` wird dort ignoriert, der gespeicherte Wert bleibt. Schickst du `species_key` und `phase_name`, ist es zugeordnet: Die gespeicherten Zielwerte fallen endgültig weg. Notiere sie vorher. Eine Zuordnung kannst du ändern, aber nicht entfernen.

`POST .../apply` merkt sich das Profil am Standort und ersetzt das bisherige. Es schaltet kein Gerät. Seine Felder `target_dli_mol` und `dif_target_c` können den Zielen des Gartens widersprechen; geprüft wird das nicht.

Fehler: `404` für eine Art, die dein Garten nicht sehen darf, für eine Phase, die die Art nicht hat, und für das Profil eines anderen Gartens. `422`, wenn Art oder Phase fehlt, wenn Zielwerte nicht angenommen werden, wenn das Profil ein geltendes Ziel nicht zulässt und beim Anwenden eines Profils mit `problems`; `details[]` nennt jedes Feld. Die Namen der Phasenziele deines Gartens, etwa `photoperiod_hours`, sind hier keine Felder und werden immer mit `422` abgelehnt. `409`, wenn andere das Profil ständig zugleich ändern; versuche es dann noch einmal.

### Sicherheitsgarantien

**Wertebereich (Envelope):** Jeder Befehl, Regel-Treffer, Zeitplan-Treffer und Override durchläuft denselben Chokepoint im Backend. Ein numerischer Wert für einen Aktor ohne konfigurierten `min_value`/`max_value` wird abgelehnt (`422` bei einem direkten Befehl oder Override; bei der automatischen Regelschleife wird der betroffene Aktor übersprungen und protokolliert). Ist ein Wertebereich konfiguriert, wird jeder Wert automatisch auf `[min_value, max_value]` begrenzt (geklemmt) — auch nicht-endliche Werte (`NaN`/`Infinity`) werden dabei nie unverändert durchgereicht.

**Zeitlich befristeter Override:** `POST /actuators/{key}/override` erfordert `expires_at` als Pflichtfeld. Ein `expires_at`, das bereits in der Vergangenheit liegt, wird mit `422` abgelehnt — es gibt keine implizite Standarddauer.

```json
POST /api/v1/t/mein-garten/actuators/act_42/override
{
  "expires_at": "2026-07-11T10:00:00Z",
  "override_state": "on",
  "reason": "Manuelle Belüftung vor dem Wochenende"
}
```

**Antwort (422), wenn `expires_at` bereits abgelaufen ist:**

```json
{
  "error_id": "err_...",
  "error_code": "VALIDATION_ERROR",
  "message": "Manual override expires_at must be in the future.",
  "details": [],
  "timestamp": "2026-07-11T09:00:00.000000+00:00",
  "path": "/api/v1/t/mein-garten/actuators/act_42/override",
  "method": "POST"
}
```

**Notabschaltung — Fehlertoleranz je Aktor:** `POST /emergency-stop` behandelt jeden betroffenen Aktor isoliert. Scheitert das Schalten eines einzelnen Aktors, bricht der Aufruf nicht ab. Die Antwort enthält Aktor-Keys:

- `stopped`, `forced_on`: Der Befehl wurde an Home Assistant übergeben.
- `failed`: Das Gerät wurde nicht erreicht und muss von Hand geschaltet werden — Home Assistant nicht erreichbar, MQTT-Aktor (noch nicht implementiert), manueller Aktor, abgelehnter Wert oder interner Fehler. Der gespeicherte Zustand bleibt.
- `task_created`: Teilmenge von `failed`, für die eine Aufgabe zur manuellen Bedienung angelegt wurde.
- `automation_locked`: `false`, wenn die Notabschaltung nicht gespeichert werden konnte. Dann ist die Automatik **nicht** gesperrt.

```json
{
  "scenario": "fire_alarm",
  "stopped": ["act_1", "act_3"],
  "forced_on": [],
  "failed": ["act_2"],
  "task_created": ["act_2"],
  "automation_locked": true
}
```

**Notabschaltung — Sperre und Freigabe:** `GET /emergency-stop` liefert die aktiven Notabschaltungen (`stops` mit `key`, `scenario`, `triggered_at`) und jedes gesperrte Gerät (`devices` mit `actuator_key`, `name`, `demand`, `fulfilled`). `demand` ist `off`, `on` oder `hold` (gesperrt, nicht bewegt); `fulfilled` ist nur `true`, wenn die Vorgabe seit der Notabschaltung bestätigt wurde. `false` heißt, dass jemand das Gerät prüfen und gegebenenfalls von Hand schalten muss, auch wenn `current_state` schon passt. `POST /emergency-stop/lift` mit `{"stop_keys": ["..."]}` hebt genau die genannten auf und antwortet mit dem neuen Stand. Eine inzwischen ausgelöste weitere Notabschaltung bleibt aktiv.

| Antwort | Bedeutung |
|---------|-----------|
| `404` | Mindestens ein Schlüssel ist unbekannt oder gehört einem anderen Mandanten; nichts wurde aufgehoben. |
| `409 EMERGENCY_STOP_IN_PROGRESS` | Die Notabschaltung schaltet noch Geräte. Nach einem Abbruch lässt sie sich nach fünf Minuten aufheben. |

**Befehl an ein gesperrtes Gerät:** Widerspricht `POST /actuators/{key}/command` der Notabschaltung, kommt `409 ACTUATOR_LOCKED`. Mit `"confirm_locked": true` wird der Befehl ausgeführt; die Automatik bleibt gesperrt. Ein widersprechender Override wird immer mit diesem Fehler abgelehnt. `GET /actuators/{key}/state` nennt die Sperre in `emergency_lock`.

**Befehl an einen MQTT-Aktor:** `POST /actuators/{key}/command` antwortet mit `201` und `"success": false`, solange es keine MQTT-Anbindung gibt; `event_source` ist `fallback_task`, wenn eine Aufgabe angelegt wurde.

### Siehe auch

- [Umgebungssteuerung & Aktorik — Benutzerhandbuch](../user-guide/actuator-control.md)
- [Sensorik — Benutzerhandbuch](../user-guide/sensors.md)
- [Umgebungsvariablen — Umgebungssteuerung & Aktorik](environment-variables.md#umgebungssteuerung-aktorik-req-018)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Phasendefinitionen: Pflanzen & Arten je Phase <!-- FIX-01 -->

Zwei schlanke, rein lesende Endpunkte speisen die beiden zusätzlichen Listen auf der Phasendefinitions-Detailseite: welche eigenen Pflanzen sich gerade in einer Phase befinden, und welche Arten diese Phase im globalen Katalog grundsätzlich durchlaufen.

### Arten für eine Phasendefinition auflisten (global)

Liefert alle Arten aus dem globalen Katalog, deren Phasenablauf die angegebene Phasendefinition enthält. Kein Mandanten-Präfix — Referenzdaten wie botanische Familien oder der Winterhärtezonen-Katalog.

```
GET /api/v1/phase-definitions/{key}/species
```

Erfordert ein gültiges JWT-Token, keine gesonderte Rollen-Einschränkung.

**Pfad-Parameter:** `key` — Schlüssel der Phasendefinition.

**Response (200):** Liste von `PhaseDefinitionSpeciesResponse`. Leer, wenn keine Art diese Phase durchläuft (kein `404`).

```json
[
  {
    "key": "species/123",
    "scientific_name": "Solanum lycopersicum",
    "common_names": ["Tomate", "Tomato"],
    "common_names_i18n": { "de": ["Tomate"], "en": ["Tomato"] },
    "typical_duration_days": 30,
    "illustration": "phases/flowering.svg"
  }
]
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `key` | string | Schlüssel der Art |
| `scientific_name` | string | Wissenschaftlicher (binomialer) Name |
| `common_names` | Liste[string] | Gebräuchliche Namen |
| `common_names_i18n` | Objekt | Gebräuchliche Namen je Sprachcode, siehe [Arten: Sprachgetaggte Volksnamen](#arten-sprachgetaggte-volksnamen-common_names_i18n) |
| `typical_duration_days` | integer | Typische Dauer dieser Phase für die Art — die eigene Dauer der Art, falls hinterlegt (siehe [Phasenablauf einer Art](#phasenablauf-einer-art)), sonst `override_duration_days` aus dem Phasenablauf-Eintrag, sonst der Standardwert der Phasendefinition |
| `illustration` | string | Illustrations-Pfad der Phasendefinition selbst (noch keine art-spezifische Illustration) |

Ist eine Art über mehrere Phasenabläufe mit derselben Phasendefinition verknüpft, erscheint sie nur einmal (dedupliziert nach Art-Schlüssel); eine gesetzte art-spezifische Überschreibung hat dabei Vorrang vor dem Standardwert der Definition.

### Phasenablauf einer Art {#phasenablauf-einer-art}

Liefert den Phasenablauf, an den die Art gebunden ist, mit den Werten **dieser Art**. `null`, wenn die Art keinen hat.

```
GET /api/v1/species/{species_key}/phase-sequence
```

Weicht die Art in einer Phase vom gemeinsamen Ablauf ab, enthalten `override_duration_days`, `effective_duration_days` und `allows_harvest` des Eintrags schon den Wert der Art. Das Feld `species_override` nennt die Abweichung; es ist nur lesbar und sonst `null`:

```json
{ "duration_days": 49, "allows_harvest": null, "harvest_from_day": 14 }
```

`null` in `duration_days` oder `allows_harvest` heißt: wie im gemeinsamen Ablauf. `harvest_from_day` nennt die Tage in der Phase, nach denen die Ernte öffnet (der erste Tag der Phase ist Tag 0); `null` heißt: ab Phasenbeginn. `allows_harvest: true` allein bedeutet also nicht, dass heute geerntet werden darf. `GET /api/v1/phase-sequences/{key}` liefert weiter die gemeinsamen Werte, dort ist `species_override` immer `null`.

### Aktuelle Phase und erwarteter Erntebeginn einer Pflanze {#aktuelle-phase-einer-pflanze}

```
GET /api/v1/plant-instances/{plant_key}/phases/current
```

Neben Phase, Tagen in der Phase und nächster Phase nennt die Antwort den erwarteten Erntebeginn:

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `expected_harvest_date` | date \| null | Tag, an dem die Ernte voraussichtlich öffnet: Beginn der laufenden Phase plus die Dauern bis zur Erntephase, mit den eigenen Werten der Art. `null`, wenn es kein einzelnes Datum gibt (mehrjährig geführte Pflanze, vorzeitiges Schossen, Art ohne Ernte, entfernte Pflanze) |
| `is_harvest_open` | boolean | Die Pflanze steht in einer Phase, deren Ernte geöffnet hat. `false` bei vergangenem Datum heißt: Der Phasenwechsel ist fällig |

### Klima- und Nährstoffziele der aktuellen Phase einer Pflanze {#ziele-der-aktuellen-phase}

```
GET /api/v1/plant-instances/{plant_key}/phases/current/targets
```

Nutze diesen Endpunkt statt `GET /api/v1/profiles/…/{phase_key}`, wenn du von einer Pflanze ausgehst: Folgt ihre Art einem Phasenablauf, ist `phase_key` kein Schlüssel einer Wachstumsphase. Jede Rolle darf lesen; die Pflanze eines anderen Gartens ergibt `404`. <!-- REQ-003, #3477 -->

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `phase` | string | Name der aktuellen Phase, leer ohne Phase |
| `phase_key` | string \| null | Phasenschlüssel der Pflanze |
| `growth_phase_key` | string \| null | Wachstumsphase der Art, von der die Ziele stammen. `null`, wenn die Art keine oder mehrere Wachstumsphasen dieses Namens hat, wenn der Phasenschlüssel zur Phase einer anderen Art gehört oder wenn dein Garten die Art nicht lesen darf |
| `requirement_profile` | Objekt \| null | Klima- und Lichtziele des Katalogs mit den eigenen Werten des Gartens, Felder wie in `GET /api/v1/profiles/requirements/{phase_key}` |
| `climate` | Objekt \| null | Dieselben Ziele je Feld mit Katalogwert, Herkunft und Hinweisen, siehe [Eigene Phasenziele](#eigene-phasenziele). `null` ohne Phase |
| `nutrient_profile` | Objekt \| null | Nährstoffziele, Felder wie in `GET /api/v1/profiles/nutrients/{phase_key}` |

Ein Profil mit `null` heißt: Der Katalog hat für diese Phase keinen Wert. Die Antwort ist trotzdem `200`. Eigene Werte des Gartens stehen dann nur in `climate`.

### Eigene Phasenziele eines Gartens {#eigene-phasenziele}

Ein Garten kann Klima- und Lichtziele je Art und Phase selbst setzen. Der Katalog ändert sich dabei nicht. <!-- REQ-003 §3a, #3460 -->

| Methode und Pfad | Zweck | Rolle |
|------------------|-------|-------|
| `GET /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets` | Alle Phasen der Art, für die der Garten eigene Werte hat (`phases`) | alle |
| `GET /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets/phase?phase_name=…` | Ziele einer Phase | alle |
| `PATCH /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets/phase?phase_name=…` | Werte setzen oder zurücksetzen | grower, lead |

`phase_name` ist der Name der Phase, zum Beispiel `vegetative`. Im Body von `PATCH` stehen nur die Felder, die du ändern willst; `null` setzt ein Feld auf den Katalog zurück:

```json
{"photoperiod_hours": 16, "humidity_day_percent": null}
```

| Feld | Einheit | Grenzen |
|------|---------|---------|
| `light_ppfd_target` | µmol/m²/s | 0–2000 |
| `photoperiod_hours` | h | 0–24 |
| `temperature_day_c`, `temperature_night_c` | °C | −10 bis 45 |
| `humidity_day_percent`, `humidity_night_percent` | % | 0–100 |
| `vpd_target_kpa` | kPa | 0–5 |
| `no_vpd_target` | — | `true`: Die Phase hat in diesem Garten kein VPD-Ziel |
| `co2_ppm` | ppm | 0–2000 |

Die Antwort nennt unter `targets` je Feld `value` (gilt), `catalogue_value` und `source`:

| `source` | Bedeutung |
|----------|-----------|
| `garden` | Eigener Wert des Gartens |
| `catalogue` | Wert des Katalogs |
| `climate` | Nur beim VPD-Ziel: aus Temperatur und Luftfeuchtigkeit am Tag berechnet, weil das niedriger ist als das Ziel des Katalogs |
| `none` | Der Katalog hat für die Phase kein Profil, und der Garten hat nichts gesetzt |

`notes` nennt Auffälliges, das nicht abgelehnt wird: `far_from_catalogue`, `vpd_mismatch` (mit `matching_humidity_percent`) und `night_not_cooler` (der Katalog hat sich geändert, oder zwei Mitglieder haben gleichzeitig gespeichert). `phase_exists: false` heißt: Die Art hat die Phase nicht mehr, die Werte wirken nicht und lassen sich nur noch zurücksetzen.

Fehler: `403` für die Rolle viewer, `404` für eine Art, die dein Garten nicht lesen darf, und beim Setzen für eine unbekannte Phase, `422` außerhalb der Grenzen oder wenn die Nacht nicht kühler wäre als der Tag (`details[].code`: `NIGHT_NOT_COOLER`, `value` ist die Nacht, `reference_value` der Tag). Eigene Werte einer Art, die dein Garten nicht mehr lesen darf, kannst du noch auf `null` setzen.

### Aktive Pflanzinstanzen des Mandanten in einer Phasendefinition auflisten

Liefert die **aktiven** Pflanzinstanzen des aufrufenden Mandanten, deren aktuelle Phase auf die angegebene Phasendefinition aufgelöst wird. Mandantengescopt (SEC-001) — ein leerer Mandanten-Kontext wird serverseitig abgelehnt, statt fremde Daten zu liefern.

```
GET /api/v1/t/{tenant_slug}/plant-instances/by-phase-definition/{phase_definition_key}
```

Erfordert ein gültiges JWT-Token und eine aktive Mandanten-Mitgliedschaft; jede Rolle darf lesen.

**Response (200):** `PlantInstancesInPhaseResponse`. `items` ist leer, wenn keine aktive Pflanze des Mandanten in dieser Phase ist (kein `404`).

```json
{
  "total": 2,
  "items": [
    {
      "key": "plant_instances/101",
      "instance_id": "T3-01",
      "plant_name": "Tomate Balkon",
      "species_key": "species/123",
      "species_scientific_name": "Solanum lycopersicum",
      "species_common_names": ["Tomate"],
      "species_common_names_i18n": { "de": ["Tomate"] },
      "location_key": "locations/5",
      "location_name": "Balkon Süd",
      "slot_key": "slots/12",
      "slot_label": "Reihe 2, Topf 3",
      "current_phase_key": "phase_sequence_entries/456",
      "current_phase_started_at": "2026-06-20T08:00:00Z"
    }
  ]
}
```

| Feld | Typ | Bedeutung |
|------|-----|----------|
| `total` | integer | Gesamtzahl der zurückgegebenen Pflanzinstanzen |
| `items[].current_phase_key` | string \| null | Rohwert von `PlantInstance.current_phase_key` — üblicherweise der Schlüssel des `PhaseSequenceEntry`, bei älteren Datensätzen ggf. noch der Schlüssel einer Legacy-`GrowthPhase` |
| `items[].current_phase_started_at` | datetime \| null | Zeitpunkt des letzten Phasenübergangs — Basis für die auf der Detailseite clientseitig berechnete Anzahl „Tage in Phase" |

"Aktiv" bedeutet `removed_on == null` — entfernte Pflanzen (siehe [Wachstumsphasen — Benutzerhandbuch: Eine Pflanze entfernen](../user-guide/growth-phases.md#pflanze-entfernen)) erscheinen hier nicht. Die Zuordnung einer Pflanze zur Phasendefinition läuft über deren aktuelle Phasenablauf-Zuordnung (`PhaseSequenceEntry.phase_definition_key`); bei Altdaten ohne Phasenablauf greift zusätzlich ein Fallback über den gemeinsamen kanonischen Phasennamen einer Legacy-`GrowthPhase`.

!!! note "Kein `days_in_phase`-Feld in der Antwort"
    Die Tage in Phase werden bewusst **nicht** vom Backend mitgeliefert, sondern von der Oberfläche aus `current_phase_started_at` abgeleitet — so bleibt der Wert auch ohne erneuten Abruf aktuell.

**Route-Reihenfolge:** `/by-phase-definition/{phase_definition_key}` ist im Router **vor** `/{key}` deklariert, damit der literale Pfad nicht versehentlich als Pflanzen-Key interpretiert wird (dasselbe Muster wie bei `/survival-stats`, siehe oben).

### Siehe auch

- [Wachstumsphasen — Benutzerhandbuch: Detailansicht einer Phasendefinition](../user-guide/growth-phases.md#phasendefinition-detailansicht)
- [Stammdaten: Pflanzenarten — Benutzerhandbuch](../user-guide/plant-management.md)
- [Fehlerbehandlung](../api/error-handling.md)

---

## Pläne und Kontingente eines Mandanten <!-- REQ-056 §7 / Issue #2142 --> {#plaene-und-kontingente}

Jeder Mandant verweist mit `plan_key` auf genau einen Plan. Ein Plan setzt je Kontingent eine Grenze oder lässt sie leer (`null` = die Server-Einstellung). Der geseedete Plan `standard` lässt alles leer und ist der Plan jedes Mandanten, dem nichts anderes zugeordnet ist. Die Antworten `GET /api/v1/tenants/{slug}` und `GET /api/v1/admin/platform/tenants` tragen zusätzlich das Feld `plan_key`.

| Kontingent (`dimension`) | Server-Einstellung bei `null` | `0` bedeutet | Ablehnung |
|---|---|---|---|
| `members` | `TENANT_MAX_MEMBERS_CEILING` (nie darüber) | — (mindestens `1`) | `422 MEMBER_LIMIT_REACHED` |
| `service_accounts` | `TENANT_MAX_SERVICE_ACCOUNTS` | — (mindestens `1`) | `422 SERVICE_ACCOUNT_LIMIT_REACHED` |
| `storage_mb` | `STORAGE_TENANT_QUOTA_MB` | unbegrenzt | `409 STORAGE_QUOTA_EXCEEDED` |
| `photos_per_instance` | `STORAGE_MAX_PHOTOS_PER_INSTANCE` | unbegrenzt | `409 PHOTO_QUOTA_EXCEEDED` |
| `plant_identities` | `SOCIAL_MAX_IDENTITIES_PER_TENANT` | — (mindestens `1`) | `422 PLANT_IDENTITY_LIMIT_REACHED` |
| `ai_calls_per_user_day` | `AI_BUDGET_USER_CALLS_PER_DAY` | Budget aus | `429 AI_BUDGET_EXCEEDED` |
| `ai_calls_per_tenant_day` | `AI_BUDGET_TENANT_CALLS_PER_DAY` | Budget aus | `429 AI_BUDGET_EXCEEDED` |
| `ai_tokens_per_tenant_day` | `AI_BUDGET_TENANT_TOKENS_PER_DAY` | Budget aus | `429 AI_BUDGET_EXCEEDED` |

!!! warning "`0` heißt unbegrenzt, nicht „nichts erlaubt“"
    Bei `storage_mb` und `photos_per_instance` hebt `0` die Grenze ganz auf, bei den drei KI-Budgets schaltet `0` das Budget ab — auch dann gibt es keine Grenze. Ein Plan kann diese Dimensionen also nicht auf „gar nichts“ setzen. Die Plan-Antwort listet solche Dimensionen im Feld `unlimited`, und das Sicherheitsprotokoll markiert eine Änderung auf `0` als `to_unlimited`.

Jedes Kontingent hat eine Obergrenze (z. B. `storage_mb` höchstens 10 000 000, `ai_tokens_per_tenant_day` höchstens 10¹²); darüber antwortet die API mit `422`. Wirksam für Mitglieder ist `min(max_members, plan.members ?? Obergrenze, TENANT_MAX_MEMBERS_CEILING)`. Der Plattform-Mandant folgt immer den Server-Einstellungen und nimmt keinen Plan an (`422`). Fehlt das Plan-Dokument eines Mandanten oder ist es beschädigt, gilt der Standardplan und danach die Server-Einstellung, nie „unbegrenzt“; ein beschädigter Plan fehlt außerdem in der Plan-Liste.

### Plan und Verbrauch eines Mandanten lesen

`GET /api/v1/tenants/{slug}/entitlements` — jedes Mitglied. `ai_calls_per_user_day.used` ist der eigene Verbrauch; `service_accounts` und `ai_tokens_per_tenant_day` erscheinen nur für Leitung. `limit: null` = unbegrenzt, `used: null` = je Pflanze gezählt oder gerade nicht lesbar.

```json
{
  "plan": {"key": "standard", "name": "Standard"},
  "limits": [
    {"dimension": "members", "limit": 50, "used": 12},
    {"dimension": "storage_mb", "limit": 2048, "used": 731},
    {"dimension": "photos_per_instance", "limit": 50, "used": null},
    {"dimension": "plant_identities", "limit": 50, "used": 3},
    {"dimension": "ai_calls_per_user_day", "limit": 50, "used": 3},
    {"dimension": "ai_calls_per_tenant_day", "limit": 500, "used": 41}
  ]
}
```

### Pläne verwalten (Plattform-Admin)

| Methode | Pfad | Wirkung |
|---|---|---|
| `GET` | `/api/v1/admin/platform/plans` | alle Pläne mit `tenant_count` |
| `POST` | `/api/v1/admin/platform/plans` | Plan anlegen (`201`; `409` bei vergebenem `key`; `422` außerhalb der Wertebereiche oder `members` über der Obergrenze) |
| `PATCH` | `/api/v1/admin/platform/plans/{plan_key}` | Name, Beschreibung, einzelne Kontingente ändern (`name: null` ist `422`); `is_default: true` macht ihn zum Standard für neue Mandanten |
| `DELETE` | `/api/v1/admin/platform/plans/{plan_key}` | löschen (`204`); `409 RESOURCE_IN_USE`, solange ein Mandant ihn nutzt oder er der Standard ist |
| `PATCH` | `/api/v1/admin/platform/tenants/{key}` mit `plan_key` | Plan zuordnen (`422` bei unbekanntem Plan, Mandant in Löschung oder Plattform-Mandant; `409 WRITE_CONFLICT`, wenn der Plan im selben Moment gelöscht wird) |
| `GET` | `/api/v1/admin/platform/tenants/{key}` | Mandant mit `entitlements` über alle Kontingente |

`key` folgt `^[a-z][a-z0-9_-]{1,39}$` und ist unveränderlich. Keine der Aktionen verlangt eine Passwort-Bestätigung; jede schreibt einen Eintrag ins Sicherheitsprotokoll (`plan_created`, `plan_changed` mit `changed_fields` und — für Kontingente — `limit_changes` mit altem und neuem Wert, `plan_deleted`, `tenant_plan_changed` mit `old_plan_key` und `plan_key`). Im Light-Modus gibt es diese Routen nicht.

### Doppelte Katalogeinträge

Gemeinsame Katalogeinträge mit gleichem Namen auflisten und klären. Nur für Plattform-Admins, auch im Light-Modus. <!-- REQ-001 §3 -->

| Methode | Pfad | Beschreibung |
|---|---|---|
| `GET` | `/api/v1/admin/catalogue-duplicates` | Gruppen gleich benannter Einträge: `catalogue`, `label`, `label_parts` (dieselben Namen einzeln: `code`, `display_name`, `display_name_de`), `resolved_by` (`rename` oder `remove`) und `rows` mit `key`, `name`, `created_at`, `dependents` und `differences` (abweichende Felder) |
| `PATCH` | `/api/v1/admin/catalogue-duplicates/{catalogue}/{key}` | Name ändern (`{"name": "…"}`, `204`); `409 DUPLICATE_ENTRY` bei vergebenem Namen (`details[0].existing` nennt den vorhandenen Eintrag, `existing_parts` einzeln mit Anzeigenamen) |
| `DELETE` | `/api/v1/admin/catalogue-duplicates/{catalogue}/{key}` | Duplikat ohne eigenen Namen entfernen (`204`); `409 RESOURCE_IN_USE`, solange Gärten darauf verweisen (`details[0].references`) oder wenn es der einzige Eintrag ist (`details[0].code: catalogue_entry_not_duplicated`) |

`catalogue` ist `cultivars`, `substrates`, `phase_sequences`, `phase_sequence_entries`, `lifecycle_configs`, `growth_phases`, `nutrient_plans`, `workflow_phases` oder `task_templates`.

### Mandanten exportieren und importieren <!-- REQ-056 §8 / Issue #2138 --> {#mandanten-export-import}

Ablauf, Inhalt des Archivs und Ablehnungen beschreibt das Runbook [Mandanten exportieren und importieren](../deployment/tenant-export-import.md). Alle Routen gibt es nur im Full-Modus; keine nimmt einen API-Schlüssel oder einen Service Account an (`403`).

| Methode | Pfad | Wer | Wirkung |
|---|---|---|---|
| `POST` | `/api/v1/tenants/{slug}/exports` | Leitung ∧ Verwaltung + Bestätigung (`tenant_export`) | Export anfordern (`202`); in `active` und `pending_deletion`. `409 EXPORT_ALREADY_RUNNING`, solange einer läuft; `429` ab dem `TENANT_EXPORTS_PER_DAY`+1-ten in 24 h; unbekannter Kurzname und fehlende Berechtigung dieselbe `403` |
| `GET` | `/api/v1/tenants/{slug}/exports` | Leitung ∧ Verwaltung | eigene Exporte, neueste zuerst (paginiert) |
| `GET` | `/api/v1/tenants/{slug}/exports/{export_key}/download` | wer ihn angefordert hat | Archiv als ZIP; `404` nach Ablauf (`RETENTION_EXPORT_FILE_RETENTION_HOURS`) |
| `POST` | `/api/v1/admin/platform/tenants/{key}/exports` | Plattform-Admin + Bestätigung | Export in jedem Zustand außer `deleted` |
| `GET` | `/api/v1/admin/platform/tenants/{key}/exports` (`…/{export_key}/download`) | Plattform-Admin | eigene Exporte bzw. Archiv |
| `POST` | `/api/v1/admin/platform/tenant-imports` | Plattform-Admin + Bestätigung (`tenant_import`, Ziel `archive:<die ersten 32 Hex-Zeichen des SHA-256 der Datei>`, geprüft bevor die Datei gelesen wird) | Archiv als `multipart/form-data` (`archive`, Bestätigungsfelder); legt nur den Import-Datensatz an und stößt die Vorprüfung an, noch keinen Garten. `202` mit `status: pending`, `verified: null`. Die Bestätigung zählt eine Stunde als die des Hochladenden. `member_mapping` oder `plan_key` im Upload → `422 VALIDATION_ERROR` (beides gehört zum Start). Die Vorprüfung endet mit `awaiting_start` oder mit `failed` und `failure_reason` (`IMPORT_FORMAT_UNSUPPORTED`, `IMPORT_FORMAT_OUTDATED`, `IMPORT_CHECKSUM_MISMATCH`, `IMPORT_UNDECLARED_REFERENCE`, `IMPORT_MISSING_CATALOG_ENTRIES`, `IMPORT_AMBIGUOUS_CATALOG_ENTRIES`, `IMPORT_SPECIES_ALREADY_EXISTS`, `IMPORT_DOCUMENT_INVALID`, `IMPORT_STORAGE`, `IMPORT_ABANDONED`) und bis zu 200 `failure_entries`; `413` über `TENANT_IMPORT_MAX_UPLOAD_MB`; `503 IMPORT_STORAGE`, wenn der Dateispeicher das Archiv nicht annimmt (der Datensatz endet dann `failed`) |
| `POST` | `/api/v1/admin/platform/tenant-imports/{import_key}/confirm` | Plattform-Admin + Bestätigung (`tenant_import`, Ziel aus `step_up_target`) | JSON mit `current_password`, `step_up_token` oder `step_up_code`, ohne Datei; die eigene Bestätigung gilt eine Stunde, nur für dich und dieses Archiv, und verlängert die Wartezeit nicht. Nur in `pending`, `validating` und `awaiting_start`, sonst `409 IMPORT_NOT_STARTABLE`; `200` mit dem Import |
| `POST` | `/api/v1/admin/platform/tenant-imports/{import_key}/start` | Plattform-Admin mit eigener Bestätigung (höchstens eine Stunde alt) | JSON `{"member_mapping": {"<alter user_key>": {"email": "…", "role": "lead\|grower\|viewer", "admin_scopes": […]}}, "plan_key": "…"}` (beides optional, unbekannte Felder → `422`); `202` mit `status: queued`, der Aufrufer wird `started_by_user_key` und handelnder Admin. Ablehnungen in dieser Reihenfolge: `409 IMPORT_NOT_STARTABLE`, `401 IMPORT_CONFIRMATION_REQUIRED`, `422 IMPORT_MEMBER_NOT_FOUND` (Zeilen in `details`), `422 VALIDATION_ERROR` (Plan), `422 MEMBER_LIMIT_REACHED`; `503 IMPORT_DISPATCH_FAILED`, wenn die Übergabe an den Worker scheitert. Ein gescheiterter Lauf (`IMPORT_CHECKSUM_MISMATCH`, `IMPORT_MEMBER_NOT_FOUND`, `FORBIDDEN`, Kontingent-Codes, `IMPORT_FAILED`) führt zurück nach `awaiting_start` |
| `POST` | `/api/v1/admin/platform/tenant-imports/{import_key}/care-plans` | Plattform-Admin als Person (kein API-Schlüssel) | Erzeugt die gemeinsamen Pflegepläne, die die Ablehnung dieses Imports in `catalogue_refusals[].care_plan` nennt; kein Body. Antwort: je Plan `name` und `outcome` (`created`, `exists`, `unavailable`, `postponed`: mehr als 20 auf einmal, noch einmal aufrufen). Ein vorhandener Plan bleibt unverändert. Mengenbegrenzung wie beim Upload (siehe [Katalogeinträge klären](../deployment/tenant-export-import.md#katalogeintraege-klaeren)) |
| `GET` | `/api/v1/admin/platform/tenant-imports` | Plattform-Admin als Person (kein API-Schlüssel, nicht im Light-Modus) | Liste aller Vorprüfungen und Importe, neueste zuerst (`offset`, `limit` 1–200, Standard 50): `key`, `status`, `phase`, `verified`, `requested_at`, `started_at`, `completed_at`, `source_name`, `source_slug`, `target_tenant_key`/`_name`/`_slug`, `requested_by_user_key`/`_name`, `started_by_user_key`/`_name`, `failure_reason`, `failure_entries`; nie Mitglieder oder ihre Zahl |
| `GET` | `/api/v1/admin/platform/tenant-imports/{import_key}` | Plattform-Admin | Zustand (`pending`, `validating`, `awaiting_start`, `queued`, `running` mit `phase` `validating`/`writing`, `completed`, `failed`, `expired` nach 24 Stunden ohne Start, `cleanup_pending`), Bericht (`report`: Anzahl je Collection), `target_tenant_key`, `verified`, `step_up_target`, `member_count`, `members_visible`, `confirmed_until`, `requested_by_user_key`, `started_by_user_key`, `failure_reason`, `failure_entries`, `source_name`, `source_slug`; `members` nur mit eigener Bestätigung |

Die Bestätigung trägt der Body wie beim Löschen (`current_password`, `step_up_code` oder `step_up_token`). Ein Export-Antrag (`status`: `pending` → `running` → `completed` / `failed` mit `failure_reason` `too_large`, `internal_error`, `storage_unavailable`, `tenant_not_exportable` → `expired`) nennt Größe (`size_bytes`), Zeilen je Archivteil (`counts`) und `expires_at`. Sicherheitsprotokoll: `tenant_export_requested`, `tenant_export_downloaded` (jeder Download), `tenant_import_requested`, `tenant_imported`. Ein importierter Mandant steht bis zum letzten geschriebenen Datensatz im Zustand `importing` und ist für niemanden erreichbar.

### Organisationen je Konto

`POST /api/v1/tenants` lehnt ab, sobald das Konto `TENANT_MAX_ORGANIZATIONS_PER_USER` Organisationen besitzt (gezählt in jedem Zustand außer `deleted`): `422 ORGANIZATION_LIMIT_REACHED` (bisher `422 VALIDATION_ERROR`). Das ist eine Grenze des Kontos, kein Plan-Kontingent.
