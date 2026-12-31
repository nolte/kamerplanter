# Ausrichtungs-Review: ZG-001, ZG-002, ZG-003

**Datum:** 2026-12-30
**Geprüfter Stand:** `develop` (41c20c90b)
**Grundlage:** Bedürfnisse, No-Gos und Ampel aus `spec/target-audiences/`, Herleitung in der [Zielgruppen-Analyse](target-audience-alignment-analysis-2026-12.md)
**Vorgehen:** Code, Seed-Daten und E2E-Quellen gelesen. Die roten Punkte wurden am Code nachgeprüft, einzelne Funktionen dazu isoliert ausgeführt (§3). Die laufende App und die E2E-Suite wurden nicht ausgeführt.

Pfadkürzel: BE = `src/backend/app`, FE = `src/frontend/src`, E2E = `tests/e2e`

---

## 1. Ergebnis

Von 30 Punkten sind 2 grün, 19 gelb und 9 rot. Sieben der neun roten Punkte sind No-Gos. Sie gehen laut Review-Regel vor neue Funktionen.

| Gruppe | Grün | Gelb | Rot |
|---|---|---|---|
| ZG-001 Cannabis Indoor Grower | – | K1, K2, K3, N1, N3, N4 | K4, K5, N2, N5 |
| ZG-002 Freilandgärtner | K2, N4 | K1, K3, K4, K5, N3, N5 | N1, N2 |
| ZG-003 Zimmerpflanzen-Enthusiast | – | K1, K2, K3, K4, K5, N3, N4 | N1, N2, N5 |

## 2. Reihenfolge der Behebung

| Rang | Punkt | Thema | Issue |
|:-:|---|---|---|
| 1 | ZG-003-N5 | Fehlende Giftdaten sehen aus wie „ungiftig" | #3456 (bestand schon) |
| 2 | nahe ZG-001-N3 | Not-Stopp und MQTT melden Erfolg für nicht erreichte Geräte | #3463 |
| 3 | ZG-001-N2 | Mischprotokoll ignoriert die Mischpriorität | #3464 |
| 4 | ZG-003-N1 | Allgemeiner Phasenwert übergeht Artwert und eigene Einstellung beim Gießen | #3465 |
| 5 | ZG-003-N2 | Home Assistant bündelt Pflegemeldungen nie | #3466 |
| 6 | ZG-002-N1 | Aussaattermine übergehen die Eisheiligen, Frostdatum nicht eingebbar | #3467 |
| 7 | ZG-001-K5 | Vermehrung speichert keine Abstammung | #3468 |

Noch ohne Issue: ZG-001-K4 (Durchgänge vergleichen), ZG-001-N5 (Messwerte), ZG-002-N2 (Pflanzsperre). Bei den letzten beiden ist die Bewertung Ermessenssache (§3).

## 3. Rote Punkte

**ZG-001-N2, falscher Mischwert ohne Warnung.** Das Mischprotokoll listet Dünger in Auswahlreihenfolge. Ein isolierter Lauf mit Sulfat vor CalMag ergab „gültig" ohne Hinweis auf die Reihenfolge. Ohne Rezept teilen sich die Basisdünger das EC-Budget zu gleichen Teilen; Zusätze bekommen keine Dosis, sondern die Warnung „not dosed". Der Plan-Rechner nutzt die Priorität. Beleg: `BE/api/v1/nutrient_calculations/router.py:71`, `BE/domain/engines/ec_budget_engine.py`

**ZG-001-N5, Messwerte gehen verloren.** Zeitreihen werden ab Werk nicht gespeichert (`timescaledb_enabled=False`). Mit TimescaleDB bleiben Rohwerte 90 Tage, Stundenmittel 2 Jahre, Tagesmittel 5 Jahre. *Ermessen:* Reichen Mittelwerte und ist TimescaleDB aktiv, wäre Gelb vertretbar. Beleg: `BE/config/settings.py`, `BE/tasks/sensor_ingestion_tasks.py`

**ZG-001-K4, Durchgänge vergleichen.** Keine Vergleichsansicht gefunden. Die Ertragsstatistik wird von keiner Seite aufgerufen. Beleg: `FE/api/endpoints/harvest.ts:241`

**ZG-001-K5, Abstammung der Klone.** Die Ansicht existiert, bleibt für selbst erfasste Stecklinge aber leer. Die Kante `descended_from` entsteht nur bei automatischen Folgepflanzen. Beleg: `BE/domain/services/propagation_service.py:194`, `BE/domain/services/plant_instance_service.py:859`, `:895`

**ZG-002-N1, Empfehlung passt nicht zum Ort.** Bei festen Aussaatmonaten gelten weder Eisheiligen-Regel noch Frostabstand. Das betrifft 15 frostempfindliche Arten in den Seeds, die Kartoffel mitgezählt (ihre Seeds widersprechen sich: `moderate` und `sensitive`). Bei 13 davon verschiebt nur die Voranzucht den Beginn auf den Frosttermin, bei Sojabohne und Sorghum wirkt er gar nicht. Ohne hinterlegtes Frostdatum rechnet der Kalender mit dem 1. Mai, und kein Formular bietet das Datum an. Beleg: `BE/domain/engines/sowing_calendar_engine.py`, `BE/domain/services/calendar_service.py`

**ZG-002-N2, Regel sperrt statt zu beraten.** „Pflanze setzen" weist bei Fruchtfolge oder schlechtem Nachbarn ab. Der Beet-Pflanzdialog lässt dagegen mit Begründung weiter. *Ermessen:* Rot gilt für den Einzelpflanzenweg. Beleg: `FE/features/gardenPlanner/planting/PlantSlotDialog.tsx`

**ZG-003-N1, starrer Gießplan.** Der Phasenwert geht vor gelerntem Intervall, Artwert und eigener Einstellung. *Zamioculcas* wird im Wachstum alle 5 Tage gemeldet, der Steckbrief nennt 14–21 Tage. Beleg: `BE/domain/engines/care_reminder_engine.py:1066`, `phase_sequences.yaml:167`

**ZG-003-N2, Flut einzelner Erinnerungen.** Der Kanal für Home Assistant sucht `care_`, die Typen beginnen mit `care.`. Ein isolierter Lauf mit zehn Pflegemeldungen ergab zehn Einzelmeldungen. Beleg: `BE/data_access/external/ha_notification_channel.py:104`

**ZG-003-N5, unbekannte Giftigkeit.** Die Artseite zeigt bei fehlenden Daten nichts, genau wie bei ungiftigen Arten. #3456 nennt 41 Arten, die laut Steckbrief giftig sind und keinen Seed-Wert haben. Beleg: `FE/pages/stammdaten/species-detail/ToxicityBadge.tsx`

## 4. Grüne und gelbe Punkte

Diese Bewertungen stammen aus der Code-Lektüre und sind nicht einzeln gegengeprüft.

### ZG-001

| Punkt | Ampel | Grund |
|---|---|---|
| K1 Zyklus bis Cure | Gelb | Phasen sind per E2E belegt. Im Cure fehlen Feuchte-Eingabe und Lüftungsplan. |
| K2 Nährlösung mischen | Gelb | Plan-Rechner stimmt, freies Mischprotokoll nicht (N2). |
| K3 Erntezeitpunkt | Gelb | Reifewert nutzbar, Trichom-Prozente nicht eingebbar. |
| N1 Daten verlassen die Instanz | Gelb | KI, Wetter und Sentry sind ab Werk aus. Der Abgleich mit GBIF läuft dagegen immer: Er schickt regelmäßig die wissenschaftlichen Artnamen, auch die selbst angelegter Arten, und lässt sich nicht abschalten. Schaltet der Betreiber Wetter ein, gehen Koordinaten ohne Einzelzustimmung an den Anbieter. |
| N3 Automatik übersteuern | Gelb | An/Aus und Not-Stopp sind bedienbar. Das dauerhafte Übersteuern gibt es nur per API; ein aktiver Regelkreis könnte Handbefehle umkehren. |
| N4 Expertenwerte versteckt | Gelb | Stufe „Experte" zeigt alle geprüften Felder. Mischprotokoll und Spülplan rechnen mit Coco, ohne es anzuzeigen. |

### ZG-002

| Punkt | Ampel | Grund |
|---|---|---|
| K1 Was wann in welches Beet | Gelb | Beet und Folgekultur per E2E belegt. Der Aussaatkalender nennt kein Beet. |
| K2 Fruchtfolge | Grün | Matrix Beet × Jahr mit Nachtrag und Pausenhinweis, E2E TC-053-018, -068, -069. |
| K3 Frostschutz | Gelb | Warnkette vorhanden, aber ab Werk aus. Sie braucht Wetterdienst, GPS und Kanal. |
| K4 Durchgehend ernten | Gelb | Staffelplan nur auf Expertenstufe, keine Erinnerung je Satz gefunden. |
| K5 Aus dem Vorjahr lernen | Gelb | „Neue Saison aus Vorjahr" per E2E belegt, Ertragsvergleich fehlt. |
| N3 Eingabe je Einzelpflanze | Gelb | Pflanzen und Räumen gehen gesammelt, die Ernte verlangt eine einzelne Pflanze. |
| N4 EC, VPD oder Tanks nötig | Grün | Pflanzung und Beetdüngung laufen ohne, E2E TC-053-020. |
| N5 Standort öffentlich | Gelb | Kein öffentlicher Zugang gefunden, aber nur im Code geprüft. |

### ZG-003

| Punkt | Ampel | Grund |
|---|---|---|
| K1 Jede Art richtig pflegen | Gelb | Vorgaben und Erinnerungen vorhanden. Der Phasenwert überschreibt sie (N1), die Artseite ist für Einsteiger gesperrt. |
| K2 Winter | Gelb | Winteranpassung wirkt im Code, kein E2E. |
| K3 Probleme erkennen | Gelb | Diagnose braucht KI, die ab Werk aus ist. Schädlingslisten erst auf Expertenstufe. |
| K4 Passend umtopfen | Gelb | Nur eine Zeit-Erinnerung, keine Substratempfehlung je Art. Nahe Rot. |
| K5 Vermehren | Gelb | Ereignis anlegbar, aber nur für Experten; Bewurzelung und Erfolg ohne Oberfläche. |
| N3 Mehr als ein Tap | Gelb | Ein Tap in Aufgaben- und Meldungsliste, zwei auf der Pflanzenseite. |
| N4 Profi-Funktionen | Gelb | Menü für Einsteiger ist schlank. Die Pflanzenseite zeigt immer 10 Reiter, Pflege an fünfter Stelle. |

## 5. Weitere Funde

- **Not-Stopp:** Ein isolierter Lauf mit nicht erreichbarem Home Assistant und einem MQTT-Gerät meldete beide als abgeschaltet und keines als fehlgeschlagen (#3463).
- **Vier E2E-Tests prüfen nichts:** Sie rufen Adressen auf, die es nicht gibt, und überspringen sich. Zwei sind Teil von #3463 und #3468. Offen bleiben `E2E/test_req008_post_harvest.py` (`/post-harvest` statt `/ernte/nachernte`) und `E2E/test_req029_recognition.py` (`/plant-identification`).

## 6. Grenzen

- Grün stützt sich auf gelesene E2E-Tests. Ob sie derzeit bestehen, wurde nicht geprüft.
- Einstellungen und Daten bestehender Installationen sind nicht bekannt.
- Keine Bewertung beruht auf Nutzeraussagen.

Nächster Review: beim nächsten Sprint-Abschluss für berührte Gruppen, sonst im ersten Quartal 2027.
