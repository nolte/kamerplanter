# Spezifikation: REQ-022 - Einfache Pflegeerinnerungen für Zimmerpflanzen & Überwinterungsmanagement

```yaml
ID: REQ-022
Titel: Einfache Pflegeerinnerungen für Zimmerpflanzen & Überwinterungsmanagement
Kategorie: Pflege & Erinnerungen
Fokus: Beides
Technologie: Python, FastAPI, ArangoDB, Celery, React, TypeScript, MUI
Status: Entwurf
Version: 3.12 (die Bestätigung eines Gießplan-Termins für einen ganzen Durchlauf läuft über den atomaren Übergang, #3493); 3.11 (die Profil-Antwort nennt den nächsten Gießtermin, die Pflanzenseite rechnet keinen mehr, F-7); 3.10 (ADR-008 Grenze 1: jeder Termin einer Pflegeerinnerung kommt aus der `RecurrenceEngine`, auch nach dem Verschieben, F-7); 3.9 (Nachschärfung zu F-9: die Benachrichtigung wird in derselben Transaktion bestätigt, nicht lesbare Daten eines anderen Gartens werden nicht verraten, die Obergrenze gilt auch für den Sammel-Abschluss); 3.8 (ADR-008 Grenze 4: ein atomarer Abschluss-Übergang für jede Antwort auf eine Erinnerung, alle Wege lernen, F-9); 3.7 (eine Regel für Phase, Jahreszeit und Lernen, F-8); 3.6 (ADR-008: offene Aufgabe und Benachrichtigung folgen Phasenwechsel, gelerntem Intervall und Verschieben, F-8/F-37); 3.5 (Pflege-Dashboard für Widgets, Schutz vor doppelter Bestätigung, F-24); 3.4 (Vorrang des Gießintervalls, #3465); 3.3 (Gießplan-Guard nur, solange der Plan die Pflanze heute wirklich gießt, #3450); 3.2 (#3446: Ruhephasen-Regel für alle Pflegeerinnerungen); 3.1 (F-30: Verschieben der Gieß-Erinnerung nach REQ-037 §3.4, Lernsperre `closes_deferred_task`); 3.0 (ADR-008 Accepted: Zuständigkeitsgrenzen übernommen — Intervall-Autorität bleibt hier, Terminmechanik in der `RecurrenceEngine` als RRULE; Verweis auf REQ-053 §12/§13 `care_events`); 2.9 (Rechte-Tabelle auf REQ-049 §3.3/§3.4 umgestellt)
```

## Versionshistorie

| Version | Datum | Änderung |
|---------|-------|----------|
| ≤ 2.5 | — | Historie bis einschließlich 2.5 nicht tabellarisch geführt; Stand 2.5: Run-Owned CareProfile mit Detach-Snapshot (W-010) |
| 2.6 | 2026-07-02 | Konsistenz-Invariante D5 (Spec-Audit D5): zwei sich gegenseitig ausschließende Winter-Pfade (winterhart in-situ → `dormancy`-Phase REQ-003 vs. frostempfindlich verlagert → `OverwinteringProfile.winter_action`); Ableitung aus `frost_sensitivity` (REQ-001) + Winterhärtezone (REQ-039); REQ-039 in Abhängigkeiten ergänzt |
| 2.7 | 2026-07-05 | Konzeptionelle Überarbeitung der Überwinterung (→ **REQ-047**): (1) Das `OverwinteringProfile` wird **automatisch aus dem Species-Template + Standort-Ampel materialisiert** — der Nutzer legt **kein** Profil mehr an, kann aber übersteuern (`user_overridden`). (2) Die Winter-/Frühlings-Erinnerungen (`winter_protection`, `spring_uncover`, `tuber_dig`, `storage_check`) werden **nicht mehr an festen Monaten**, sondern durch **Saison-Zustandsübergänge** (SeasonState-Engine, REQ-047) ausgelöst; `winter_action_month`/`spring_action_month` bleiben als Kalender-Fallback. (3) Neuer **Dormancy-Care-Modus** im CareProfile (reduziertes Gießen nach `winter_watering`, kein Dünger, Fäulnis-/Feuchte-/Klima-Kontrolle im Winterquartier). (4) Zwei neue Erinnerungstypen `dormancy_health_check`, `quarter_climate_check`. Auslöser-Datenquelle: Live-Wetter/Sensorik (REQ-005/046) → Klimanormale (REQ-041) → Kalender (Hemisphäre). |
| 2.8 | 2026-07-11 | Additive Cluster-Angleichung zur Überwinterungs-Vertiefung (REQ-047 v1.1): Klarstellung, dass die **maßgebliche** Winterhärte-Ampel `evaluate_winter_hardiness()` in REQ-039 §3 ist (die inline-String-Darstellung im §"Winterhärte-Ampel" ist illustrativ); Querverweis auf die vertieften Winter-Pfad-Prozesse in **REQ-047 §§3.7–3.10** (Winterquartier-Typen, Ein-/Ausräumen, Fäulnis-/Feuchte-/Schädlingskontrolle, gestaffelte Abhärtung, Arten-Sonderfälle, Automatik-Robustheit). Keine Modell-/Feld-Änderung; art-spezifische Werte bleiben SSOT in Steckbrief §4.3. |
| 2.9 | — | Rechte-Tabelle auf REQ-049 §3.3/§3.4 umgestellt (nicht tabellarisch erfasst). |
| 3.0 | 2026-10-15 | **ADR-008 Accepted (REQ-053 E-02):** neuer Abschnitt „Zuständigkeitsgrenzen (ADR-008)" in §3 Logik-Anforderungen. Die `CareReminderEngine` bleibt **Intervall-Autorität** (Grenze 2: Saison/Phase/Substrat/adaptiv → „alle 6 Tage"), drückt das Ergebnis aber als iCal-`RRULE` aus und lässt den Termin ausschließlich von der `RecurrenceEngine` fortschreiben (Grenze 1); kein eigener `timedelta`-Vorschub. Notification-Nachzug nur über den `NotificationPropagationService` (Grenze 3, REQ-030 §3.8a). Der Task-Abschluss einer Care-Reminder-Task läuft über den einen Abschluss-Übergang (Grenze 4) und schreibt atomar einen `care_event` (REQ-053 §12.3 GP-FR-083, §13); `care_confirmations` bleiben das adaptive Lern-Log, ihr `care_event`-Spiegel ist REQ-053 GP-FR-106 (SHOULD, nicht MVP). Die bestehenden Kadenz-Vorschübe der Care-Pfade außerhalb der `RecurrenceEngine` (Phase-0-Inventar 2026-09-01) sind ein eigener ADR-008-Strang, nicht Teil von REQ-053. Keine Modell-/Feld-Änderung. |
| 3.1 | 2026-12-26 | **F-30 (#3266):** §3 „Zuständigkeitsgrenzen“ verweist auf das Verschieben der Gieß-Erinnerung nach der Bodenwasser-Bilanz (REQ-037 §3.4) und grenzt es vom Schlummern ab; neues Feld `closes_deferred_task` an `care_confirmations` als Lernsperre. |
| 3.2 | 2026-12-30 | **Ruhephasen (#3446, zwei Betreiberentscheidungen 2026-12-30):** `DORMANCY_PHASES` ist durch eine Regel aus Phase und Pflegeprofil ersetzt (§3 „Ruhephasen"): `dry_storage`/`winter_hull_change` nur Kontrolle; `dormancy` ebenso, das Gießen richtet sich dort nach der Winterpflege (`dormancy_watering`); die übrigen Ruhephasen und `maintenance` ohne Düngen; `senescence`/`hardening_off`/`acclimatization` ohne Einschränkung. Sie gilt für Dashboard, erzeugte Aufgaben, Saisonwechsel und Gießvorschau; Verhalten beim Eintritt und beim Verlassen festgelegt. |
| 3.3 | 2026-12-30 | **Gießplan-Guard (#3450):** Er greift nur, solange der Plan die Pflanze heute gießt. Trocken ruhende Pflanzen gießt kein Plan; die Regel „Ruhephasen“ gilt auch für Gießaufgaben und Gießtermine eines Runs. Gilt für die Phase kein Eintrag, laufen Gieß- und Dünge-Erinnerung weiter. Gilt wieder einer, schließt die tägliche Planung die offenen Gieß- und Düngeaufgaben, die sie selbst erzeugt hat, als `skipped`. Die Winterpflege „kein Gießen“ gilt in allen Ruhephasen, nicht nur in `dormancy`. Eine Pflanze, deren Phase das Düngen stumm schaltet, behält ihre Gieß-Erinnerung, solange der Plan nur düngend gießt. |
| 3.4 | 2026-12-30 | **Vorrang des Gießintervalls (#3465, Betreiberentscheidung 2026-12-30):** Neuer Abschnitt in §3. Es gilt die erste Quelle mit einem Wert: vom Nutzer gesetzt, gelernt, Art oder Sorte, Phase, allgemeine Vorlage. Bisher ging der Wert der geteilten Phase allem vor (fünf Tage für eine Zamioculcas). Neue Felder `watering_interval_source`, `watering_interval_learned_base` (`care_profiles`) und `interval_base_days` (`care_confirmations`). Dashboard, Aufgabe, Vorschau und Kalender lesen dieselbe Regel. Sukkulenten und Kakteen ohne eigenen Wert der Art bekommen das längere aus Phase und Vorlage (zweite Betreiberentscheidung 2026-12-30). Die API nennt das geltende Intervall samt Quelle; `use_own_watering_interval` setzt einen eigenen Wert auch dann, wenn er dem gespeicherten gleicht. |
| 3.5 | 2026-12-31 | **Pflege-Dashboard für Widgets (F-24, #2502):** `GET …/care-reminders/dashboard` nimmt `location_key`, `reminder_type` und `range_days`; ohne Parameter bleibt die Auswahl wie bisher. Einträge nennen Standort, Foto, offene Aufgabe, Vermerk `rain_deferred` und `occurrence`. Steht eine offene Aufgabe zum Eintrag, gilt ihr Datum. Bestätigen und Verschieben nehmen `occurrence` und antworten 409 `care_reminder.already_answered`, wenn die Erinnerung inzwischen beantwortet wurde. Verschieben versetzt jetzt auch die offene Aufgabe (war im Abnahmekriterium gefordert, aber nicht umgesetzt). |
| 3.6 | 2026-12-31 | **Verschobene Termine ziehen nach (ADR-008, F-8, F-37, #1061):** Neuer Abschnitt „Ein geändertes Intervall und der offene Termin“ in §3: Phasenwechsel und gelerntes Intervall terminieren die offene Aufgabe samt Benachrichtigung um, von Hand gesetzte und verschobene Termine bleiben. Verschieben rechnet ab dem späteren von heute und Fälligkeit (Betreiberentscheidung 2026-12-25, ersetzt „behält ihren Termin“ aus 3.5); dieselbe Verschiebung am selben Tag wirkt einmal. Neues Feld `snooze_requested_days` an `care_confirmations`. |
| 3.7 | 2026-12-31 | **Eine Regel für jede Intervalländerung (F-8, #1061):** Der Abschnitt „Ein geändertes Intervall und der offene Termin“ gilt auch für den Wechsel der Jahreszeit; bisher konnte dieser einen von Hand gesetzten Termin überschreiben und eine Aufgabe überfällig machen. Eine vom kürzeren Intervall fällig gestellte Aufgabe rückt auch Tage später wieder nach hinten. Umterminieren überschreibt nichts, was inzwischen an der Aufgabe geschah; eine verlorene Benachrichtigungsänderung wird nachgeholt. |
| 3.8 | 2026-12-31 | **Ein atomarer Abschluss-Übergang (ADR-008 Grenze 4, F-9, #1061):** Neuer Abschnitt „Eine Antwort, ein Übergang“ in §3. Bestätigen und Überspringen speichern Aufgabe, Bestätigung, Gießprotokoll, Folgeaufgabe und In-App-Benachrichtigung in einer Transaktion. Alle drei Wege, ein Gießen zu bestätigen (Pflege-Erinnerung, Aufgabenliste, Gießprotokoll), lernen das Intervall und kündigen die Folgeaufgabe an; gelernt wird aus dem Gießdatum. |
| 3.9 | 2026-12-31 | **Nachschärfung zu F-9 (#1061):** §3 „Eine Antwort, ein Übergang“: „Erledigt“ an der Benachrichtigung steht in der Transaktion der Bestätigung. Eine wieder geöffnete Aufgabe beendet das Fünf-Minuten-Fenster. Ein nicht lesbares Dokument eines anderen Mandanten wird wie ein unbekannter Schlüssel beantwortet, eine eigene nicht lesbare Aufgabe mit 409. Die Obergrenze von 45 s gilt auch für den Sammel-Abschluss. |
| 3.10 | 2026-12-31 | **Eine Stelle für den Termin (ADR-008 Grenze 1, F-7, #1061):** Die `CareReminderEngine` rechnet kein Datum mehr selbst. Auch nach dem Verschieben bestimmt die `RecurrenceEngine` den Tag, für die Erinnerung und ihre Aufgabe. Kein Termin ändert sich. |
| 3.11 | 2026-12-31 | **Die Pflanzenseite zeigt den Termin der Erinnerung (F-7, #1061, Betreiberentscheidung 2026-12-31):** Neues Feld `next_watering_on` in der Profil-Antwort. Bisher rechnete die Seite ohne offene Gießaufgabe letzte Antwort plus Intervall und zeigte nach dem Verschieben ein anderes Datum als die Erinnerung. „Zuletzt gegossen“ nennt nur bestätigtes Gießen, kein Verschieben oder Überspringen. „Heute“, „morgen“ und „überfällig“ zählen Kalendertage ab dem heutigen Tag des Nutzers (seine Ortszeit); der Fälligkeitstag ist der des Servers. Pflanzenseite, Aufgabenliste und Aktivitätsplan zählen gleich. |
| 3.12 | 2026-12-31 | **Auch das Gießen eines ganzen Durchlaufs läuft über den Übergang (#3493):** §3 „Eine Antwort, ein Übergang“ nennt ihn als weiteren Weg mit seinen Abweichungen; die Ausnahme in der Abgrenzung zu REQ-053 entfällt. |

## 1. Business Case

**User Story (Gießerinnerung):** "Als Zimmerpflanzen-Besitzer mit 15 Pflanzen möchte ich eine einfache Erinnerung bekommen, welche Pflanze heute gegossen werden muss — ohne Workflow-Templates, Task-Dependencies oder Cron-Expressions verstehen zu müssen."

**User Story (Ein-Tap-Bestätigung):** "Als Einsteiger möchte ich eine Pflege-Aktion mit einem einzigen Fingertipp als erledigt markieren können — damit ich nicht durch Formulare navigieren muss, nur um zu sagen 'Ja, gegossen'."

**User Story (Adaptive Intervalle):** "Als erfahrener Pflanzenhalter möchte ich, dass das System mein tatsächliches Gießverhalten lernt — wenn ich meine Monstera konsequent alle 8 statt 7 Tage gieße, soll das Intervall automatisch angepasst werden."

**User Story (Saisonale Erinnerungen):** "Als Zimmerpflanzen-Besitzer möchte ich im Oktober daran erinnert werden, meine Pflanzen vom Balkon zu holen und im März daran, sie an hellere Standorte umzuziehen — ohne diese Termine selbst im Kalender pflegen zu müssen."

**User Story (Dünge-Saison):** "Als Pflanzenbesitzer möchte ich, dass Dünge-Erinnerungen nur während der Wachstumssaison (März–Oktober) erscheinen — weil Zimmerpflanzen im Winter nicht gedüngt werden sollen."

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
**User Story (Überwinterung):** "Als Gartenbesitzerin möchte ich im Oktober automatisch daran erinnert werden, welche meiner Pflanzen Winterschutz brauchen, welche ich ausgraben muss und welche ins Haus müssen — damit mir kein einziger Dahlienknolle erfriert."

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
**User Story (Winterhärte-Ampel):** "Als Gärtnerin möchte ich auf einen Blick sehen, welche meiner 120 Pflanzen den Winter draußen überstehen (grün), welche Schutz brauchen (gelb) und welche unbedingt frostfrei überwintert werden müssen (rot) — abgestimmt auf MEINE Klimazone."

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
**User Story (Frühlings-Erinnerung):** "Als Gartenbesitzerin möchte ich im März/April daran erinnert werden, dass ich die Dahlienknollen vorziehen, die Rosen abhäufeln und die Kübelpflanzen schrittweise wieder rausstellen muss."

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
**User Story (Knollen-Zyklus):** "Als Gärtnerin möchte ich den kompletten Jahreszyklus meiner Dahlien, Gladiolen und Canna dokumentieren: Auspflanzen → Blühen → Ausgraben → Trocknen → Einlagern → Kontrollieren → Vorziehen → wieder Auspflanzen."

**Beschreibung:**
Zimmerpflanzen-Enthusiasten (5–50 Pflanzen) brauchen ein einfaches, verlässliches Erinnerungssystem für wiederkehrende Pflegeaufgaben. Das professionelle Workflow-System (REQ-006) mit seinen Templates, Dependency-Chains, HST-Validierung und Workflow-Executions ist für diesen Anwendungsfall überdimensioniert und einschüchternd.

REQ-022 ist eine **spezialisierte Vereinfachungsschicht** auf dem bestehenden Task-System. Alle Erinnerungen werden als reguläre `Task`-Objekte (mit `skill_level=beginner`, `category='care_reminder'`) in der bestehenden `tasks`-Collection gespeichert — kein paralleler Reminder-Store, keine Datenbank-Duplizierung.

**Kernkonzepte:**

**CareProfile — Pflegekonfiguration pro PlantingRun oder standalone PlantInstance (Dual-Support, REQ-013 v2.0):**

<!-- Quelle: Widerspruchsanalyse W-010 -->
Das `CareProfile` ist analog zur Phase (REQ-003) und zu IPM-Treatments (ADR-001) **Run-Owned**, wenn die Pflanze Mitglied eines aktiven `PlantingRun` ist:

| Zustand der PlantInstance | CareProfile-Eigentümer |
|--------------------------|------------------------|
| Mitglied eines aktiven Runs (`run_contains.detached_at = null` UND `run.status = 'active'`) | **Run** — alle Pflanzen im Run teilen das CareProfile; eine Pflege-Erinnerung pro Run, nicht pro Plant (UX-Konsistenz) |
| Standalone (kein Run, oder `detached_at != null`, oder Run nicht `active`) | **Plant** — eigenes CareProfile, individuell editierbar |

Das Profil wird beim ersten Zugriff automatisch aus den Species-Stammdaten generiert (via `RequirementProfile` und `care_style`-Preset) und kann vom Nutzer nachträglich angepasst werden — am Run für Run-Mitglieder, an der Plant für Standalone.

**Detach-Snapshot (W-010, analog ADR-001 Karenz):** Beim Detach einer Plant aus einem Run wird das aktuelle Run-CareProfile als **Plant-CareProfile-Snapshot** auf die nun-standalone Plant kopiert (mit allen aktuellen Intervallen und Multiplikatoren). Die Plant kann ab diesem Moment ihr CareProfile individuell anpassen, ohne Auswirkung auf die im Run verbleibenden Schwesterpflanzen.
<!-- /Quelle: Widerspruchsanalyse W-010 -->

**Care-Style-Presets:**
Vordefinierte Pflegeprofile für typische Zimmerpflanzen-Kategorien:

| care_style | Gießen (Sommer) | Winter-Multiplikator | Düngen | Umtopfen | Schädlingsk. | Typische Pflanzen |
|------------|----------------|---------------------|--------|----------|-------------|-------------------|
| `tropical` | 7 Tage | 1.5× (→ 10–11 Tage) | 14 Tage (Mär–Okt) | 18 Monate | 14 Tage | Monstera, Philodendron, Ficus |
| `succulent` | 14 Tage | 2.5× (→ 35 Tage) | 30 Tage (Apr–Sep) | 24 Monate | 21 Tage | Echeveria, Haworthia, Aloe |
| `orchid` | 7 Tage (Tauchbad) | 1.5× (→ 10–11 Tage) | 14 Tage (Mär–Okt) | 24 Monate | 14 Tage | Phalaenopsis, Dendrobium |
| `calathea` | 5 Tage | 1.3× (→ 6–7 Tage) | 14 Tage (Mär–Sep) | 18 Monate | 7 Tage | Calathea, Maranta, Ctenanthe |
| `herb_tropical` | 3 Tage | 1.5× (→ 4–5 Tage) | 21 Tage (Mär–Okt) | 12 Monate | 14 Tage | Basilikum, Minze, Koriander |
| `mediterranean` | 10 Tage | 2.0× (→ 20 Tage) | 30 Tage (Apr–Sep) | 24 Monate | 21 Tage | Rosmarin, Lavendel, Thymian, Salbei |
| `fern` | 4 Tage | 1.3× (→ 5–6 Tage) | 21 Tage (Mär–Okt) | 12 Monate | 14 Tage | Nephrolepis, Adiantum, Asplenium |
| `cactus` | 21 Tage | 3.0× (→ 63 Tage) | 30 Tage (Mai–Aug) | 36 Monate | 30 Tage | Kakteen (Cactaceae). **Nicht** für Lithops/Mesembs (Aizoaceae) — deren Gießrhythmus erfordert gattungsspezifische Logik (Schrumpfphase Feb–Mai = 0 Wasser) |
| `custom` | Frei konfigurierbar | Frei konfigurierbar | Frei konfigurierbar | Frei konfigurierbar | — | — |

**Gießmethode pro Preset (`watering_method`):**

Die Erinnerung sagt nicht nur *wann*, sondern auch *wie* gegossen werden soll. Die Gießmethode ist artspezifisch und für Einsteiger eine der häufigsten Fehlerquellen:

| care_style | `watering_method` | Anleitung (i18n) |
|------------|-------------------|------------------|
| `tropical` | `top_water` | "Von oben gießen, bis Wasser unten herausläuft. Überschuss nach 30 Min. wegkippen." |
| `succulent` | `drench_and_drain` | "Kräftig durchgießen, vollständig ablaufen lassen. Untersetzer nach 10 Min. leeren." |
| `orchid` | `soak` | "Tauchbad: Topf 10–15 Minuten in zimmerwarmes Wasser stellen, dann abtropfen lassen." |
| `calathea` | `top_water` | "Von oben mit kalkarmem Wasser gießen. Blätter nicht benetzen (Pilzgefahr)." |
| `herb_tropical` | `top_water` | "Von oben gießen, Substrat gleichmäßig feucht halten." |
| `mediterranean` | `drench_and_drain` | "Durchdringend gießen, dann vollständig abtrocknen lassen." |
| `fern` | `top_water` | "Von oben gießen + regelmäßig Blätter besprühen (Luftfeuchte)." |
| `cactus` | `drench_and_drain` | "Kräftig durchgießen, vollständig austrocknen lassen (Substrat muss trocken sein)." |
| `custom` | Frei wählbar | — |

**Wasserqualitäts-Hinweis pro Preset (`water_quality_hint`):**

Bestimmte Pflanzengruppen reagieren empfindlich auf Kalk im Leitungswasser. Der Hinweis wird als optionaler Tooltip in der ReminderCard angezeigt:

| care_style | `water_quality_hint` |
|------------|---------------------|
| `tropical` | `null` (Leitungswasser OK) |
| `succulent` | `null` |
| `orchid` | "Kalkarmes Wasser bevorzugt. Abgestandenes Leitungswasser oder Regenwasser." |
| `calathea` | "Kalkempfindlich! Regenwasser, gefiltertes oder abgestandenes Wasser verwenden." |
| `herb_tropical` | `null` |
| `mediterranean` | `null` |
| `fern` | "Weiches Wasser bevorzugt. Abgestandenes Leitungswasser oder Regenwasser." |
| `cactus` | `null` |

Biologische Begründung: Calatheen und Maranteen reagieren mit braunen Blattspitzen auf kalkhaltiges Wasser. Orchideen-Velamen-Wurzeln können durch Kalkablagerungen in der Wasseraufnahme blockiert werden. Farne (insbes. Adiantum) sind kalkempfindlich.

**Biologische Begründung der Preset-Werte:**
- **Tropische Grünpflanzen** stammen aus gleichmäßig feuchten Wäldern — konstante Wasserversorgung, aber keine Staunässe. Dünger nur in der lichtreichen Wachstumsphase (Mär–Okt auf der Nordhalbkugel), da bei geringer Lichtintensität im Winter die Photosynthese-Rate sinkt und Nährstoffe nicht verwertet werden können (Salzakkumulation im Substrat).
- **Sukkulenten/Kakteen** speichern Wasser in sukkulenten Geweben (CAM-Metabolismus) — längere Trockenperioden sind physiologisch nötig, da dauerfeuchtes Substrat zu Wurzelfäule führt (Phytophthora, Pythium). Düngung nur in der kurzen Aktivphase. Im Winter nahezu komplett trocken halten (3× Multiplikator).
- **Calatheen** sind Unterwuchs-Pflanzen tropischer Regenwälder — hoher Wasserbedarf, empfindlich gegen Austrocknung und Spinnmilbenbefall (trockene Heizungsluft im Winter ist Hauptrisiko). Kürzere Schädlingskontroll-Intervalle sind daher essenziell. Im Winter nur leicht reduziertes Gießen (1.3×), da Calatheen Trockenheit nicht tolerieren.
- **Orchideen** (epiphytisch) haben Velamen-Wurzeln, die zyklisches Durchnässen und Abtrocknen brauchen — Tauchbad-Methode ist Standard. Wurzelfäule bei Staunässe ist häufigste Todesursache.
- **Kräuter (tropisch)** (`herb_tropical`): Feuchtigkeitsliebende, schnellwachsende Kräuter (Basilikum, Minze, Koriander) — hoher Wasserverbrauch durch große Blattfläche und schnelle Transpiration. Im Winter bei reduziertem Licht weniger Wasserverbrauch (1.5×).
- **Mediterrane Pflanzen** (`mediterranean`): Rosmarin, Lavendel, Thymian und Salbei stammen aus der Macchie — angepasst an Trockenperioden mit geringem Nährstoffbedarf. Überwässerung und Überdüngung sind die häufigsten Pflegefehler. Im Winter bei kühler Überwinterung stark reduzieren (2×). **Dürfen NICHT mit `herb_tropical` zusammengefasst werden** — Rosmarin bei 3-Tage-Gießintervall entwickelt Wurzelfäule innerhalb weniger Wochen.
- **Farne** (`fern`): Pteridophyten mit hohem Feuchtigkeitsbedarf — sowohl Substrat- als auch Luftfeuchte. Empfindlicher gegen Austrocknung als die meisten Blütenpflanzen, da Farne keine Cuticula-Verdickung als Verdunstungsschutz entwickelt haben. Im Winter nur minimal reduzieren (1.3×), da Farne keinen echten Dormanz-Modus haben.

**Saisonale Gießintervall-Anpassung (`winter_watering_multiplier`):**
Der Wasserbedarf von Zimmerpflanzen schwankt zwischen Sommer und Winter um den Faktor 1,3 bis 3,0. Die Ursachen sind:
- Reduzierte Lichtintensität → geringere Photosynthese-Rate → weniger Transpiration
- Kürzere Tage → weniger Stomata-Öffnungszeit
- Niedrigere Temperaturen (Fensterbankeffekt) → reduzierte Evaporation
- Heizungsluft senkt zwar rH, aber die Kombination mit kaltem Substrat (Fensterbankeffekt) erhöht das Risiko für Wurzelfäule bei gleichbleibendem Gießvolumen

Ohne saisonale Anpassung ist **Überwässerung im Winter die häufigste Todesursache** bei Zimmerpflanzen (Wurzelfäule durch Phytophthora, Pythium).

Der `winter_watering_multiplier` wird auf das Gießintervall angewendet, wenn der aktuelle Monat in den Winter-Monaten liegt (November–Februar auf der Nordhalbkugel, Mai–August auf der Südhalbkugel). Die Hemisphäre wird **je Pflanze aus ihrem Standort** abgeleitet (Default: Nordhalbkugel): maßgeblich ist der Breitengrad der `Site.gps_coordinates` — negativ bedeutet Südhalbkugel, ohne Koordinaten gilt die Nordhalbkugel; ein eigenes Feld `Site.hemisphere` gibt es im Ist-Stand nicht. Sie ist **kein Aufrufparameter**: Fälligkeiten, Pflege-Dashboard (API, Druck) und Gießprognose im Kalender lesen sie serverseitig, damit ein Mandant mit Standorten auf beiden Halbkugeln je Pflanze richtig bedient wird (#3201). Das effektive Intervall berechnet sich als: `effective_interval = base_interval × multiplier`.

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
**Outdoor-/Freiland-Care-Style-Presets:**

Ergänzende Presets für Freilandpflanzen, die nicht unter die Zimmerpflanzen-Presets fallen:

| care_style | Gießen (Sommer) | Winter-Aktion | Schnitt | Typische Pflanzen |
|------------|----------------|---------------|---------|-------------------|
| `outdoor_perennial` | Witterungsabhängig | Winterschutz prüfen (Mulch, Vlies) | Rückschnitt Frühjahr | Stauden (Rittersporn, Phlox, Astilbe) |
| `outdoor_annual_veg` | 2-3 Tage (Hochbeet: täglich) | Abräumen, Gründüngung | Ausgeizen (Tomate) | Tomaten, Zucchini, Gurken, Paprika |
| `fruit_tree` | Bei Trockenheit (Jungbäume regelmäßig) | Kalkanstrich, Stammschutz | Winter-/Sommerschnitt | Apfel, Birne, Kirsche, Pflaume |
| `berry_shrub` | Regelmäßig bei Trockenheit | Mulchen | Sortenabhängig | Himbeere, Johannisbeere, Stachelbeere |
| `rose` | 1x pro Woche tief | Anhäufeln + Vlies | Frühjahrsschnitt (Forsythienblüte!) | Beet-, Strauch-, Kletterrosen |
| `frost_tender_tuber` | Normal | AUSGRABEN + frostfrei lagern | Laub nach Frost abschneiden | Dahlie, Gladiole, Canna, Knollenbegonie |
| `frost_tender_container` | Normal (wenig im Winter) | Ins Winterquartier (5-12°C, hell) | Vor Einräumen | Oleander, Zitrus, Olive, Schmucklilie |
| `winter_vegetable` | Reduziert | Vlies bei Kahlfrost, draußen lassen | — | Grünkohl, Feldsalat, Winterpostelein |
| `spring_bulb` | — (Ruhe im Sommer) | Winterhart (im Boden lassen) | Laub einziehen lassen! | Tulpe, Narzisse, Krokus, Hyazinthe |

**12 Erinnerungstypen:**

> **Auslöser-Wechsel (REQ-047):** Die saisonalen Winter-/Frühlings-Typen (`winter_protection`, `spring_uncover`, `tuber_dig`, `storage_check`, `dormancy_health_check`, `quarter_climate_check`) werden **nicht mehr an festen Monaten** ausgelöst, sondern durch **Saison-Zustandsübergänge** der SeasonState-Engine (REQ-047). Diese speist aus der besten verfügbaren Quelle — Live-Wetter/Sensorik (REQ-005/046) → klimatologische Stufe (Ist-Stand: Standort-Durchschnittsfrostdaten + Zonen-Frosttermine, REQ-002/015-A/039; Ausbaupfad Klimanormale REQ-041) → Kalender/Hemisphäre. Die unten genannten Monats-Defaults (`winter_action_month`, `spring_action_month`) bleiben ausschließlich als **Kalender-Fallback** gültig, wenn weder Livedaten noch Klimanormale für den Standort vorliegen.

| Typ | Schlüssel | Auslöser | Priorität |
|-----|-----------|----------|-----------|
| Gießen | `watering` | Intervall seit letzter Bestätigung (im Dormancy-Care-Modus nach `dormancy_watering`, REQ-047) | `high` (Pflanze vertrocknet) |
| Düngen | `fertilizing` | Intervall + nur in Aktivmonaten UND Phase `active_growth` / `vegetative` | `medium` |
| Umtopfen | `repotting` | Monate seit letztem Umtopfen | `low` |
| Schädlingskontrolle | `pest_check` | Festes Intervall (Default 14 Tage) | `medium` |
| Standort-Check | `location_check` | Saisonal: konfigurierbar (Default: Oktober + März, hemisphärenabhängig) | `medium` |
| Luftfeuchte-Check | `humidity_check` | Saisonal: Heizperiode (Okt–Mär NH), nur für feuchtigkeitsempfindliche Presets | `medium` |
| Winterschutz | `winter_protection` | **SeasonState → `pre_winter`** (REQ-047); Fallback: `winter_action_month` (Default Okt NH / Apr SH) | `high` (Pflanze erfriert!) |
| Frühlings-Auspacken | `spring_uncover` | **SeasonState → `pre_spring`** (REQ-047); Fallback: `spring_action_month` (Default Mär NH / Sep SH) | `high` |
| Knollen ausgraben | `tuber_dig` | **SeasonState → `pre_winter`** (REQ-047, vor erstem Frost); Fallback: `winter_action_month` | `critical` (Knollen erfrieren!) |
| Knollen-Kontrolle | `storage_check` | Intervall während `winter_dormancy` (Default: 30 Tage) | `medium` |
| Ruhe-/Winterquartier-Kontrolle | `dormancy_health_check` | Intervall (`dormancy_check_interval_days`) während `winter_dormancy` — Fäulnis, Schimmel, Feuchte, Schädlinge (REQ-047) | `medium` |
| Winterquartier-Klima-Warnung | `quarter_climate_check` | Ist-Stand: periodisch, sobald das Winterquartier Livedaten liefert; *Ausbaustufe (noch nicht implementiert):* erst bei Verletzung von `winter_quarter_temp_min/max` (REQ-047 §3.7.3) | `high` (Pflanze erfriert/treibt vorzeitig) |

**Dünge-Guard:**
Dünge-Erinnerungen werden nur generiert, wenn **beide** Bedingungen erfüllt sind:
1. Aktueller Monat liegt innerhalb der `fertilizing_active_months` des CareProfile
2. Die aktuelle Phase der Pflanze schaltet das Düngen nicht stumm (siehe „Ruhephasen")

<!-- Quelle: Issue #3446, Betreiberentscheidungen 2026-12-30 -->
**Ruhephasen — welche Phase welche Erinnerung stumm schaltet:**

| Phase | Erinnerungen |
|-------|--------------|
| `dry_storage`, `winter_hull_change` | nur Kontrolle: `pest_check` sowie die Winter-Typen nach REQ-047 (`winter_protection`, `spring_uncover`, `tuber_dig`, `storage_check`, `dormancy_health_check`, `quarter_climate_check`). Stumm: `watering`, `fertilizing`, `repotting`, `location_check`, `humidity_check`, `deadheading` |
| `dormancy` | wie oben, aber `watering` richtet sich nach der Winterpflege: Bei aktiver Winterpflege (`dormancy_care_mode`) schaltet `dormancy_watering = "none"` es stumm; `minimal`, `reduced` und `normal` lassen es im Intervall aus REQ-047 §3.5 laufen. Ohne aktive Winterpflege oder ohne Vorgabe bleibt es an |
| `winter_rest`, `rest_phase`, `summer_rest`, `cool_rest`, `rest_after_bloom`, `summer_dormancy`, `winter_dormancy` | `fertilizing` ist stumm; `watering` richtet sich wie in `dormancy` nach der Winterpflege: stumm nur bei aktiver Winterpflege mit `dormancy_watering = "none"` |
| `maintenance`, `repotting_recovery` (keine Ruhe) | Gießen bleibt, `fertilizing` ist stumm |
| `senescence`, `hardening_off`, `acclimatization` | nichts ist stumm |
| jede andere Phase | nichts ist stumm |

- **Eine Regel, alle Wege:** Pflege-Dashboard, erzeugte Aufgaben (tägliche Planung und Folgeaufgabe nach dem Gießen), Saisonwechsel, Gießvorschau im Kalender sowie Gießaufgaben und Gießtermine eines Runs (REQ-004 §4.7) lesen dieselbe Regel (`silenced_reminder_types` in der `CareReminderEngine`). Die Rolle aus REQ-003 §D8 entscheidet hier nicht: `dry_storage` und `winter_rest` haben dort dieselbe Rolle.
- **Herkunft der Phase:** Die Phase kommt aus dem Phasenablauf der Pflanze, ersatzweise aus den älteren Wachstumsphasen.
- **Vorrang:** In `dormancy` und den übrigen Ruhephasen entscheidet die Gießvorgabe `dormancy_watering` (REQ-047 §3.5) über die Gieß-Erinnerung (#3450). Ohne Vorgabe ändert sich nichts. In `dry_storage` und `winter_hull_change` bleibt sie stumm, gleich was die Vorgabe sagt.
- **Gießvorschau:** Bei aktiver Winterpflege rechnet sie mit dem Intervall der Gießvorgabe bis zum Ende der laufenden Phase; bei `none` zeigt sie bis dahin keinen Termin. Endet damit eine Ruhe, gilt die Vorgabe für spätere Ruhephasen der Vorschau nicht mehr: Eine Winterpflege von heute sagt nichts über die Sommerruhe.
- **Eintritt in die Phase:** Offene Aufgaben (`PENDING`) stumm geschalteter Typen, die die Pflege-Automatik erzeugt hat, schließt die nächste tägliche Planung als `SKIPPED`, ihre Benachrichtigung gilt als erledigt; bei einem Saisonwechsel, der die Gießvorgabe umschaltet, geschieht das für die Gießaufgabe sofort. Es entsteht keine Pflegebestätigung. Erkannt werden erzeugte Aufgaben an `source = "care_automation"` bei `origin = "user"`: Dieses Paar setzt nur der Server, über die API ist es nicht erreichbar. Andere Aufgaben bleiben offen, auch die vor Version 3.2 erzeugten. Ausnahme wie bisher (#1061): Gibt der Saisonwechsel `dormancy_watering = "none"` vor, wird die offene Gießaufgabe unabhängig von ihrer Herkunft geschlossen. Offen bleiben Aufgaben in Bearbeitung, wieder geöffnete Aufgaben und Aufgaben mit Wiederholungsregel (die Pflege-Automatik legt keine an; das Überspringen würde die Serie beenden). Erledigt oder startet jemand die Aufgabe im selben Moment, gilt dessen Änderung.
- **Verlassen der Phase:** Die geschlossene Aufgabe lebt nicht wieder auf. Die nächste tägliche Planung legt den nächsten fälligen Termin neu an, gerechnet ab der letzten echten Pflege.
- `repotting_recovery` steht nicht in der Entscheidung; hier gilt weiter die Regel „keine Düngung" dieses Abschnitts.
- **Nicht entschieden:** Die Startphase einer neuen Pflanze und Pflanzen, die schon in `dormancy` stehen, ändert diese Regel nicht. Sie werden ans Gießen erinnert und behalten die Kontrollen. `fertilizing`, `repotting`, `location_check`, `humidity_check` und `deadheading` bleiben stumm, bis die Pflanze die Phase wechselt. Das trifft auch eine neue mehrjährige Pflanze, deren Phasenablauf mit `dormancy` beginnt, gleich zu welcher Jahreszeit.

Biologische Begründung: Eine ruhende Knolle verbraucht kein Wasser und fault in nassem Substrat. Düngung während der Ruhe kann Salzstress verursachen, da die Pflanze keine aktive Nährstoffaufnahme betreibt: Überschüssige Ionen akkumulieren im Substrat und können osmotischen Stress auslösen. Bei `repotting_recovery` sind die Wurzeln noch nicht etabliert.

**Vorrang des Gießintervalls (#3465, Betreiberentscheidung 2026-12-30):**

Das Gießintervall kommt aus der ersten Quelle, die einen Wert hat:

| Rang | Quelle | Woher |
|------|--------|-------|
| 1 | vom Nutzer gesetzt | `watering_interval_days` mit `watering_interval_source = "user"` |
| 2 | gelernt | `watering_interval_learned`, solange `watering_interval_learned_base` das Intervall ist, das ohne Lernen gälte |
| 3 | Art oder Sorte | zuerst der Wert für die Phase: `Cultivar.phase_watering_overrides`, dann eine nur für diese Art angelegte Phase, dann die eigenen Wachstumsphasen der Art; danach der allgemeine Wert aus der Gießanleitung (`watering_guide`, `watering_interval_source = "species"`) |
| 4 | Phase | `watering_interval_days` der geteilten Phasendefinition |
| 5 | allgemeine Vorlage | Preset des Pflegestils (`watering_interval_source = "template"`) |

- **Davor stehen** unverändert die Regel „Ruhephasen“ (#3446) und der Gießplan-Guard (#3450). In einer Ruhephase gilt das Intervall der Ruhephase vor allen fünf Quellen, nur ein Wert der Sorte für genau diese Phase geht ihm vor. Saisonfaktor und Winterpflege wirken danach auf das Ergebnis.
- **Leitsatz:** Zu viel Wasser schadet mehr als zu wenig. Wo die Daten nichts entscheiden, gilt das längere Intervall.
- **Eigener Wert der Art oder geteilte Phase:** Eine Phase gehört der Art, wenn weder Definition noch Ablauf mitgeliefert sind (`is_system`) und der Ablauf die Art nennt (`species_key`). Wachstumsphasen am eigenen Lebenszyklus der Art gelten als Wert der Art, außer sie tragen noch den Standardwert, den jede Art ohne eigene Daten bekommt (Jungpflanze 2, vegetativ 3, Blüte 2, Spülen 1, Reife 2 Tage). Eine Tomate behält so die Werte ihrer Phase.
- **Andere Phasennamen:** Heißt die Phase im Ablauf anders als bei der Art (`active_growth` statt `vegetative`), zählen die Phasen der gleichen Grundart, fehlen auch sie, die vegetativen. Bei mehreren gilt das längste Intervall.
- **Sukkulenten und Kakteen** (`care_style` `succulent`, `cactus`; Betreiberentscheidung 2026-12-30): Hat die Art oder Sorte keinen eigenen Wert, gilt das längere aus Phase (Rang 4) und Vorlage (Rang 5). Dasselbe gilt für `custom`: Der Stil sagt nichts über die Pflanze, sie kann ein Kaktus sein. Für die übrigen Pflegestile bleibt die Reihenfolge. Als Vorlage zählt mindestens die des gewählten Stils, auch wenn noch der kürzere Wert der Familie gespeichert ist.
- **Die Gießanleitung wird beim Rechnen gelesen**, nicht nur beim Erzeugen des Profils. Eine später ergänzte Anleitung wirkt so auch auf bestehende Pflanzen.
- **Vom Nutzer gesetzt** ist das Intervall, wenn sich sein Wert in einer Bearbeitung ändert oder wenn `use_own_watering_interval = true` mitkommt, auch bei gleichem Wert. `false` gibt ein eigenes Intervall zurück und ist zusammen mit `watering_interval_days` ein 422. Fehlt das Feld, setzt ein unverändertes Intervall in einem ganzen Profil nichts.
- **Wechsel des Pflegestils:** Stammt das gespeicherte Intervall aus der Vorlage, gilt danach die Vorlage des neuen Stils (außer bei `custom`). Ein eigener Wert und der Wert der Art bleiben.
- **Anzeige:** Die Profil-Antwort nennt das geltende Intervall (`effective_watering_interval_days`), seine Quelle (`effective_watering_interval_source`: `rest`, `user`, `learned`, `species`, `phase`, `template`, `unknown`) und den Wert mit Saisonfaktor und Winterpflege (`watering_interval_days_now`, `null` = kein Termin aus dem Intervall: Winterpflege, stille Phase oder gießender Plan). `watered_by_nutrient_plan` sagt, dass heute ein Plan die Termine vorgibt. `next_watering_on` ist der Tag, an dem die Gieß-Erinnerung fällig ist: der ihrer offenen Aufgabe, sonst der aus Intervall oder Verschieben; `null`, wenn `watering_interval_days_now` `null` ist. Die Pflanzenseite zeigt ihn, sobald eine Gieß-Erinnerung einmal beantwortet wurde. Oberflächen zeigen diese Werte und rechnen nicht selbst. Der Dialog beginnt mit dem geltenden Intervall, in einer Ruhephase mit dem gespeicherten. Ein leeres oder unzulässiges Zahlenfeld verhindert das Speichern.
- **Winterfaktor aus der Gießanleitung:** Winterintervall geteilt durch Intervall, höchstens 5,0. Unter 1 (bei Lithops steht 1 Tag mit 0 ml für „nicht gießen“) gilt der Faktor des Pflegestils.
- **Fehlerhafte Daten einer Pflanze** verhindern nicht das Dashboard der anderen: Die Pflanze wird protokolliert und ausgelassen.
- **Zurücksetzen** macht das Intervall wieder zu einem erzeugten, die offenen Aufgaben folgen.
- **Bestand:** Die Herkunft älterer Profile leitet v0118 ab: gleich dem heute erzeugten Wert = erzeugt; abweichend auf einem bearbeiteten Profil = vom Nutzer, außer der Wert ist ein früherer Standardwert (7 Tage oder das Preset des Pflegestils), dann bleibt die Herkunft leer. Lässt sie sich nicht ableiten, bleibt das Feld leer, und es gilt das längere aus gespeichertem und erzeugtem Intervall. Ein gelerntes Intervall ohne vermerkte Basis kann aus zu frühen Erinnerungen stammen. Es gilt nur, wenn es das Intervall nicht verkürzt.
- **Eine Regel, alle Wege:** Dashboard, erzeugte Aufgaben samt Anleitungstext, Vorschau und Kalender fragen `watering_interval_resolver`.

**Adaptive Learning (Intervallanpassung):**
Das System lernt aus dem tatsächlichen Bestätigungsmuster des Nutzers:
- Wenn 3 aufeinanderfolgende Bestätigungen konsistent ≥1 Tag über dem Intervall liegen → Intervall um 1 Tag erhöhen
- Wenn 3 aufeinanderfolgende Bestätigungen konsistent ≥1 Tag unter dem Intervall liegen → Intervall um 1 Tag verringern
- Beim Gießen ist die Basis das Intervall, das ohne Lernen gilt (Abschnitt „Vorrang des Gießintervalls“). Es zählen nur Bestätigungen, die auf dieselbe Basis folgen (`interval_base_days`); wechselt die Basis mit der Phase, beginnt das Lernen neu. Ein vom Nutzer gesetztes Intervall und eine Ruhephase werden nicht angepasst (#3465). Ein zweites Gießen am selben Tag (UTC) beendet kein neues Intervall und lehrt nichts (F-8)
- Maximale Abweichung von der Basis: ±30% (Sicherheitsgrenze — verhindert, dass ein vergesslicher Nutzer das Gießintervall versehentlich auf 30 Tage "trainiert")
- Gelernt wird auf jedem Weg, auf dem eine Erinnerung bestätigt wird (§3 „Eine Antwort, ein Übergang“)
- Adaptive Learning ist pro Erinnerungstyp und pro Pflanze individuell

**Integration mit REQ-006 Task-System:**
Alle Erinnerungen werden als reguläre `Task`-Objekte gespeichert:
- `category: 'care_reminder'` (neue Task-Kategorie, ergänzt die bestehende Liste in REQ-006)
- `skill_level: 'beginner'`
- `stress_level: 'none'`
- `requires_photo: false`
- `requires_confirmation: false` (Ein-Tap genügt)
- Edge `has_task` verbindet Task mit PlantInstance (bestehende Edge-Collection aus REQ-006)

**Abgrenzung zu TaskTemplate:**
Care-Reminder-Tasks werden **direkt** vom `CareReminderEngine` erstellt — sie durchlaufen NICHT das `TaskTemplate`/`WorkflowTemplate`-System. Die `category: 'care_reminder'` existiert nur auf `:Task`-Ebene (freier `str` in REQ-006), nicht im `TaskTemplate.category`-Literal. Dies ist bewusste Vereinfachung: Pflegeerinnerungen brauchen keine Dependency-Chains, HST-Validation oder Workflow-Executions.

## 2. ArangoDB-Modellierung

### Nodes:

- **`:CareProfile`** — Pflegekonfiguration pro PlantInstance
  - Collection: `care_profiles`
  - Properties:
    - `care_style: Literal['tropical', 'succulent', 'orchid', 'calathea', 'herb_tropical', 'mediterranean', 'fern', 'cactus', 'bromeliad', 'outdoor_annual_veg', 'outdoor_annual_ornamental', 'outdoor_perennial', 'fruit_tree', 'berry_shrub', 'rose', 'frost_tender_tuber', 'frost_tender_container', 'winter_vegetable', 'spring_bulb', 'aquatic', 'custom']` <!-- Quelle: #1505 — die Liste führte nur die neun Zimmerpflanzen-Stile, während das Backend seit REQ-022 v2.5 §3.1 zehn Freiland-Stile vergibt -->
    - `watering_interval_days: int` (Default aus care_style-Preset, Sommer-Basiswert)
    - `winter_watering_multiplier: float` (Default aus care_style-Preset, z.B. 1.5 für tropical)
    - `fertilizing_interval_days: int`
    - `fertilizing_active_months: list[int]` (z.B. `[3, 4, 5, 6, 7, 8, 9, 10]` für Mär–Okt)
    - `repotting_interval_months: Optional[int]` (None = kein Umtopfen, z.B. bei annuellen Zierpflanzen)
    - `pest_check_interval_days: int`
    - `watering_method: Literal['soak', 'drench_and_drain', 'top_water', 'bottom_water']` (Default aus care_style-Preset)
    - `water_quality_hint: Optional[str]` (Default aus care_style-Preset, z.B. "Kalkarmes Wasser bevorzugt" für Orchideen)
    - `location_check_enabled: bool` (Default: `true`)
    - `location_check_months: Optional[dict]` (Konfigurierbare Monate für Standort-Checks, z.B. `{"winter_warning": 10, "spring_reminder": 3}`. Default: `null` = Oktober/März für NH, April/September für SH)
    - `humidity_check_enabled: bool` (Default aus care_style-Preset — `true` für `calathea`, `fern`, `tropical`; `false` für Rest)
    - `humidity_check_interval_days: int` (Default: 14 — nur relevant wenn `humidity_check_enabled`)
    - `adaptive_learning_enabled: bool` (Default: `true`)
    - `watering_interval_source: Optional[Literal['user', 'species', 'template']]` (Herkunft von `watering_interval_days`; `null` = nicht bekannt, #3465)
    - `watering_interval_learned: Optional[float]` (Gelerntes Intervall, `null` = noch nicht adaptiert)
    - `watering_interval_learned_base: Optional[int]` (Intervall, aus dem das gelernte entstand, #3465)
    - `fertilizing_interval_learned: Optional[float]`
    - `notes: Optional[str]` (Freitext-Notiz des Nutzers, z.B. "Mag kein Leitungswasser")
    - `dormancy_care_mode: bool` (Default `False`; aktiver Winterruhe-Pflegeplan — gesetzt/gelöscht durch SeasonState-Übergänge, REQ-047; nicht direkt nutzer-editierbar)
    - `dormancy_watering: Optional[Literal['none', 'minimal', 'reduced', 'normal']]` (Default `None`; Gießvorgabe während der Ruhe, materialisiert aus `OverwinteringProfile.winter_watering`; `None` ⇒ Rückfall auf `winter_watering_multiplier`; REQ-047)
    - `dormancy_check_interval_days: int` (Default `30`; Intervall der Winterquartier-/Ruhe-Kontrolle, Default aus `OverwinteringProfile.storage_check_interval_days`; REQ-047)
    - `created_at: datetime`
    - `updated_at: datetime`
    - `auto_generated: bool` (True wenn automatisch aus Species-Defaults erstellt)

- **`:CareConfirmation`** — Immutables Event-Log für Bestätigungen und Snoozes
  - Collection: `care_confirmations`
  - Properties:
    - `reminder_type: ReminderType` (kanonisches Literal, s. §3 — umfasst auch die saisonalen Winter-/Frühlings-Typen `winter_protection`/`spring_uncover`/`tuber_dig`/`storage_check`/`dormancy_health_check`/`quarter_climate_check`, damit auch Winter-Erinnerungen bestätigt/gesnoozed/übersprungen werden können)
    - `action: Literal['confirmed', 'snoozed', 'skipped']`
    - `confirmed_at: datetime`
    - `snooze_days: Optional[int]` (Default: 2, nur bei `action='snoozed'`)
    - `snooze_requested_days: Optional[int]` (die gewünschten Tage; `snooze_days` zählt ab der Bestätigung und ist größer, wenn die Erinnerung noch nicht fällig war)
    - `closes_deferred_task: bool` (Default: `false`; die beantwortete Gieß-Erinnerung war verschoben, REQ-037 §3.4)
    - `interval_base_days: Optional[int]` (Gießintervall ohne Lernen, das ab dieser Bestätigung gilt, #3465)
    - `task_key: Optional[str]` (Referenz auf den bestätigten Task, wenn vorhanden)
    - `notes: Optional[str]` (Optionale Notiz, z.B. "Blätter leicht welk")
    - `interval_at_time: int` (Gültiges Intervall zum Zeitpunkt der Bestätigung — für Adaptive Learning)

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
> **Auto-Materialisierung (REQ-047):** Das `OverwinteringProfile` wird **nicht mehr vom Nutzer angelegt**. Es wird beim Saison-Übergang eines Outdoor-Standorts nach `pre_winter` (SeasonState-Engine, REQ-047) **automatisch aus dem Species-Überwinterungs-Template** (`overwintering_profiles.yaml`, extrahiert aus Steckbrief §4.3) **und der Standort-Winterhärte-Ampel** (`evaluate_winter_hardiness`, REQ-039) materialisiert. Der Nutzer kann einzelne Werte optional übersteuern (setzt `user_overridden=True`); die Automatik überschreibt ein übersteuertes Profil nie. Für winterharte Arten (Ampel grün) wird gar kein Profil materialisiert (Winterschutz-Guard).

- **`:OverwinteringProfile`** — Überwinterungs-Konfiguration pro PlantInstance (auto-materialisiert, REQ-047)
  - Collection: `overwintering_profiles`
  - Properties:
    - `hardiness_zone_min: Optional[str]` (Mindest-Winterhärtezone der Pflanze, z.B. "7b")
    - `hardiness_rating: Literal['hardy', 'needs_protection', 'frost_free', 'dig_and_store']`
      (hardy = draußen ohne Schutz, needs_protection = Vlies/Mulch/Anhäufeln,
       frost_free = ins Winterquartier (5-12°C), dig_and_store = Knollen ausgraben + einlagern)
    - `winter_action: Literal['none', 'mulch', 'fleece', 'earth_up', 'move_indoors', 'dig_store', 'wrap']`
      (Konkrete Schutzmaßnahme)
    - `winter_action_month: int` (Monat der Winterschutz-Aktion, z.B. 10 für Oktober)
    - `spring_action: Optional[Literal['uncover', 'move_outdoors', 'replant', 'prune', 'harden_off']]`
      (Frühlings-Aktion: Abdeckung entfernen / rausstellen / neu pflanzen / schneiden / abhärten)
    - `spring_action_month: Optional[int]` (Monat der Frühlings-Aktion, z.B. 3 für März)
    - `winter_quarter_key: Optional[str]` (Referenz auf Location = Winterquartier)
    - `winter_quarter_temp_min: Optional[float]` (Mindesttemperatur Winterquartier in °C)
    - `winter_quarter_temp_max: Optional[float]` (Maximaltemperatur Winterquartier)
    - `winter_quarter_light: Optional[Literal['bright', 'semi_bright', 'dark']]`
    - `winter_watering: Optional[Literal['none', 'minimal', 'reduced', 'normal']]`
      (Gießverhalten im Winter: none = Knollen trocken lagern, minimal = alle 4-6 Wochen, etc.)
    - `storage_medium: Optional[str]` (Lagermedium für Knollen: "Sand", "Torf", "Zeitungspapier", "luftig aufgehängt")
    - `storage_check_interval_days: Optional[int]` (Kontrollintervall für eingelagerte Knollen, z.B. 30)
    - `tuber_status: Optional[Literal['planted', 'growing', 'dig_pending', 'drying', 'stored', 'pre_sprouting']]`
      (Aktueller Status im Knollen-/Zwiebel-Jahreszyklus — nur für `hardiness_rating == 'dig_and_store'`)
    - `notes: Optional[str]`
    - `auto_generated: bool` (True wenn automatisch aus Species-Defaults/Template erstellt — bei materialisierten Profilen immer True)
    - `user_overridden: bool` (Default `False`; True sobald der Nutzer einen Wert manuell gesetzt hat — die Auto-Materialisierung ergänzt dann nur additiv fehlende Felder, überschreibt nie; REQ-047)
    - `derived_path: Optional[Literal['A', 'B']]` (aus der Ampel abgeleiteter Winter-Pfad — A = in-situ/Dormanz, B = verlagert; Invariante D5; REQ-047)
    - `dormancy_care_active: bool` (Default `False`; True während der Pflanze im Dormancy-Care-Modus; gesetzt/gelöscht durch SeasonState-Übergänge, REQ-047)
    - `materialized_at: Optional[datetime]` (Zeitpunkt der Auto-Materialisierung aus dem Template; REQ-047)
    - `source_template_key: Optional[str]` (`_key` des verwendeten `overwintering_profiles`-Templates — Nachvollziehbarkeit; REQ-047)
    - `created_at: datetime`
    - `updated_at: datetime`

<!-- Spec-Audit 2026-07-02 D5 -->
#### Konsistenz-Invariante D5: Winter-Pfad (dormancy vs. OverwinteringProfile)

Die Überwinterung existiert im System in zwei Darstellungen, die konsistent gehalten werden
MÜSSEN: der `dormancy`-GrowthPhase aus der Phasensteuerung (REQ-003: `GrowthPhase name='dormancy'`
mit `is_recurring`, `LifecycleConfig.dormancy_required`, `seasonal_cycles.chill_hours_accumulated`)
und dem hier definierten `OverwinteringProfile`. Damit diese beiden Winter-Darstellungen nicht
divergieren, gilt die folgende Invariante:

**Es gibt genau zwei sich gegenseitig ausschließende Winter-Pfade pro PlantInstance/Run:**

1. **Pfad A — Winterhart, in-situ:** Die Pflanze verbleibt am Standort und betritt die
   `dormancy`-GrowthPhase (REQ-003) mit regulärer Kältestunden-Akkumulation
   (`chill_hours_accumulated`). Zulässig, wenn die Winterhärte der Art für die Standort-Klimazone
   ausreicht (Winterhärte-Ampel **grün** oder **gelb**, siehe §"Winterhärte-Ampel" bzw.
   `evaluate_winter_hardiness` in REQ-039). `OverwinteringProfile.winter_action` MUSS dann aus
   `{'none', 'mulch', 'fleece', 'earth_up', 'wrap'}` stammen (in-situ-Schutzmaßnahmen);
   `move_indoors` und `dig_store` sind auf Pfad A **unzulässig**.
2. **Pfad B — Frostempfindlich, verlagert:** `OverwinteringProfile.winter_action` steuert die
   Verlagerung bzw. Einlagerung (`move_indoors` ins Winterquartier oder `dig_store` für Knollen).
   Die Pflanze durchläuft **keine** reguläre Freiland-`dormancy`-Kältephase — es werden KEINE
   Freiland-Kältestunden (`chill_hours_accumulated`) erwartet oder akkumuliert. Stattdessen findet
   eine **geschützte Ruhe** im Winterquartier (bzw. im Knollenlager) statt, deren Bedingungen die
   `winter_quarter_*`-/`storage_*`-Felder beschreiben. Verlangt die Art laut
   `LifecycleConfig.dormancy_required` (REQ-003) eine Ruhephase, wird diese als geschützte Ruhe im
   Winterquartier abgebildet, nicht als Freiland-Dormanz.

**Ableitung des Pfads:** Der Winter-Pfad leitet sich deterministisch aus
`Species.frost_sensitivity` (REQ-001) und der Winterhärtezone des Standorts (REQ-039,
`evaluate_winter_hardiness`) ab:

| Ampel (REQ-039) | typ. `frost_sensitivity` | Winter-Pfad | zulässige `winter_action` | `dormancy`-Phase (REQ-003) |
|-----------------|--------------------------|-------------|---------------------------|----------------------------|
| grün | `hardy` | A (in-situ) | `none` | Freiland-Dormanz mit Kältestunden |
| gelb | `half_hardy` / Zonendifferenz ≤ 1 | A (in-situ + Schutz) | `mulch`, `fleece`, `earth_up`, `wrap` | Freiland-Dormanz mit Kältestunden |
| rot | `tender` / Zonendifferenz > 1 | B (verlagert) | `move_indoors`, `dig_store` | KEINE Freiland-Dormanz; geschützte Ruhe im Winterquartier/Lager |

**Widerspruchsverbot:** `dormancy`-Phase (REQ-003) und `OverwinteringProfile.winter_action` dürfen
sich NIE widersprechen. Insbesondere:

- Eine PlantInstance mit `winter_action IN ('move_indoors', 'dig_store')` darf NICHT gleichzeitig
  eine Freiland-`dormancy`-Kältephase (Kältestunden-Erwartung am Außenstandort) führen — z.B. darf
  ein frostempfindlicher Kübel-Kandidat (`frost_sensitivity='tender'`, "zieht nach drinnen") keine
  offene `chill_hours_accumulated`-Erwartung im Freien behalten.
- Umgekehrt darf eine Pflanze auf Pfad A (Ampel grün/gelb, Freiland-Dormanz) kein
  `winter_action IN ('move_indoors', 'dig_store')` tragen.
- Validierung: `PATCH`/`POST` auf das OverwinteringProfile sowie die automatische Profil-Generierung
  (`auto_generated=true`) MÜSSEN die Pfad-Zuordnung gegen die Ampel prüfen und bei Widerspruch mit
  HTTP 422 ablehnen (manuelle Overrides erfordern explizite Bestätigung und werden als bewusste
  Nutzerentscheidung protokolliert). Die `CareReminderEngine` generiert Winterschutz- bzw.
  Einräum-Erinnerungen ausschließlich passend zum abgeleiteten Pfad.

**Zuordnungs-Beispiele:**

- *Apfelbaum* (`hardy`, Zone passt) → Pfad A: bleibt draußen, `dormancy`-Phase mit
  Kältestunden-Akkumulation, `winter_action='none'`.
- *Feige* (Zone 8 nötig, Standort 7b, `half_hardy`) → Pfad A mit Schutz: Freiland-Dormanz,
  `winter_action='wrap'` oder `'fleece'`.
- *Dahlie* (`tender`, `hardiness_rating='dig_and_store'`) → Pfad B: `winter_action='dig_store'`,
  keine Freiland-Dormanz; Ruhe als Knollenlager (`tuber_status='stored'`, `winter_watering='none'`).
- *Zitrone im Kübel* (`tender`) → Pfad B: `winter_action='move_indoors'`, geschützte Ruhe im
  Winterquartier (5–12 °C), keine Freiland-Kältestunden.
<!-- /Spec-Audit 2026-07-02 D5 -->

### Edges:

```
has_care_profile:  planting_runs|plant_instances → care_profiles       (1:1, Dual-Support REQ-013 v2.0: Run primaer, standalone Plant als Fallback)
confirms_care:     care_confirmations → care_profiles                 (N:1, Bestaetigung gehoert zu Profil)
care_event_for:    care_confirmations → planting_runs|plant_instances  (N:1, Dual-Support: Bestaetigung bezieht sich auf Run oder standalone Plant)
```

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
```
has_overwintering_profile:  planting_runs|plant_instances → overwintering_profiles  (1:1, Dual-Support REQ-013 v2.0)
overwinters_at:             overwintering_profiles → locations         (N:1, Winterquartier)
```

### Indizes:

```
care_profiles:
  - PERSISTENT INDEX on [auto_generated]

care_confirmations:
  - PERSISTENT INDEX on [reminder_type, confirmed_at]
  - PERSISTENT INDEX on [action]

has_care_profile:
  - PERSISTENT INDEX on [_from] UNIQUE  (jeder Run/standalone Plant maximal ein CareProfile)
```

### AQL-Beispiellogik:

**Fällige Erinnerungen für alle Pflanzen (Dashboard-Query):**
```aql
LET today = DATE_ISO8601(DATE_NOW())
LET current_month = DATE_MONTH(DATE_NOW())

// Dual-Support (REQ-013 v2.0): Iteriert ueber aktive Runs + standalone Plants
FOR entity IN UNION_DISTINCT(
    (FOR r IN planting_runs FILTER r.status IN ['active', 'harvesting'] RETURN r),
    (FOR p IN plant_instances FILTER p.removed_on == null
        LET in_run = LENGTH(FOR run, e IN 1..1 INBOUND p run_contains FILTER e.detached_at == null RETURN 1)
        FILTER in_run == 0
        RETURN p)
)
  // Hole CareProfile
  LET profile = FIRST(
    FOR cp IN 1..1 OUTBOUND entity GRAPH 'kamerplanter_graph'
      OPTIONS { edgeCollections: ['has_care_profile'] }
      RETURN cp
  )
  FILTER profile != null

  // Hole aktuelle Phase (liegt auf dem Run oder standalone Plant)
  LET phase = FIRST(
    FOR p IN 1..1 OUTBOUND entity GRAPH 'kamerplanter_graph'
      OPTIONS { edgeCollections: ['current_phase'] }
      RETURN p
  )

  // Letzte Bestaetigungen pro Typ
  LET last_watering = FIRST(
    FOR cc IN care_confirmations
      FILTER cc.reminder_type == 'watering'
      FOR edge IN care_event_for
        FILTER edge._from == cc._id AND edge._to == entity._id
        FILTER cc.action == 'confirmed'
        SORT cc.confirmed_at DESC
        LIMIT 1
        RETURN cc
  )
  LET last_fertilizing = FIRST(
    FOR cc IN care_confirmations
      FILTER cc.reminder_type == 'fertilizing'
      FOR edge IN care_event_for
        FILTER edge._from == cc._id AND edge._to == entity._id
        FILTER cc.action == 'confirmed'
        SORT cc.confirmed_at DESC
        LIMIT 1
        RETURN cc
  )

  // Berechne Fälligkeit (mit saisonaler Anpassung, hemisphärenabhängig)
  LET site_hemisphere = FIRST(
    FOR s IN sites
      FOR loc IN locations FILTER loc._key == plant.location_key
        FILTER s._key == loc.site_key
        RETURN s.hemisphere
  ) ?? 'northern'
  LET winter_months = site_hemisphere == 'southern' ? [5, 6, 7, 8] : [11, 12, 1, 2]
  LET is_winter = current_month IN winter_months
  // Vereinfacht: Die Quelle des Intervalls bestimmt §3 „Vorrang des Gießintervalls“ (#3465)
  LET watering_base = profile.watering_interval_learned != null
    ? profile.watering_interval_learned
    : profile.watering_interval_days
  LET watering_interval_seasonal = is_winter
    ? ROUND(watering_base * profile.winter_watering_multiplier)
    : watering_base
  // Acclimatization-Phase: Gießintervall × 1.3 (Wurzeln noch nicht etabliert)
  LET is_acclimatization = phase != null AND phase.name == 'acclimatization'
  LET watering_interval = is_acclimatization
    ? ROUND(watering_interval_seasonal * 1.3)
    : watering_interval_seasonal
  LET days_since_watering = last_watering != null
    ? DATE_DIFF(last_watering.confirmed_at, DATE_NOW(), 'day')
    : 999
  LET watering_due = days_since_watering >= watering_interval

  LET fertilizing_interval = profile.fertilizing_interval_learned != null
    ? profile.fertilizing_interval_learned
    : profile.fertilizing_interval_days
  LET days_since_fertilizing = last_fertilizing != null
    ? DATE_DIFF(last_fertilizing.confirmed_at, DATE_NOW(), 'day')
    : 999
  LET fertilizing_in_season = current_month IN profile.fertilizing_active_months
  // Zuordnung: §"Ruhephasen"
  LET no_fertilizing_phases = ['dormancy', 'dry_storage', 'winter_rest', 'rest_phase', 'maintenance', 'repotting_recovery',
    'winter_hull_change', 'summer_rest', 'cool_rest', 'rest_after_bloom', 'summer_dormancy', 'winter_dormancy']
  LET phase_allows_fertilizing = phase == null OR phase.name NOT IN no_fertilizing_phases
  LET fertilizing_due = days_since_fertilizing >= fertilizing_interval
    AND fertilizing_in_season
    AND phase_allows_fertilizing

  // Humidity Check: Nur in Heizperiode und nur für feuchtigkeitsempfindliche Presets
  LET humidity_due = profile.humidity_check_enabled
    AND is_winter
    AND (
      LET last_humidity = FIRST(
        FOR cc IN care_confirmations
          FILTER cc.reminder_type == 'humidity_check'
          FOR edge IN care_event_for
            FILTER edge._from == cc._id AND edge._to == plant._id
            FILTER cc.action == 'confirmed'
            SORT cc.confirmed_at DESC
            LIMIT 1
            RETURN cc
      )
      LET days_since_humidity = last_humidity != null
        ? DATE_DIFF(last_humidity.confirmed_at, DATE_NOW(), 'day')
        : 999
      RETURN days_since_humidity >= profile.humidity_check_interval_days
    )

  // Dringlichkeit: Tage überfällig
  LET watering_urgency = days_since_watering - watering_interval
  LET fertilizing_urgency = days_since_fertilizing - fertilizing_interval

  FILTER watering_due OR fertilizing_due OR humidity_due

  LET species = FIRST(
    FOR s IN 1..1 INBOUND plant GRAPH 'kamerplanter_graph'
      OPTIONS { edgeCollections: ['has_instance'] }
      RETURN s
  )

  SORT MAX(watering_urgency, fertilizing_urgency) DESC

  RETURN {
    plant_key: plant._key,
    plant_name: plant.display_name,
    species_name: species.common_names[0],
    location: plant.location_name,
    reminders: APPEND(
      watering_due ? [{ type: 'watering', days_overdue: watering_urgency, watering_method: profile.watering_method, water_quality_hint: profile.water_quality_hint }] : [],
      fertilizing_due ? [{ type: 'fertilizing', days_overdue: fertilizing_urgency }] : [],
      humidity_due ? [{ type: 'humidity_check', days_overdue: 0 }] : []
    )
  }
```

<!-- Quelle: Outdoor-Garden-Planner Review G-002 -->
### Winterhärte-Ampel (Hardiness Traffic Light)

Das System berechnet pro PlantInstance eine Winterhärte-Ampel basierend auf:
1. `Species.frost_sensitivity` (REQ-001)
2. `Site.climate_zone` (REQ-002)
3. `OverwinteringProfile.hardiness_zone_min`

**Ampel-Logik:**
- **Winterhart (grün):** `frost_sensitivity == 'hardy'` UND `species.hardiness_zone_min < site.climate_zone` (Standortzone strikt wärmer; Gleichheit → gelb, s. REQ-039 §3) — Kein Handlungsbedarf. **Keine Winterschutz-Erinnerungen generieren.**
- **Schutz nötig (gelb):** `frost_sensitivity == 'half_hardy'` ODER Hardiness-Zone knapp (Differenz <= 1 Zone) — Mulch/Vlies/Anhäufeln empfohlen
- **Muss rein (rot):** `frost_sensitivity == 'tender'` ODER Hardiness-Zone deutlich zu niedrig (Differenz > 1) — Winterquartier oder Ausgraben

> **Maßgebliche Implementierung (REQ-039):** Die obige String-Vergleichs-Darstellung ist illustrativ. Die **verbindliche, zonen-numerische** Ampel-Berechnung ist `evaluate_winter_hardiness()` in REQ-039 §3 (vergleicht `zone_number(species_min_zone)` gegen `zone_number(site.hardiness_zone)`). `CareReminderEngine` und der `OverwinteringMaterializer` (REQ-047) rufen diese Funktion auf. Die **vertieften Winter-Pfad-Prozesse** — Winterquartier-Typen, Ein-/Ausräumen, Fäulniskontrolle, gestaffelte Abhärtung, Arten-Sonderfälle und Automatik-Robustheit — sind in **REQ-047 §§3.7–3.10** spezifiziert; die art-spezifischen Werte bleiben SSOT in den Steckbriefen §4.3.

<!-- Spec-Audit 2026-07-02 D5 -->
> **Pfad-Bindung (Invariante D5):** Das Ampel-Ergebnis bestimmt verbindlich den Winter-Pfad gemäß
> §"Konsistenz-Invariante D5": grün/gelb → Pfad A (in-situ, `dormancy`-Phase nach REQ-003 mit
> Kältestunden), rot → Pfad B (verlagert via `OverwinteringProfile.winter_action`, keine
> Freiland-Dormanz). Ampel, `winter_action` und `dormancy`-Phasenlogik dürfen einander nie
> widersprechen.
<!-- /Spec-Audit 2026-07-02 D5 -->

<!-- Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03 -->
**Winterschutz-Guard für frostharte Pflanzen:**
Die `CareReminderEngine` MUSS vor der Generierung von Winterschutz-Erinnerungen (`winter_protection`, `spring_uncover`, `tuber_dig`, `storage_check`) prüfen, ob `Species.frost_sensitivity == 'hardy'`. Ist dies der Fall, werden **keine** Winterschutz-Erinnerungen generiert. Dies verhindert irreführende Erinnerungen für frostharte Pflanzen wie Stiefmütterchen (Viola), Hornveilchen, Primeln oder Schneeglöckchen.

> **Maßgebliches Prädikat (Konsistenz mit REQ-047):** Der `frost_sensitivity == 'hardy'`-Kurzschluss ist eine grobe Abkürzung; **maßgeblich** ist das Ampel-Ergebnis (`evaluate_winter_hardiness`, REQ-039 §3). Der `OverwinteringMaterializer` (REQ-047 §3.4) materialisiert nur bei Ampel ≠ grün; die Erinnerungs-Unterdrückung folgt demselben Ampel-Ergebnis. So entsteht am Grenzfall (`hardy`, aber `delta == 0` → gelb) kein „verwaistes" Profil ohne zugehörige Erinnerung.

**FAMILY_CARE_MAP-Erweiterung für Zierpflanzen:**
Die Backend-Implementation (`care_reminder_engine.py`) MUSS um folgende Einträge erweitert werden:

| Familie | Care-Style | Begründung |
|---------|-----------|-----------|
| `Violaceae` | `outdoor_annual_ornamental` | Stiefmütterchen — frosthart, annuelle Balkonkultur. **Ausnahme:** *Viola cornuta* (Hornveilchen) ist eine winterharte Staude — für überwinterte Exemplare `mediterranean`-Preset verwenden (Rückschnitt nach Hauptblüte, Umtopfen alle 2–3 Jahre). |
| `Primulaceae` | `outdoor_annual_ornamental` | Primeln — frosthart, Frühblüher |
| `Geraniaceae` | `outdoor_annual_ornamental` | Geranien — frostempfindlich, annuelle Balkonkultur. **Hinweis Überwinterung (AB-003):** Werden *Pelargonium zonale* überwintert statt entsorgt, benötigen sie ein OverwinteringProfile (5–10°C, hell, reduziertes Gießen Nov–Feb, Rückschnitt im Frühjahr). Das `outdoor_annual_ornamental`-Preset gilt nur für den jährlichen Neukauf-Use-Case. |
| `Campanulaceae` | `outdoor_annual_ornamental` | Lobelien — annuelle Balkonkultur |
| `Balsaminaceae` | `outdoor_annual_ornamental` | Fleißiges Lieschen — Schattenbalkon |

<!-- Quelle: Agrarbiologie-Review AB-004, AB-016, 2026-03 -->
Hinweis: Die `auto_generate_profile()`-Methode nutzt `FAMILY_CARE_MAP` als Fallback. Für Outdoor-Zierpflanzen mit `traits=['ornamental']` (lowercase, konsistent mit Cultivar-Validator) UND `is_indoor == false` am Standort SOLL der `outdoor_annual_ornamental`-Preset bevorzugt werden, auch wenn die Familie nicht in der Map ist.

<!-- Quelle: Issue #1505, Messung 2026-09-18 -->
**FAMILY_CARE_MAP-Abdeckung aller geseedeten Familien (#1505):**

`FAMILY_CARE_MAP` war bis 2026-09-18 eine Zimmerpflanzen-Map: Sie kannte 14 der **63** botanischen Familien, die die Seeds anlegen. Tomate, Kohl und Rose fielen auf die dritte Stufe, das `tropical`-7-Tage-Zimmerpflanzen-Preset — sichtbar erst, seit #1489 der Engine tatsächlich den Familien-**Namen** übergibt.

> **Messabweichung zur Issue-Zahl:** Das Issue zählte 18 Familien aus `botanical_families.yaml`. Das ist nicht der Katalog: sieben weitere Seed-Dateien (`plant_info_*.yaml`, `adventskalender.yaml`) bringen eigene `new_families:`-Blöcke mit, und sechs Familien werden ausschließlich über das `family`-Feld einer Art benannt. Alle werden beim Start über `app/migrations/seeds/registry.py` angewandt. Ebenso: nicht 11, sondern **eine** Map-Zeile (`Campanulaceae`) benennt eine nicht geseedete Familie.

**Entscheidung (REQ-022):** Die Map deckt **jede geseedete Familie** ab. Das `tropical`-Preset bleibt die letzte Stufe für eine Familie, die kein Seed anlegt (selbst angelegte Art, Import) — es gibt **keinen** standortabhängigen Fallback.

**Ableitungsregel je Familie, in dieser Reihenfolge:**

1. Der `Pflege-Stil`-Wert, den die Steckbriefe der Familie in `spec/knowledge/plants/<art>.md` §4.1 (`care_profiles.care_style`) führen — 209 der 210 Dokumente haben einen —, als Mehrheit je Familie.
2. Fehlt diese Mehrheit, steht sie unentschieden, lautet sie `custom` oder ist sie gar kein `CareStyleType` (zwei Dokumente sagen `temperate`, das es im Enum nie gab): der Stil, dessen Preset zur dominanten Kulturform der Familie in den Seeds passt (`plant_category`, `growth_habit`, `frost_sensitivity`). Jede solche Abweichung ist unten benannt.
3. `CUSTOM` ist nie ein Familien-Default — als *Vorgabe* sind das die `tropical`-Zahlen unter einem Namen, der dem Nutzer nichts sagt.

Eine Familienzuordnung ist notwendigerweise grob (Rosaceae trägt Apfelbaum und Erdbeere). Sie ist die **dritte** Stufe: eine Art mit `WateringGuide` überschreibt die Gießfelder (#1481), und der Nutzer kann das Profil jederzeit ändern. Gesucht ist also, welches Preset für die Arten, die diese Familie tatsächlich seedet, am wenigsten falsch ist — nicht, welches für alle richtig ist.

Die **Zuordnung selbst** steht in `FAMILY_CARE_MAP` (`care_reminder_engine.py`) und wird von dort in die Doku-Faktentabelle `docs/_generated/family-care-map.<locale>.md` generiert (`scripts/docs/gen_fact_tables.py`) — diese Spec führt sie nicht ein drittes Mal, sondern nur die Begründung je Familie. Dass die Tabelle der Ableitungsregel folgt, prüft `src/backend/tests/unit/domain/engines/test_family_care_map_derivation.py`: Der Test zählt die `Pflege-Stil`-Zeilen der Steckbriefe je Familie aus und verlangt entweder die Mehrheit oder einen begründeten Eintrag in seiner Abweichungsliste (unbenutzte Einträge sind rot).

| Familie | Quelle / Begründung |
|---------|---------------------|
| `Acanthaceae` | Steckbriefe 2/2 `calathea` (aphelandra_squarrosa, fittonia_albivenis) — hohe Luftfeuchte, weiches Wasser. |
| `Aizoaceae` | lithops_spp.md `cactus` — extrem trockene Führung mit Ruhephase. |
| `Apocynaceae` | Steckbriefe 2/3 `tropical` (hoya, stephanotis); Ceropegia weicht als Sukkulente ab. |
| `Araliaceae` | Steckbriefe 2/3 `mediterranean` (fatsia, hedera) — kühltolerant, zwischen den Gaben abtrocknen. |
| `Arecaceae` | Zimmerpalmen 4/4 `tropical`. |
| `Asparagaceae` | Regel 2, vollständige Auszählung: succulent 4 (aspidistra, d. angolensis, d. trifasciata, yucca), tropical 3 (chlorophytum, d. marginata 2x), custom 1 (asparagus_officinalis), fern 1 (asparagus_setaceus), cactus 1 (beaucarnea), temperate 1 (hosta — ebenfalls kein `CareStyleType`). 4 von 11 ist eine Pluralität, keine Mehrheit. **Preis, benannt:** Hosta und Asparagus officinalis sind Freilandstauden und tragen (gemessen) keinen `WateringGuide`, bekommen also 14 Tage, drench-and-drain und Winterfaktor 3.0. Trotzdem der geringere Schaden: 9 der 11 geseedeten Arten sind Zimmerpflanzen, 4 davon speichern Wasser im Blatt, und Wurzelfäule tötet, wo zwei trockene Wochen eine Hosta welken lassen. Ein art-spezifischer Care-Style-Override ist der eigentliche Fix (Folge-Issue). |
| `Aspleniaceae` | asplenium_nidus.md `fern`. |
| `Asteraceae` | Regel 2: 3x `mediterranean` / 3x `outdoor_annual_veg` / 2x `custom` (lactuca, dahlia); mit den beiden Gemüse-`custom`-Einträgen ergibt sich 5 von 10 für die Küchengarten-Lesart. **Preis:** Tagetes und Dahlie verlieren die Deadheading-Erinnerung. |
| `Begoniaceae` | Regel 2: `calathea`/`tropical`-Gleichstand, der generische Stil gewinnt. |
| `Bromeliaceae` | **Abweichung** von einer echten Regel-1-Mehrheit (`tropical` 3/5: vriesea, neoregelia, aechmea; guzmania und tillandsia sagen `orchid`). Keiner der beiden Stile passt: gegossen wird der Blatttrichter, nicht das Substrat, und der Familiensatz nennt die Familie einen extremen Schwachzehrer, dem die 14-Tage-Düngung von `orchid` widerspricht. Daher das neue `bromeliad`-Preset aus den fünf Steckbriefen. |
| `Commelinaceae` | tradescantia_zebrina.md `tropical`. |
| `Euphorbiaceae` | croton, poinsettia 2/2 `tropical`. |
| `Gesneriaceae` | Steckbriefe 2/3 `calathea` (Streptocarpus) — von unten gießen, weiches Wasser. |
| `Malvaceae` | hibiscus, pachira 2/2 `tropical`. |
| `Nephrolepidaceae` | nephrolepis_exaltata.md `fern`. |
| `Oxalidaceae` | oxalis_triangularis.md `tropical`. |
| `Piperaceae` | peperomia_obtusifolia.md `succulent` — fleischige Blätter, staunässeempfindlich. |
| `Pteridaceae` | adiantum_raddianum.md `fern`. |
| `Rubiaceae` | Regel 2: coffea/gardenia-Gleichstand, beide warm-innen. |
| `Strelitziaceae` | **Abweichung** von strelitzia_reginae.md (`mediterranean`): die Seeds sagen tropical_foliage, indoor, frostempfindlich. |
| `Urticaceae` | Regel 2: pilea/soleirolia-Gleichstand, beide warm-innen. |
| `Amaranthaceae` | Rote Bete, Spinat — Freilandgemüse. |
| `Amaryllidaceae` | Regel 2: 4 der 6 Arten sind Küchen-Allium (Zwiebel, Lauch, Knoblauch, Schnittlauch); Clivia und Hippeastrum weichen als Zimmerzwiebeln ab. |
| `Apiaceae` | Steckbriefe 5/9 — Karotte, Sellerie, Pastinake. |
| `Boraginaceae` | phacelia_tanacetifolia.md — Gründüngung. |
| `Brassicaceae` | Steckbriefe 8/9. |
| `Cannabaceae` | **Abweichung** von humulus_lupulus.md (`mediterranean`): der Familiensatz sagt `typical_nutrient_demand: heavy`, und die zweite Art ist Cannabis sativa (indoor, Starkzehrer). Eine 30-Tage-Düngung widerspricht beidem. |
| `Cucurbitaceae` | Regel 2: 3/3-Gleichstand, alle sechs Arten sind frostempfindliches Freilandgemüse. |
| `Fabaceae` | Steckbriefe 6/8. |
| `Poaceae` | Getreide 6/6. |
| `Solanaceae` | Steckbriefe 5/6 — Tomate, Paprika, Kartoffel. Der Kernfall des Issues. |
| `Tropaeolaceae` | tropaeolum_majus.md. |
| `Adoxaceae` | sambucus, viburnum 2/2. |
| `Buxaceae` | buxus_sempervirens.md. |
| `Caprifoliaceae` | weigela_florida.md. |
| `Cornaceae` | cornus_mas.md. |
| `Ericaceae` | Regel 2/3: alle drei Steckbriefe sagen `custom`. Vaccinium *ist* ein Beerenstrauch, und die Werte passen zum sauren, schwach gedüngten Ericaceen-Regime. Der Kalkfrei-Hinweis fehlt dem geteilten Preset noch. |
| `Grossulariaceae` | Regel 2/3: beide Steckbriefe `custom`; Johannis- und Stachelbeere sind namentlich die Pflanzen, für die `berry_shrub` geschrieben wurde. |
| `Hydrangeaceae` | **Regel 2:** hydrangea_macrophylla.md sagt `temperate` — kein `CareStyleType` (das zweite solche Dokument ist hosta_spp.md, siehe Asparagaceae). Winterharter Strauch mit hohem Wasserbedarf. |
| `Iridaceae` | **Abweichung** von tigridia_pavonia.md (`mediterranean`): die Seeds sagen `bulb_tuber`, frostempfindlicher Geophyt — genau die Definition von `frost_tender_tuber`. |
| `Nymphaeaceae` | Regel 2: nymphaea_alba.md benennt das fehlende Preset selbst (kein Standard-Preset passe für aquatische Pflanzen). Neues Preset, Werte aus derselben Tabelle. |
| `Paeoniaceae` | paeonia_lactiflora.md. |
| `Polemoniaceae` | phlox_paniculata.md. |
| `Polygonaceae` | Regel 3: rheum_rhabarbarum.md sagt `custom`; Rhabarber ist eine winterharte Gemüsestaude. |
| `Ranunculaceae` | **Abweichung** von 2x `mediterranean` (clematis, helleborus): alle vier Arten sind winterharte Freilandstauden, Clematis und Rittersporn sind ausgesprochen durstig. |
| `Rosaceae` | Regel 2/3: 6 von 8 Steckbriefen sagen `custom`; 4 der 8 Arten sind die Obstbäume, die `fruit_tree` benennt. Rose und Rubus verdienen eigene Stile — eine Familienzuordnung kann sie ihnen nicht geben. |
| `Saxifragaceae` | astilbe_chinensis.md. |
| `Verbenaceae` | **Abweichung** von verbena (`mediterranean`): eine frostempfindliche Balkonbeetpflanze — der Anwendungsfall von `outdoor_annual_ornamental`. |
| `Vitaceae` | **Abweichung** von vitis (`mediterranean`): dessen 36-Monats-Umtopfintervall erzeugte eine Umtopf-Erinnerung für eine ausgepflanzte Rebe; `fruit_tree` deckelt bei 60 und düngt einmal im Frühjahr. |

**Zwei neue Presets (Werte je Feld aus den Steckbriefen der geseedeten Arten):**

| care_style | Gießen (Sommer) | Winter-Mult. | Düngen | Umtopfen | Schädlingsk. | Typische Pflanzen |
|-----------|----------------|--------------|--------|----------|--------------|-------------------|
| `bromeliad` | 7 Tage (in den Trichter, kalkfrei) | 1.5 | 28 Tage, Apr–Sep | 24 Monate | 21 Tage | Guzmania, Vriesea, Aechmea, Tillandsia |
| `aquatic` | 7 Tage (Teichstand nachfüllen, 2–5 cm/Woche) | 4.0 | 30 Tage, Apr–Aug (Depot-Tabletten) | 48 Monate | 14 Tage | Seerose (Nymphaea) |

**Entscheidung `aquatic` + Gieß-Task (Review SCR-010):** Die Gießerinnerung bleibt — ein Teich muss im Sommer wöchentlich nachgefüllt werden —, aber `auto_create_watering_task` steht als einziges Preset auf `false`. Grund: Das Abschließen einer Gieß-**Aufgabe** schreibt einen Gießprotokoll-Eintrag (`CareReminderService.record_care_task_completion`), und „2 Liter an der Seerose gegossen" ist ein Protokoll über eine Pflanze, die im Teich steht. Der Hinweistext im `water_quality_hint` sagt, worum es stattdessen geht (Pegelkontrolle). Nutzer können den Task pro Profil wieder einschalten.

`bromeliad` entsteht als Median der fünf Bromelien-Steckbriefe; `orchid` schied aus, weil es doppelt so oft düngt, wie ein extremer Schwachzehrer (so der Familiensatz) verträgt. `aquatic` übernimmt die Tabelle aus `nymphaea_alba.md` §4.1, die das fehlende Preset ausdrücklich benennt; die Gießerinnerung ist dort die wöchentliche Pegelkontrolle, keine Wassergabe.

**Bestandsdaten:** Ein Pflegeprofil wird einmal geschrieben und danach nur noch gelesen, also trägt jede vorhandene Pflanze dieser Familien weiterhin das `tropical`-Preset. Migration `v0053` rechnet sie neu — mit der Maschinerie von v0050, aber einem anderen Kriterium, weil v0050 auf einer bereits gelaufenen Installation genau diese Zeilen als `already_correct` stehen ließ.

**Nicht Teil dieser Änderung** (bewusst, weil es Bestandsprofile umschreiben würde, ohne dass das Issue es entscheidet): `Lamiaceae` → `herb_tropical` steht gegen 8 von 10 Steckbriefe, die `mediterranean` sagen; `Primulaceae` → `outdoor_annual_ornamental` steht gegen zwei reine Zimmertopfpflanzen (Ardisia, Cyclamen persicum).

<!-- /Quelle: Issue #1505 -->

**Deadheading-Guard für Self-Cleaning-Sorten (AB-016):**
Cultivare mit `traits: ['self_cleaning']` (z.B. Surfinia-Petunien, Calibrachoa 'Million Bells') sollen KEINE Deadheading-Erinnerungen erhalten, auch wenn der Preset `deadheading_enabled: True` setzt. Die `CareReminderEngine` prüft vor der Deadheading-Generierung: `if 'self_cleaning' in cultivar.traits: skip deadheading`.
<!-- /Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03 -->

**Dashboard-Widget "Winterschutz-Übersicht":**
Ab September zeigt das Dashboard ein Widget mit:
- Anzahl Pflanzen pro Ampelfarbe (z.B. "42 grün / 18 gelb / 7 rot")
- Liste der rot-Pflanzen mit konkreter Handlungsanweisung
- Countdown "Tage bis erster Frost" (basierend auf historischem Durchschnitt der Klimazone oder Wetter-API wenn verfügbar, REQ-005)
- Checkliste der erledigten/offenen Winterschutz-Maßnahmen

**Knollen-/Zwiebel-Zyklus:**
Für `hardiness_rating == 'dig_and_store'` (Dahlien, Gladiolen, Canna) bildet das System den kompletten Jahreszyklus ab:

| Monat (NH) | Status | Aktion | Erinnerung |
|-----------|--------|--------|------------|
| Mai | `planted` | Auspflanzen nach Eisheiligen | "Dahlienknollen einpflanzen" |
| Jun–Sep | `growing` | Normale Pflege | Standard Care-Reminders |
| Okt | `dig_pending` | Vor erstem Frost ausgraben | "3 Dahlien ausgraben! Frost in 5 Tagen" |
| Okt | `drying` | 1-2 Wochen kopfüber trocknen | "Dahlien sind trocken — einlagern" |
| Nov | `stored` | Frostfrei einlagern (5-10°C, Sand/Torf) | — |
| Nov–Mär | `stored` | Regelmäßig kontrollieren | "Knollen kontrollieren (Fäulnis, Austrocknung)" |
| Apr | `pre_sprouting` | Optional: Vorziehen bei 15-18°C | "Dahlienknollen vorziehen" |
| Mai | `planted` (Zyklus wiederholt) | Zyklus wiederholt sich | — |

Status-Feld auf OverwinteringProfile:
- `tuber_status: Optional[Literal['planted', 'growing', 'dig_pending', 'drying', 'stored', 'pre_sprouting']]`

## 3. Technische Umsetzung (Python)

### Pydantic-Modelle:

```python
from datetime import datetime, date
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

# --- Care Style Presets ---
# Alle Presets definieren Monate für die Nordhalbkugel.
# Bei Site.hemisphere == 'southern' verschiebt CareReminderEngine._adjust_months_for_hemisphere()
# alle fertilizing_active_months um +6 Monate (z.B. Mär(3)→Sep(9), Mai(5)→Nov(11)).

CARE_STYLE_PRESETS: dict[str, dict] = {
    'tropical': {
        'watering_interval_days': 7,
        'winter_watering_multiplier': 1.5,
        'watering_method': 'top_water',
        'water_quality_hint': None,
        'fertilizing_interval_days': 14,
        'fertilizing_active_months': [3, 4, 5, 6, 7, 8, 9, 10],
        'repotting_interval_months': 18,
        'pest_check_interval_days': 14,
        'humidity_check_enabled': True,
        'humidity_check_interval_days': 14,
    },
    'succulent': {
        'watering_interval_days': 14,
        'winter_watering_multiplier': 2.5,
        'watering_method': 'drench_and_drain',
        'water_quality_hint': None,
        'fertilizing_interval_days': 30,
        'fertilizing_active_months': [4, 5, 6, 7, 8, 9],
        'repotting_interval_months': 24,
        'pest_check_interval_days': 21,
        'humidity_check_enabled': False,
        'humidity_check_interval_days': 14,
    },
    'orchid': {
        'watering_interval_days': 7,
        'winter_watering_multiplier': 1.5,
        'watering_method': 'soak',
        'water_quality_hint': 'pages.care.waterQuality.orchid',  # i18n-Key
        'fertilizing_interval_days': 14,
        'fertilizing_active_months': [3, 4, 5, 6, 7, 8, 9, 10],
        'repotting_interval_months': 24,
        'pest_check_interval_days': 14,
        'humidity_check_enabled': True,
        'humidity_check_interval_days': 14,
    },
    'calathea': {
        'watering_interval_days': 5,
        'winter_watering_multiplier': 1.3,
        'watering_method': 'top_water',
        'water_quality_hint': 'pages.care.waterQuality.calathea',  # i18n-Key
        'fertilizing_interval_days': 14,
        'fertilizing_active_months': [3, 4, 5, 6, 7, 8, 9],
        'repotting_interval_months': 18,  # Calathea/Maranten sind langsam wachsend und wurzelstörungsempfindlich
        'pest_check_interval_days': 7,
        'humidity_check_enabled': True,
        'humidity_check_interval_days': 7,  # Calatheen: höchste Empfindlichkeit gegen trockene Luft
    },
    'herb_tropical': {
        'watering_interval_days': 3,
        'winter_watering_multiplier': 1.5,
        'watering_method': 'top_water',
        'water_quality_hint': None,
        'fertilizing_interval_days': 21,
        'fertilizing_active_months': [3, 4, 5, 6, 7, 8, 9, 10],
        'repotting_interval_months': 12,
        'pest_check_interval_days': 14,
        'humidity_check_enabled': False,
        'humidity_check_interval_days': 14,
    },
    'mediterranean': {
        'watering_interval_days': 10,
        'winter_watering_multiplier': 2.0,
        'watering_method': 'drench_and_drain',
        'water_quality_hint': None,
        'fertilizing_interval_days': 30,
        'fertilizing_active_months': [4, 5, 6, 7, 8, 9],
        'repotting_interval_months': 24,
        'pest_check_interval_days': 21,
        'humidity_check_enabled': False,
        'humidity_check_interval_days': 14,
    },
    'fern': {
        'watering_interval_days': 4,
        'winter_watering_multiplier': 1.3,
        'watering_method': 'top_water',
        'water_quality_hint': 'pages.care.waterQuality.fern',  # i18n-Key
        'fertilizing_interval_days': 21,
        'fertilizing_active_months': [3, 4, 5, 6, 7, 8, 9, 10],
        'repotting_interval_months': 12,
        'pest_check_interval_days': 14,
        'humidity_check_enabled': True,
        'humidity_check_interval_days': 7,  # Farne: hoher Luftfeuchtebedarf
    },
    'cactus': {
        'watering_interval_days': 21,
        'winter_watering_multiplier': 3.0,
        'watering_method': 'drench_and_drain',
        'water_quality_hint': None,
        'fertilizing_interval_days': 30,
        'fertilizing_active_months': [5, 6, 7, 8],
        'repotting_interval_months': 36,
        'pest_check_interval_days': 30,
        'humidity_check_enabled': False,
        'humidity_check_interval_days': 14,
    },
    # Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03
    # Quelle: Agrarbiologie-Review AB-005, AB-014, AB-017, 2026-03
    'outdoor_annual_ornamental': {
        'watering_interval_days': 2,       # Balkonkästen trocknen schnell aus (Sommer, Jun–Aug)
        'winter_watering_multiplier': 1.5,  # Frühjahr/Herbst: alle 3 Tage (niedrigere Temperaturen)
        'watering_method': 'top_water',
        'water_quality_hint': None,         # Leitungswasser OK für Stiefmütterchen, Petunien etc.
        'fertilizing_interval_days': 14,    # Alle 2 Wochen Flüssigdünger
        'fertilizing_active_months': [3, 4, 5, 6, 7, 8, 9],  # März–September (AB-017: inkl. März für Voranzucht-Sämlinge)
        'repotting_interval_months': None,  # Kein Umtopfen (annuelle Kultur) — AB-005: None statt 0
        'pest_check_interval_days': 14,     # Blattläuse, Weiße Fliege, Grauschimmel
        'humidity_check_enabled': False,    # Outdoor — Luftfeuchtigkeit irrelevant
        'humidity_check_interval_days': 14,
        'deadheading_enabled': True,        # Verblühtes entfernen verlängert Blütezeit
        'deadheading_interval_days': 5,     # Alle 5 Tage kontrollieren (AB-016: Cultivar.self_cleaning überschreibt)
        'deadheading_active_phases': ['flowering'],  # Nur während der Blüte
    },
}

CareStyleType = Literal['tropical', 'succulent', 'orchid', 'calathea', 'herb_tropical', 'mediterranean', 'fern', 'cactus', 'outdoor_annual_ornamental', 'custom']
ReminderType = Literal[
    'watering', 'fertilizing', 'repotting', 'pest_check',
    'location_check', 'humidity_check', 'deadheading',
    # Saisonale Winter-/Frühlings-Typen — SeasonState-getriggert (REQ-047)
    'winter_protection', 'spring_uncover', 'tuber_dig', 'storage_check',
    'dormancy_health_check', 'quarter_climate_check',
]
ConfirmAction = Literal['confirmed', 'snoozed', 'skipped']

# --- Phases that silence reminders: §"Ruhephasen", silenced_reminder_types(phase_name, profile) ---


WateringMethod = Literal['soak', 'drench_and_drain', 'top_water', 'bottom_water']


class CareProfile(BaseModel):
    """Pflegekonfiguration für eine einzelne PlantInstance."""

    care_style: CareStyleType
    watering_interval_days: int = Field(ge=1, le=90)
    winter_watering_multiplier: float = Field(
        ge=1.0, le=5.0, default=1.5,
        description="Multiplikator für Gießintervall in Wintermonaten (Nov–Feb NH / Mai–Aug SH — wird aus Site.hemisphere abgeleitet)"
    )
    watering_method: WateringMethod = Field(
        default='top_water',
        description="Gießmethode (aus care_style-Preset). Wird in der ReminderCard als Anleitungstext angezeigt."
    )
    water_quality_hint: Optional[str] = Field(
        None,
        description="i18n-Key für Wasserqualitäts-Hinweis (z.B. kalkarm für Calathea). None = Leitungswasser OK."
    )
    fertilizing_interval_days: int = Field(ge=7, le=90)
    fertilizing_active_months: list[int] = Field(
        min_length=1, max_length=12,
        description="Monate (1–12) in denen gedüngt werden soll"
    )
    repotting_interval_months: Optional[int] = Field(None, ge=6, le=60)  # AB-005: None = kein Umtopfen (annuelle Kultur)
    pest_check_interval_days: int = Field(ge=3, le=90)
    location_check_enabled: bool = True
    location_check_months: Optional[dict] = Field(
        None,
        description="Konfigurierbare Monate für Standort-Checks. Format: {'winter_warning': 10, 'spring_reminder': 3}. "
                    "None = Default (Okt/Mär für NH, Apr/Sep für SH)."
    )
    humidity_check_enabled: bool = Field(
        default=False,
        description="Luftfeuchte-Erinnerungen (Default aus care_style-Preset — true für calathea, fern, tropical)"
    )
    humidity_check_interval_days: int = Field(
        default=14, ge=3, le=90,
        description="Intervall für Luftfeuchte-Checks (nur aktiv in Heizperiode Okt–Mär NH / Apr–Sep SH)"
    )
    # Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03
    deadheading_enabled: bool = Field(
        default=False,
        description="Verblühtes-Entfernen-Erinnerungen (Default aus care_style-Preset — true für outdoor_annual_ornamental). "
                    "Nur aktiv wenn Species.traits 'ornamental' enthält UND aktuelle Phase 'flowering' ist."
    )
    deadheading_interval_days: int = Field(
        default=5, ge=2, le=30,
        description="Intervall für Deadheading-Checks in Tagen. Standard 5 Tage für Stiefmütterchen/Petunien."
    )
    deadheading_active_phases: list[str] = Field(
        default=['flowering'],
        description="Phasen in denen Deadheading-Erinnerungen generiert werden."
    )
    # /Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03
    adaptive_learning_enabled: bool = True
    watering_interval_learned: Optional[float] = Field(
        None, ge=1.0, le=90.0,
        description="Adaptiv gelerntes Gießintervall (None = noch nicht adaptiert)"
    )
    fertilizing_interval_learned: Optional[float] = Field(
        None, ge=7.0, le=90.0,
    )
    notes: Optional[str] = Field(None, max_length=500)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    auto_generated: bool = False

    @field_validator('fertilizing_active_months')
    @classmethod
    def validate_months(cls, v: list[int]) -> list[int]:
        if not all(1 <= m <= 12 for m in v):
            raise ValueError("Alle Monate müssen zwischen 1 und 12 liegen")
        return sorted(set(v))

    @classmethod
    def from_care_style(cls, care_style: CareStyleType) -> 'CareProfile':
        """Erstellt CareProfile aus einem Preset."""
        if care_style == 'custom':
            # Custom startet mit tropical-Defaults
            preset = CARE_STYLE_PRESETS['tropical'].copy()
        else:
            preset = CARE_STYLE_PRESETS[care_style].copy()
        return cls(care_style=care_style, auto_generated=True, **preset)


class CareProfileUpdate(BaseModel):
    """Partielle Aktualisierung des CareProfile."""
    care_style: Optional[CareStyleType] = None
    watering_interval_days: Optional[int] = Field(None, ge=1, le=90)
    winter_watering_multiplier: Optional[float] = Field(None, ge=1.0, le=5.0)
    watering_method: Optional[WateringMethod] = None
    water_quality_hint: Optional[str] = None
    fertilizing_interval_days: Optional[int] = Field(None, ge=7, le=90)
    fertilizing_active_months: Optional[list[int]] = None
    repotting_interval_months: Optional[int] = Field(None, ge=6, le=60)
    pest_check_interval_days: Optional[int] = Field(None, ge=3, le=90)
    location_check_enabled: Optional[bool] = None
    location_check_months: Optional[dict] = None
    humidity_check_enabled: Optional[bool] = None
    humidity_check_interval_days: Optional[int] = Field(None, ge=3, le=90)
    adaptive_learning_enabled: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=500)


class CareConfirmation(BaseModel):
    """Immutables Event: Nutzer hat eine Pflegeaktion bestätigt/verschoben."""

    reminder_type: ReminderType
    action: ConfirmAction
    confirmed_at: datetime = Field(default_factory=datetime.utcnow)
    snooze_days: Optional[int] = Field(None, ge=1, le=7)
    task_key: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=500)
    interval_at_time: int = Field(
        ge=1,
        description="Gültiges Intervall zum Zeitpunkt der Bestätigung (für Adaptive Learning)"
    )

    @field_validator('snooze_days')
    @classmethod
    def validate_snooze(cls, v: Optional[int], info) -> Optional[int]:
        if info.data.get('action') == 'snoozed' and v is None:
            return 2  # Default Snooze: 2 Tage
        return v


class CareDashboardEntry(BaseModel):
    """Ein Eintrag im Pflege-Dashboard (fällige Erinnerung)."""

    plant_key: str
    plant_name: str
    species_name: Optional[str] = None
    location_name: Optional[str] = None
    care_style: CareStyleType
    reminder_type: ReminderType
    days_overdue: int = Field(
        description="Tage über dem Intervall. 0 = heute fällig, >0 = überfällig, <0 = noch nicht fällig"
    )
    urgency: Literal['overdue', 'due_today', 'upcoming']
    interval_days: int
    last_confirmed_at: Optional[datetime] = None
    instruction_i18n_key: str = Field(
        description="i18n-Schlüssel für die natürlichsprachliche Anweisung"
    )
    watering_method: Optional[WateringMethod] = Field(
        None,
        description="Gießmethode — nur bei reminder_type == 'watering' befüllt"
    )
    water_quality_hint: Optional[str] = Field(
        None,
        description="i18n-Key für Wasserqualitäts-Hinweis — nur bei 'watering' und wenn relevant"
    )
    repotting_hint_i18n_key: Optional[str] = Field(
        None,
        description="i18n-Key für Symptom-Check-Hinweis — nur bei 'repotting'"
    )


class CareConfirmRequest(BaseModel):
    """Request für Ein-Tap-Bestätigung."""
    reminder_type: ReminderType
    notes: Optional[str] = Field(None, max_length=500)


class CareSnoozeRequest(BaseModel):
    """Request für Snooze (Verschiebung)."""
    reminder_type: ReminderType
    snooze_days: int = Field(default=2, ge=1, le=7)
```

### Logik-Anforderungen:

**0. Zuständigkeitsgrenzen (ADR-008, Accepted 2026-10-15 — REQ-053 E-02):**

Pflegeerinnerungen behalten ihre Fachlichkeit, aber keine eigene Terminmechanik und keinen eigenen Propagationsweg (`spec/decisions/ADR-008-task-care-notification-consolidation.md`):

| Grenze | Was REQ-022 besitzt | Was REQ-022 **nicht** besitzt |
|--------|---------------------|-------------------------------|
| 1 — eine Recurrence-Engine | — | Den nächsten Termin. Die `CareReminderEngine` drückt ihr Intervall als iCal-`RRULE` aus (`FREQ=DAILY;INTERVAL=6`) und lässt ihn von der `RecurrenceEngine` fortschreiben; ein eigenes `timedelta(days=interval)` im Service ist ein Defekt. Nach dem Verschieben treten die verschobenen Tage an die Stelle des Intervalls. Gezählt wird ab dem Tag der Antwort (fällig Montag, erledigt Mittwoch, alle 6 Tage: nächster Termin Dienstag). Der Hook `recurrence-boundary` im Pflicht-Job lehnt eine eigene Rechnung ab (F-7). |
| 2 — fachliche Intervall-Bestimmung | Die **Intervall-Autorität**: Gießintervall nach Saison, Phase, Substrat und adaptivem Lernen (`is_reminder_due`, `ADAPTIVE_*`), Dünge-Saisonalität, Dormancy-Care-Modus, Winterhärte-Ampel. Die Care-Engine sagt „alle 6 Tage", die Recurrence-Engine sagt „also am 14.". | — |
| 3 — ein Propagationspfad | — | Den Nachzug der In-App-Benachrichtigung bei Bestätigen, Überspringen, Snooze, Umplanen: nur über den `NotificationPropagationService` (REQ-030 §3.8a, idempotent über `group_key`, mandantenfest). Kein direkter Notification-Repository-Write. |
| 4 — ein Abschluss-Übergang | `care_confirmations` als immutables Lern-Log (Adaptive Learning) | Den Abschluss der Care-Reminder-**Task**: er läuft über den einen Übergang `TaskService.complete_task` / `POST /tasks/{key}/complete` / `POST /tasks/batch/status` / `reopen` (REQ-006 v3.5), der atomar einen `care_event` schreibt (REQ-053 §12.3 GP-FR-083, §13 Pflegehistorie). Der Spiegel einer `care_confirmation` als `care_event` (`trigger = reminder`) ist REQ-053 GP-FR-106 (SHOULD, nicht MVP). |

**Verschieben nach der Bodenwasser-Bilanz (REQ-037 §3.4, F-30):** Zeigt die Bilanz ohne vorhergesagten Regen keinen Bedarf, wird die offene Gieß-Erinnerung auf den nächsten Tag mit Bedarf verschoben. Das Intervall bleibt unberührt. Die Verschiebung ist **kein Schlummern**: Sie schreibt keine Bestätigung, ist nicht auf 7 Tage begrenzt und fließt nicht ins adaptive Lernen ein. Eine `care_confirmation`, die eine verschobene Aufgabe schließt, trägt `closes_deferred_task = true`; das Intervall, das mit ihr endet, zählt beim Lernen nicht, sie beginnt aber das nächste.

**Ein geändertes Intervall und der offene Termin (ADR-008 Grenze 3, F-8):** Ändert ein Phasenwechsel oder die Jahreszeit (Winterpflege, REQ-047) das geltende Gießintervall, bekommt die offene Gießaufgabe sofort ihren neuen Termin und eine vorhandene Benachrichtigung im selben Zug denselben. Das gilt für jeden Weg, auf dem sich die Phase ändert: einzeln, mit dem Durchlauf, beim Herauslösen aus ihm, beim Rückgängigmachen und beim Löschen des laufenden Phaseneintrags. Lernt eine Bestätigung ein neues Intervall, trägt es schon die dabei angelegte Folgeaufgabe; eine offene, noch nicht fällige Aufgabe wird ebenso umterminiert. Für Phase, Jahreszeit und Lernen entscheidet dieselbe Regel.

- **Was stehen bleibt:** ein von Hand gesetzter Termin (jedes Datum, das nicht aus einer Bestätigung und dem bisherigen Intervall folgt), eine verschobene, eine nach REQ-037 §3.4 verschobene oder daraus zurückgeholte, eine wieder geöffnete, eine wiederkehrende Aufgabe und eine in Bearbeitung. Ändert sich das Intervall nicht, ändert sich nichts.
- **Kein zusätzliches Gießen:** Ein kürzeres Intervall macht die Aufgabe frühestens heute fällig und rückt eine schon fällige nicht weiter in die Vergangenheit. Wird das Intervall später wieder länger, zählt es ab der letzten Bestätigung, auch wenn die Aufgabe inzwischen tagelang fällig war. Der Phasenwechsel legt nie eine Aufgabe an. Schaltet die neue Phase das Gießen stumm oder gießt ein Nährstoffplan, bleibt die Aufgabe unberührt; die tägliche Planung schließt sie (siehe „Ruhephasen“). Eine Aufgabe, die nicht die Pflege-Automatik angelegt hat, schließt die Planung nicht; in einer stummen Phase rückt sie höchstens nach hinten, nie nach vorn.
- **Grenze der Erkennung:** Eine überfällige Aufgabe, die jemand von Hand auf heute oder einen früheren Tag nach dem errechneten Termin gelegt hat, ist nicht von einer zu unterscheiden, die ein kürzeres Intervall dort fällig gestellt hat. Ein längeres Intervall verschiebt sie dann nach hinten: lieber zu wenig Wasser als zu viel.
- **Gleichzeitige Änderungen:** Geschrieben werden nur Termin und Anweisung, und nur, wenn die Aufgabe noch offen ist und auf dem gelesenen Termin steht. Wurde sie inzwischen erledigt, begonnen oder verschoben, bleibt das bestehen.
- Ein Fehler beim Nachziehen macht den Phasenwechsel nicht rückgängig. Blieb nur die Benachrichtigung zurück, holt sie dieselbe Änderung beim nächsten Mal oder die tägliche Planung nach.
- **Mit dem Durchlauf** ziehen die Erinnerungen erst nach, wenn Pflanzen und Durchlauf gespeichert sind: Ob ein Nährstoffplan gießt, hängt auch von der Phase des Durchlaufs ab.

**Eine Antwort, ein Übergang (ADR-008 Grenze 4, F-9):** Eine Erinnerung wird über die Pflege-Erinnerung, über die Aufgabenliste (einzeln oder gesammelt) oder, beim Gießen, über einen Eintrag im Gießprotokoll beantwortet. Jeder Weg läuft über denselben Übergang (`ITaskCompletionRepository`) und bewirkt dasselbe.

- **Alles oder nichts:** Aufgabe, Bestätigung, `care_event`, Gießprotokoll, die nächste Aufgabe und die In-App-Benachrichtigung stehen in einer Transaktion. Schlägt ein Schreibzugriff fehl, ist nichts gespeichert und die Aufgabe bleibt offen. Ein Sammel-Abschluss ist eine Transaktion für alle seine Aufgaben, ein Protokoll-Eintrag eine für alle seine Pflanzen. Ein Konflikt mit einer gleichzeitigen Änderung ergibt 409; die Anfrage kann wiederholt werden.
- **Lernen:** Alle Wege lernen das Intervall, und zwar aus dem Tag, an dem gegossen wurde, nicht aus dem Zeitpunkt der Eingabe. Gespeichert wird das gelernte Intervall nach der Transaktion; scheitert das, gilt die Antwort trotzdem, und die nächste lernt neu. Nicht gelernt wird aus einer nach Regen verschobenen Aufgabe (REQ-037 §3.4), aus einer Blattspritzung und aus einem zusätzlichen Gießen (`is_supplemental`) im Protokoll.
- **Früherer Gießtag:** Der nächste Termin zählt ab dem letzten bestätigten Gießen. Ein Gießprotokoll-Eintrag mit einem Tag davor wird nur festgehalten: Die offene Aufgabe und ihre Benachrichtigung bleiben. Über die API trägt ein Protokoll-Eintrag immer den Zeitpunkt der Eingabe; einen früheren Tag kann nur der Abschluss einer Aufgabe nennen (`performed_at`). Eine Zeit ohne Zone gilt als UTC.
- **Einmal je Anlass:** Ob die Aufgabe, die eine Benachrichtigung nennt, schon erledigt ist, wird in der Transaktion geprüft. Nennt die Benachrichtigung oder der Aufrufer keine Aufgabe, zählt eine Bestätigung der letzten fünf Minuten als dieselbe, außer die Aufgabe der Benachrichtigung wurde seither wieder geöffnet. „Erledigt“ an der Benachrichtigung steht in derselben Transaktion wie die Bestätigung: Scheitert sie, bleibt die Benachrichtigung offen und kann erneut bestätigt werden. Im Zweifel wird nicht doppelt gebucht.
- **Nicht lesbare Daten:** Eine Benachrichtigung, eine alte Bestätigung, eine Mitgliedschaft oder ein Konto, das nicht mehr zum Modell passt, hält keine Antwort auf; es wird protokolliert und übergangen. Fehlt damit, was die Antwort braucht (die Aufgabe selbst, Pflanze, Pflegeprofil, Art, Standort oder die Benachrichtigung, an der bestätigt wird), wird sie mit `STORED_DOCUMENT_INVALID` (409) abgelehnt und nichts gespeichert. Eine Sammel-Aktion meldet diese Aufgabe unter `failed` und erledigt die übrigen. Wird ein Dokument erst unlesbar, während die Transaktion eines Sammel-Abschlusses läuft, wird der ganze Abschluss abgelehnt.
- **Fremde Daten:** Gehört das nicht lesbare Dokument einem anderen Mandanten, ist die Antwort dieselbe wie bei einem unbekannten Schlüssel. Sie nennt weder das Dokument noch ein Feld. Entschieden wird nach dem gespeicherten Mandanten, auch wenn sich der Rest nicht lesen lässt.
- **Obergrenze der Dauer:** Vorbereiten und Speichern dauern zusammen höchstens 45 s, damit die Antwort vor der Zeitgrenze des Proxys (60 s) kommt. Das gilt für jede Antwort, auch für den Sammel-Abschluss. Ist nach der Hälfte der Zeit noch nicht alles vorbereitet, wird nicht weitergemacht. Was zu lange dauert, wird mit `TRANSACTION_TIME_BUDGET_EXCEEDED` (422) abgelehnt, nichts ist gespeichert, und die Meldung bittet um Aufteilung (für einen ganzen Durchlauf gilt REQ-014, „Große Durchläufe“).
- **Serie:** Schließt die Antwort eine wiederkehrende Aufgabe, entsteht deren nächste Aufgabe in derselben Transaktion, gleich auf welchem Weg.
- **Ein ganzer Durchlauf (REQ-014, #3493):** Auch die Bestätigung eines Gießplan-Termins ist eine Transaktion über denselben Übergang, für alle Pflanzen des Durchlaufs zusammen. Anders als bei einer einzelnen Erinnerung entsteht darin keine nächste Aufgabe und kein `care_event`, und gelernt wird erst mit der nächsten einzelnen Antwort: Ob Plan oder Erinnerung als Nächstes gießt, entscheidet die tägliche Planung. Mit einer `client_event_id` wird auch sie nur einmal gespeichert (REQ-014, „Kennung des Clients“).
- **Zustellung:** Kanäle (Home Assistant, E-Mail, Web Push) sind nie Teil der Transaktion.

**Abgrenzung zu REQ-053:** REQ-053 Welle 4 setzt Grenze 4 **nur für den Task-Abschluss** um; die Erinnerungs-Seite ist mit F-9 umgesetzt. Die Kadenz-Vorschübe der Care-Pfade laufen seit F-7 über die `RecurrenceEngine`; auch die Pflanzenseite zeigt den Termin des Servers und rechnet keinen.

**1. CareReminderEngine — Generierungslogik + Adaptive Learning:**

```python
from datetime import datetime, date, timedelta
from typing import Optional

class CareReminderEngine:
    """
    Kernlogik für Pflegeerinnerungen:
    - Generiert fällige Erinnerungen basierend auf CareProfile-Intervallen
    - Berechnet Dringlichkeit (overdue / due_today / upcoming)
    - Adaptiert Intervalle basierend auf Bestätigungsmuster
    - Prüft Dünge-Saisonalität und Phasen-Guard
    """

    # Adaptive Learning: Anzahl konsistenter Signale für Anpassung
    ADAPTIVE_SIGNAL_THRESHOLD = 3
    # Maximale Abweichung vom Basis-Intervall (30%)
    ADAPTIVE_MAX_DEVIATION = 0.30
    # Tage Vorschau für "upcoming" Erinnerungen
    UPCOMING_WINDOW_DAYS = 2

    def is_reminder_due(
        self,
        reminder_type: ReminderType,
        profile: CareProfile,
        last_confirmed_at: Optional[datetime],
        current_phase: Optional[str] = None,
    ) -> tuple[bool, int]:
        """
        Prüft ob eine Erinnerung fällig ist.

        Args:
            reminder_type: Typ der Erinnerung
            profile: CareProfile der Pflanze
            last_confirmed_at: Zeitpunkt der letzten Bestätigung
            current_phase: Aktuelle Wachstumsphase der Pflanze

        Returns:
            (is_due, days_overdue) — days_overdue kann negativ sein (noch nicht fällig)
        """
        interval = self._get_effective_interval(
            reminder_type, profile, current_phase=current_phase,
        )
        if interval is None:
            return False, 0

        # Sonderfall: Saisonale Erinnerungen
        if reminder_type == 'location_check':
            return self._check_location_reminder(profile)

        # Dünge-Guard: Saison + Phase prüfen
        if reminder_type == 'fertilizing':
            if not self._is_fertilizing_allowed(profile, current_phase):
                return False, 0

        # Intervall-basierte Prüfung
        if last_confirmed_at is None:
            return True, 999  # Nie bestätigt → sofort fällig

        days_since = (datetime.utcnow() - last_confirmed_at).days
        days_overdue = days_since - interval
        is_due = days_overdue >= -self.UPCOMING_WINDOW_DAYS

        return is_due, days_overdue

    # Winter-Monate nach Hemisphäre (aus Site.hemisphere abgeleitet)
    WINTER_MONTHS_NORTHERN = frozenset([11, 12, 1, 2])
    WINTER_MONTHS_SOUTHERN = frozenset([5, 6, 7, 8])
    # Offset für fertilizing_active_months bei Südhalbkugel: +6 Monate (mod 12)
    HEMISPHERE_MONTH_OFFSET = 6

    @staticmethod
    def _get_winter_months(hemisphere: str = 'northern') -> frozenset[int]:
        """Gibt Winter-Monate basierend auf Hemisphäre zurück."""
        if hemisphere == 'southern':
            return CareReminderEngine.WINTER_MONTHS_SOUTHERN
        return CareReminderEngine.WINTER_MONTHS_NORTHERN

    @staticmethod
    def _adjust_months_for_hemisphere(months: list[int], hemisphere: str) -> list[int]:
        """Verschiebt Monatslisten um 6 Monate für Südhalbkugel.

        Presets werden für Nordhalbkugel definiert. Bei hemisphere='southern'
        werden alle Monate um +6 (mod 12) verschoben, z.B. März(3) → September(9).
        """
        if hemisphere == 'northern':
            return months
        return [((m + 5) % 12) + 1 for m in months]

    # Acclimatization-Faktor: Gießintervall × 1.3 während Eingewöhnung
    ACCLIMATIZATION_WATERING_FACTOR = 1.3

    def _get_effective_interval(
        self,
        reminder_type: ReminderType,
        profile: CareProfile,
        hemisphere: str = 'northern',
        current_phase: Optional[str] = None,
    ) -> Optional[int]:
        """Gibt das effektive Intervall zurück (Quelle nach „Vorrang des Gießintervalls“, saisonal angepasst).

        Sonderbehandlung acclimatization-Phase (U-005):
        Während der Eingewöhnung nach Kauf/Umtopfen wird das Gießintervall
        um Faktor 1.3 verlängert. Biologische Begründung: Wurzeln sind durch
        Transport/Umtopfen geschädigt, reduzierte Wasseraufnahmekapazität,
        Substrat beim Kauf oft bereits durchfeuchtet.
        """
        if reminder_type == 'watering':
            base = resolve_watering_interval(profile, phase)  # §3 „Vorrang des Gießintervalls“
            if date.today().month in self._get_winter_months(hemisphere):
                interval = round(base * profile.winter_watering_multiplier)
            else:
                interval = round(base)
            # Acclimatization: Gießintervall verlängern (Wurzeln noch nicht etabliert)
            if current_phase == 'acclimatization':
                interval = round(interval * self.ACCLIMATIZATION_WATERING_FACTOR)
            return interval
        elif reminder_type == 'fertilizing':
            if profile.fertilizing_interval_learned is not None:
                return round(profile.fertilizing_interval_learned)
            return profile.fertilizing_interval_days
        elif reminder_type == 'repotting':
            if profile.repotting_interval_months is None:
                return None  # AB-005: Kein Umtopfen (annuelle Kultur) — keine Erinnerung generieren
            return profile.repotting_interval_months * 30  # Approximation
        elif reminder_type == 'pest_check':
            return profile.pest_check_interval_days
        elif reminder_type == 'humidity_check':
            if not profile.humidity_check_enabled:
                return None
            # Nur in Heizperiode (= Winter-Monate) aktiv
            if date.today().month not in self._get_winter_months(hemisphere):
                return None
            return profile.humidity_check_interval_days
        elif reminder_type == 'location_check':
            return None  # Saisonal, kein Intervall
        return None

    def _is_fertilizing_allowed(
        self,
        profile: CareProfile,
        current_phase: Optional[str],
    ) -> bool:
        """Prüft ob Düngung erlaubt ist (Saison + Phase)."""
        current_month = date.today().month
        if current_month not in profile.fertilizing_active_months:
            return False
        if 'fertilizing' in silenced_reminder_types(current_phase):
            return False
        return True

    def _check_location_reminder(
        self,
        profile: CareProfile,
        hemisphere: str = 'northern',
    ) -> tuple[bool, int]:
        """
        Saisonale Standort-Checks (hemisphärenabhängig, konfigurierbar).

        Die Monate können pro CareProfile über `location_check_months` konfiguriert
        werden. Falls nicht gesetzt, gelten die Defaults:
        - Nordhalbkugel: Oktober → Winterquartier, März → Frühlings-Umstellung
        - Südhalbkugel: April → Winterquartier, September → Frühlings-Umstellung

        Hinweis (P-001): Feste Datumswerte sind eine Vereinfachung. In Zukunft
        könnte eine Integration mit Wetterdaten (Frost-Warnung < 3°C oder
        7-Tage-Durchschnitt < 10°C) eine präzisere Auslösung ermöglichen.
        Die konfigurierbaren Monate erlauben dem Nutzer, die Werte an seine
        Klimazone anzupassen (z.B. September in Südbayern, November in Köln).
        """
        if not profile.location_check_enabled:
            return False, 0
        today = date.today()

        # Konfigurierbare Monate oder Default
        if profile.location_check_months:
            winter_warning_month = profile.location_check_months.get(
                'winter_warning', 10 if hemisphere == 'northern' else 4
            )
            spring_reminder_month = profile.location_check_months.get(
                'spring_reminder', 3 if hemisphere == 'northern' else 9
            )
        else:
            winter_warning_month = 10 if hemisphere == 'northern' else 4
            spring_reminder_month = 3 if hemisphere == 'northern' else 9

        if today.month == winter_warning_month and today.day <= 15:
            return True, 0
        if today.month == spring_reminder_month and today.day <= 15:
            return True, 0
        return False, 0

    def calculate_urgency(self, days_overdue: int) -> str:
        """Bestimmt die Dringlichkeitsstufe."""
        if days_overdue > 0:
            return 'overdue'
        elif days_overdue >= -self.UPCOMING_WINDOW_DAYS:
            return 'due_today'
        else:
            return 'upcoming'

    def adapt_interval(
        self,
        reminder_type: ReminderType,
        profile: CareProfile,
        recent_confirmations: list[CareConfirmation],
    ) -> Optional[float]:
        """
        Adaptive Learning: Passt Intervall basierend auf Bestätigungsmuster an.

        Algorithmus:
        1. Berechne tatsächliche Intervalle aus den letzten N Bestätigungen
        2. Prüfe ob N konsistente Signale in eine Richtung vorliegen
        3. Passe um 1 Tag an, maximal ±30% vom Basis-Intervall

        Args:
            reminder_type: Typ der Erinnerung
            profile: Aktuelles CareProfile
            recent_confirmations: Letzte Bestätigungen (nur 'confirmed', sortiert nach Datum)

        Returns:
            Neues Intervall oder None wenn keine Anpassung nötig
        """
        if not profile.adaptive_learning_enabled:
            return None
        if len(recent_confirmations) < self.ADAPTIVE_SIGNAL_THRESHOLD + 1:
            return None

        # Berechne tatsächliche Intervalle zwischen aufeinanderfolgenden Bestätigungen
        actual_intervals = []
        for i in range(1, len(recent_confirmations)):
            delta = (
                recent_confirmations[i - 1].confirmed_at
                - recent_confirmations[i].confirmed_at
            ).days
            if delta > 0:
                actual_intervals.append(delta)

        if len(actual_intervals) < self.ADAPTIVE_SIGNAL_THRESHOLD:
            return None

        # Prüfe die letzten N Intervalle auf konsistente Abweichung
        base_interval = self._get_base_interval(reminder_type, profile)
        current_effective = self._get_effective_interval(reminder_type, profile)
        if base_interval is None or current_effective is None:
            return None

        recent_n = actual_intervals[:self.ADAPTIVE_SIGNAL_THRESHOLD]
        deviations = [interval - current_effective for interval in recent_n]

        # Alle Abweichungen in gleiche Richtung und mindestens 1 Tag?
        all_above = all(d >= 1 for d in deviations)
        all_below = all(d <= -1 for d in deviations)

        if not (all_above or all_below):
            return None

        # Anpassung um 1 Tag
        adjustment = 1 if all_above else -1
        new_interval = current_effective + adjustment

        # Sicherheitsgrenze: max ±30% vom Basis-Intervall
        min_allowed = base_interval * (1 - self.ADAPTIVE_MAX_DEVIATION)
        max_allowed = base_interval * (1 + self.ADAPTIVE_MAX_DEVIATION)
        new_interval = max(min_allowed, min(max_allowed, new_interval))

        # Mindestens 1 Tag
        new_interval = max(1.0, new_interval)

        return round(new_interval, 1)

    def _get_base_interval(
        self,
        reminder_type: ReminderType,
        profile: CareProfile,
    ) -> Optional[int]:
        """Gibt das konfigurierte Basis-Intervall zurück (vor Adaptive Learning)."""
        if reminder_type == 'watering':
            return profile.watering_interval_days
        elif reminder_type == 'fertilizing':
            return profile.fertilizing_interval_days
        return None
```

**2. CareReminderService — Orchestrierung:**

```python
class CareReminderService:
    """
    Orchestriert Pflege-Erinnerungen:
    - get_or_create_profile: CareProfile laden/erstellen
    - confirm_reminder: Bestätigung verarbeiten + Adaptive Learning
    - snooze_reminder: Verschieben um N Tage
    - get_care_dashboard: Alle fälligen Erinnerungen abrufen
    - reset_profile: Auf Species-Defaults zurücksetzen
    """

    def __init__(
        self,
        care_repo: CareReminderRepository,
        task_service: TaskService,  # Aus REQ-006
        engine: CareReminderEngine,
    ):
        self.care_repo = care_repo
        self.task_service = task_service
        self.engine = engine

    async def get_or_create_profile(
        self,
        plant_key: str,
    ) -> CareProfile:
        """
        Lädt das CareProfile einer Pflanze. Falls keins existiert, wird
        automatisch eines aus den Species-Defaults generiert:

        1. Lade PlantInstance → Species → RequirementProfile
        2. Bestimme care_style aus Species-Daten (growth_habit, native_habitat)
        3. Erstelle CareProfile aus Preset
        4. Speichere + Edge has_care_profile

        Mapping-Logik (Priorität von oben nach unten):
        0. Species.care_style (wenn explizit gesetzt — bevorzugte Methode, siehe P-002)
        1. BotanicalFamily 'Cactaceae' → 'cactus'
        2. BotanicalFamily 'Orchidaceae' → 'orchid'
        3. BotanicalFamily 'Marantaceae' → 'calathea'
        4. BotanicalFamily 'Polypodiaceae'/'Pteridaceae'/'Aspleniaceae'/'Nephrolepidaceae' → 'fern'
        5. BotanicalFamily 'Crassulaceae'/'Asphodelaceae' (Aloe/Haworthia) → 'succulent'
        6. common_names containing 'Rosmarin/Rosemary/Lavendel/Lavender/Thymian/Thyme/Salbei/Sage' → 'mediterranean'
        7. growth_habit == 'herb' → 'herb_tropical'
        8. native_habitat containing 'tropical'/'rainforest' → 'tropical'
        9. Fallback → 'tropical'

        Empfehlung (P-002): Das Heuristik-basierte Mapping über native_habitat und
        common_names (Stufen 6–8) ist fehleranfällig (z.B. "subtropical" enthält
        "tropical", Sprachvarianten). Es wird empfohlen, ein optionales
        `care_style: Optional[CareStyleType]`-Feld auf der Species-Ebene in REQ-001
        einzuführen. Wenn dieses Feld gesetzt ist (Stufe 0), wird die Heuristik
        übersprungen. Für existierende Species ohne explizites care_style greift
        die Heuristik als Fallback.

        Hinweis: Da REQ-001 kein `growth_habit: 'succulent'` definiert, werden
        Sukkulenten über ihre BotanicalFamily erkannt (Crassulaceae, Asphodelaceae)
        statt über den growth_habit.
        """
        ...

    async def confirm_reminder(
        self,
        plant_key: str,
        request: CareConfirmRequest,
    ) -> CareConfirmation:
        """
        Verarbeitet eine Ein-Tap-Bestätigung:

        1. Erstelle CareConfirmation (action='confirmed')
        2. Markiere zugehörigen Task als 'completed' (via TaskService)
        3. Triggere Adaptive Learning (engine.adapt_interval)
        4. Aktualisiere CareProfile falls neues Intervall berechnet
        5. Generiere nächsten Task für den gleichen Erinnerungstyp
        """
        ...

    async def snooze_reminder(
        self,
        plant_key: str,
        request: CareSnoozeRequest,
    ) -> CareConfirmation:
        """
        Verschiebt eine Erinnerung um N Tage:

        1. Erstelle CareConfirmation (action='snoozed')
        2. Setze due_date des zugehörigen Tasks und seiner Benachrichtigung auf max(heute, Fälligkeit) + N
        3. Kein Adaptive Learning bei Snooze (würde Ergebnis verfälschen)
        """
        ...

    async def get_care_dashboard(self) -> list[CareDashboardEntry]:
        """
        Lädt alle fälligen Erinnerungen über alle Pflanzen.

        1. Iteriere über alle PlantInstances mit CareProfile
        2. Prüfe pro Pflanze alle 6 Erinnerungstypen
        3. Sortiere nach Dringlichkeit (overdue first, dann due_today)
        4. Füge natürlichsprachliche Anweisungen hinzu (i18n-Keys)
        """
        ...

    async def reset_profile(self, plant_key: str) -> CareProfile:
        """
        Setzt CareProfile auf Species-Defaults zurück:

        1. Lösche gelerntes Intervall (watering_interval_learned = None)
        2. Lade Species-Defaults neu
        3. Setze care_style basierend auf Species
        4. Behalte notes und location_check_enabled
        """
        ...

    async def get_confirmation_history(
        self,
        plant_key: str,
        limit: int = 50,
    ) -> list[CareConfirmation]:
        """Lädt Bestätigungshistorie für eine Pflanze."""
        ...
```

**3. Celery-Beat Task:**

```python
from celery import shared_task
from celery.schedules import crontab

@shared_task(name='care_reminders.generate_due')
def generate_due_care_reminders():
    """
    Täglicher Celery-Beat Task (06:00 UTC):

    1. Iteriere über alle PlantInstances mit CareProfile
    2. **Gießplan-Guard (NEU):** Prüfe ob die Pflanze in einem aktiven
       PlantingRun mit NutrientPlan + WateringSchedule ist:
       - Wenn ja: Unterdrücke WATERING und FERTILIZING Erinnerungen
         (diese werden über den Gießplan-Workflow REQ-006/REQ-014 gesteuert)
       - Andere Erinnerungstypen (repotting, pest_check, location_check,
         humidity_check) bleiben AKTIV — der Gießplan ersetzt nur die
         Bewässerungs-/Düngungsplanung, nicht die allgemeine Pflanzenpflege
    3. Prüfe pro Pflanze alle (nicht-unterdrückten) Erinnerungstypen via CareReminderEngine
    4. Für fällige Erinnerungen: Erstelle Task (REQ-006) falls noch kein
       offener Task für diesen Typ + Pflanze existiert
    5. Task-Properties:
       - category: 'care_reminder'
       - skill_level: 'beginner'
       - priority: basierend auf Erinnerungstyp (watering→high, rest→medium/low)
       - due_date: heute
       - stress_level: 'none'

    Gießplan-Guard-Logik:
    ```python
    def has_active_watering_schedule(plant_key: str) -> bool:
        # 1. Prüfe ob Pflanze in aktivem PlantingRun ist (run_contains-Edge, detached_at=null)
        # 2. Prüfe ob Run einen NutrientPlan hat (run_follows_plan-Edge oder nutrient_plan_key)
        # 3. Prüfe ob NutrientPlan ein watering_schedule hat (nicht null)
        # 4. Prüfe ob der Plan heute einen Eintrag mit Gießplan für den Run hat
        #    (REQ-004 §4.7, dieselbe Funktion wie generate_watering_tasks, #3450)
        # 5. Prüfe ob der Plan diese Pflanze versorgt: Sie ruht nicht trocken, und schaltet ihre Phase das
        #    Düngen stumm, gibt es heute eine Gießaufgabe ohne Dünger (Regel „Ruhephasen“, REQ-004 §4.7)
        # → Alle 5 Bedingungen müssen erfüllt sein. Sonst bekäme die Pflanze
        #   weder eine Aufgabe aus dem Plan noch eine Erinnerung.
        ...

    SUPPRESSED_TYPES_WITH_SCHEDULE = {'watering', 'fertilizing'}
    ```

    Idempotenz: Erstellt keine Duplikate — prüft ob bereits ein pending
    Task für [plant_key, reminder_type] existiert.
    """
    ...

# Celery Beat Schedule (in celery_config.py):
# beat_schedule = {
#     'generate-care-reminders-daily': {
#         'task': 'care_reminders.generate_due',
#         'schedule': crontab(hour=6, minute=0),
#     },
# }
```

**4. CareReminderRepository:**

```python
class CareReminderRepository:
    """
    ArangoDB-Zugriff für CareProfile und CareConfirmation.

    Collections: care_profiles, care_confirmations
    Edge-Collections: has_care_profile, confirms_care, care_event_for
    """

    async def get_profile_by_plant(self, plant_key: str) -> Optional[CareProfile]:
        """Lädt CareProfile über has_care_profile Edge."""
        ...

    async def create_profile(self, plant_key: str, profile: CareProfile) -> str:
        """Erstellt CareProfile + has_care_profile Edge."""
        ...

    async def update_profile(self, profile_key: str, update: dict) -> CareProfile:
        """Partielle Aktualisierung des CareProfile."""
        ...

    async def create_confirmation(
        self,
        plant_key: str,
        profile_key: str,
        confirmation: CareConfirmation,
    ) -> str:
        """Erstellt CareConfirmation + confirms_care + care_event_for Edges."""
        ...

    async def get_recent_confirmations(
        self,
        plant_key: str,
        reminder_type: ReminderType,
        limit: int = 10,
    ) -> list[CareConfirmation]:
        """Letzte N Bestätigungen für Adaptive Learning."""
        ...

    async def get_last_confirmation(
        self,
        plant_key: str,
        reminder_type: ReminderType,
    ) -> Optional[CareConfirmation]:
        """Letzte Bestätigung (für Fälligkeitsberechnung)."""
        ...

    async def get_all_plants_with_profiles(self) -> list[dict]:
        """Alle PlantInstances mit CareProfile (für Dashboard/Celery)."""
        ...

    async def has_active_watering_schedule(self, plant_key: str) -> bool:
        """
        Prüft ob eine Pflanze in einem aktiven PlantingRun mit NutrientPlan
        + WateringSchedule ist (Gießplan-Guard für Duplikat-Vermeidung).

        AQL: plant → run_contains (detached_at null) → planting_run (status active)
             → run_follows_plan → nutrient_plan (watering_schedule != null)
        """
        ...

    async def get_confirmation_history(
        self,
        plant_key: str,
        limit: int = 50,
    ) -> list[CareConfirmation]:
        """Vollständige Bestätigungshistorie einer Pflanze."""
        ...
```

**5. CareConfirmation-Interop mit Gießplan-Workflow (REQ-014):**

Wenn eine Gießplan-basierte Bewässerung über den Bestätigungsflow (`POST /watering-events/confirm` oder `POST /watering-events/quick-confirm`) bestätigt wird, muss **zusätzlich** eine `CareConfirmation` erzeugt werden — damit die Adaptive-Learning-Daten fließen und die Fälligkeitsberechnung korrekt bleibt.

```python
def create_watering_plan_confirmation(
    plant_key: str,
    profile_key: str,
    task_key: str,
) -> CareConfirmation:
    """
    Wird von WateringEventService (REQ-014) aufgerufen, wenn ein
    Gießplan-Task bestätigt wird.

    Erzeugt CareConfirmation mit:
    - reminder_type: 'watering'
    - action: 'confirmed'
    - task_key: Referenz auf den bestätigten Gießplan-Task
    - interval_at_time: aktuelles Gieß-Intervall aus CareProfile
      (für Adaptive Learning — auch wenn das Gieß-Intervall vom
      WateringSchedule gesteuert wird, fließen die Daten als
      Feedback für das CareProfile)

    Damit bleibt die CareConfirmation-Timeline lückenlos — auch für
    Pflanzen, die sowohl über den Gießplan als auch über Care-Reminders
    versorgt werden (z.B. bei temporärer Deaktivierung des Gießplans).
    """
    ...
```

**Wichtig:** Die CareConfirmation wird **nur für Pflanzen mit bestehendem CareProfile** erzeugt. Pflanzen ohne CareProfile (z.B. reine Nutzpflanzen ohne Zimmerpflanzen-Pflege) erhalten keine CareConfirmation.

## 4. API-Endpunkte

Router: `/api/v1/care-reminders`

| Methode | Pfad | Beschreibung | Request | Response | Auth |
|---------|------|-------------|---------|----------|------|
| `GET` | `/api/v1/t/{slug}/care-reminders/dashboard` | Fällige und anstehende Erinnerungen, sortiert nach Dringlichkeit | Query: `location_key`, `reminder_type` (mehrfach), `range_days` 0–7; alle optional | `list[CareDashboardEntry]` | Alle Rollen |
| `GET` | `/plants/{plant_key}/profile` | CareProfile abrufen; existiert keines, wird es **beim ersten Zugriff eines Aufrufers ab der Rolle Leitung** aus den Species-Defaults erzeugt (Anlegen ist Leitung, §7 und REQ-024 §1a.1 — ein Gärtner ist schreibberechtigt fuer *Aendern*, nicht fuer *Anlegen*). Ein Beobachter erhaelt in diesem Fall das berechnete Profil **ohne** Persistierung — ein Lesezugriff darf keine Ressource anlegen (REQ-024 AK-12) | — | `CareProfile` | Alle Rollen |
| `PATCH` | `/plants/{plant_key}/profile` | Intervalle anpassen | `CareProfileUpdate` | `CareProfile` | Ab Gärtner |
| `POST` | `/plants/{plant_key}/confirm` | Ein-Tap-Bestätigung einer Pflegeaktion | `CareConfirmRequest` | `CareConfirmation` | Ab Gärtner |
| `POST` | `/plants/{plant_key}/snooze` | Erinnerung um N Tage verschieben | `CareSnoozeRequest` | `CareConfirmation` | Ab Gärtner |
| `GET` | `/plants/{plant_key}/history` | Bestätigungshistorie | Query: `?limit=50&reminder_type=watering` | `list[CareConfirmation]` | Alle Rollen |
| `POST` | `/plants/{plant_key}/reset-profile` | CareProfile auf Species-Defaults zurücksetzen | — | `CareProfile` | Ab Gärtner |

**Auswahl des Pflege-Dashboards (F-24):** Ohne Parameter liefert es Überfälliges, heute Fälliges und die nächsten zwei
Tage. `range_days` ersetzt die zwei Tage (0 = nur bis heute). `location_key` schließt die Bereiche darunter ein; ein
unbekannter oder fremder Standort ist 404. Steht zu Pflanze und Pflegeart eine offene Aufgabe, gilt deren Datum, und
`task_key` nennt sie: Aufgabenliste und Dashboard nennen so denselben Tag. Eine Gießaufgabe, die nach der
Bodenwasser-Bilanz verschoben ist und deren Zieltag noch kommt, trägt `rain_deferred = true`.

**Verschobene Erinnerung (F-24):** Verschieben bewegt den Termin, nicht das Vorkommen. Die Aufgabe behält in
`postponed_from` den Tag, an dem sie vor dem ersten Verschieben fällig war. Pflege, die ab diesem Tag eingetragen wird,
schließt sie, gleich auf welchem Weg (Pflegeübersicht, Widget, Benachrichtigung, Aufgabe, Gießprotokoll, Durchlauf,
MCP); danach gibt es genau eine Folgeaufgabe. Das gilt auch nach einer Regenverschiebung. Setzt der Nutzer selbst ein
Datum, endet die Verschiebung.

**Das neue Datum (Betreiberentscheidung 2026-12-25, F-37):** Der spätere von heute und der bisherigen Fälligkeit, plus N
Tage. Überfällig oder heute fällig heißt das heute + N, noch nicht fällig Fälligkeit + N; ein Verschieben zieht nie vor.
`snooze_days` der Bestätigung nennt die Tage ab heute, `snooze_requested_days` die gewünschten. Dieselbe Verschiebung am
selben Tag (UTC, gleiches N) ein zweites Mal ändert nichts und antwortet mit der ersten Bestätigung; ein anderes N
verschiebt weiter. Wer zwei Tage möchte, wählt zwei Tage.

**Einmal je Erinnerung (F-24):** `occurrence` am Eintrag bezeichnet die Erinnerung, die der Nutzer sieht. Schickt er
den Wert bei Bestätigen oder Verschieben mit, antwortet der Server **409** `care_reminder.already_answered`, sobald
diese Erinnerung schon beantwortet ist, auch bei gleichzeitigen Anfragen; es entsteht kein zweites Gießprotokoll. Ohne
`occurrence` gilt das bisherige Verhalten. Ein Eintrag mit `task_key` wird über den Aufgabenabschluss bestätigt (409
`task.already_closed`).

**Verschieben (Schlummern)** versetzt auch die offene Aufgabe und eine vorhandene Benachrichtigung auf den neuen Tag, nie
auf einen früheren; ohne Benachrichtigung entsteht keine. Bis dahin steht die Erinnerung nicht in der Tagesübersicht und
wird nicht eskaliert, schon verschickte „Überfällig“-Meldungen gelten als erledigt. Trug die Aufgabe eine
Regen-Verschiebung, ersetzt die Wahl des Nutzers diese, und die Bodenwasser-Bilanz fasst sie bis zum neuen Tag nicht an.

**Fehlerbehandlung (NFR-006):**

| HTTP-Status | Bedingung |
|-------------|-----------|
| `404` | PlantInstance nicht gefunden |
| `409` | Die Erinnerung ist schon beantwortet (`care_reminder.already_answered`) |
| `422` | Ungültige Intervall-Werte (Validation Error) |

## 5. Frontend-Spezifikation

### 5.1 Pflegeerinnerungen in der Aufgabenwarteschlange (`/pflege` → `/aufgaben/queue`)

Fällige Pflegeerinnerungen werden als Karten innerhalb der gemeinsamen
Aufgabenwarteschlange (`TaskQueuePage`, REQ-006) dargestellt. Es gibt **keine
eigenständige `PflegeDashboardPage`** mehr: Die Route `/pflege` leitet dauerhaft
per Redirect auf `/aufgaben/queue` um. Aktive Tasks und fällige
Care-Reminder-Karten teilen sich dort eine nach Dringlichkeit gruppierte Liste.
Der Quellen-Filter der Warteschlange ("Alle" / "Aufgaben" / "Pflege") blendet
wahlweise nur die Care-Reminder-Karten ein.

**Layout (Care-Reminder-Karten in der Warteschlange):**
- Gruppierung nach Dringlichkeit: Überfällig → Heute fällig → Diese Woche → Zukunft
- Care-Reminder-Karten werden dedupliziert, wenn bereits ein `care_reminder`-Task
  für dieselbe Pflanze + denselben Typ existiert (kein Doppel-Eintrag)
- Leerer Zustand: Illustration + Erfolgsmeldung ("Keine offenen Aufgaben")
- Quellen-Filter erlaubt die Fokussierung auf reine Pflege-Erinnerungen

**ReminderCard — Einzelne Erinnerungskarte:**

| Element | Beschreibung |
|---------|-------------|
| Pflanzenname | Display-Name der PlantInstance |
| Species-Name | Umgangssprachlicher Artname |
| Erinnerungstyp-Icon | Wassertropfen (Gießen), Flasche (Düngen), Topf (Umtopfen), Lupe (Schädling), Sonne/Mond (Standort), Tropfen/Nebel (Luftfeuchte) |
| Dringlichkeits-Badge | Rot: "X Tage überfällig", Gelb: "Heute fällig", Grau: "In X Tagen" |
| Ein-Tap-Bestätigung | Prominenter Button: "Gegossen" / "Gedüngt" / "Kontrolliert" |
| Snooze-Link | Dezenter Link: "Später (+2 Tage)" |
| Letzte Aktion | "Zuletzt gegossen: vor 8 Tagen" |
| Gießmethode (nur bei `watering`) | Anleitungstext aus `watering_method` (i18n) — z.B. "Tauchbad: Topf 10–15 Min. in Wasser stellen" |
| Wasserqualität (wenn `water_quality_hint` gesetzt) | Tooltip/Hinweis: z.B. "Kalkempfindlich! Regenwasser oder gefiltertes Wasser verwenden." |
| Symptom-Check (nur bei `repotting`) | Hinweistext mit Prüfkriterien: Wurzeln aus Ablaufloch, schnelle Austrocknung, verlangsamtes Wachstum |
| **"Warum?"-Button** (KI optional) | Kleiner `<WhyButton>` (REQ-031 v2.0 §6.4) öffnet `<WhyDrawer>` mit kontextbezogener Begründung der Erinnerung. Sichtbar nur wenn `AI_FEATURES_ENABLED=true`, `tenant.settings.ai_features_enabled=true` und User-Consent `ai_tenant_data_access` erteilt. Question-Template: `care_reminder_{type}` (z.B. `care_reminder_watering`). <!-- Quelle: REQ-031 v2.0 --> |

**Farbcodierung:**
- Überfällig (`days_overdue > 0`): Rot (`error.main`)
- Heute fällig (`days_overdue == 0`): Gelb/Orange (`warning.main`)
- Demnächst (`days_overdue < 0`): Grau (`text.secondary`)

### 5.2 CareProfileEditDialog

Vereinfachter Dialog zur Anpassung der Pflegeintervalle. Erreichbar über die ReminderCard oder die PlantInstance-Detailseite.

**Felder:**

| Feld | Eingabe | Beschreibung |
|------|---------|-------------|
| Care-Style | Dropdown | Wechselt Preset (setzt alle Intervalle zurück auf Preset-Werte) |
| Gießintervall (Sommer) | Slider (1–30 Tage) | Basisintervall mit Tagesanzeige |
| Winter-Multiplikator | Slider (1.0–3.0×) | "Im Winter X-mal seltener gießen" mit Ergebnis-Anzeige |
| Düngeintervall | Slider (7–60 Tage) | Mit Tagesanzeige |
| Aktive Düngemonate | Monats-Chips (Jan–Dez) | Multi-Select, visuell hervorgehoben |
| Umtopfintervall | Slider (6–36 Monate) | Mit Monatsanzeige |
| Schädlingskontrolle | Slider (3–30 Tage) | Mit Tagesanzeige |
| Gießmethode | Dropdown (soak/drench_and_drain/top_water/bottom_water) | Vorbelegt aus Preset, änderbar |
| Standort-Check | Toggle | An/Aus für saisonale Erinnerungen |
| Standort-Check Monate | 2× Monats-Dropdown (Winter-Warnung, Frühlings-Erinnerung) | Nur sichtbar wenn Standort-Check aktiv. Default aus Hemisphäre. |
| Luftfeuchte-Check | Toggle | An/Aus — Default aus Preset (aktiv für calathea, fern, tropical) |
| Luftfeuchte-Intervall | Slider (3–30 Tage) | Nur sichtbar wenn Luftfeuchte-Check aktiv |
| Adaptive Learning | Toggle | An/Aus |
| Notizen | Textfeld | Freitext, z.B. "Mag Regenwasser" |

**Verhalten bei Care-Style-Wechsel:**
Wenn der Nutzer den Care-Style ändert, werden alle Intervalle auf die Preset-Werte des neuen Styles gesetzt. Ein Bestätigungsdialog warnt: "Alle Intervalle werden auf die Standardwerte für [Style] zurückgesetzt. Fortfahren?"

### 5.3 Integration mit REQ-021 Einsteiger-Pflegekarte

Die Einsteiger-Pflegekarte (REQ-021, Sektion 3.5) zeigt eine "Nächste Aktion"-Zeile. REQ-022 liefert die Daten dafür:

| Information | Quelle (REQ-022) | Darstellung |
|-------------|------------------|-------------|
| Nächste Aktion | `CareDashboardEntry` mit höchster Dringlichkeit | "Morgen gießen", "Heute düngen", "Schädlingskontrolle in 3 Tagen" |
| Letzte Pflege | `CareConfirmation` (letzte Bestätigung) | "Zuletzt gegossen: vor 5 Tagen" |
| Pflegeprofil | `CareProfile.care_style` | "Tropische Grünpflanze" |

### 5.4 Redux Slice

```typescript
interface CareRemindersState {
  dashboard: {
    entries: CareDashboardEntry[];
    status: 'idle' | 'loading' | 'error';
    error: string | null;
    lastFetched: string | null;  // ISO timestamp
  };
  profiles: Record<string, CareProfile>;  // Keyed by plant_key
  history: Record<string, CareConfirmation[]>;  // Keyed by plant_key
}

interface CareDashboardEntry {
  plantKey: string;
  plantName: string;
  speciesName: string | null;
  locationName: string | null;
  careStyle: CareStyleType;
  reminderType: ReminderType;
  daysOverdue: number;
  urgency: 'overdue' | 'due_today' | 'upcoming';
  intervalDays: number;
  lastConfirmedAt: string | null;
  instructionI18nKey: string;
  /** Gießmethode — nur bei reminderType === 'watering' befüllt */
  wateringMethod: WateringMethod | null;
  /** Wasserqualitäts-Hinweis (i18n-Key) — nur bei reminderType === 'watering' und wenn relevant */
  waterQualityHint: string | null;
  /** Symptom-Check-Hinweis (i18n-Key) — nur bei reminderType === 'repotting' */
  repottingHintI18nKey: string | null;
}

type WateringMethod = 'soak' | 'drench_and_drain' | 'top_water' | 'bottom_water';
type ReminderType = 'watering' | 'fertilizing' | 'repotting' | 'pest_check' | 'location_check' | 'humidity_check' | 'deadheading' | 'winter_protection' | 'spring_uncover' | 'tuber_dig' | 'storage_check' | 'dormancy_health_check' | 'quarter_climate_check';

interface CareProfile {
  careStyle: CareStyleType;
  wateringIntervalDays: number;
  winterWateringMultiplier: number;
  wateringMethod: WateringMethod;
  waterQualityHint: string | null;
  fertilizingIntervalDays: number;
  fertilizingActiveMonths: number[];
  repottingIntervalMonths: number;
  pestCheckIntervalDays: number;
  locationCheckEnabled: boolean;
  locationCheckMonths: { winterWarning: number; springReminder: number } | null;
  humidityCheckEnabled: boolean;
  humidityCheckIntervalDays: number;
  adaptiveLearningEnabled: boolean;
  wateringIntervalLearned: number | null;
  fertilizingIntervalLearned: number | null;
  notes: string | null;
  autoGenerated: boolean;
}

// Actions (mit Optimistic Updates für Confirm/Snooze):
// fetchDashboard() — GET /dashboard
// fetchProfile(plantKey) — GET /plants/{plantKey}/profile
// updateProfile(plantKey, update) — PATCH /plants/{plantKey}/profile
// confirmReminder(plantKey, request) — POST /plants/{plantKey}/confirm (optimistic: entfernt Eintrag aus Dashboard)
// snoozeReminder(plantKey, request) — POST /plants/{plantKey}/snooze (optimistic: verschiebt Eintrag auf "upcoming")
// fetchHistory(plantKey) — GET /plants/{plantKey}/history
// resetProfile(plantKey) — POST /plants/{plantKey}/reset-profile
```

**Optimistic Updates:**
- `confirmReminder`: Entfernt den Dashboard-Eintrag sofort aus der Liste (vor API-Response). Bei Fehler: Eintrag wird wieder eingefügt + Fehler-Snackbar.
- `snoozeReminder`: Verschiebt den Eintrag sofort auf "upcoming" (Grau) und passt `daysOverdue` an.

### 5.5 i18n-Schlüssel

```
pages.care.title                             = "Pflege-Erinnerungen" / "Care Reminders"
pages.care.allCaredFor                       = "Alle Pflanzen sind versorgt!" / "All plants are taken care of!"
pages.care.lastAction                        = "Zuletzt {{action}}: vor {{days}} Tagen" / "Last {{action}}: {{days}} days ago"

pages.care.types.watering                    = "Gießen" / "Watering"
pages.care.types.fertilizing                 = "Düngen" / "Fertilizing"
pages.care.types.repotting                   = "Umtopfen" / "Repotting"
pages.care.types.pest_check                  = "Schädlingskontrolle" / "Pest Check"
pages.care.types.location_check              = "Standort-Check" / "Location Check"
pages.care.types.humidity_check              = "Luftfeuchte-Check" / "Humidity Check"

pages.care.actions.watered                   = "Gegossen" / "Watered"
pages.care.actions.fertilized                = "Gedüngt" / "Fertilized"
pages.care.actions.repotted                  = "Umgetopft" / "Repotted"
pages.care.actions.checked                   = "Kontrolliert" / "Checked"
pages.care.actions.snooze                    = "Später (+{{days}} Tage)" / "Later (+{{days}} days)"

pages.care.urgency.overdue                   = "{{days}} Tage überfällig" / "{{days}} days overdue"
pages.care.urgency.dueToday                  = "Heute fällig" / "Due today"
pages.care.urgency.upcoming                  = "In {{days}} Tagen" / "In {{days}} days"

pages.care.instructions.watering             = "{{plantName}} braucht Wasser" / "{{plantName}} needs water"
pages.care.instructions.fertilizing          = "{{plantName}} braucht Dünger" / "{{plantName}} needs fertilizer"
pages.care.instructions.repotting            = "{{plantName}} sollte umgetopft werden" / "{{plantName}} should be repotted"
pages.care.instructions.repotting_hint       = "Prüfen: (1) Wachsen Wurzeln aus dem Ablaufloch? (2) Trocknet das Substrat ungewöhnlich schnell? (3) Wächst die Pflanze merklich langsamer?" / "Check: (1) Are roots growing out of the drain hole? (2) Does the soil dry out unusually fast? (3) Has growth noticeably slowed down?"
pages.care.instructions.pest_check           = "{{plantName}} auf Schädlinge kontrollieren" / "Check {{plantName}} for pests"
pages.care.instructions.location_check_oct   = "{{plantName}} ins Winterquartier holen" / "Move {{plantName}} to winter location"
pages.care.instructions.location_check_mar   = "{{plantName}} an helleren Standort stellen" / "Move {{plantName}} to brighter location"
pages.care.instructions.humidity_check       = "Luftfeuchtigkeit bei {{plantName}} prüfen — ggf. Luftbefeuchter oder Kieselschale verwenden" / "Check humidity for {{plantName}} — consider using a humidifier or pebble tray"

pages.care.wateringMethod.soak               = "Tauchbad: Topf 10–15 Min. in zimmerwarmes Wasser stellen, abtropfen lassen." / "Soak: Place pot in lukewarm water for 10-15 min, then drain."
pages.care.wateringMethod.drench_and_drain   = "Kräftig durchgießen, vollständig ablaufen lassen. Überschuss wegkippen." / "Drench thoroughly, let drain completely. Discard excess water."
pages.care.wateringMethod.top_water          = "Von oben gießen, bis Wasser unten herausläuft. Überschuss nach 30 Min. wegkippen." / "Water from top until water runs out the bottom. Discard excess after 30 min."
pages.care.wateringMethod.bottom_water       = "Untersetzer mit Wasser füllen, 20–30 Min. saugen lassen, Rest wegkippen." / "Fill saucer with water, let absorb for 20-30 min, discard remainder."

pages.care.waterQuality.orchid               = "Kalkarmes Wasser bevorzugt. Abgestandenes Leitungswasser oder Regenwasser." / "Prefers low-lime water. Use stale tap water or rainwater."
pages.care.waterQuality.calathea             = "Kalkempfindlich! Regenwasser, gefiltertes oder abgestandenes Wasser verwenden." / "Lime-sensitive! Use rainwater, filtered, or stale tap water."
pages.care.waterQuality.fern                 = "Weiches Wasser bevorzugt. Abgestandenes Leitungswasser oder Regenwasser." / "Prefers soft water. Use stale tap water or rainwater."

pages.care.profile.title                     = "Pflegeprofil bearbeiten" / "Edit Care Profile"
pages.care.profile.careStyle                 = "Pflegestil" / "Care Style"
pages.care.profile.wateringInterval          = "Gießintervall (Tage)" / "Watering Interval (days)"
pages.care.profile.fertilizingInterval       = "Düngeintervall (Tage)" / "Fertilizing Interval (days)"
pages.care.profile.activeMonths              = "Aktive Düngemonate" / "Active Fertilizing Months"
pages.care.profile.repottingInterval         = "Umtopfintervall (Monate)" / "Repotting Interval (months)"
pages.care.profile.pestCheckInterval         = "Schädlingskontrolle (Tage)" / "Pest Check Interval (days)"
pages.care.profile.locationCheck             = "Saisonale Standort-Erinnerungen" / "Seasonal Location Reminders"
pages.care.profile.humidityCheck             = "Luftfeuchte-Erinnerungen (Heizperiode)" / "Humidity Reminders (Heating Season)"
pages.care.profile.humidityCheckInterval     = "Luftfeuchte-Check (Tage)" / "Humidity Check (days)"
pages.care.profile.wateringMethod            = "Gießmethode" / "Watering Method"
pages.care.profile.waterQuality              = "Wasserqualität" / "Water Quality"
pages.care.profile.adaptiveLearning          = "Automatische Intervallanpassung" / "Automatic Interval Adjustment"
pages.care.profile.notes                     = "Notizen" / "Notes"
pages.care.profile.resetConfirm              = "Auf Standardwerte zurücksetzen?" / "Reset to defaults?"
pages.care.profile.styleChangeConfirm        = "Alle Intervalle werden auf {{style}}-Standardwerte zurückgesetzt." / "All intervals will be reset to {{style}} defaults."

enums.careStyle.tropical                     = "Tropische Grünpflanze" / "Tropical Foliage"
enums.careStyle.succulent                    = "Sukkulente" / "Succulent"
enums.careStyle.orchid                       = "Orchidee" / "Orchid"
enums.careStyle.calathea                     = "Calathea / Marante" / "Calathea / Prayer Plant"
enums.careStyle.herb_tropical                = "Kräuter (feuchtigkeitsliebend)" / "Herbs (moisture-loving)"
enums.careStyle.mediterranean                = "Mediterrane Pflanze" / "Mediterranean Plant"
enums.careStyle.fern                         = "Farn" / "Fern"
enums.careStyle.cactus                       = "Kaktus" / "Cactus"
enums.careStyle.custom                       = "Benutzerdefiniert" / "Custom"

enums.wateringMethod.soak                    = "Tauchbad" / "Soak"
enums.wateringMethod.drench_and_drain        = "Durchgießen & ablaufen lassen" / "Drench & Drain"
enums.wateringMethod.top_water               = "Von oben gießen" / "Top Watering"
enums.wateringMethod.bottom_water            = "Von unten gießen" / "Bottom Watering"
```

### 5.6 Navigations-Integration (REQ-021)

Der Pflege-Menüpunkt wird in die Navigations-Tiering-Konfiguration integriert.
Er verlinkt auf `/pflege`, das per Redirect auf die Aufgabenwarteschlange
(`/aufgaben/queue`) führt; dort sind die Care-Reminder-Karten über den
Quellen-Filter "Pflege" erreichbar.

| Modus | Navigation | Position |
|-------|-----------|----------|
| Einsteiger | "Pflege" (prominenter Menüpunkt) | Position 3 (nach Dashboard, Meine Pflanzen) |
| Fortgeschritten | "Pflege" | Position 3 |
| Experte | "Pflege & Erinnerungen" (zusätzlich zu "Aufgaben & Workflows") | Position 6 |

Es gibt keine getrennte Pflege-Ansicht mehr: In allen Modi münden sowohl der
"Pflege"- als auch der "Aufgaben"-Menüpunkt in dieselbe gemergte
Aufgabenwarteschlange (REQ-006). Der Quellen-Filter der Warteschlange trennt bei
Bedarf Aufgaben von Pflege-Erinnerungen.

## 6. Akzeptanzkriterien

### Funktional:

- [ ] CareProfile wird automatisch generiert beim ersten Zugriff auf `/plants/{key}/profile`
- [ ] Auto-generiertes Profil nutzt Species-Defaults (BotanicalFamily → care_style Mapping, Fallback über common_names/native_habitat)
- [ ] Alle 9 `care_style`-Presets liefern agrobiologisch sinnvolle Intervall-Werte
- [ ] Gieß-Erinnerungen erscheinen nach Ablauf des konfigurierten Intervalls (saisonal angepasst via `winter_watering_multiplier` in Nov–Feb)
- [ ] Winter-Multiplikator verhindert Überwässerung: Kaktus 3×, Sukkulente 2.5×, Mediterran 2×, Tropical 1.5×, Calathea/Farn 1.3×
- [ ] Dünge-Erinnerungen erscheinen NUR in den konfigurierten Aktivmonaten
- [ ] Ruhephasen: Dashboard, erzeugte Aufgaben und Gießvorschau schalten je Phase genau die Erinnerungen der Tabelle „Ruhephasen" stumm, bei Phasenablauf und bei älteren Wachstumsphasen
- [ ] Beim Eintritt in eine Ruhephase schließt die tägliche Planung offene stumm geschaltete Aufgaben als `SKIPPED`; nach dem Verlassen entstehen die Erinnerungen wieder
- [ ] Umtopf-Erinnerungen erscheinen basierend auf dem Monatsintervall seit letztem Umtopfen
- [ ] Schädlingskontroll-Erinnerungen erscheinen im konfigurierten Intervall
- [ ] Standort-Check-Erinnerungen erscheinen in den konfigurierbaren Monaten (Default: Oktober/März NH, April/September SH, jeweils erste 15 Tage)
- [ ] Standort-Check-Monate sind pro CareProfile über `location_check_months` konfigurierbar (Anpassung an Klimazone)
- [ ] Ein-Tap-Bestätigung markiert den zugehörigen Task als completed
- [x] Snooze verschiebt Aufgabe und vorhandene Benachrichtigung auf max(heute, Fälligkeit) + N; dieselbe Verschiebung am selben Tag wirkt einmal
- [x] Ein Phasenwechsel oder ein gelerntes Intervall terminiert die offene Gießaufgabe samt Benachrichtigung um; von Hand gesetzte und verschobene Termine bleiben
- [ ] Pflege nach einem Snooze schließt die verschobene Aufgabe und lässt genau eine Folgeaufgabe offen, auf jedem Weg
- [ ] Adaptive Learning passt Intervall nach 3 konsistenten Signalen um 1 Tag an
- [ ] Adaptive Learning-Grenze: maximal ±30% Abweichung vom Basis-Intervall
- [ ] Reset-Profile setzt alle Intervalle und gelernten Werte auf Species-Defaults zurück
- [ ] Dashboard zeigt alle fälligen Erinnerungen, sortiert nach Dringlichkeit
- [ ] Dashboard: Überfällige Erinnerungen haben rotes Badge, heutige gelb, kommende grau
- [ ] Care-Style-Wechsel setzt alle Intervalle auf Preset-Werte (mit Bestätigungsdialog)
- [ ] Gieß-Erinnerungen zeigen die artspezifische Gießmethode (`watering_method`) als Anleitungstext an
- [ ] Gieß-Erinnerungen zeigen ggf. einen Wasserqualitäts-Hinweis (`water_quality_hint`) als Tooltip an (Calathea, Orchidee, Farn)
- [ ] Umtopf-Erinnerungen zeigen zusätzlich einen Symptom-Check-Hinweis an (Wurzeln aus Ablaufloch, schnelle Austrocknung, verlangsamtes Wachstum)
- [ ] Luftfeuchte-Check-Erinnerungen erscheinen saisonal (Heizperiode Okt–Mär NH) für feuchtigkeitsempfindliche Presets (calathea, fern, tropical)
- [ ] Gießintervall wird in der `acclimatization`-Phase automatisch um Faktor 1.3 verlängert (Wurzeln nach Kauf/Umtopfen noch nicht etabliert)
- [ ] Das Gießintervall folgt dem Vorrang aus §3 (Nutzer, gelernt, Art oder Sorte, Phase, Vorlage); eine Zamioculcas in `active_growth` wird im Bereich ihres Steckbriefs erinnert (14–21 Tage)
- [ ] Ein geändertes Gießintervall ändert die nächste Erinnerung in jeder Phase, die keine Ruhephase ist
- [ ] Pflege-Dashboard und erzeugte Gießaufgabe nennen denselben Tag
- [ ] Pflanzenseite und Pflegedialog zeigen das geltende Intervall mit seiner Quelle; ein eigener Wert lässt sich auch setzen, wenn er dem angezeigten gleicht
- [ ] Alle Bestätigungen werden als immutable CareConfirmation-Events gespeichert
- [ ] Celery-Beat generiert täglich fehlende Tasks (idempotent, keine Duplikate)
- [ ] **Gießplan-Guard:** WATERING und FERTILIZING Erinnerungen werden unterdrückt für Pflanzen in aktivem Run mit NutrientPlan+WateringSchedule, solange der Plan die Pflanze heute gießt (REQ-004 §4.7, #3450). Offene, automatisch erzeugte Gieß- und Düngeaufgaben dieser Pflanzen werden als `skipped` geschlossen; eigene, begonnene, wieder geöffnete und wiederkehrende Aufgaben bleiben offen
- [ ] **Gießplan-Guard Granularität:** Nur WATERING und FERTILIZING werden unterdrückt — repotting, pest_check, location_check, humidity_check bleiben aktiv
- [ ] **CareConfirmation-Interop:** Gießplan-Bestätigung (REQ-014 confirm/quick-confirm) erzeugt CareConfirmation für adaptive Learning
- [ ] **CareConfirmation-Interop nur bei CareProfile:** CareConfirmation wird nur erzeugt wenn die Pflanze ein bestehendes CareProfile hat
- [ ] i18n: Alle Texte in DE und EN verfügbar

### Technisch:

- [ ] Erinnerungen werden als reguläre `Task`-Objekte gespeichert (`category='care_reminder'`)
- [ ] Keine Duplizierung des Task-Stores — vollständige Integration mit REQ-006
- [ ] CareProfile 1:1 Beziehung zu PlantInstance (UNIQUE Index auf `has_care_profile._from`)
- [ ] CareConfirmation ist immutable (Insert-only, kein Update/Delete)
- [ ] Dashboard-API < 200ms Antwortzeit für 50 Pflanzen (Index-basierte Abfragen)
- [ ] Optimistic Updates im Frontend für Confirm/Snooze
- [ ] Redux Slice mit camelCase-Konvention (Frontend) ↔ snake_case (API)
- [ ] Slider-Komponenten für Intervall-Anpassung (nicht Zahlenfelder)
- [ ] Celery-Beat Task ist idempotent (Duplikat-Prüfung vor Task-Erstellung)
- [ ] Alle neuen Collections/Edges sind im `kamerplanter_graph` registriert

## 7. Authentifizierung & Autorisierung

> **Hinweis (SEC-H-001):** Dieser Abschnitt wurde nachträglich ergänzt, um die Auth-Anforderungen
> gemäß REQ-023 (Authentifizierung) und REQ-024 (Mandantenverwaltung) zu dokumentieren.

**Standardregel:** Alle Endpunkte dieses Dokuments erfordern Anmeldung und Mitgliedschaft im
adressierten Mandanten, sofern nicht anders angegeben.

> **Vokabular:** Diese Tabelle folgt dem verbindlichen Schema aus **REQ-049 §3.3** und wurde nach
> den Migrationsregeln aus **REQ-049 §3.4** umgeschrieben. Die früheren Werte `Mitglied` und
> `Admin` sind dort ausdrücklich **verboten**: `Mitglied` umfasst den Beobachter und erlaubte in
> der Spalte „Schreiben" jeder Zeile dem Beobachter das Schreiben — im Widerspruch zu REQ-024.
> `Admin` stand überwiegend für „darf löschen" (jetzt **Nur Leitung**) und an den übrigen Stellen
> für Mandantenverwaltung (**Verwaltung**), technische Konfiguration (**Technik**) oder globale
> Stammdaten (**Plattform-Admin**). Die Spalte „Schreiben" ist nach §3.3 in **Anlegen** und
> **Ändern** aufgeteilt. Bei Widerspruch gilt REQ-049.

| Ressource | Lesen | Anlegen | Ändern | Löschen | Sonderaktionen |
|-----------|-------|---------|--------|---------|----------------|
| Pflege-Dashboard | Alle Rollen | — | — | — | Aggregierte Ansicht |
| Pflegepläne (pro Pflanze) | Alle Rollen | **Nur Leitung** | Ab Gärtner (bestätigen, verschieben) | Nur Leitung | Ein Pflegeprofil ist eine **Vorlage**, keine Beobachtung — Anlegen ist Leitung (REQ-024 §1a.1), Bestätigen und Verschieben ab Gärtner |
| Erinnerungen (pro Pflanze) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |

## 8. Abhängigkeiten

| REQ/NFR | Art | Beschreibung |
|---------|-----|-------------|
| REQ-047 | Erweitert von | Saison- & Überwinterungs-Automatik: materialisiert das `OverwinteringProfile` automatisch, verlagert die Winter-/Frühlings-Erinnerungen auf SeasonState-Übergänge (Monatsfelder = Fallback), schaltet den Dormancy-Care-Modus im CareProfile und ergänzt `dormancy_health_check`/`quarter_climate_check`. Kern-Querbezug der Überwinterungs-Überarbeitung. |
| REQ-006 | Nutzt | Task/TaskService/TaskRepository — alle Erinnerungen als Tasks gespeichert; Abschluss über den einen Übergang (ADR-008 Grenze 4, REQ-006 v3.5) |
| REQ-053 | Verweist | §12 Beetpflege / §13 Pflegehistorie: `care_events` als Protokoll des Task-Abschlusses (GP-FR-083); `care_confirmation` → `care_event` (GP-FR-106, SHOULD) |
| ADR-008 | Einhält | Zuständigkeitsgrenzen 1–4 (§3 „0. Zuständigkeitsgrenzen"); Accepted 2026-10-15 |
| REQ-001 | Liest | Species + BotanicalFamily für CareProfile-Auto-Generierung (care_style-Mapping) |
| REQ-003 | Liest | PlantInstance.current_phase für Dünge-Guard (Dormanz-Check) + RequirementProfile für Species-Defaults; `dormancy`-GrowthPhase + `LifecycleConfig.dormancy_required` + `chill_hours_accumulated` für die Winter-Pfad-Konsistenz (Invariante D5) <!-- Spec-Audit 2026-07-02 D5 --> |
| REQ-039 | Liest | Winterhärtezone des Standorts + `evaluate_winter_hardiness` (Ampel) als Ableitungsbasis für den Winter-Pfad (Invariante D5) und die Winterhärte-Ampel <!-- Spec-Audit 2026-07-02 D5 --> |
| REQ-020 | Liest | Zimmerpflanzen-Phasen (acclimatization, active_growth, maintenance, repotting_recovery) für die Ruhephasen-Regel |
| REQ-021 | Erweitert | Einsteiger-Pflegekarte: "Nächste Aktion"-Zeile + Navigations-Tiering |
| REQ-004 | Liest | NutrientPlan.watering_schedule für Gießplan-Guard (Duplikat-Vermeidung: Pflanzen mit aktivem Schedule erhalten keine WATERING/FERTILIZING Reminders) |
| REQ-013 | Liest | PlantingRun + run_contains-Edge für Gießplan-Guard (Prüfung ob Pflanze in aktivem Run mit NutrientPlan ist) |
| REQ-014 | Muster + Aufrufer | Celery-Beat-Pattern (tägliche Task-Generierung analog `tank_maintenance_check`); **Aufrufer:** WateringEventService ruft `create_watering_plan_confirmation` auf bei Gießplan-Bestätigung |
| NFR-001 | Einhält | 5-Layer-Architektur (API → Service → Engine → Repository → ArangoDB) |
| NFR-003 | Einhält | Source Code in English, Dokumentation in German |
| NFR-006 | Einhält | Fehlerbehandlung mit strukturierten HTTP-Statuscodes |
| NFR-010 | Erweitert | CRUD-Masken für CareProfile mit Validierung (siehe CRUD-Ausnahmen unten) |

### NFR-010 CRUD-Ausnahmen

Die folgenden Entitäten weichen begründet von der NFR-010-Vorgabe "Jede Domänenentität MUSS Delete unterstützen" ab:

| Entität | Create | Read | Update | Delete | Begründung |
|---------|--------|------|--------|--------|------------|
| CareProfile | Auto (get_or_create) | GET `/plants/{key}/profile` | PATCH `/plants/{key}/profile` | Nein — `reset-profile` stattdessen | 1:1-Beziehung zu PlantInstance; Löschen würde sofort Neuanlage erzwingen. Reset auf Species-Defaults ist die fachlich korrekte Alternative. |
| CareConfirmation | POST `/plants/{key}/confirm` | GET (via Dashboard-Aggregation) | Nein | Nein | Immutables Event-Log (Audit-Trail). Nachträgliche Änderung würde Adaptive-Learning-Integrität gefährden. |
