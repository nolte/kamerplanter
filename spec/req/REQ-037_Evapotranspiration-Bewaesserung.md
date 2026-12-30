# Spezifikation: REQ-037 - Evapotranspiration & bedarfsgerechte Bewässerung

```yaml
ID: REQ-037
Titel: Evapotranspiration (ET₀/ETc) & bedarfsgerechte Bewässerungsberechnung
Kategorie: Bewässerung & Düngung
Fokus: Beides
Technologie: Python 3.14+, PyETo, FastAPI, ArangoDB, Celery, React, TypeScript, MUI
Status: Entwurf
Version: 1.10 (Aufgabe für den ganzen Run auch bei Plänen mit Kanälen, #3450); 1.9 (reine Gießaufgaben aus dem Gießplan eines Runs werden ebenfalls verschoben, ein Kanal mit CalMag nicht; F-30, #3266); 1.8 (Gieß-Erinnerung verschieben statt unterdrücken: Rechnung ohne vorhergesagten Regen, Zieldatum, Zurückholen, morgendliche Kette mit Zeitgrenze; F-30, #3266); 1.7 (Wasserbilanz-Widget auf der Standort-Detailseite mit Lese-Endpunkt, Hinweis bei Abweichung von Messung und Prognose, Balkon als Standorttyp nachgezogen; F-31, #3002); 1.6 (Bodenwasser-Bilanz: Speicher je Run mit Kapazitätskette, Bedarfsschwelle, Regenexposition, Gießen als Zufluss, Vorausrechnung über den Prognosehorizont, Rückfall auf die Tagesbilanz mit gemessenem Regen; Szenario 4 neu gefasst; F-29, #3002); 1.5 (Pflanzentyp an der Art, Zuordnung Kernrolle → Saisonstufe, Rechenregel der Spätstufe, Geltungsbereich der Typ-Tabelle, `kc_source` und Vermerke am Bedarfsdatensatz; F-36, #3002); 1.4 (Kc-Tabelle nach FAO-56 Tab. 12 mit Fundstelle je Zeile, Code folgt der Tabelle; #3160); 1.3 (Bewässerungsbedarf nach jedem erfolgreichen Wetterabruf und täglich um 06:40; #2934); 1.2 (Abschnitt Autorisierung nach REQ-049 §3.3, gegen den Code gemessen; #2121); 1.1
Abhängigkeit: REQ-004 (Dünge-Logik), REQ-005 (Hybrid-Sensorik/Wetter), REQ-022 (Pflegeerinnerungen), REQ-002 (Standort), REQ-019 (Substrat)
```

## Versionshistorie

| Version | Datum | Änderung |
|---------|-------|----------|
| 1.0 | 2026-06-19 | Initialer Entwurf — Integration von PyETo (awesome-agriculture). Berechnung der Referenz-Evapotranspiration ET₀ → ETc → Netto-Gießbedarf für Freiland- und Gewächshaus-Standorte. |
| 1.1 | 2026-06-20 | Lizenz-Schärfung: aquacropeto (BSD-3) als Dependency, pyTSEB (GPL-3.0) als Dependency ausgeschlossen |
| 1.10 | 2026-12-30 | **#3450:** §3.4 nennt die Aufgabe für den ganzen Run, die es seit REQ-004 v3.12 auch bei Plänen mit Kanälen ohne eigenen Gießplan gibt; der Override eines Eintrags mit `top_dress` oder `foliar` zählt als Düngegabe. |
| 1.9 | 2026-12-26 | **F-30 acceptance-8 (#3266), Betreiberentscheidung vom 2026-12-26:** §3.4 gilt auch für die Gießaufgaben aus dem Gießplan eines Runs, wenn sie reine Wassergaben sind. Ein Kanal, den die Dosierung automatisch mit CalMag versorgt, ist keine reine Wassergabe und läuft wie geplant. Beschrieben sind das Merkmal, die eine Aufgabe je Kanal am Zieltag und das Verhalten des Erzeugers. §4 und Definition of Done nachgezogen. |
| 1.8 | 2026-12-26 | **F-30 (#3266, #3002):** §3.4 neu gefasst: Zeigt die Bilanz keinen Bedarf, wird die offene Gieß-Erinnerung verschoben statt unterdrückt. Beschrieben sind die Rechnung ohne vorhergesagten Regen, das Zieldatum, der Vermerk, das Zurückholen (UTC-Tag) und die Abgrenzung zu Schlummern und adaptivem Lernen. §2.2: drei Felder `deferral_*` am Datensatz des laufenden Tages. §3.3: Verschiebung nach jeder Bedarfsberechnung und die morgendliche Kette mit Zeitgrenze; der Verweis auf die nicht vorhandene Funktion `apply_irrigation_demand()` ist berichtigt. §4, §6, Autorisierung, Szenario 3 und Definition of Done nachgezogen. Die Gießaufgaben aus dem Gießplan eines Runs (F-30 acceptance-8) sind noch nicht enthalten. |
| 1.7 | 2026-12-26 | **F-31 (#3002):** Das Widget „Wasserbilanz“ und sein Lese-Endpunkt sind beschrieben, wie sie gebaut sind. §4: Ort (Standort-Detailseite; kein Dashboard-Widget), Inhalt je Run und Tag (Speicherstand, Folgetage, Herkunft des Regens, „nicht angerechnet“, Grund im Rückfall), Leerzustand und der Hinweis ab 10 mm Abweichung zwischen gemessenem und vorhergesagtem Regen des Vortags mit der Regel, welcher Prognosestand gilt; i18n-Schlüssel nachgezogen. Autorisierung: `GET /sites/{site_key}/water-balance` für alle Mitglieder (bisher „Kein eigener Endpunkt“). Balkon als wetterrelevanter Standorttyp in §1, §2.2, §6 und der Definition of Done (§3.3 nennt ihn seit 1.6). Am Modell und an der Berechnung ändert sich nichts. |
| 1.6 | 2026-12-11 | **F-29 (#3002):** Der Gießbedarf ist eine mehrtägige Bodenwasser-Bilanz, wo der Ort des Runs eine Speicherkapazität hat; sonst bleibt die Tagesbilanz (Rückfall). Modell und Parameter nach dem agrarbiologischen Review `spec/analysis/agrobiology-soil-water-balance-review-3002.md` (§1, §6, §7), vom Betreiber am 2026-12-10 bestätigt. Neu in §3.1 („Bodenwasser-Bilanz“): Tagesschritt mit Überlauf, Wurzeltiefe (höchstens 30 cm; ohne Art-Wert 30 cm und `height_m` als Obergrenze der Fülltiefe eines Hochbeets, Betreiberentscheidungen 2026-12-11), Kapazitätskette Substrat × Fülltiefe (nur Hochbeete) → Bodenart (Tabelle der nutzbaren Feldkapazität, „aus Spannen“) → Standardwert des Standorts → Rückfall mit genau einem Grund, Bedarfsschwelle 0,40 × Kapazität, Regenexposition (Gewächshaus und Balkon zählen nicht, je Ort überschreibbar), Ausschluss erdloser Kultur, Gießen als Zufluss, Anfangsfüllstand und Lücken, Neuberechnung des Vortags-Endstands bei jeder Berechnung. Die Regel „über 5 mm zählen 80 %“ ist als **hauseigene Regel ohne Quelle** benannt (bisher fälschlich „FAO-Faustregel“; Review §7 Nr. 5 und Nr. 13) und gilt nur noch im Rückfall; im Speicher zählt Regen ungekürzt, der Überlauf begrenzt. Der Rückfall rechnet mit dem gemessenen Regen des Vortags plus dem Regen des laufenden Tages (Abweichung von Parameter 13 des Reviews, Betreiberentscheidung 2026-12-10). Neu in §2.2: Stufe, Rückfall-Grund, Kapazität, Wurzeltiefe, Speicherstand, Regen-Eingänge je Tag mit Herkunft, Gieß-Gutschrift, Vermerke, Folgetage (`is_lookahead`) und `first_demand_date`. Neu in §3.3: Vorausrechnung über `IRRIGATION_DEMAND_HORIZON_DAYS` (3) mit dem Kc des laufenden Tages, aufrufbarer Rechenschritt. Der Deckel der Einzelgabe durch `water_holding_capacity_mm` ist abgelöst; Szenario 4 (§7) ist neu gefasst, Szenarien 8 bis 13 sind neu. §6: REQ-019 liefert `easily_available_water_percent`, nicht `water_holding_capacity_percent`. Autorisierung: Standardwert der Speicherkapazität am Standort und Regen-Überschreibung je Ort nur Leitung. |
| 1.5 | 2026-12-11 | **F-36 (#3002, #3160):** Die Stufe Pflanzentyp der Kaskade ist angebunden. Die Art trägt das optionale Feld `kc_plant_type` (§2.1); leer heißt „keiner passt“ ebenso wie „nicht gepflegt“. Drei neue Zeilen in der Kc-Tabelle, an FAO-56 Tabelle 12 abgelesen: `cucurbits` (Gruppenzeile c, 0.50 / 1.00 / 0.80), `legumes` (Zeile „Beans, green“, 0.50 / 1.05 / 0.90, Betreiberentscheidung 2026-12-11) und `strawberry` (Zeile „Strawberries“, 0.40 / 0.85 / 0.75). Neu in §2.1: die Zuordnung Kernrolle der Wachstumsphase → Saisonstufe als Vertragstabelle, Ruhephasen ohne Stufe, die Rechenregel der Spätstufe ((`mid` + `late`) / 2; die Tabelle behält den Endwert) und die Regel für fehlende oder unbekannte Phasen (`mid` mit Vermerk). Neu in §2.2: `kc_source` und das Vermerk-Feld `kc_notes` am Bedarfsdatensatz. Neu in §3.2: der Geltungsbereich der Typ-Tabelle (wetterrelevante Standorttypen, nicht an Zelt-Orten; Gefäße mit Vermerk). Kein Tabellenwert der Version 1.4 ist geändert; die Zeilen ohne Quelle bleiben unbelegt. Die Sätze der Version 1.4, nach denen der Task die Typ-Tabelle nicht erreicht, sind damit überholt. |
| 1.4 | 2026-12-10 | **#3160:** Die Kc-Tabelle in §2.1 ist der Vertrag (Betreiberentscheidung 2026-11-27), der Code folgt ihr. Werte nach FAO-56 Tabelle 12, je Zeile mit Fundstelle; Zeilen ohne Fundstelle (`herb`, `cannabis`, `shrub`, `green_manure`) sind als unbelegter Default markiert. Geändert: `vegetable_root` `mid` 1.05 → 1.10, `berry` 0.5 / 1.05 / 0.85 → 0.30 / 1.05 / 0.50, `lawn` `mid` 1.00 → 0.95, `tree` 0.45 / 0.95 / 0.70 → 0.50 / 1.20 / 0.95 (Unterzeile mit Bodenbegrünung, Betreiberentscheidung 2026-12-10). Keine dieser Änderungen erreicht der Task heute: Die Stufe Pflanzentyp der Kaskade (§3.2) wird in der Produktion erst erreicht, wenn die Art einen Pflanzentyp trägt und die Zuordnung Wachstumsphase → Saisonstufe entschieden ist; diese Anbindung ist mit R-27 / F-29 (Bodenwasserbilanz) geplant. Die Kategorie `herb` rechnet unverändert mit dem Kategorie-Rückfall 0.90. Die Doppelzeilen `berry` / `shrub` und `lawn` / `green_manure` sind getrennt. Neu beschrieben: der Rückfall je `plant_category`, den der Code schon hatte, und in §3.2 die Saisonstufe als Parameter mit Default `mid` (Zuordnung Phase → Stufe nicht entschieden). |
| 1.3 | 2026-11-22 | **#2934:** Der Wetterabruf (REQ-046 §3.6a) reiht `compute_irrigation_demand` nach jedem erfolgreichen Abruf ein — im Abrufintervall (Minimum 6 h) also bis zu viermal am Tag. Der tägliche Beat um 06:40 UTC bleibt als Sicherheitsnetz (Betreiberentscheidung 2026-11-22): `DEMAND_LOOKBACK_DAYS = 1` braucht für jeden Tag einen Wert, auch wenn das Intervall über 24 Stunden liegt oder die Dienste ausfallen. Der Upsert je Standort, Durchlauf und Tag hält das idempotent. |
| 1.2 | 2026-10-05 | **#2121 (MT-025):** Abschnitt „Autorisierung“ nach REQ-049 §3.3 ergänzt, gegen den Code gemessen: `irrigation_demands` hat keinen Endpunkt, schreibt nur der Celery-Task, gelesen wird über die Pflegeerinnerungen. |

## 1. Business Case

### User Stories

- **Als Freiland-Gärtner** möchte ich, dass meine Gießerinnerungen den tatsächlichen Wasserbedarf meiner Beete aus Wetter- und Standortdaten berechnen, **damit** ich nicht stur alle 3 Tage gieße, obwohl es geregnet hat oder eine Hitzewelle den Bedarf verdoppelt.
- **Als Gewächshaus-Betreiber** möchte ich pro Kultur und Wachstumsphase einen realistischen Tageswasserbedarf (Liter pro m²) sehen, **damit** ich meine Bewässerung dimensionieren und Wasser sparen kann.
- **Als ambitionierter Hobbygärtner** möchte ich eine Wasserbilanz pro Standort sehen (Verdunstung minus Niederschlag), **damit** ich verstehe, warum das System eine Gießerinnerung verschiebt oder verschärft.
- **Als Experten-Nutzer** möchte ich den Kulturkoeffizienten (Kc) pro Art und Phase überschreiben können, **damit** die Berechnung zu meinen spezifischen Sorten und meinem Mikroklima passt.
- **Als Sparsamer** möchte ich, dass mir höchstens so viel Wasser empfohlen wird, wie im Wurzelraum-Speicher meines Beets fehlt (die Entleerung des Speichers, nie mehr als seine Kapazität), und dass Regen und Gießen der letzten Tage dabei mitzählen, **damit** mir nicht mehr Wasser empfohlen wird, als der Boden überhaupt speichern kann.

### Was ist PyETo und welche Lücke schließt es?

**PyETo** ist eine kleine, fokussierte Python-Bibliothek zur Berechnung der **Referenz-Evapotranspiration ET₀** (auch potenzielle Evapotranspiration / PET) aus meteorologischen Standarddaten. Sie implementiert drei etablierte agrarwissenschaftliche Verfahren:

- **FAO-56 Penman-Monteith** (Allen et al., 1998) — der internationale Referenzstandard; benötigt Temperatur, Luftfeuchte, Windgeschwindigkeit und Strahlung.
- **Hargreaves** (Hargreaves & Samani, 1982/1985) — robuster Fallback, der nur Min-/Max-Temperatur und extraterrestrische Strahlung (aus Breitengrad + Tag des Jahres) benötigt.
- **Thornthwaite** (1948) — rein temperaturbasiert, monatliche Auflösung (für unsere Zwecke nur als grober Notnagel relevant).

Die **Evapotranspiration** ist die Summe aus Bodenverdunstung und Pflanzentranspiration — also der reale Wasserverlust eines Bestands an die Atmosphäre. Aus ET₀ wird über den **Kulturkoeffizienten Kc** (crop coefficient, pro Art und Wachstumsphase) die **kulturspezifische Evapotranspiration ETc = ET₀ × Kc** berechnet. Der **Netto-Gießbedarf** ergibt sich seit Version 1.6 aus einer Bodenwasser-Bilanz über mehrere Tage (Speicher des Wurzelraums: Regen und Gießen füllen ihn bis zu seiner Kapazität, ETc zehrt ihn auf, §3.1); wo der Ort keine Speicherkapazität hat, bleibt die Tagesbilanz `ETc − effektiver Niederschlag`.

**Geschlossene Lücke:** REQ-004 (Dünge-/Bewässerungs-Logik) und REQ-022 (Pflegeerinnerungen) arbeiten heute mit **festen Gießintervallen** (z. B. `watering_interval_days`) plus saisonalen Multiplikatoren. Es fehlt eine **physikalisch fundierte Bedarfsberechnung** für Freiland- und Gewächshaus-Kulturen. REQ-037 schließt diese Lücke: Es nutzt die in REQ-005 bereits beschafften `weather_forecasts` als **Input** und speist die berechnete Wasserbilanz **zurück** in die adaptiven Gießerinnerungen (REQ-022) und die Aufgabenplanung (REQ-006).

**Abgrenzung Indoor vs. Outdoor:** ET₀ ist primär **outdoor-relevant** (und für Gewächshäuser mit Wetterbezug bedingt nutzbar). Für reine **Indoor-Kulturen** ohne Wetterdaten ist die Penman-Monteith-/Hargreaves-Berechnung nicht sinnvoll — dort bleibt die Transpirations-/VPD-basierte Logik aus REQ-005 (`vpd`, Leaf-VPD) bzw. das feste Intervall aus REQ-022 maßgeblich. REQ-037 ist deshalb **nur für `Site.type ∈ {'outdoor', 'greenhouse', 'balcony'}`** aktiv, die wetterrelevanten Standorttypen (`WEATHER_RELEVANT_SITE_TYPES`).

### Projekt-Steckbrief

| Eigenschaft | Wert |
|-------------|------|
| Name | PyETo |
| Autor | Mark Richards (GitHub: `woodcrafty`) |
| Repo-URL | https://github.com/woodcrafty/PyETo |
| Doku | https://pyeto.readthedocs.io/ (Release 0.2, 2022-07-29) |
| Lizenz | BSD 3-Clause ("New"/"Revised") |
| Sprache | Python (deklariert: 2.7, 3.4–3.8, PyPy) |
| Typ | Bibliothek (reine Berechnung, keine externen Calls) |
| Methoden | FAO-56 Penman-Monteith, Hargreaves, Thornthwaite |
| Reifegrad / Wartungsstand | **Pre-alpha**, **nicht auf PyPI**, letzter dokumentierter Stand 2022 — klein und stabil, aber nicht aktiv gepflegt |
| Rolle in REQ-037 | **Nur Upstream-Vorlage** (BSD-3-Clause) — keine Dependency, da nicht pip-installierbar; siehe Fork `aquacropeto` |

**Empfohlene Dependency — installierbarer Fork (PyPI `aquacropeto`):**

| Eigenschaft | Wert |
|-------------|------|
| Name (Projekt) | aquacrop-eto (Fork von PyETo, AquaCrop-Projekt) |
| PyPI-Paketname | **`aquacropeto`** (ohne Bindestrich) → `pip install aquacropeto` |
| Repo-URL | https://github.com/aquacropos/aquacrop-eto |
| Lizenz | BSD 3-Clause (Copyright-Notice „Mark Richards" aus PyETo erhalten) |
| Letztes Release | 2022 — funktionsfähig, aber nicht aktiv weiterentwickelt |
| Status | API-kompatibler Fork von PyETo, identische Kernmethoden (`fao56_penman_monteith`, `hargreaves`) + Hilfsfunktionen zur Schätzung fehlender Wetterparameter |

> **Caveat / Entscheidung:** Das Original-PyETo ist **pre-alpha, nicht pip-installierbar und seit 2022 inaktiv** — für Python 3.14 und einen produktiven Stack ist es ungeeignet. REQ-037 verwendet daher den **API-kompatiblen Fork** als pip-Dependency. Der installierbare Fork heißt auf PyPI **`aquacropeto`** (ohne Bindestrich, `pip install aquacropeto`), Lizenz BSD-3-Clause, gleiche Funktionen `fao56_penman_monteith`, `hargreaves` plus Strahlungs-/Hilfsfunktionen. Im weiteren Dokument steht "PyETo" stellvertretend für diese kompatible Engine. **Vor Produktiveinsatz** ist wegen des letzten Releases (2022) die **Python-3.14-Kompatibilität zu prüfen**; falls inkompatibel, ist der Source **vendored** einzubinden, wobei die **Copyright-Notice „Mark Richards" zu erhalten** ist (BSD-3-Clause-Pflicht). Verifizierte Lizenzbewertung: `spec/analysis/awesome-agriculture-lizenz-und-nutzungsanalyse.md`.
>
> 🔴 **`pyTSEB` (Two-Source Energy Balance, thermisches Remote-Sensing) ist verifiziert GPL-3.0-or-later (starkes Copyleft) und damit als Dependency tabu:** Ein Import würde die MIT-lizenzierte, öffentlich verteilte Kamerplanter-Codebasis auf GPL zwingen (Outbound-Inkompatibilität). pyTSEB wird daher **nicht** als Dependency eingebunden. Falls die TSEB-Methodik je benötigt wird, gibt es nur zwei zulässige Wege: das Konzept eigenständig nachbauen **oder** pyTSEB strikt prozessgetrennt als eigenen Microservice betreiben (kein Code-Import). Siehe `spec/analysis/awesome-agriculture-lizenz-und-nutzungsanalyse.md`.

**Lizenz-Übersicht der ET-Optionen:**

| Paket | Lizenz | Bezugsquelle | Rolle in REQ-037 |
|-------|--------|--------------|------------------|
| **`aquacropeto`** | BSD-3-Clause | PyPI (`pip install aquacropeto`), Release 2022 | **Empfohlene Dependency** — Py-3.14-Kompatibilität vor Produktiveinsatz prüfen, sonst vendored (Copyright „Mark Richards" erhalten) |
| PyETo (Upstream) | BSD-3-Clause | nur GitHub `woodcrafty/PyETo`, pre-alpha, **kein PyPI** | Vorlage / Referenz — keine Dependency |
| `evapotranspiration` | MIT | PyPI, Beta (2020) | Höchstens **Fallback**, falls `aquacropeto` ausfällt |
| **`pyTSEB`** | **GPL-3.0-or-later** | — | 🔴 **MEIDEN als Dependency** (Copyleft, unvereinbar mit MIT-Outbound) — nur eigenständiger Nachbau ODER prozessgetrennter Microservice |

Quelle der Bewertung: `spec/analysis/awesome-agriculture-lizenz-und-nutzungsanalyse.md`.

## 2. Datenmodell-Erweiterung (ArangoDB)

### 2.1 Kulturkoeffizient (Kc) — Erweiterung `GrowthPhase` / `Species`

Der Kc-Wert hängt von Art **und** Wachstumsphase ab. Primär wird er pro `GrowthPhase` gepflegt (feingranular), mit einem Default aus einer art-/typbasierten Kc-Tabelle, falls kein expliziter Wert gesetzt ist.

```python
from pydantic import BaseModel, Field
from typing import Optional

class GrowthPhaseEtExtension(BaseModel):
    """Felder, die REQ-037 zur bestehenden GrowthPhase (REQ-003) ergänzt."""

    crop_coefficient_kc: Optional[float] = Field(
        default=None,
        ge=0.1,
        le=1.5,
        description=(
            "Kulturkoeffizient Kc dieser Phase (FAO-56). "
            "ETc = ET0 * Kc. None => Fallback auf KC_DEFAULTS pro plant_type. "
            "Typisch: Keimung/Initial 0.3-0.5, vegetativ/Entwicklung 0.7-1.0, "
            "Voll-/Bluetephase 1.0-1.2, Reife/Spaetphase 0.6-0.9."
        ),
    )
    kc_source: Optional[str] = Field(
        default=None,
        description="Herkunft des Kc-Werts: 'fao56_default', 'species_table', 'user_override'.",
    )
```

```python
class SpeciesEtExtension(BaseModel):
    """Optionaler Art-Default, falls keine Phase einen Kc setzt."""

    default_crop_coefficient_kc: Optional[float] = Field(
        default=None, ge=0.1, le=1.5,
        description="Art-weiter Kc-Default (mid-season). Niedrigere Prioritaet als GrowthPhase.crop_coefficient_kc.",
    )
    kc_plant_type: Optional[KcPlantType] = Field(
        default=None,
        description=(
            "Pflanzentyp der Kc-Tabelle (KC_DEFAULTS). Optional: leer steht fuer 'keiner passt' "
            "ebenso wie fuer 'nicht gepflegt'; einen eigenen Wert dafuer gibt es nicht. "
            "Ohne Pflanzentyp rechnet die Art mit dem Rueckfall ihrer Pflanzenkategorie."
        ),
    )
```

**Pflanzentyp an der Art (`Species.kc_plant_type`).** Zulässig sind genau die dreizehn Schlüssel der Kc-Tabelle unten; einen zulässigen Wert ohne Tabellenzeile gibt es nicht. Das Feld ist optional und lässt sich über die Arten-API setzen und wieder leeren: Ein Aufruf, der es ausdrücklich leert (`null`), entfernt den Typ; ein Aufruf, der es nicht nennt, lässt ihn unverändert; ein unbekannter Wert wird mit 422 abgelehnt. Quelle des Werts ist der Steckbrief der Art (`spec/knowledge/plants/*.md`, Zeile „Pflanzentyp“, KA-Feld `species.kc_plant_type`); die Seed-Daten tragen genau diesen Wert. Für eine globale Katalog-Art führt damit der Steckbrief: Die Seed-Daten werden bei jedem Start angewendet und schreiben einen im Steckbrief genannten Typ über einen abweichenden; ein über die API gesetzter oder geleerter Typ einer solchen Art gilt deshalb nur bis zum nächsten Start und wird dauerhaft im Steckbrief geändert. Die eigene Art eines Mandanten berührt der Seed nie; ihr Typ bleibt, wie er gesetzt wurde. Der Pflanzentyp ist kein Ersatz für die orthogonalen Klassifikationsfelder der Art (`plant_category`, `growth_habit`, `harvested_part`): Er benennt allein die Zeile der Kc-Tabelle, mit der die Art rechnet, und wird aus keinem dieser Felder abgeleitet.

**Kc-Default-Tabelle (`KC_DEFAULTS`)** — Richtwerte je Pflanzentyp (`KcPlantType`) und Saisonstufe (`KcStage`: `initial`, `mid`, `late`). Die Tabelle ist der Vertrag; `app/domain/calculators/crop_coefficient.py` bildet sie Zeile für Zeile ab, und ein Test hält beide gleich (#3160). Sie dient nur als Rückfall und soll je Art und Phase verfeinert werden.

Die Werte stammen aus FAO-56, Tabelle 12 (Allen, Pereira, Raes, Smith 1998, Kapitel 6: zeitlich gemittelter Kc für gut versorgte Bestände in subhumidem Klima, RHmin ≈ 45 %, u2 ≈ 2 m/s). Die Spalte „Quelle“ nennt die Zeile der Tabelle 12; bei Unterzeilen ist die Fundstelle aus Gruppenüberschrift, Zeile und Unterzeile zusammengesetzt („Gruppe: Zeile - Unterzeile“) und steht so nicht wörtlich in FAO-56. Eine Zeile ohne Fundstelle ist ein **unbelegter Default**: Der Wert hat keine Quelle und gilt, bis eine gefunden ist (Regel E-10).

| `plant_type` | `initial` | `mid` | `late` | Quelle |
|--------------|-----------|-------|--------|--------|
| `vegetable_leafy` (Salat, Kohl) | 0.70 | 1.05 | 0.95 | FAO-56 Tab. 12: „a. Small Vegetables“ |
| `vegetable_fruit` (Tomate, Paprika, Aubergine) | 0.60 | 1.15 | 0.80 | FAO-56 Tab. 12: „b. Vegetables - Solanum Family (Solanaceae)“ |
| `vegetable_root` (Rote Bete, Pastinake, Rübe) | 0.50 | 1.10 | 0.95 | FAO-56 Tab. 12: „d. Roots and Tubers“ |
| `herb` (Kräuter) | 0.50 | 0.95 | 0.90 | unbelegter Default |
| `cannabis` | 0.40 | 1.10 | 0.90 | unbelegter Default |
| `berry` (Beerensträucher) | 0.30 | 1.05 | 0.50 | FAO-56 Tab. 12: „m. Grapes and Berries: Berries (bushes)“ |
| `shrub` (Ziersträucher) | 0.50 | 1.05 | 0.85 | unbelegter Default |
| `tree` (Kernobst, Kirsche) | 0.50 | 1.20 | 0.95 | FAO-56 Tab. 12: „n. Fruit Trees: Apples, Cherries, Pears - active ground cover, killing frost“ |
| `lawn` (Rasen) | 0.90 | 0.95 | 0.95 | FAO-56 Tab. 12: „j. Forages: Turf grass - cool season“ |
| `green_manure` (Gründüngung) | 0.90 | 1.00 | 0.95 | unbelegter Default |
| `cucurbits` (Gurke, Zucchini, Kürbis, Melone) | 0.50 | 1.00 | 0.80 | FAO-56 Tab. 12: „c. Vegetables - Cucumber Family (Cucurbitaceae)“ |
| `legumes` (Bohne, Erbse, Dicke Bohne) | 0.50 | 1.05 | 0.90 | FAO-56 Tab. 12: „e. Legumes (Leguminosae): Beans, green“ |
| `strawberry` (Erdbeere) | 0.40 | 0.85 | 0.75 | FAO-56 Tab. 12: „f. Perennial Vegetables (with winter dormancy and initially bare or mulched soil): Strawberries“ |

Hinweise zu einzelnen Zeilen:

- **Gruppenzeile und Einzelkultur.** `vegetable_leafy`, `vegetable_fruit` und `vegetable_root` tragen die Werte der Gruppenzeile. Einzelne Kulturen weichen in Tabelle 12 davon ab: Salat und Spinat `mid` 1.00, Radies 0.90 / 0.85, Rote Bete und Pastinake `mid` 1.05, Kartoffel 1.15 / 0.75, Paprika und Aubergine `mid` 1.05 / `late` 0.90. Die Möhre steht in Tabelle 12 unter „a. Small Vegetables“ (0.70 / 1.05 / 0.95), nicht unter den Wurzelgemüsen; ihr Kc folgt damit der Zeile von `vegetable_leafy`, nicht der von `vegetable_root` (`initial` 0.50).
- **`cucurbits`** trägt die Gruppenzeile der Kürbisgewächse, nicht eine Einzelzeile, wie `vegetable_leafy`, `vegetable_fruit` und `vegetable_root` ihre Gruppenzeilen tragen. Einzelne Kulturen weichen ab: Gurke für den Frischmarkt 0.60 / 1.00 / 0.75, Zucchini `mid` 0.95 / `late` 0.75, Wassermelone `initial` 0.40 / `late` 0.75, Cantaloupe-Melone `mid` 0.85 / `late` 0.60, Zuckermelone („Sweet Melons“) `mid` 1.05 / `late` 0.75. An Rankhilfen gezogene Gurken brauchen nach Fußnote 2 in der Hauptsaison 1.15 statt 1.00.
- **`legumes`.** Die Gruppenzeile „e. Legumes (Leguminosae)“ (0.40 / 1.15 / 0.55) mittelt über Frisch- und Trockenernte. Im Hausgarten werden Bohnen, Erbsen und Dicke Bohnen frisch geerntet und stehen bis zur Ernte grün; die Zeile trägt deshalb die Variante „Beans, green“ (Betreiberentscheidung 2026-12-11). Frische Erbsen und Dicke Bohnen stehen in Tabelle 12 mit 0.50 / 1.15 / 1.10 höher; Trockenkulturen (Sojabohne `late` 0.50, Linse `late` 0.30, „Beans, dry and Pulses“ `late` 0.35) fallen am Ende stärker ab, als diese Zeile rechnet. An Stangen gezogene Bohnen brauchen nach Fußnote 2 in der Hauptsaison 1.15 statt 1.05, Erbsen 1.20; eine Korrektur nach Wuchshöhe ist hier nicht beschrieben. Abgrenzung (Festlegung der Planung, nicht FAO-56): `legumes` ist für Hülsenfrüchte bestimmt, die als Gemüse oder Körnerfrucht angebaut werden; Leguminosen, die als Gründüngung stehen (Klee, Lupine, Luzerne), tragen `green_manure`.
- **`strawberry`** trägt die einzige Erdbeerzeile der Tabelle 12; sie steht in der Gruppe „f. Perennial Vegetables“, deren Gruppenzeile (0.50 / 1.00 / 0.80) nicht verwendet wird.
- **`herb`.** Tabelle 12 hat keine Zeile für Kräuter als Gruppe. Die einzige Kräuterzeile ist Minze (0.60 / 1.15 / 1.10); sie ist nicht auf die Gruppe übertragen.
- **`cannabis`.** Tabelle 12 hat keine Zeile; unter „g. Fibre Crops“ stehen Baumwolle, Flachs und Sisal, kein Hanf.
- **`shrub` und `green_manure`** standen bis Version 1.3 mit `berry` und `lawn` in je einer Zeile. Die FAO-Zeilen gelten nur für Beerensträucher und für Rasen; `shrub` und `green_manure` behalten deshalb die bisherigen Werte als unbelegten Default.
- **`tree`.** Die Zeile trägt die Werte der Unterzeile mit Bodenbegrünung („active ground cover, killing frost“). Bis Version 1.3 standen hier die Werte der Unterzeile ohne Bodenbegrünung („no ground cover, killing frost“, 0.45 / 0.95 / 0.70). Welche Unterzeile gilt, hat der Betreiber am 2026-12-10 entschieden: Obstbäume im Hausgarten stehen meist auf Rasen oder Wiese. Der `late`-Wert gilt vor dem Laubfall; danach nennt Fußnote 18 etwa 0.50 bis 0.80 bei aktiv wachsender Bodendecke und etwa 0.20 für kahlen, trockenen Boden oder abgestorbene Bodendecke.
- **`berry`.** Die FAO-Zeile senkt `initial` (0.50 → 0.30) und `late` (0.85 → 0.50) gegenüber Version 1.3 deutlich, also in Richtung weniger Wasser. Wirksam ist das seit Version 1.5: Die Bedarfsberechnung übergibt Pflanzentyp und Saisonstufe (§3.2).
- **`initial`.** Kc ini hängt nach Fußnote 1 der Tabelle 12 vom Benetzungsintervall ab; bei häufiger Benetzung (Beregnung in kurzen Abständen, täglicher Regen) kann er 1.0 bis 1.2 erreichen.
- **`late`.** Tabelle 12 nennt Kc end, den Wert am **Ende** der Spätphase. FAO-56 (Kapitel 6, Gl. 66) lässt Kc in der Spätphase linear von `mid` auf diesen Wert fallen. Wer `late` über die ganze Spätphase konstant ansetzt, unterschätzt den Bedarf an ihrem Anfang. Die Bedarfsberechnung setzt deshalb in der Spätstufe das Mittel aus `mid` und `late` an (siehe „Rechenregel der Spätstufe“ unten); eine Interpolation über die Dauer der Phase ist hier nicht beschrieben.

**Zuordnung Kernrolle → Saisonstufe (`_CORE_TO_KC_STAGE`)** — die Saisonstufe folgt der Kernrolle der Wachstumsphase (`core_phase()` in `app/domain/engines/phase_role_map.py`, REQ-003 §D8), nicht dem Phasennamen. Die Tabelle ist der Vertrag; der Code bildet sie Zeile für Zeile ab, jede der 17 Kernrollen hat genau einen Eintrag, und ein Test hält beide gleich. FAO-56 (Kapitel 6) teilt die Saison in vier Abschnitte nach Bodenbedeckung (Anfang, Entwicklung, Mitte, Spät); welche Wachstumsphase von Kamerplanter in welchen Abschnitt fällt, steht dort nicht. Die Zuordnung ist eine Näherung über die typische Pflanzengröße einer Rolle, keine Ablesung aus FAO-56. Die Spalte „Herkunft“ nennt die Betreiberentscheidung A vom 2026-12-10, mit der die Zuordnung festgelegt wurde (geprüft im agrarbiologischen Review vom 2026-12-11, `spec/analysis/agrobiology-review-req-037-kc-plant-type-stage.md`), oder kennzeichnet den Eintrag als **Festlegung ohne Quelle**: Dort hat die Planung zugeordnet, und kein Abschnitt aus FAO-56 stützt die Zuordnung.

| `core_phase` | Saisonstufe | Herkunft |
|--------------|-------------|----------|
| `germination` | `initial` | Entscheidung A, 2026-12-10 |
| `seedling` | `initial` | Entscheidung A, 2026-12-10 |
| `rooting` | `initial` | Entscheidung A, 2026-12-10 |
| `hardening_off` | `initial` | Entscheidung A, 2026-12-10 |
| `acclimatization` | `initial` | Entscheidung A, 2026-12-10 |
| `repotting_recovery` | `initial` | Entscheidung A, 2026-12-10 |
| `bud_break` | `initial` | Festlegung ohne Quelle |
| `vegetative` | `mid` | Entscheidung A, 2026-12-10 |
| `active_growth` | `mid` | Entscheidung A, 2026-12-10 |
| `maintenance` | `mid` | Entscheidung A, 2026-12-10 |
| `bolting` | `mid` | Festlegung ohne Quelle |
| `flowering` | `mid` | Entscheidung A, 2026-12-10 |
| `fruit_development` | `mid` | Entscheidung A, 2026-12-10 |
| `senescence` | `late` | Entscheidung A, 2026-12-10 |
| `flushing` | `late` | Festlegung ohne Quelle |
| `ripening` | `late`: `vegetable_leafy`, `vegetable_fruit`, `vegetable_root`, `herb`, `cannabis`, `green_manure`, `cucurbits`, `legumes`; `mid`: `tree`, `berry`, `shrub`, `lawn`, `strawberry` | Entscheidung A, 2026-12-10, für die einjährigen Typen; Festlegung ohne Quelle für die mehrjährigen Typen |
| `dormancy` | keine | Betreiberentscheidung B, 2026-12-10 |

Regeln zur Zuordnung:

- **Erweiterte Phasennamen** folgen der Stufe ihrer Kernrolle: `establishment` → `seedling` → `initial`, `sprouting` → `bud_break` → `initial`, `tuber_formation` → `fruit_development` → `mid`, `corm_ripening` → `senescence` → `late`. `juvenile` hat die Kernrolle `vegetative` und rechnet damit in `mid`; das ist eine **Festlegung ohne Quelle** und steht deshalb hier und nicht als Zeile in der Tabelle.
- **`ripening`** ist die einzige Kernrolle, deren Stufe vom Pflanzentyp abhängt: Bei den einjährigen Typen ist die Reife das Ende der Kultur (`late`); bei den mehrjährigen Typen reift die Frucht an einem voll belaubten Bestand, der weiter verdunstet (`mid`). Die Zeile nennt jeden der dreizehn Pflanzentypen genau einmal. Bei Dauerernte (Tomate, Gurke, Zucchini, mehrfach beerntete Buschbohne) steht auch ein einjähriger Bestand in der Reife noch voll belaubt; die Spätstufe unterschätzt dort den Bedarf.
- **Ruhephasen haben keine Stufe.** In einer Phase mit der Kernrolle `dormancy` (etwa `winter_rest`, `summer_rest`, `rest_phase`, `dry_storage`) gilt kein Typ-Kc; der Kc folgt dort der Kaskade ohne Typ-Tabelle (Phase, Art, Pflanzenkategorie, Standardwert, §3.2). **Bekannte Folge:** Der Wert der Pflanzenkategorie liegt in der Regel über dem `initial`-Wert des Typs (Beerenstrauch mit der Kategorie `outdoor_vegetable`: 1.05 statt `initial` 0.30). Das überschätzt den Bedarf in der Ruhe, in der der Bestand kaum verdunstet; für Obstbäume nennt FAO-56 Tabelle 12, Fußnote 18, nach dem Laubfall etwa 0.20 auf kahlem Boden. Für ausgegrabene, trocken gelagerte Knollen (`dry_storage`) entsteht ein Bedarf ohne Bezug zur Wasseraufnahme. Version 1.5 ändert daran nichts (Betreiberentscheidung B, 2026-12-10); ein Kc in der Ruhe, der nicht über `initial` liegt, ist ein offener Folgeschritt. Wer die Überschätzung vermeiden will, pflegt einen Kc an der Art.
- **Rechenregel der Spätstufe.** In `initial` und `mid` rechnet die Bedarfsberechnung mit dem Tabellenwert. In `late` rechnet sie mit dem Mittel (`mid` + `late`) / 2 der Zeile. Die Tabelle behält den Endwert aus FAO-56 (Kc end). Fällt Kc über die Spätphase linear von `mid` auf den Endwert, ist das Mittel der Mittelwert der Phase; weil der Wert über die Phase konstant angesetzt wird, bleibt er an ihrem Anfang zu niedrig und an ihrem Ende zu hoch. Beispiel `legumes`: (1.05 + 0.90) / 2 = 0.975; `berry`: (1.05 + 0.50) / 2 = 0.775.
- **Fehlende oder unbekannte Phase.** Hat ein Run keine Phase, einen Phasenschlüssel, der sich in keinem der beiden Schlüsselräume auflösen lässt (Phasensequenz-Eintrag, alte Wachstumsphase), einen Sequenz-Eintrag ohne Definition oder eine Phase, deren Kernrolle die Tabelle nicht kennt (selbst angelegte Phase), rechnet die Bedarfsberechnung mit `mid`, nie mit `initial` oder `late`, und vermerkt am Bedarfsdatensatz „Stufe angenommen“ (`stage_assumed`, §2.2). `mid` ist die Stufe mit dem höchsten Wert jeder Zeile (bei `lawn` gleichauf mit `late`); die Annahme führt nicht zu einer zu niedrigen Empfehlung, kann den Bedarf junger Pflanzen und besonders in Gefäßen aber überschätzen (Risiko von Staunässe). Der Vermerk macht den Fall sichtbar.
- **Bekannte Grenze: `vegetative` = `mid` überschätzt den Bedarf im frühen Wachstum.** FAO-56 kennt zwischen Anfang und Hauptsaison eine Entwicklungsphase, in der Kc mit der Bodenbedeckung von `initial` auf `mid` steigt; `KcStage` hat drei Stufen und keine Entwicklungsstufe. Eine junge Pflanze in `vegetative` rechnet deshalb schon mit dem Wert des geschlossenen Bestands. Eine Interpolation ist ein späterer Schritt.
- **Bekannte Grenze: Randphasen der mehrjährigen Typen.** Bei `tree`, `berry` und `shrub` fällt die Blüte vor die volle Belaubung, und zwischen Austrieb und Hauptsaison liegt eine lange Entwicklung; `flowering` und `active_growth` rechnen dort schon mit `mid` und überschätzen den Bedarf im Frühjahr. Im Herbst (`senescence`) rechnet die Spätstufe mit dem Wert vor dem Laubfall; danach gilt nach FAO-56 Tabelle 12, Fußnote 18, etwa 0.20 auf kahlem Boden und 0.50 bis 0.80 mit Bodenbegrünung. Auch `hardening_off`, `acclimatization` und `repotting_recovery` sind Näherungen: Für eine ausgewachsene Pflanze, etwa ein umgetopftes Gehölz, ist `initial` zu niedrig.
- **Bekannte Grenze: Klima und Wuchshöhe.** Die Tabellenwerte gelten für subhumides Klima (RHmin ≈ 45 %, u2 ≈ 2 m/s). Die Korrektur nach Klima und Wuchshöhe (FAO-56 Gl. 62) wird nicht angewandt.

**Rückfall je Pflanzenkategorie (`KC_CATEGORY_FALLBACK`)** — für eine Art ohne Pflanzentyp (`kc_plant_type` leer) greift ein einzelner Wert je Kategorie (Stufe `mid`, keine Saisonstufen). Alle Werte sind unbelegte Defaults; FAO-56 kennt diese Kategorien nicht.

| `plant_category` | Kc | Quelle |
|------------------|----|--------|
| `outdoor_vegetable` | 1.05 | unbelegter Default |
| `outdoor_ornamental` | 0.90 | unbelegter Default |
| `balcony_plant` | 0.90 | unbelegter Default |
| `herb` | 0.90 | unbelegter Default |
| `bulb_tuber` | 0.85 | unbelegter Default |
| `tropical_foliage` | 0.80 | unbelegter Default |
| `indoor_houseplant` | 0.75 | unbelegter Default |
| `orchid` | 0.70 | unbelegter Default |
| `succulent_cactus` | 0.40 | unbelegter Default |

Jede Kategorie hat hier einen Wert; eine Art mit Kategorie fällt also nie auf den Globaldefault. Die Kategorie wird nicht auf einen Pflanzentyp abgebildet, auch `herb` nicht: Für die meisten Kategorien gibt es keine eindeutige Zuordnung (`outdoor_vegetable` umfasst Blatt-, Frucht- und Wurzelgemüse), und der Pflanzentyp kommt von der Art (`Species.kc_plant_type`).

**Unbelegte Werte.** Ohne Quelle sind: die Typzeilen `herb`, `cannabis`, `shrub` und `green_manure`, jeder Wert je Pflanzenkategorie und der Globaldefault 0.8. Ihre Werte ändert Version 1.5 nicht. Ein Bedarfsdatensatz, dessen Kc aus einem dieser Werte stammt, trägt den Vermerk „unbelegt“ (`unsourced`, §2.2); ein Kc von Phase oder Art und ein Kc aus einer belegten Typzeile tragen ihn nicht.

> **Caveat:** Kc-Werte sind klima-, sorten- und bestandsdichteabhängig. Die Tabelle ist ein bewusst grober Startpunkt; die zuverlässige Beschaffung präziser Kc-Werte pro Art bleibt eine fachliche Aufgabe (siehe §6/§7). Experten überschreiben pro Phase (`user_override`).

### 2.2 Ergebnis-Collection `irrigation_demands`

Das Berechnungsergebnis pro Standort (und optional pro PlantingRun) und Tag wird als eigenes Dokument persistiert — analog zu `weather_forecasts` (REQ-005), damit Frontend, Gießerinnerungen (REQ-022) und Tasks (REQ-006) es ohne Neuberechnung lesen können.

```python
from datetime import date, datetime
from typing import Literal, Optional

class IrrigationDemand(BaseModel):
    """Tages-Wasserbilanz pro Outdoor-/Gewaechshaus-/Balkon-Standort.

    Collection: irrigation_demands
    """

    demand_id: str
    site_key: str                              # Referenz auf Site (REQ-002)
    planting_run_key: Optional[str] = None     # optional je PlantingRun (REQ-013)
    target_date: date

    # Eingangsgroessen
    et0_mm: float = Field(ge=0, description="Referenz-Evapotranspiration ET0 in mm/Tag.")
    kc_used: float = Field(ge=0.1, le=1.5, description="Effektiv verwendeter Kulturkoeffizient.")
    kc_source: Literal["phase", "species", "plant_type_default", "category_default", "global_default"] = Field(
        description="Herkunft des Kc: die Stufe der Kaskade aus §3.2, die ihn geliefert hat."
    )
    kc_notes: list[Literal["stage_assumed", "unsourced", "open_field_kc"]] = Field(
        default_factory=list,
        description="Vermerke zum Kc, festes Vokabular; immer als Liste geschrieben, auch leer.",
    )
    etc_mm: float = Field(ge=0, description="ETc = ET0 * Kc in mm/Tag.")
    effective_precipitation_mm: float = Field(
        ge=0,
        description=(
            "Speicherpfad: angerechneter Regen des Bilanztags, ungekuerzt (0, wenn Regen am Ort nicht zaehlt). "
            "Rueckfall: Summe der angerechneten Regenmengen nach der hauseigenen Regel (ueber 5 mm zaehlen 80 %)."
        ),
    )

    # Wasserbilanz
    net_demand_mm: float = Field(
        description=(
            "Speicherpfad: Entleerung D = Kapazitaet - Speicherstand am Tagesende, sobald D die Schwelle "
            "0,40 x Kapazitaet erreicht, sonst 0. "
            "Rueckfall: ETc - effektiver Niederschlag (kann negativ sein = Wasserueberschuss)."
        )
    )
    net_demand_mm_capped: float = Field(
        ge=0,
        description="Speicherpfad: gleich net_demand_mm. Rueckfall: nicht-negativer Netto-Bedarf max(0, net_demand_mm).",
    )
    recommended_volume_liters: Optional[float] = Field(
        default=None, ge=0,
        description="net_demand_mm_capped * bewaesserte Flaeche (m2). 1 mm = 1 L/m2.",
    )

    # Methode & Qualitaet
    et_method: Literal["fao56_penman_monteith", "hargreaves", "thornthwaite"]
    method_reason: str = Field(description="Warum diese Methode (z.B. 'kein Wind/Strahlung -> Hargreaves-Fallback').")
    quality: Literal["high", "medium", "low"]  # high=PM mit allen Params, medium=Hargreaves, low=interpoliert

    weather_source: str                        # uebernommen aus weather_forecasts.source
    computed_at: datetime

    # Bodenwasser-Bilanz (Version 1.6, §3.1); alle Felder optional oder mit Vorgabe
    balance_tier: Optional[Literal["substrate_volume", "soil_texture", "site_default", "fallback"]] = None
    fallback_reason: Optional[Literal["vessel", "soilless", "no_capacity"]] = None
    capacity_mm: Optional[float] = Field(default=None, ge=0, description="Speicherkapazitaet C in mm; None im Rueckfall.")
    root_depth_cm: Optional[float] = Field(default=None, ge=0, description="Wurzeltiefe Zr, mit der C gerechnet ist.")
    store_start_mm: Optional[float] = Field(default=None, ge=0, description="Speicherstand am Tagesanfang.")
    store_end_mm: Optional[float] = Field(default=None, ge=0, description="Speicherstand am Tagesende.")
    rain_inputs: list[RainInput] = Field(default_factory=list)
    watering_credit_mm: Optional[float] = Field(default=None, ge=0)
    balance_notes: list[Literal["efficiency_unknown", "filled_without_volume"]] = Field(default_factory=list)
    is_lookahead: bool = False
    first_demand_date: Optional[date] = None
    # Rechnung ohne vorhergesagten Regen (§3.4), nur am Datensatz des laufenden Tages (Version 1.8)
    deferral_net_demand_mm: Optional[float] = Field(default=None, ge=0)
    deferral_first_demand_date: Optional[date] = None
    deferral_rain_inputs: list[RainInput] = Field(default_factory=list)


class RainInput(BaseModel):
    """Eine Regenmenge, die in die Bilanz eines Datensatzes eingeht."""

    day: date                                  # Tag, an dem der Regen fiel oder fuer den er vorhergesagt ist
    amount_mm: float = Field(ge=0)             # gemessene oder vorhergesagte Menge, ungekuerzt
    origin: Literal["measured", "forecast", "gap"]
    credited: bool                             # zaehlt Regen an diesem Ort (Regenexposition, §3.1)?
```

**Felder der Bodenwasser-Bilanz (Version 1.6).** Gespeichert werden die englischen Schlüssel.

| Feld | Bedeutung |
|------|-----------|
| `balance_tier` | Stufe der Kapazitätskette (§3.1), die den Datensatz bestimmt: `substrate_volume` (Substrat × Fülltiefe, nur Hochbeete), `soil_texture` (Bodenart), `site_default` (Standardwert des Standorts) oder `fallback` (Tagesbilanz ohne Speicher). |
| `fallback_reason` | Nur bei `balance_tier = fallback`, genau ein Grund, der erste zutreffende in dieser Reihenfolge: `vessel` (Gefäß oder Zelt), `soilless` (erdlose Kultur), `no_capacity` (keine Stufe liefert eine Kapazität). Sonst `None`. |
| `capacity_mm` | Speicherkapazität C des Wurzelraums in mm. Im Rückfall `None`. |
| `root_depth_cm` | Wurzeltiefe Zr in cm, mit der C gerechnet ist (§3.1). Im Rückfall `None`. |
| `store_start_mm`, `store_end_mm` | Speicherstand am Anfang und am Ende des Bilanztags in mm. Auch der heutige Datensatz trägt beide. Im Rückfall `None`: Dort führt Kamerplanter keinen Speicher. |
| `rain_inputs` | Die Regenmengen, die in diesen Datensatz eingehen, je Eintrag mit Tag (`day`), Menge (`amount_mm`, ungekürzt), Herkunft (`origin`: `measured` = gemessen, `forecast` = vorhergesagt, `gap` = Tag einer Datenlücke, mit 0 mm fortgeschrieben) und `credited`. Im Speicherpfad ein Eintrag für den Bilanztag; im Rückfall bis zu zwei (Vortag und laufender Tag), ohne Messwert des Vortags nur einer. |
| `credited` (je Regen-Eingang) | „Angerechnet“ heißt: Regen zählt an diesem Ort (Regenexposition, §3.1). Das Feld sagt nicht, wie viel davon im Speicher blieb: Regen über die Kapazität hinaus ist Überlauf, ändert das Kennzeichen nicht und zeigt sich im Speicherstand. Ebenso ändert die Kürzung der hauseigenen Regel im Rückfall das Kennzeichen nicht. |
| `watering_credit_mm` | Gutschrift aus bestätigtem Gießen mit Menge an diesem Bilanztag in mm, nach dem Wirkungsgrad der Zone (§3.1). Eine Bestätigung ohne Menge steht nicht als Betrag hier, sondern als Vermerk `filled_without_volume`. Im Rückfall `None`. |
| `balance_notes` | Vermerke zur Bilanz, festes Vokabular: `efficiency_unknown` (eine Gießmenge wurde ungekürzt gutgeschrieben, weil die Zone keinen Wirkungsgrad trägt oder der Ort keiner Zone angehört) und `filled_without_volume` (eine Gießbestätigung ohne Menge hat den Speicher gefüllt). Immer als Liste geschrieben, auch leer. |
| `is_lookahead` | `true` für einen Folgetag der Vorausrechnung (§3.3), `false` für den laufenden Tag und für jeden vergangenen. |
| `first_demand_date` | Nur am Datensatz des laufenden Tages: der erste Tag ab heute mit Bedarf (heute eingeschlossen), oder `None`, wenn im Horizont keiner liegt. Im Rückfall `None`. |
| `deferral_net_demand_mm` | Nur am Datensatz des laufenden Tages: der Bedarf des Tages, gerechnet **ohne vorhergesagten Regen** (§3.4). `0` heißt: Eine Gieß-Erinnerung kann verschoben werden. `None` an Folgetagen und an Datensätzen vor Version 1.8. |
| `deferral_first_demand_date` | Der erste Tag ab heute mit Bedarf in dieser Rechnung, oder `None`, wenn im Horizont keiner liegt oder der Ort keinen Speicher hat und heute kein Bedarf besteht. |
| `deferral_rain_inputs` | Die gemessenen Regenmengen von Vortag und laufendem Tag, die in diese Rechnung eingehen; Grundlage des Vermerks (§3.4). |

**Der Task schreibt jedes dieser Felder bei jedem Lauf**, auch leer oder `None`: Der Upsert führt Felder zusammen, und ein ausgelassenes Feld ließe den Wert des vorigen Laufs stehen (wie bei `kc_notes`). Wechselt ein Ort etwa vom Speicher in den Rückfall, stehen Kapazität und Speicherstand danach auf `None`. Ein Datensatz aus der Zeit vor Version 1.6 hat die Felder nicht und liest sich unverändert: ohne Stufe, mit leeren Listen und `is_lookahead = false`.

**Bestehende Felder im Speicherpfad.** `effective_precipitation_mm` ist der angerechnete Regen des Bilanztags, ungekürzt; die hauseigene Regel wirkt dort nicht, und den Überlauf zeigt der Speicherstand. `net_demand_mm` und `net_demand_mm_capped` sind gleich: die Entleerung D des Speichers am Tagesende, sobald sie die Schwelle erreicht, sonst 0. `recommended_volume_liters` ist D × Fläche, sonst 0. Im Rückfall behalten die drei Felder ihre bisherige Bedeutung (`net_demand_mm` kann negativ sein).

**Bilanztag.** Der Bilanztag eines Datensatzes ist sein Datum (`target_date` im Modell oben, im Code `demand_date`), ein UTC-Kalendertag; der Schlüssel Standort, Run und Tag bleibt, wie er ist. **Folgetage sind eigene Datensätze** unter ihrem eigenen Datum mit `is_lookahead = true`. Wird ein Folgetag zum laufenden Tag, überschreibt ihn die Berechnung dieses Tages mit `is_lookahead = false`.

**Herkunft des Regens.** `weather_source` nennt weiter die Quelle der Wetterwerte für ET₀. Ob ein Regenwert gemessen oder vorhergesagt ist, steht je Tag in `rain_inputs`.

**Herkunft und Vermerke des Kc.** `kc_source` nennt die Stufe der Kaskade (§3.2), aus der `kc_used` stammt. `kc_notes` ist eine Liste aus einem festen Vokabular mit genau drei Einträgen; gespeichert werden die englischen Schlüssel, in dieser Reihenfolge:

| Schlüssel | Bezeichnung | Gesetzt, wenn |
|-----------|-------------|---------------|
| `stage_assumed` | Stufe angenommen | der Kc aus der Typ-Tabelle stammt (`kc_source='plant_type_default'`) und die Stufe `mid` angenommen wurde, weil die Phase fehlt, sich nicht auflösen lässt oder ihre Kernrolle unbekannt ist (§2.1). Nicht bei einem Kc der Phase oder der Art und nicht an einem Zelt-Ort. |
| `unsourced` | unbelegt | der Kc aus einem Wert ohne Quelle stammt: aus einer der Typzeilen `herb`, `cannabis`, `shrub`, `green_manure`, aus einem Wert je Pflanzenkategorie oder aus dem Globaldefault. |
| `open_field_kc` | Freiland-Kc | der Kc aus der Typ-Tabelle stammt und der Run in einem Gefäß steht (§3.2). Die Tabellenwerte sind Freilandwerte für einen geschlossenen Bestand im gewachsenen Boden. |

Die Liste wird bei jedem Lauf vollständig geschrieben, auch leer: Der Upsert führt Felder zusammen, und ein ausgelassenes Feld ließe die Vermerke des vorigen Laufs stehen. Ein Datensatz aus der Zeit vor Version 1.5 hat das Feld nicht und liest sich als leere Liste. Der Lese-Endpunkt der Wasserbilanz (§4, „Autorisierung“) gibt `kc_used`, `kc_source` und `kc_notes` nicht aus; wo der Nutzer die Herkunft sieht, ist offen.

**Edge** (named graph `kamerplanter_graph`):

```
Edge Collection        _from                _to                   Attribut
─────────────────────────────────────────────────────────────────────────
has_irrigation_demand  sites                irrigation_demands     // wie has_forecast (REQ-005)
demand_for_run         planting_runs        irrigation_demands     // optional, je Run
```

**AQL — jüngste Wasserbilanz je Site:**

```aql
FOR site IN sites
  FILTER site.type IN ['outdoor', 'greenhouse', 'balcony']
  LET latest = FIRST(
    FOR d IN 1..1 OUTBOUND site has_irrigation_demand
      FILTER d.target_date >= DATE_FORMAT(DATE_NOW(), "%yyyy-%mm-%dd")
      SORT d.target_date ASC
      LIMIT 1
      RETURN d
  )
  FILTER latest != null
  RETURN { site: site._key, net_demand_mm: latest.net_demand_mm_capped, method: latest.et_method }
```

## 3. Technische Umsetzung (Python)

### 3.1 Engine `EvapotranspirationCalculator`

Neuer Calculator in der Engine-/Calculator-Schicht (5-Layer: API → Service → **Engine/Calculator** → Repository → ArangoDB). Reine Berechnung, keine I/O, kein DB-Zugriff — deterministisch und damit gut unit-testbar.

```python
import math
from datetime import date
from typing import Literal, Optional

import aquacrop_eto as pyeto   # PyPI-Paket `aquacropeto`, Import-Name `aquacrop_eto`; API-kompatibler PyETo-Fork (siehe Steckbrief)

class EvapotranspirationCalculator:
    """Berechnet ET0 (PyETo), ETc und die Tages-Wasserbilanz.

    Methodenwahl:
      - FAO-56 Penman-Monteith, wenn Strahlung/Wind ableitbar sind (hoechste Genauigkeit).
      - Hargreaves als Fallback, wenn nur temp_min/temp_max vorliegen
        (Wetter-API liefert immer temp_min_c/temp_max_c -> Hargreaves ist immer moeglich).
    """

    def calculate_et0(
        self,
        *,
        latitude_deg: float,
        target_date: date,
        temp_min_c: float,
        temp_max_c: float,
        humidity_percent: Optional[float] = None,
        wind_speed_m_s: Optional[float] = None,
        solar_radiation_mj_m2: Optional[float] = None,
        altitude_m: float = 0.0,
    ) -> tuple[float, Literal["fao56_penman_monteith", "hargreaves"], str]:
        """Returns (et0_mm_per_day, method, reason)."""
        lat_rad = pyeto.deg2rad(latitude_deg)
        day_of_year = target_date.timetuple().tm_yday

        # Extraterrestrische Strahlung (nur aus Breitengrad + Tag des Jahres)
        sol_dec = pyeto.sol_dec(day_of_year)
        sha = pyeto.sunset_hour_angle(lat_rad, sol_dec)
        ird = pyeto.inv_rel_dist_earth_sun(day_of_year)
        et_rad = pyeto.et_rad(lat_rad, sol_dec, sha, ird)

        t_mean_c = (temp_min_c + temp_max_c) / 2.0

        # Bevorzugt: FAO-56 Penman-Monteith, wenn genuegend Parameter vorhanden
        if humidity_percent is not None and wind_speed_m_s is not None:
            # Strahlung: gemessen oder per Hargreaves-Formel aus dem Temperaturhub geschaetzt
            if solar_radiation_mj_m2 is not None:
                sol_rad = solar_radiation_mj_m2
            else:
                sol_rad = pyeto.sol_rad_from_t(et_rad, cs_rad=pyeto.cs_rad(altitude_m, et_rad),
                                               tmin=temp_min_c, tmax=temp_max_c, coastal=False)

            svp = pyeto.svp_from_t(t_mean_c)
            avp = pyeto.avp_from_rhmean(pyeto.svp_from_t(temp_min_c),
                                        pyeto.svp_from_t(temp_max_c), humidity_percent)
            net_rad = pyeto.net_rad(
                pyeto.net_in_sol_rad(sol_rad),
                pyeto.net_out_lw_rad(pyeto.celsius2kelvin(temp_min_c),
                                     pyeto.celsius2kelvin(temp_max_c),
                                     sol_rad, pyeto.cs_rad(altitude_m, et_rad), avp),
            )
            et0 = pyeto.fao56_penman_monteith(
                net_rad=net_rad, t=pyeto.celsius2kelvin(t_mean_c), ws=wind_speed_m_s,
                svp=svp, avp=avp, delta_svp=pyeto.delta_svp(t_mean_c),
                psy=pyeto.psy_const(pyeto.atm_pressure(altitude_m)),
            )
            return max(0.0, et0), "fao56_penman_monteith", "Strahlung & Wind verfuegbar"

        # Fallback: Hargreaves (nur Tmin/Tmax/Tmean + extraterrestrische Strahlung)
        et0 = pyeto.hargreaves(tmin=temp_min_c, tmax=temp_max_c, tmean=t_mean_c, et_rad=et_rad)
        return max(0.0, et0), "hargreaves", "Wind/Feuchte fehlen -> Hargreaves-Fallback"

    def calculate_water_balance(
        self,
        *,
        et0_mm: float,
        kc: float,
        precipitation_mm: float,
        irrigated_area_m2: Optional[float] = None,
    ) -> dict:
        """Tagesbilanz ohne Speicher: ETc, Netto-Bedarf und (optional) empfohlenes Volumen.

        Seit Version 1.6 nur noch der Rueckfall fuer Orte ohne Speicherkapazitaet (siehe
        "Bodenwasser-Bilanz"). precipitation_mm ist dort die Summe der angerechneten Regenmengen
        (gemessener Vortag + laufender Tag).
        """
        etc_mm = et0_mm * kc

        # Effektiver Niederschlag: hauseigene Regel ohne Quelle (nicht FAO-56): bis 5 mm zaehlt
        # alles, darueber zaehlen 80 % der gesamten Menge. Gilt nur in dieser Tagesbilanz.
        eff_precip = precipitation_mm * 0.8 if precipitation_mm > 5 else precipitation_mm

        net_mm = etc_mm - eff_precip
        net_capped = max(0.0, net_mm)

        # Der fruehere Deckel der Einzelgabe (water_holding_capacity_mm, bis Version 1.5) ist
        # abgeloest: Die Begrenzung leistet das Speichermodell (Empfehlung = Entleerung <= Kapazitaet).

        volume_l = (net_capped * irrigated_area_m2) if irrigated_area_m2 else None  # 1 mm = 1 L/m2

        return {
            "etc_mm": round(etc_mm, 2),
            "effective_precipitation_mm": round(eff_precip, 2),
            "net_demand_mm": round(net_mm, 2),
            "net_demand_mm_capped": round(net_capped, 2),
            "recommended_volume_liters": round(volume_l, 1) if volume_l is not None else None,
        }
```

> **Hinweis zur API:** Die exakten Hilfsfunktionsnamen (`sol_dec`, `et_rad`, `fao56_penman_monteith`, `hargreaves`, `deg2rad` …) stammen aus der PyETo-/`aquacrop-eto`-API. Bei der Implementierung ist die Funktionssignatur gegen die installierte Version zu verifizieren; die Skizze zeigt den Datenfluss, nicht das letzte Argument-Detail.

#### Bodenwasser-Bilanz (Speichermodell, Version 1.6)

Seit Version 1.6 ist der Gießbedarf eines Runs eine **mehrtägige Bodenwasser-Bilanz** nach FAO-56 Kapitel 8 (Gl. 85, 86, 88), wo der Ort des Runs eine Speicherkapazität hat: Niederschlag und bestätigtes Gießen füllen den Wurzelraum-Speicher bis zu seiner Kapazität, der Überschuss geht verloren, ETc zehrt ihn auf. Überall sonst bleibt die Tagesbilanz ohne Gedächtnis (`calculate_water_balance`), ergänzt um den gemessenen Regen des Vortags und des laufenden Tages („Rückfall“). Modell und Parameter sind agrarbiologisch geprüft (`spec/analysis/agrobiology-soil-water-balance-review-3002.md`, im Folgenden „Review“; Modell §1.1, Minimalmodell §6, Entscheidungsvorlage §7) und vom Betreiber am 2026-12-10 bestätigt. Wo diese Spezifikation vom Vorschlag des Reviews abweicht, steht es bei der Regel.

Die Bilanz ist eine reine Engine-Funktion ohne I/O (`app/domain/engines/soil_water_balance_engine.py`); der Task (§3.3) liest die Eingänge und schreibt die Datensätze. Ein Run liegt an höchstens einem Ort (`PlantingRun.location_key`); Stufe, Grund und Regenexposition eines Datensatzes folgen diesem Ort. Die Art ist die erste Art des Runs, wie bei der Kc-Auflösung (§3.2).

**Tagesschritt.** Der Speicher hat den Füllstand S und die Kapazität C, beide in mm. Je Bilanztag gilt:

```
S_end = min(C, max(0, S_start + Regen + Gießen − ETc))
D     = C − S_end                      # Entleerung
```

Was über C hinausgeht, ist Überlauf und geht am selben Tag verloren; er senkt den Bedarf späterer Tage nicht. Regen unter der Kapazität senkt den Bedarf, bis ETc ihn aufgezehrt hat. Abfluss, Kapillaraufstieg, Interzeption und ein Stresskoeffizient (Ks) werden nicht gerechnet (Review §1.2, §6); ohne Ks entleert sich der Speicher unterhalb der Schwelle eher zu schnell, also in die sichere Richtung.

**Bedarfsschwelle.** Bedarf entsteht erst, wenn die Entleerung den Anteil 0,40 der Kapazität erreicht: `D ≥ 0,40 × C` (Review §7 Nr. 4, Belegklasse „aus Spannen“; vom Betreiber bestätigt). Dann ist `net_demand_mm = net_demand_mm_capped = D` und `recommended_volume_liters = D × Fläche`; darunter stehen alle drei auf 0. Die empfohlene Menge ist die Entleerung und damit nie größer als die Kapazität; eine eigene Untergrenze je Gabe gibt es nicht (Review §7 Nr. 8). Die Schwelle ist ein Wert für alle Kulturen. Sie gilt nur im Speicher; im Rückfall gibt es keinen.

**Wurzeltiefe.** `Zr = min(Species.effective_root_depth_cm, 30 cm)`. Die 30 cm sind der Deckel des Reviews (§7 Nr. 1); eine Verschiebung für Jungphasen gibt es nicht. Zwei Betreiberentscheidungen vom 2026-12-11 schließen, was das Review offen ließ:

- **Ohne Art-Wert 30 cm.** Trägt die Art des Runs kein `effective_root_depth_cm`, rechnet die Bilanz mit 30 cm.
- **`height_m` als Obergrenze der Fülltiefe.** Für ein Hochbeet gilt zusätzlich `Zr = min(Zr, Location.height_m)`. Ein eigenes Feld für die Fülltiefe gibt es nicht. Ein Hochbeet ohne `height_m` hat keine Stufe Substrat × Fülltiefe und fällt auf die Stufe Bodenart.

Der Datensatz trägt die verwendete Wurzeltiefe (`root_depth_cm`).

**Kapazitätskette.** Gefäß und erdlose Kultur werden **zuerst** geprüft; trifft eines zu, steht der Ort im Rückfall, auch wenn eine der Stufen einen Wert lieferte. Danach gilt die erste Stufe, die einen Wert liefert:

| Stufe (`balance_tier`) | Bedingung | Kapazität C |
|------------------------|-----------|-------------|
| `substrate_volume` | Ortstyp `raised_bed` (`RAISED_BED_LOCATION_TYPES = {"raised_bed"}`), `height_m` gesetzt, und `soil_profile.substrate_key` löst sich auf ein Substrat mit `easily_available_water_percent` (REQ-019) auf | `easily_available_water_percent / 100 × Zr [mm]` |
| `soil_texture` | `soil_profile.soil_texture` des Orts hat einen Wert in der Tabelle unten | `nFK [mm/dm] × Zr [dm]` |
| `site_default` | `Site.soil_water_capacity_default_mm_per_dm` ist gesetzt | `Standardwert [mm/dm] × Zr [dm]` |
| `fallback` | keine der drei Stufen liefert einen Wert, oder Gefäß, oder erdlose Kultur | keine; Tagesbilanz |

Die Stufe Substrat rechnet mit dem leicht verfügbaren Wasser, nie mit `water_holding_capacity_percent`: Die Gesamtkapazität schließt Wasser ein, das die Pflanze nicht aufnimmt (Review §7 Nr. 2). Die Stufe gilt nur für Hochbeete (Betreiberentscheidung 2026-12-10, zweite Runde; REQ-053 GP-FR-113 ist angeglichen).

**Rückfall und sein Grund.** Im Rückfall führt Kamerplanter keinen Speicher; der Bedarf entsteht je Tag neu aus der Tagesbilanz (unten). Der Datensatz nennt **genau einen** Grund (`fallback_reason`), den ersten zutreffenden in dieser festen Reihenfolge:

1. `vessel` — der Ort ist ein Zelt-Ort oder ein Gefäß nach den zwei benannten Mengen aus §3.2 (Zelt: Ortstyp `tent` oder ein Ort unter einem Zelt; Gefäß: `planter`, `shelf`, `container`). Kübel, Töpfe und Zelte stehen immer im Rückfall, auch wenn Substrat und Volumen bekannt sind (Review §3 und §7, letzte Zeile).
2. `soilless` — erdlose Kultur (Liste unten).
3. `no_capacity` — keine Stufe der Kette liefert einen Wert.

Ein Ort, der zugleich Gefäß und erdlos ist, trägt `vessel`.

**Nutzbare Feldkapazität je Bodenart (nFK).** Die Tabelle ist der Vertrag. Sie steht **fest im Code** und ist **keine Konfiguration**; im Code trägt jeder Wert seine Quelle (`from_ranges` mit dem Verweis auf das Review; REQ-053 E-10).

| `soil_texture` | nFK in mm je dm | Quelle |
|----------------|-----------------|--------|
| `sand` | 5 | aus Spannen — Review §2 Parameter 3, §7 Nr. 3 |
| `loamy_sand` | 8 | aus Spannen — Review §2 Parameter 3, §7 Nr. 3 |
| `sandy_loam` | 12 | aus Spannen — Review §2 Parameter 3, §7 Nr. 3 |
| `loam` | 16 | aus Spannen — Review §2 Parameter 3, §7 Nr. 3 |
| `silt_loam` | 17 | aus Spannen — Review §2 Parameter 3, §7 Nr. 3 |
| `clay` | 13 | aus Spannen — Review §2 Parameter 3, §7 Nr. 3 |
| `clay_loam` | kein Wert | die Quellen widersprechen sich (Review §2 Parameter 3); nächste Stufe |
| `unknown` | kein Wert | nächste Stufe |

„Aus Spannen“ heißt: Der Wert liegt innerhalb der Spannen dreier unabhängiger Quellen und gilt damit als belegt (Betreiberentscheidung 2026-11-27); das Review nennt die Quellen je Zeile. Bei 30 cm Wurzeltiefe ergeben sich Kapazitäten von 15 mm (`sand`) bis 51 mm (`silt_loam`). Humus, Steingehalt, Drainage, Wasserregime und Mulch gehen nicht als Zahl ein (Review §6). **Außer dieser Tabelle liefert Kamerplanter keinen eingebauten Kapazitätswert.**

**Standardwert des Standorts.** `Site.soil_water_capacity_default_mm_per_dm`: die nutzbare Feldkapazität in mm je dm Wurzelraum, zulässig 1 bis 30, **ohne Vorgabe** (leer, bis die Leitung ihn setzt; Review §7 Nr. 12). Ein Wert gilt für alle Beete des Standorts, deren Substrat und Bodenart keinen Wert liefern. Die Leitung kann ihn setzen und wieder löschen (Abschnitt „Autorisierung“). Der Hilfetext im Formular nennt keine Zahl.

**Erdlose Kultur.** Für erdlose Kultur führt Kamerplanter keinen Speicher (Review §2 Parameter 10). Ausgeschlossen ist ein Ort, wenn eines gilt:

- das Bewässerungssystem des Orts (`Location.irrigation_system`) ist `hydro`, `nft`, `ebb_flow` oder `mist`;
- das Kulturmedium (`soil_profile.growing_medium_kind`) ist `mineral_substrate`;
- der Typ des Substrats ist `clay_pebbles`, `rockwool_slab`, `rockwool_plug`, `perlite`, `vermiculite`, `pon_mineral`, `hydro_solution` oder `none`;
- oder er ist `orchid_bark` oder `sphagnum`.

`coco` ist nicht ausgeschlossen und zählt wie `soil`, `living_soil` und `peat` (Betreiberentscheidung 2026-12-10, zweite Runde). Ein ausgeschlossener Ort ist vom Speicher ausgeschlossen, nicht vom Gießbedarf: Er rechnet mit der Tagesbilanz, und der Datensatz nennt den Grund `soilless`.

**Regenexposition.** Der Regenmesser misst am Standort, nicht am Beet. Unter Glas oder Dach zählt Regen nicht, weder gemessener noch vorhergesagter, weder im Speicher noch im Rückfall. Die Vorgabe richtet sich nach dem Standorttyp (Review §7 Nr. 9):

| Standorttyp | Regen zählt |
|-------------|-------------|
| `outdoor` | ja |
| `greenhouse` | nein |
| `balcony` | nein |

Die Leitung kann die Vorgabe je Ort überschreiben: `Location.rain_exposed` (`true`, `false` oder leer = Vorgabe des Standorttyps), etwa `false` für ein Frühbeet im Freiland oder `true` für einen offenen Balkon. Zählt Regen am Ort nicht, geht er mit 0 mm in die Rechnung ein; der Datensatz trägt die gemessene oder vorhergesagte Menge trotzdem, mit `credited = false`. **Bekannte Grenze:** Das Review setzt auch die Ortstypen `greenhouse_bed`, `cold_frame` und `tent` auf „zählt nicht“; diese Spezifikation leitet die Vorgabe nur aus dem Standorttyp ab, weil Ortstypen nutzererweiterbar sind. Ein Frühbeet oder Zelt-Ort an einem Freiland-Standort bekommt Regen angerechnet, bis die Leitung überschreibt. Für Gewächshaus und Balkon steigt der Bedarf gegenüber der Zeit vor Version 1.6, in der dort der vorhergesagte Regen abgezogen wurde; das ist gewollt.

**Regen je Bilanztag.** Je Tag zählt **eine** Regenquelle: der gemessene Niederschlag der Wetterquelle des Standorts, sonst die Prognose. Bilanztag ist das UTC-Datum des Datensatzes (§2.2); Wetter und Bilanztag werden **nach Datumsgleichheit** gepaart. Welcher Wert gilt, bestimmt die Auswahl aus F-28 (`select_daily_weather`) gegen den lokalen Tag des Standorts:

- **Laufender Tag** (das Datum ist der lokale Tag des Standorts): der Messwert, wenn er höchstens 6 Stunden alt ist, auch wenn die Prognose mehr Regen nennt; sonst die Prognose.
- **Abgeschlossener Tag:** der letzte Messwert des Tages („Regen gestern“ oder der zuletzt gelesene Stand), sonst die Prognose dieses Tages.
- **Folgetag:** die Prognose.

Die Herkunft steht je Tag am Datensatz (`rain_inputs[].origin`). Im Speicherpfad kommen ET₀ und Regen eines Bilanztags aus dem Wetter desselben Datums (dieselbe Auswahl gegen den lokalen Tag, also nach der Regel für abgeschlossene Tage, wenn der Bilanztag lokal schon vorbei ist); nur ohne Wetter dieses Datums gilt für ET₀ die Wetterauswahl von F-28 (lokaler Tag des Standorts, sonst der nächstliegende), die der Rückfall unverändert nutzt. Ein `rainfall`-Pflegeereignis geht **nie** in die Bilanz ein, weder mit noch ohne Menge: Regen kommt allein aus dem Messwert oder der Prognose, sonst zählte er neben dem Regenmesser doppelt (REQ-053 GP-FR-113, §32.6 Pkt. 11).

**Effektiver Niederschlag.** Die Regel „bis 5 mm zählt alles, darüber zählen 80 % der gesamten Menge“ ist eine **hauseigene Regel ohne Quelle**. Bis Version 1.5 hieß sie hier „FAO-Faustregel“; FAO-56 enthält weder die 5-mm-Schwelle noch den Faktor 0,8 (Review §2 Parameter 5, §7 Nr. 5 und Nr. 13). Sie gilt **nur im Rückfall** ohne Kapazität. Im Speicher zählt Regen, gemessen wie vorhergesagt, **ungekürzt**; den Verlust regelt der Überlauf über die Kapazität (Review §7 Nr. 5). Damit ist auch die Regel für den effektiven Niederschlag bei gemessenem Regen beschrieben: Ein gemessener Wert wird im Speicher nicht gekürzt und im Rückfall wie ein vorhergesagter behandelt.

**„Angerechnet“ und Überlauf.** `credited` an einem Regen-Eingang sagt, ob Regen an diesem Ort zählt (Regenexposition). Regen, der über die Kapazität hinausgeht, gilt weiter als angerechnet; der Überlauf zeigt sich im Speicherstand (`store_end_mm = capacity_mm`), nicht im Kennzeichen.

**Gießen als Zufluss.** In den Speicher geht bestätigtes Gießen ein: jedes nicht stornierte und nicht ersetzte Pflegeereignis (`care_events`) der Kategorie `watering` am Ort des Runs, dem Bilanztag zugeordnet nach dem UTC-Datum von `performed_at`.

- **Mit Menge:** Gutschrift in mm = Menge in Litern / Fläche des Orts in m² × `application_efficiency` der Bewässerungszone des Orts (Review §7 Nr. 7). Trägt die Zone keinen Wirkungsgrad, zählt die Menge ungekürzt, und der Tag trägt den Vermerk `efficiency_unknown`. Die Gutschrift endet bei der Kapazität (Tagesschritt).
- **Ohne Menge:** Der Speicher ist am Ende dieses Tages voll (`S_end = C`), und der Tag trägt den Vermerk `filled_without_volume`. **Das weicht vom Review ab** (§7 Nr. 7 und §6: „ohne Menge keine Gutschrift“); es gilt die Betreiberentscheidung vom 2026-11-27.

Im Rückfall gibt es keinen Speicher, den das Gießen füllen könnte; die Tagesbilanz rechnet ohne Gießen wie bisher.

**Anfangsfüllstand und Lücken.** Gibt es für den Run noch keinen Datensatz mit Speicher, beginnt der Speicher **genau an der Schwelle**: `S_start = C − 0,40 × C` (Review §7 Nr. 6). Voll wird er nur durch ein füllendes Ereignis (Regen oder Gießen), nie durch eine Kalenderregel. Fehlt der Datensatz des Vortags, setzt die Rechnung auf dem neuesten Datensatz davor auf, der einen Speicher trägt und kein Folgetag ist, und schreibt jeden fehlenden Tag mit Regen 0 und der ETc dieses Datensatzes fort; die Herkunft dieser Tage ist `gap`. Eine Höchstlänge der Lücke ist nicht festgelegt. Ändert sich die Kapazität (anderes Substrat, andere Bodenart, anderer Standardwert, andere Wurzeltiefe), wird der Füllstand auf die neue Kapazität begrenzt.

**Kette und Idempotenz.** Der Bedarf wird am Tag mehrfach neu berechnet (§3.3). **Jede** Berechnung am Tag T rechnet zuerst den Endstand des Vortags T−1 neu, bevor der laufende Tag darauf aufsetzt:

1. Eingänge des Vortags: sein gespeicherter Anfangsstand (`store_start_mm` am Datensatz von T−1), sein Regen nach der Regel für abgeschlossene Tage, das bestätigte Gießen von T−1 und die am Datensatz von T−1 gespeicherte ETc.
2. Der neu gerechnete Endstand wird am Datensatz von T−1 festgehalten, zusammen mit dessen Regen-Eingang und Bedarfsfeldern.
3. Der laufende Tag beginnt mit diesem Endstand (`store_start_mm` am Datensatz von T).

Der Anfangsstand des laufenden Tages ist damit eine Funktion des gespeicherten Zustands eines abgeschlossenen Tages: Mehrere Berechnungen am selben Tag liefern dasselbe und zehren den Speicher nicht mehrfach auf. Zwei Fälle fängt die Neuberechnung ab: Der morgendliche Lesevorgang hat den gemessenen Regen des Vortags ersetzt (F-28), oder die letzte Berechnung des Vortags nahm noch die Prognose, obwohl inzwischen ein Messwert vorliegt. Die Neuberechnung ist nicht an „die erste Berechnung des Tages“ gebunden; das ist die engere Lesart, weil eine Berechnung zwischen Tageswechsel und Morgen-Lesung sonst die spätere Korrektur verhinderte.

**Rückfall: Tagesbilanz mit gemessenem Regen.** Ohne Speicher bleibt die Tagesbilanz `ETc − effektiver Niederschlag` wie bisher (`calculate_water_balance`), die Wetterauswahl des laufenden Tages ist die von F-28, unverändert. Als Regen gehen zwei Mengen ein:

- **Vortag, nur gemessen:** der gemessene Regen des abgeschlossenen Vortags („Regen gestern“ oder der zuletzt gelesene Stand). Ein vorhergesagter Wert für den Vortag zählt nie; ohne Messwert des Vortags zählt nur der laufende Tag, und der Datensatz trägt für den Vortag **keinen Eintrag**.
- **Laufender Tag:** der Messwert allein, wenn er höchstens 6 Stunden alt ist, auch wenn die Prognose mehr Regen nennt (0 mm frisch gemessen neben 10 mm Prognose zählen als 0 mm); sonst die Prognose des laufenden Tages.

Die hauseigene Regel wirkt auf die **Summe** beider Tage, nicht je Tag: 3 mm + 3 mm sind 6 mm und zählen als 4,8 mm. Der heutige Datensatz trägt beide Mengen getrennt in `rain_inputs`, je mit Tag, Herkunft und `credited`; `effective_precipitation_mm` ist die gekürzte Summe der angerechneten Mengen. Die Regel gilt für **jede** Berechnung des Tages, nicht nur für die am Morgen, damit eine Neuberechnung am Mittag den Bedarf nicht zurückbringt, den der Regen vom Vorabend gedeckt hat. Ein Freiland-Standort ohne Messwert und ohne Kapazität liefert damit denselben Bedarf wie vor Version 1.6.

> **Abweichung vom Review.** Parameter 13 des Reviews schlägt für den Rückfall `R = max(gemessen 24 h, Prognose heute)` vor, „nie die Summe“. Diese Spezifikation rechnet stattdessen mit der Summe aus gemessenem Vortag und laufendem Tag, und ein frischer Messwert ersetzt die Prognose, statt mit ihr das Maximum zu bilden (Betreiberentscheidung 2026-12-10, vierte Runde; Festlegungen der Planung, fünfte Runde). **Das Review hat diese Regel nicht geprüft.** Bekannte Folge: Regen vom Vorabend zählt an zwei Tagen (am Tag, an dem er fiel, und am Folgetag), und spät am Tag stehen bis zu zwei Kalendertage Regen gegen die ETc eines Tages. Das ist hingenommen; der Rückfall führt keinen Speicher, der es ausgleichen könnte.

### 3.2 Kc-Auflösung (Service-Schicht)

Prioritäts-Kaskade für den effektiven Kc je Run/Phase:

1. `GrowthPhase.crop_coefficient_kc` (`kc_source='phase'`)
2. `Species.default_crop_coefficient_kc` (`kc_source='species'`)
3. `KC_DEFAULTS[plant_type][stage]` (Tabelle aus §2.1, `kc_source='plant_type_default'`; in `late` das Mittel aus `mid` und `late`). Nur wenn die Art einen Pflanzentyp trägt, die Typ-Tabelle am Ort des Runs gilt und die Phase keine Ruhephase ist (siehe unten).
4. `KC_CATEGORY_FALLBACK[plant_category]` (Tabelle aus §2.1, `kc_source='category_default'`)
5. Konservativer Globaldefault `0.8` (`kc_source='global_default'`)

`kc_source` meint hier die Herkunft im Ergebnis (`IrrigationDemand.kc_source`), nicht das gleichnamige Feld der `GrowthPhase` aus §2.1.

**Saisonstufe.** Die Bedarfsberechnung liest die aktuelle Phase des Runs (`PlantingRun.current_phase_key`), löst sie in beiden Schlüsselräumen auf einen Phasennamen auf (Eintrag einer Phasensequenz, sonst alte Wachstumsphase) und bestimmt aus dessen Kernrolle die Stufe nach der Tabelle in §2.1. Die Regeln für Ruhephasen, die Spätstufe und fehlende oder unbekannte Phasen stehen dort.

**Pflanzentyp.** Die Bedarfsberechnung liest `kc_plant_type` der ersten Art des Runs. Trägt die Art keinen, rechnet sie wie vor Version 1.5 mit dem Rückfall ihrer Kategorie (`kc_source='category_default'`), auch die Kategorie `herb` (0.90). Ein Kc an der Art (Stufe 2) geht dem Typ-Kc in jeder Phase vor, auch wenn er unter dem `mid`-Wert der Typzeile liegt.

**Kc an der Phase (Stufe 1).** Der Zweig bleibt, wie er ist. Er liest `crop_coefficient_kc` der alten Wachstumsphase; ein Run auf einer Phasensequenz trägt den Schlüssel eines Sequenz-Eintrags, und weder `PhaseDefinition` noch `PhaseSequenceEntry` haben ein Kc-Feld. Für solche Runs ist die Stufe 1 deshalb wirkungslos. Version 1.5 stellt den Vorrang nicht her und entfernt ihn nicht (bekannte Lücke).

**Geltungsbereich der Typ-Tabelle.** Die Bedarfsberechnung läuft für die wetterrelevanten Standorttypen `outdoor`, `greenhouse` und `balcony` (`WEATHER_RELEVANT_SITE_TYPES`); die Indoor-Standorttypen `indoor`, `windowsill` und `grow_tent` erreichen sie nicht, für sie entsteht kein Bedarfsdatensatz. Innerhalb dieses Bereichs entscheidet der Ortstyp (`Location.location_type_key`) des einen Orts, den der Run trägt (`PlantingRun.location_key`), auch wenn einzelne Pflanzen des Runs an einem anderen Ort stehen:

| Ort des Runs | Typ-Tabelle | Vermerk |
|--------------|-------------|---------|
| Zelt-Ort: Ortstyp `tent` oder ein Ort, über dem in der Ortshierarchie (`parent_location_key`) ein Ort mit dem Ortstyp `tent` liegt | nein; Kaskade ohne Stufe 3 | keiner aus der Typ-Tabelle |
| Gefäß: Ortstyp `planter`, `shelf` oder `container`, kein Zelt-Ort | ja | `open_field_kc` |
| jeder andere Ortstyp, auch ein leerer (etwa `bed`, `room`, `building`) | ja | keiner |

Ein Elternverweis auf einen Ort, den es nicht gibt, macht den Ort nicht zum Zelt-Ort. Ein Run ohne Ort oder mit einem Ort, den es nicht mehr gibt, erreicht die Bedarfsberechnung nicht. Die Zelt-Menge und die Gefäß-Menge sind zwei getrennte, benannte Mengen. **Bekannte Grenze:** Die Typ-Tabelle gilt damit auch im Gewächshaus und auf dem Balkon, obwohl ihre Werte Freilandwerte sind. Den Vermerk `open_field_kc` trägt nur das Gefäß (Bestand und Substrat weichen vom gewachsenen Boden ab); ein Beet im Gewächshaus trägt ihn nicht, obwohl Strahlung und Wind dort vom Freiland abweichen. Ein Ort mit dem Ortstyp `room` oder `building` an einem wetterrelevanten Standort rechnet ebenfalls mit der Typ-Tabelle und ohne Vermerk, obwohl ein Raum dem Außenwetter nicht folgt (widerrufbare Festlegung der Planung). Beides hat das agrarbiologische Review vom 2026-12-11 beanstandet (Befunde F-02, F-03); die Entscheidung darüber ist offen. Die übrigen Nennungen der Standorttypen in dieser Spezifikation (§1, §2.2, §6, Definition of Done) sprechen noch von `outdoor` und `greenhouse`; sie zieht F-31 nach.

### 3.3 Celery-Task `compute_irrigation_demand`

Läuft **nach jedem erfolgreichen** Lauf des REQ-005-Tasks `fetch_weather_forecasts`, der die `weather_forecasts` im Abrufintervall `fetch_interval_hours` (Minimum und Default 6 h) aktualisiert und den Task danach selbst einreiht (REQ-046 §3.6a, #2934). Ein fehlgeschlagener Abruf reiht ihn nicht ein. Zusätzlich läuft er täglich um 06:40 UTC über den eigenen Beat und rechnet mit der zuletzt gespeicherten Vorhersage.

```python
@celery_app.task(name="irrigation.compute_irrigation_demand")
def compute_irrigation_demand() -> dict:
    """Nach jedem Wetter-Update und taeglich: ET0/ETc und Bodenwasser-Bilanz je Site und aktivem Run."""
    calc = EvapotranspirationCalculator()
    today = utc_today()                       # Bilanztag T = UTC-Datum des Datensatzes
    horizon = settings.irrigation_demand_horizon_days   # IRRIGATION_DEMAND_HORIZON_DAYS, Default 3
    written = 0

    # wetterrelevante Standorttypen (WEATHER_RELEVANT_SITE_TYPES)
    for site in site_repo.find_by_types({"outdoor", "greenhouse", "balcony"}):
        if not site.gps_coordinates:
            continue  # ohne GPS keine ET0-Berechnung -> ueberspringen, Log-Hinweis
        records = weather_repo.find_by_site(site.key, site.tenant_key)
        local_day = local_date(site.timezone)
        weather_today = pick_weather(records, current_day=local_day)     # F-28, unveraendert
        if weather_today is None:
            continue
        et0, method, reason = calc.calculate_et0(latitude_deg=site.gps_coordinates[0], weather=weather_today)

        for run in planting_run_repo.active_runs_for_site(site.key):     # nur Runs mit Ort
            location = site_repo.get_location(run.location_key)
            kc = kc_service.resolve_demand_kc(run, location)             # §3.2
            etc_today = et0 * kc.value
            exposed = rain_exposed(site, location)                       # Standorttyp, Location.rain_exposed
            capacity = resolve_capacity(site, location, species_of(run)) # Stufe, Grund, C, Zr (§3.1)

            if capacity.tier == "fallback":
                # Tagesbilanz wie bisher: gemessener Vortag + laufender Tag, hauseigene Regel auf die Summe
                rain = fallback_rain_inputs(records, today=today, local_day=local_day, exposed=exposed)
                balance = calc.calculate_water_balance(
                    et0_mm=et0, kc=kc.value,
                    precipitation_mm=sum(r.amount_mm for r in rain if r.credited),
                    irrigated_area_m2=run.irrigated_area_m2,
                )
                demand_repo.upsert(fallback_record(site, run, today, balance, rain, capacity))
                written += 1
                continue                                                 # keine Folgetage im Rueckfall

            # Speicherpfad: Endstand des Vortags bei JEDER Berechnung neu, dann heute, dann Folgetage
            yesterday = recompute_previous_day(run, today, capacity, records, local_day, exposed)
            demand_repo.upsert(yesterday.record)                         # Endstand, Regen, Bedarf von T-1
            days = [
                DayInput(day=today, etc_mm=etc_today,
                         rain=rain_of_day(records, today, local_day, exposed),
                         watering=watering_of_day(location, today)),
            ]
            for offset in range(1, horizon + 1):
                day = today + timedelta(days=offset)
                forecast = forecast_of_day(records, day)
                days.append(DayInput(
                    day=day,
                    # Folgetag: ET0 aus der Prognose des Tages, Kc des laufenden Tages;
                    # ohne Prognose: Regen 0 und die ETc des Vortags
                    etc_mm=(calc.calculate_et0(..., weather=forecast)[0] * kc.value) if forecast else None,
                    rain=forecast_rain(forecast, exposed) if forecast else RainInput(day=day, amount_mm=0, origin="gap", credited=exposed),
                ))
            result = run_store_balance(                                  # reine Engine-Funktion
                store_start_mm=yesterday.store_end_mm, capacity_mm=capacity.capacity_mm,
                threshold_fraction=0.40, days=days,
            )
            for step in result.days:                                     # heute + Folgetage (is_lookahead)
                demand_repo.upsert(store_record(site, run, step, capacity, is_lookahead=step.day > today,
                                                first_demand_date=result.first_demand_date if step.day == today else None))
                written += 1

    # Danach, als eigener Task: Gieß-Erinnerungen verschieben, die der Boden nicht braucht (§3.4)
    celery_app.send_task("app.tasks.watering_deferral_tasks.defer_watering_tasks")
    return {"demands_written": written}
```

Der Pseudocode zeigt den Datenfluss, nicht die Signaturen. Ablauf je Standort und Run:

1. **Geltungsbereich.** Der Task nimmt die wetterrelevanten Standorttypen `outdoor`, `greenhouse` und `balcony` (§3.2); ein Run ohne Ort erreicht ihn nicht.
2. **ET₀ und Kc des laufenden Tages:** im Rückfall wie bisher das Wetter des lokalen Tages nach F-28; im Speicherpfad das Wetter des Bilanztags selbst (§3.1, „Regen je Bilanztag“), ohne solches das nach F-28. Kc nach §3.2.
3. **Stufe bestimmen** (§3.1): Gefäß, erdlose Kultur, dann die Kapazitätskette.
4. **Rückfall:** die Tagesbilanz mit dem gemessenen Regen des Vortags und dem Regen des laufenden Tages. Es entsteht **nur der Datensatz des laufenden Tages**; Orte im Rückfall bekommen keine Folgetage, ihr Bedarf entsteht je Tag neu. Ein Zieldatum aus einer Vorausrechnung gibt es für sie nicht (Betreiberentscheidung 2026-12-10, dritte Runde).
5. **Speicherpfad:** Endstand des Vortags neu rechnen und festhalten, den laufenden Tag darauf aufsetzen, dann über den Horizont vorausrechnen.

**Vorausrechnung (nur Orte mit Speicher).** Die Bilanz rechnet über `horizon_days` Folgetage voraus (`IRRIGATION_DEMAND_HORIZON_DAYS`, Default 3; Review §7 Nr. 14): die Tage T+1 bis T+3 als eigene Datensätze mit `is_lookahead = true`. Je Folgetag hält der Datensatz fest: ET₀ aus der Prognose dieses Tages mit Methode und Qualität seiner eigenen Berechnung, ETc, den Regen mit Herkunft, den Speicherstand (Anfang und Ende) und den Netto-Bedarf in mm und Litern.

- **Kc der Folgetage.** Die Folgetage rechnen mit dem **Kc des laufenden Tages** (§3.2); eine Phase, die im Horizont wechselt, wird nicht vorweggenommen.
- **Regen der Folgetage.** Vorhergesagter Regen füllt die Folgetage ungekürzt, mit der Herkunft `forecast`; jede Neuberechnung ersetzt ihn, sobald der Tag gemessen ist. Die Regenexposition gilt wie am laufenden Tag.
- **Tag ohne Prognose.** Ein Folgetag ohne Prognose rechnet mit Regen 0 und der ETc des Vortags (Review §2 Parameter 14).
- **Gießen.** Für Folgetage gibt es kein bestätigtes Gießen; die Vorausrechnung unterstellt auch keines. Der Speicher zehrt über den Horizont weiter.
- **Erster Tag mit Bedarf.** Der Datensatz des laufenden Tages trägt `first_demand_date`: den ersten Tag ab dem laufenden Tag, an dem die Entleerung die Schwelle erreicht, oder `None`, wenn im Horizont keiner liegt.

**Aufrufbarer Rechenschritt.** Der Rechenschritt ist eine reine Funktion: Er rechnet ab einem **vorgegebenen Speicherstand** mit **vorgegebenen Regenmengen** für Vortag, laufenden Tag und Folgetage und liefert je Tag Speicherstand und Bedarf sowie den ersten Tag mit Bedarf. Der Task ruft ihn mit den gewählten Wetterwerten auf. Andere Aufrufer geben eigene Regenmengen vor: F-30 (regenbedingt verschobene Gießerinnerung) rechnet so **ohne vorhergesagten Regen**, um zu prüfen, ob gemessener Regen allein den Bedarf deckt.

**Leser von „neuester Bedarf“.** Weil Folgetage unter einem späteren Datum gespeichert sind, liest jeder Leser des neuesten Bedarfs **höchstens bis heute** (UTC): Die Abfragen für Run und Standort nehmen eine Obergrenze `on_or_before` (heute) und liefern nie einen Folgetag. Das betrifft die ET-Gießmenge des Gießdienstes (`WateringService`), die Verschiebung der Gieß-Erinnerungen (§3.4, nur der Datensatz von heute) und den Zonenstatus (REQ-053 GP-FR-113, der den Bedarf des heutigen Tages liest). Zonenstatus und ET-Gießmenge folgen damit dem neuen Bedarf: Unter der Schwelle ist er 0, ab der Schwelle die Entleerung. Der Lese-Endpunkt der Wasserbilanz (§4) ist der einzige Leser, der Folgetage ausgibt, und auch er nur hinter einem tatsächlichen Datensatz von heute.

**Beat-Schedule (Sicherheitsnetz, #2934):** `irrigation-demand-compute-daily` um **06:40 UTC** bleibt, damit jeder Tag einen Bedarf erhält, auch ohne Abruf an diesem Tag. Zusammen mit den Läufen nach jedem erfolgreichen Abruf schreiben bis zu fünf Läufe am Tag je Standort, Durchlauf und Tag denselben Datensatz neu (Upsert). Im Speicherpfad schreibt jeder Lauf zusätzlich den Datensatz des Vortags (neu gerechneter Endstand) und die Folgetage; weil der laufende Tag vom gespeicherten Endstand des Vortags ausgeht, liefern alle Läufe eines Tages bei gleichen Eingängen dasselbe (§3.1 „Kette und Idempotenz“).

**Verschiebung nach jedem Lauf (F-30).** Jeder Lauf von `compute_irrigation_demand` reiht am Ende `defer_watering_tasks` ein (§3.4): nach einem planmäßigen oder von Hand gestarteten Wetterabruf, nach dem Sicherheitsnetz und in der morgendlichen Kette.

**Morgendliche Kette (F-30).** Sind Wetterabruf (`WEATHER_ENABLED`) und Bedarfsberechnung (`IRRIGATION_DEMAND_ENABLED`) eingeschaltet, startet der Beat `morning-care-chain-daily` um **06:05 UTC** die Kette, unabhängig davon, ob ein Wetterabruf fällig ist:

`read_measured_rain` (REQ-046 §3.5b) → `compute_irrigation_demand` → `defer_watering_tasks` → `notifications.dispatch_due_care` → `notifications.send_daily_summary`

- Jedes Glied reiht das nächste ein, wenn es fertig ist; auf einen Abstand zwischen Uhrzeiten verlässt sich nichts.
- **Startzeit.** 06:05 UTC liegt auch im Winter nach dem Ende der voreingestellten Ruhezeit (07:00 Uhr in Berlin, 06:00 UTC), in der eine Erinnerung nicht zugestellt, sondern zurückgestellt würde. Am Erzeugen der Pflegeaufgaben hängt die Startzeit nicht: `care-generate-reminders-daily` läuft alle 24 Stunden, aber zu keiner festen Uhrzeit. Eine Erinnerung, die erst nach dem Lauf der Kette entsteht, wird von der Kette dieses Morgens weder verschoben noch verschickt.
- **Zeitgrenze.** Versand und Tagesübersicht behalten eigene Beats um **06:25** und **06:30 UTC**. Sie senden, wenn die Kette bis dahin nicht gesendet hat; die Erinnerungen gehen dann unverschoben hinaus. Die Laufzeit der Glieder vor dem Versand ist begrenzt (5, 8 und 5 Minuten), zusammen unter der Spanne bis zur Zeitgrenze.
- **Genau einmal.** Versand und Tagesübersicht beanspruchen den Tag (UTC) vor dem Senden in `system_settings`; wer zu spät kommt, sendet nicht. Scheitert ein Versand mit einem Fehler oder bei allen Mandanten, für die er etwas zu senden versucht, wird der Anspruch zurückgegeben. Ein beendeter Versand wird am Anspruch vermerkt; findet die Zeitgrenze einen Anspruch ohne diesen Vermerk, protokolliert sie einen Fehler und sendet nicht erneut, weil ein Teil der Erinnerungen schon zugestellt sein kann. Ein verspätetes Glied eines früheren Tages sendet nicht.
- **Alle Mandanten.** Auch Mandanten ohne Wetterquelle bekommen ihre Erinnerungen in einer solchen Installation am Ende der Kette, spätestens an der Zeitgrenze.
- **Ohne Kette.** Ist einer der beiden Schalter aus, laufen Versand und Tagesübersicht wie bisher um 06:05 und 06:30 UTC.
- **Bekannte Grenze.** Regen nach dem Versand ändert die Erinnerung des Tages nicht mehr.

### 3.4 Verschieben der Gieß-Erinnerung (REQ-022)

Zeigt die Bilanz keinen Bedarf, wird die offene Gieß-Erinnerung der betroffenen Pflanzen **verschoben**, nicht unterdrückt (seit Version 1.8; die frühere Unterdrückung in der `CareReminderEngine` bekam nie Daten und ist entfernt, #3266). Verschoben wird dieselbe Aufgabe; es entsteht kein neues Vorkommen. Allein der `WateringDeferralService` entscheidet das. Er läuft als Task `defer_watering_tasks` nach **jeder** Bedarfsberechnung (§3.3).

**Betroffen** sind offene, noch nicht begonnene Gieß-Erinnerungen (Kategorie `care_reminder`, Typ `watering`), die bis zum Ende des laufenden Tages (UTC) fällig oder bereits verschoben sind und deren Pflanze einem Run mit einem Bedarfsdatensatz von heute angehört. Pflanzen ohne Run und Standorte ohne `IrrigationDemand` (etwa Indoor) behalten die Intervall-Logik aus REQ-022. Steht eine Pflanze in mehreren Runs, wird nur verschoben, wenn keiner Bedarf zeigt; es gilt der früheste Zieltag. Für die Gießaufgaben aus dem Gießplan eines Runs gilt der Abschnitt „Gießaufgaben aus dem Gießplan“ unten.

**Rechnung ohne Prognose.** Vorhergesagter Regen löst nie eine Verschiebung aus und verlängert keine. Maßgeblich ist deshalb nicht `net_demand_mm_capped`, sondern `deferral_net_demand_mm` (§2.2): derselbe Rechenschritt (§3.3) ab dem Speicherstand zu **Beginn des Vortags**, wobei jeder nicht gemessene Regen mit 0 mm zählt; gemessener, angerechneter Regen des Vortags und des laufenden Tages sowie bestätigtes Gießen zählen. Ein Messwert des laufenden Tages gilt hier den ganzen Tag, auch wenn er älter als 6 Stunden ist. Lässt sich der Vortag nicht neu rechnen (erster Tag, Datenlücke), beginnt die Rechnung am Speicherstand des laufenden Tages. Im Rückfall gelten dieselben zwei Tage. **Bekannte Grenze:** Ein Tag vor dem Vortag, den die Bilanz mit der Prognose gefüllt hat, bleibt im Speicherstand enthalten. Bilanz und Widget (§4) rechnen die Prognose weiter ein, wo kein Messwert vorliegt.

**Zieldatum.** Der erste Tag der Vorausrechnung ohne vorhergesagten Regen, an dem wieder Bedarf besteht (`deferral_first_demand_date`). Hat der Ort keinen Speicher oder liegt im Horizont kein solcher Tag, ist es **morgen**. Jeder Lauf bestimmt das Zieldatum neu, in beide Richtungen, aber nie vor dem ursprünglichen Fälligkeitsdatum. Besteht heute Bedarf, ist eine verschobene Aufgabe heute fällig. Der ursprüngliche Termin bleibt über mehrere Verschiebungen derselbe.

**Vermerk.** Regenmenge und Messtag, wenn gemessener, angerechneter Regen beigetragen hat: die Summe aus Vortag und laufendem Tag, mit dem jüngsten Tag, an dem Regen gemessen wurde, als „12 mm Regen **bis** 14.06.2026“, weil die Menge nicht allein an diesem Tag gefallen sein muss. Liegt der Regen länger zurück und wirkt im Speicher nach, bleibt der bisherige Vermerk stehen. Sonst lautet er „Boden noch ausreichend feucht“.

**Zurückholen.** Der Nutzer kann eine verschobene Aufgabe in der Aufgabenliste zurückholen. Sie ist dann zum ursprünglichen Termin fällig und wird am selben Tag nicht erneut verschoben; der Tag ist der **UTC-Tag**, unter dem auch der Bedarfsdatensatz steht. Ändert der Nutzer das Fälligkeitsdatum selbst, ersetzt das die Verschiebung ebenso.

**Gießaufgaben aus dem Gießplan (seit Version 1.9).** Dieselben Regeln gelten für die offenen Aufgaben, die `generate_watering_tasks` (REQ-004) für einen Run anlegt (`watering:{run}:{date}` und `watering:{run}:{channel}:{date}`), wenn sie eine **reine Wassergabe** sind. Der Bedarf ist der des Runs, zu dem die Aufgabe gehört. Eine Düngegabe verschiebt der Regen nicht; sie bleibt fällig.

- **Merkmal.** Es entscheidet der Nährstoffplan des Runs, nicht Name, Bezeichnung oder Kategorie der Aufgabe, und zwar das, was die Dosierung (REQ-004 §4b) dem Wasser zusetzen würde. Geprüft wird jeder Phaseneintrag, weil die Aufgabe einen Phasenwechsel überdauern kann. Im Zweifel ist es eine Düngegabe, auch wenn der Plan den Kanal nicht (mehr) führt. Das Merkmal darf deshalb strenger sein als die Dosierung, nie großzügiger.
- **Nährstoffziel:** Ein Phaseneintrag hat eines, wenn sein NPK-Verhältnis nicht 0-0-0 ist oder ein EC-Ziel oder eine Angabe in ppm (Calcium, Magnesium, Schwefel, Eisen, Bor, Mangan, Zink, Kupfer, Molybdän) über 0 liegt.
- **Kanal-Aufgabe:** rein, wenn der Kanal in keinem Eintrag eine Düngerdosis, ein eigenes EC-Ziel über 0 oder die Ausbringart `top_dress` oder `foliar` trägt **und** kein Eintrag, der ihn führt, zugleich ein wirksames EC-Ziel über 0 und ein Ziel für Calcium oder Magnesium hat. In diesem Fall gibt die Dosierung automatisch CalMag zu. Hat ein Eintrag, der den Kanal führt, ein Nährstoffziel, aber noch keinen aktiven Kanal mit einer Düngerdosis, ist das Rezept noch nicht eingetragen: Dann gelten alle seine Kanäle als Düngegabe. Bringt ein anderer aktiver Kanal des Eintrags die Dünger, bleibt der Kanal mit klarem Wasser rein. **Ein Kanal mit CalMag oder einem anderen Zusatz gilt nicht als reine Wassergabe** (Betreiberentscheidung 2026-12-26, #3266). Das Wasserprofil spielt dabei keine Rolle, weil es sich ändern kann.
- **Aufgabe für den ganzen Run:** rein, wenn kein Eintrag ein Nährstoffziel oder einen düngenden Kanal trägt und weder der Gießplan noch der Override eines Eintrags `top_dress` oder `foliar` ausbringt (#3450).
- **Mehrere Kanäle:** Die Entscheidung fällt je Kanal.
- **Eine Aufgabe am Zieltag.** Solange eine verschobene Aufgabe offen ist, legt der Erzeuger für denselben Kanal keine weitere an, ebenso am Tag des Zurückholens und an dem Tag, an dem sie abgeschlossen oder übersprungen wird. Das gilt nur, solange der Kanal eine reine Wassergabe ist: Bekommt er Dünger, legt der Erzeuger die fällige Aufgabe an. Sind mehrere Aufgaben desselben Kanals offen, trägt die älteste die Verschiebung; die übrigen werden als übersprungen geschlossen, weil sie dieselbe Wassergabe meinen. Jeder Lauf ohne Bedarf holt das nach, falls neben der verschobenen noch eine offen ist. Eine Aufgabe, die der Nutzer wieder geöffnet hat, bleibt offen.
- **Uhrzeit.** Die Aufgabe behält am Zieltag ihre Uhrzeit.
- **Neue Aufgaben.** Hat der Erzeuger Aufgaben angelegt, reiht er `defer_watering_tasks` ein; eine Aufgabe, die erst nach der letzten Bedarfsberechnung des Tages entsteht, bleibt so nicht unnötig fällig.
- **Geänderter Plan.** Bekommt der Kanal einer verschobenen Aufgabe nachträglich Dünger, geht sie auf ihren ursprünglichen Termin zurück.
- **Nicht betroffen:** Diese Aufgaben haben keine Eskalationsstufe und gehören nicht zum morgendlichen Versand der Pflege-Erinnerungen.

**Was die Verschiebung nicht ist.** Sie ist kein Schlummern (REQ-022): keine Grenze von 7 Tagen, keine Bestätigung. Sie fließt nicht ins adaptive Lernen ein, ebenso wenig das Intervall, das mit der Bestätigung einer verschobenen Aufgabe endet. Die Eskalationsstufe bleibt, bereits gesendete Überfällig-Hinweise werden erledigt. Die Benachrichtigung folgt nur über den `NotificationPropagationService` (ADR-008). Ein geändertes Pflegeprofil oder eine Neubestimmung der offenen Aufgabe hebt die Verschiebung nicht auf; tritt die Pflanze in eine Ruhephase ohne Gießen ein, wird die Aufgabe wie sonst geschlossen. Eine wegen Regen übersprungene Zonen-Runde (REQ-053 GP-FR-117) ändert an der Verschiebung nichts, und die Runde bleibt dokumentiert.

Diese Regel ersetzt die frühere Prognoseregel aus REQ-005 (Erinnerung bei mehr als 5 mm vorhergesagtem Regen unterdrücken oder verschieben).

## 4. Frontend-Integration

- **Standort-Detailseite (REQ-002):** Widget **„Wasserbilanz“** für die wetterrelevanten Standorttypen `outdoor`, `greenhouse` und `balcony`, mit oder ohne GPS-Koordinaten. Es ist kein Dashboard-Widget und steht nicht in der Widget-Registry (REQ-045). Inhalt und Regeln unten.
- **Pflege-Dashboard (REQ-022, `PflegeDashboardPage`):** Gieß-Karten zeigen bei vorhandener Bilanz statt "fällig in X Tagen" den **Bedarf in Litern**. Eine verschobene Gieß-Erinnerung (§3.4) zeigt es nicht als fällig.
- **Aufgabenliste (REQ-006, `TaskQueuePage`):** Eine verschobene Gieß-Erinnerung oder Gießplan-Aufgabe trägt bis zu ihrem neuen Termin den Vermerk aus §3.4 („Verschoben: 12 mm Regen bis 14.06.2026, Regenmesser“ oder „Verschoben: Boden noch ausreichend feucht“) und die Aktion **„Zurückholen“** (ab Gärtner).
- **Kc-Pflege (Expertenmodus, REQ-021):** In den GrowthPhase-/Species-Editierdialogen erscheint hinter `ExpertiseFieldWrapper` (Stufe `expert`) ein Feld **"Kulturkoeffizient (Kc)"** mit Hinweis auf den FAO-56-Default; leeres Feld = Tabellen-Fallback.
- **MUI:** Wasserbilanz als `Card` mit einer Karte je Tag, auf dem Telefon untereinander (keine Tabelle, kein horizontales Scrollen); Speicherstand als Text und `LinearProgress`; Methoden-Qualität als `Chip` (high=grün, medium=gelb, low=grau) mit Tooltip.

**Widget „Wasserbilanz“ (Version 1.7).** Es zeigt, was der Task gespeichert hat (§2.2), und rechnet nichts. Quelle ist `GET /sites/{site_key}/water-balance` („Autorisierung“).

- **Je Pflanzdurchlauf ein Block** mit Name und Ort. Abgeschlossene Durchläufe stehen hinter einer Schaltfläche, solange es andere gibt.
- **Je Tag** ET₀, ETc, Niederschlag, Speicherstand am Tagesende (von der Kapazität), Netto-Gießbedarf in mm und Litern sowie Methode und Qualität. Orte mit Speicher zeigen heute und die Folgetage der Vorausrechnung (§3.3); ihre Zahl folgt `IRRIGATION_DEMAND_HORIZON_DAYS`. „Heute“ ist der Bilanztag, ein UTC-Kalendertag (§2.2).
- **Ort ohne Speicher (Rückfall):** nur heute, mit dem Grund aus `fallback_reason` als Text, warum Speicherstand und Folgetage fehlen. Die Regenmengen des Datensatzes stehen getrennt, je mit Tag und Herkunft; ohne Messwert des Vortags ist es nur eine.
- **Herkunft des Regens:** gemessen oder vorhergesagt, mit derselben Kennzeichnung wie `WeatherProvenanceBadge` (REQ-046 §4.2). Ein Tag ohne Wetterwert (`gap`) trägt keine der beiden, sondern den Vermerk, dass mit 0 mm gerechnet ist.
- **Regen, der nicht zählt** (`credited = false`, unter Glas oder Dach), ist als „nicht angerechnet“ gekennzeichnet.
- **Leerzustand:** Hat kein Durchlauf des Standorts einen tatsächlichen Datensatz von heute (kein Durchlauf, keine GPS-Koordinaten, keine Wetterdaten, Berechnung ausgefallen oder am UTC-Tag noch nicht gelaufen), zeigt das Widget den Leerzustand. Weder ein Datensatz von gestern noch ein gestern vorausgerechneter Folgetag ersetzt ihn. Lade- und Fehlerzustand (mit „Erneut versuchen“) sind eigene Zustände.

**Hinweis bei Abweichung von Messung und Prognose.** Liegen gemessener und vorhergesagter Regen des letzten abgeschlossenen Tages (gestern) um **mindestens 10 mm** auseinander (Review §7 Nr. 15), zeigt das Widget für den Standort einen Hinweis mit beiden Werten. Kein Wert wird korrigiert. Für den laufenden Tag gibt es keinen Hinweis.

- „Gestern“ ist der **lokale** Vortag des Standorts (`Site.timezone`); Messung und Prognose gehören ihm über Datumsgleichheit an.
- **Prognosewert** ist der gespeicherte Prognose-Datensatz dieses Datums in seinem zuletzt gespeicherten Stand, nicht die Morgenprognose. Der Hinweis nennt Datum und Uhrzeit dieses Abrufs in der Zeitzone des Standorts. Bei einer Quelle, deren Abruffenster am UTC-Tag hängt (DWD), kann der Stand nach der lokalen Mitternacht noch einmal überschrieben sein; dann gilt dieser Stand, und der genannte Zeitpunkt liegt am Folgetag.
- Bei mehreren eingeschalteten Quellen gilt die mit der höchsten Priorität (REQ-046). Datensätze einer nicht aktiven Quelle und Reanalyse-Datensätze zählen nicht.
- **Kein Hinweis**, wenn der Messwert oder der Prognosewert fehlt, wenn an keinem Ort des Standorts Regen angerechnet wird oder wenn der Standort keinen Bedarfsdatensatz von heute hat.

**i18n-Keys (DE/EN, `react-i18next`):**

```
pages.irrigation.waterBalance.*              // Titel, Beschreibung, Beschriftungen, Zustände, Hinweis
enums.etMethod.*                             // fao56_penman_monteith, hargreaves
enums.etQuality.*, enums.etQualityHint.*     // high, medium, low
enums.waterBalanceFallbackReason.*           // vessel, soilless, no_capacity
fields.cropCoefficientKc                     // "Kulturkoeffizient (Kc)"
```

## 5. Konfiguration, Deployment & Lizenz

- **pip-Dependency:** PyPI-Paket **`aquacropeto`** (`pip install aquacropeto`; Import-Name `aquacrop_eto`), der API-kompatible PyETo-Fork. Eintrag in `pyproject.toml` des Backends; Renovate hält die Version aktuell. (Original-PyETo ist **nicht** pip-installierbar und wird **nicht** verwendet.)
  - **Python-3.14-Vorbehalt:** Letztes `aquacropeto`-Release stammt aus 2022. Vor Produktiveinsatz die Lauffähigkeit unter Python 3.14 verifizieren; falls inkompatibel, den BSD-3-Clause-Source **vendored** ins Backend übernehmen und dabei die **Copyright-Notice „Mark Richards" erhalten**.
- **Lizenz-Verträglichkeit:** `aquacropeto` ist BSD 3-Clause — permissiv, kompatibel mit der MIT-lizenzierten Kamerplanter-Codebasis; keine Copyleft-Verpflichtung. Fallback-Option `evapotranspiration` (PyPI, MIT, Beta 2020) ist ebenfalls permissiv. **`pyTSEB` ist verifiziert GPL-3.0-or-later (starkes Copyleft) und als Dependency tabu** — ein Import würde die öffentlich verteilte MIT-Codebasis auf GPL zwingen (Outbound-Inkompatibilität); zulässig nur als eigenständiger Nachbau oder prozessgetrennter Microservice. Verifizierte Bewertung: `spec/analysis/awesome-agriculture-lizenz-und-nutzungsanalyse.md`.
- **Offline-Fähigkeit:** PyETo/`aquacropeto` ist **reine Berechnung** ohne Netzwerk-Calls. Alle Eingaben kommen aus `weather_forecasts` (REQ-005) und `Site`/`Substrate` (REQ-002/019). Damit kein zusätzlicher externer Dienst, kein API-Key, keine Rate-Limits, voll cluster-intern.
- **Konfig-Defaults (Env):**
  - `IRRIGATION_DEMAND_HORIZON_DAYS=3` — Zahl der Folgetage, über die die Bodenwasser-Bilanz vorausrechnet (§3.3). Wirkt nur an Orten mit Speicher; Orte im Rückfall bekommen keine Folgetage. Der Wert 3 ist die vorhandene Konfiguration, kein agronomischer Wert (Review §2 Parameter 14, §7 Nr. 14). Bis Version 1.5 war der Schalter hier genannt, aber im Code nicht angebunden; der Task schrieb nur den laufenden Tag.
  - `IRRIGATION_EFFECTIVE_PRECIP_RUNOFF_FACTOR=0.8` (Faktor der hauseigenen Regel bei >5 mm) — gilt seit Version 1.6 nur noch im Rückfall (§3.1). Der Code liest diesen Schalter nicht; Schwelle (5 mm) und Faktor (0,8) stehen als Konstanten im Calculator.
  - `IRRIGATION_KC_GLOBAL_DEFAULT=0.8`
  - `IRRIGATION_DEMAND_ENABLED=true`
  - **Keine Konfiguration** sind die Tabelle der nutzbaren Feldkapazität je Bodenart, die Bedarfsschwelle 0,40 und der Deckel der Wurzeltiefe von 30 cm (§3.1): Sie stehen fest im Code. Der Standardwert der Speicherkapazität ist kein Schalter, sondern ein Feld am Standort (`Site.soil_water_capacity_default_mm_per_dm`).
- **DSGVO (REQ-025):** ET₀-Berechnung verarbeitet **keine Personendaten**. Einziger personenbezogener Aspekt: der **GPS-Standortbezug** der Site (Breitengrad als Eingabe). Dieser ist bereits in REQ-002 (`gps_coordinates`) erfasst und durch dessen Consent-/Retention-Regeln abgedeckt; REQ-037 führt keine neue Personendaten-Kategorie ein. `irrigation_demands` enthält nur abgeleitete physikalische Größen und referenziert die Site per Key.

## 6. Abhängigkeiten

| REQ | Beziehung | Impact |
|-----|-----------|--------|
| REQ-005 (Hybrid-Sensorik/Wetter) | **benötigt** — liest `weather_forecasts` (`temp_min_c`, `temp_max_c`, `precipitation_mm`, `humidity_percent`, `wind_speed_kmh`, `source`); Task läuft nach `fetch_weather_forecasts` | **HOCH** — ohne Wetterdaten keine ET₀-Berechnung |
| REQ-004 (Dünge-/Bewässerungs-Logik) | **erweitert** — ergänzt die Freiland-Bewässerung um physikalische Bedarfsberechnung; ergänzt `WaterMixCalculator`/area-based dosing um Volumen-Empfehlung | **HOCH** |
| REQ-022 (Pflegeerinnerungen) | **erweitert / speist** — der `WateringDeferralService` verschiebt die offene Gieß-Erinnerung, solange `IrrigationDemand` keinen Bedarf zeigt (§3.4); das Intervall bleibt bei REQ-022 | **HOCH** |
| REQ-002 (Standortverwaltung) | **benötigt** — `Site.type ∈ {outdoor, greenhouse, balcony}`, `gps_coordinates` (Breitengrad), `total_area_m2`/Slot-`area_m2`, `hemisphere` | **HOCH** |
| REQ-019 (Substratverwaltung) | **benötigt** — `easily_available_water_percent` (leicht verfügbares Wasser) für die Speicherkapazität eines Hochbeets (§3.1) und der Substrattyp für den Ausschluss erdloser Kultur; **nicht** `water_holding_capacity_percent` | **MITTEL** |
| REQ-003 (Phasensteuerung) | **erweitert** — `GrowthPhase.crop_coefficient_kc` je Phase | **MITTEL** |
| REQ-013 (Pflanzdurchlauf) | **nutzt** — `IrrigationDemand` optional je aktivem `PlantingRun` (`irrigated_area_m2`) | **MITTEL** |
| REQ-053 (Garten-/Beetplanung) | **benötigt / speist** — `Location.height_m`, `soil_profile` (`substrate_key`, `soil_texture`, `growing_medium_kind`), `irrigation_system`, Bewässerungszone mit `application_efficiency`, bestätigtes Gießen als `care_events` der Kategorie `watering`; der Zonenstatus (GP-FR-113) liest den Bedarf des laufenden Tages | **HOCH** |
| REQ-006 (Aufgaben) | **speist** — hoher Netto-Bedarf kann Gieß-Task hoher Priorität auslösen | **NIEDRIG** |
| REQ-021 (UI-Erfahrungsstufen) | **nutzt** — Kc-Feld nur im Expertenmodus (`ExpertiseFieldWrapper`) | **NIEDRIG** |
| REQ-025 (DSGVO) | **berührt** — nur indirekter GPS-Standortbezug, bereits durch REQ-002 abgedeckt; keine neue Datenkategorie | **NIEDRIG** |

**Zukunfts-Option (nicht Teil v1.0):** Satellitengestützte ET-Schätzung (Two-Source Energy Balance aus thermischem Remote-Sensing) für großflächige Outdoor-Betriebe — separater REQ. 🔴 **`pyTSEB` darf dabei nicht als Dependency eingebunden werden:** Es ist verifiziert **GPL-3.0-or-later** und damit unvereinbar mit dem MIT-Outbound der öffentlich verteilten Kamerplanter-Codebasis. Falls die TSEB-Methodik benötigt wird, ist sie **eigenständig nachzubauen** ODER `pyTSEB` **strikt prozessgetrennt als eigener Microservice** (kein Code-Import) zu betreiben. Siehe `spec/analysis/awesome-agriculture-lizenz-und-nutzungsanalyse.md`.

## Autorisierung

**Standardregel:** Alle Endpunkte dieses Dokuments erfordern Anmeldung und Mitgliedschaft im
adressierten Mandanten, sofern nicht anders angegeben.

> **Vokabular:** Schema aus **REQ-049 §3.3**, Werte nach **REQ-049 §3.1** (Alle Rollen / Ab Gärtner / Nur Leitung /
> Technik / Verwaltung / Plattform-Admin). Ergänzt mit v1.2 (#2121, MT-025) und **gegen den Code gemessen**
> (`develop` `b064e63b7`); wo das Zielbild abweicht, steht es in der Spalte Sonderaktionen.

| Ressource | Lesen | Anlegen | Ändern | Löschen | Sonderaktionen |
|-----------|-------|---------|--------|---------|----------------|
| `irrigation_demands` (Wasserbilanz je Standort, seit v1.6 mit Speicherstand, Stufe und Folgetagen) | Alle Rollen — `GET /api/v1/t/{tenant_slug}/sites/{site_key}/water-balance`; mittelbar auch über die Pflegeerinnerungen (REQ-022) | — (nur System) | — (nur System) | — (Mandantenlöschung) | **Nur ein Lese-Endpunkt** (seit v1.7), für das Widget „Wasserbilanz“ (§4). Ein unbekannter Standort und der eines anderen Mandanten antworten gleich mit 404; wer nicht Mitglied des adressierten Mandanten ist, erhält wie auf jeder Mandanten-Route 403. Die Antwort trägt je Run und Tag die Bilanz (§2.2, ohne die Angaben zum Kc) und, auch für einen Standort ohne Run, den gemessenen und den vorhergesagten Regen des lokalen Vortags mit dem Zeitpunkt des Prognoseabrufs. Geschrieben ausschließlich vom Celery-Task `compute_irrigation_demand` (Schalter `IRRIGATION_DEMAND_ENABLED`), gelesen vom `WateringDeferralService` (§3.4), dessen Zurückholen `POST /api/v1/t/{tenant_slug}/tasks/{key}/restore-deferral` den Rechten der Aufgabe folgt (REQ-006, Ab Gärtner); jede Zeile trägt den `tenant_key` ihres Standorts und fällt unter das Mandanten-Löschinventar |
| Standardwert der Speicherkapazität am Standort (`Site.soil_water_capacity_default_mm_per_dm`) | wie der Standort (REQ-002) | **Nur Leitung** (setzen) | **Nur Leitung** | **Nur Leitung** (löschen = Feld leeren) | Feld des Standorts, kein eigener Endpunkt. Ein Schreibzugriff ohne Leitungsrolle, der den Wert setzt, ändert oder leert, wird mit 403 abgelehnt; die übrigen Felder des Standorts folgen weiter REQ-002 |
| Regen-Überschreibung je Ort (`Location.rain_exposed`) | wie der Ort (REQ-002) | **Nur Leitung** (setzen) | **Nur Leitung** | **Nur Leitung** (löschen = Feld leeren, es gilt wieder die Vorgabe des Standorttyps) | Feld des Orts, kein eigener Endpunkt. Ein Schreibzugriff ohne Leitungsrolle, der den Wert setzt, ändert oder leert, wird mit 403 abgelehnt; ein Schreibzugriff, der das Feld nicht ändert, folgt weiter REQ-002 |
| Kulturkoeffizient `kc` an `GrowthPhase`/`Species` | wie die Trägerressource | wie die Trägerressource | wie die Trägerressource | wie die Trägerressource | Folgt REQ-001 bzw. REQ-003 §4 (globale Zeilen: Plattform-Admin) |

## 7. Akzeptanzkriterien

**Szenario 1 — Penman-Monteith bei vollständigen Wetterdaten**
- **GIVEN** eine `outdoor`-Site mit `gps_coordinates` und ein `weather_forecast` mit Tmin/Tmax, Feuchte und Wind
- **WHEN** `compute_irrigation_demand` läuft
- **THEN** wird ein `IrrigationDemand` mit `et_method = 'fao56_penman_monteith'`, `quality = 'high'` und positivem `etc_mm` geschrieben.

**Szenario 2 — Hargreaves-Fallback bei fehlenden Parametern**
- **GIVEN** ein `weather_forecast` mit nur Tmin/Tmax (kein Wind, keine Feuchte)
- **WHEN** ET₀ berechnet wird
- **THEN** wird `et_method = 'hargreaves'`, `quality = 'medium'` gesetzt und `method_reason` erklärt den Fallback; es wird **keine** Exception geworfen.

**Szenario 3 — Regen deckt Bedarf**
- **GIVEN** ein Ort im Rückfall (ohne Speicherkapazität), `ETc = 3.5 mm` und heute gemessene 12 mm Regen
- **WHEN** die Wasserbilanz berechnet wird
- **THEN** ist `net_demand_mm < 0` und `net_demand_mm_capped == 0`; die offene Gieß-Erinnerung (REQ-022) wird auf morgen **verschoben** und trägt den Vermerk „12 mm Regen“ mit dem Messtag.
- **AND** sind die 12 mm nur vorhergesagt, bleibt die Erinnerung fällig (§3.4).

**Szenario 4 — Empfehlung ist die Entleerung des Speichers, höchstens die Kapazität** (neu gefasst in Version 1.6; ersetzt „Deckelung durch Substrat“ mit `water_holding_capacity_mm`)
- **GIVEN** ein Freiland-Beet mit der Bodenart `loam` und 30 cm Wurzeltiefe (`capacity_mm = 48`), dessen Speicher am Tagesanfang weniger enthält, als die ETc des Tages zehrt, ohne Regen und ohne Gießen
- **WHEN** die Bodenwasser-Bilanz berechnet wird
- **THEN** ist `store_end_mm == 0` (der Speicher fällt nicht unter 0) und `net_demand_mm == net_demand_mm_capped == 48`: Die Empfehlung ist die Entleerung und nie größer als `capacity_mm`, gleich wie hoch die ETc ist; `recommended_volume_liters` ist 48 × Fläche.

**Szenario 5 — Kc-Prioritäts-Kaskade**
- **GIVEN** eine `GrowthPhase` mit `crop_coefficient_kc = 1.1` und ein abweichender `KC_DEFAULTS`-Tabellenwert
- **WHEN** `resolve_kc` aufgerufen wird
- **THEN** wird `1.1` verwendet (`kc_used == 1.1`), nicht der Tabellen-Default.

**Szenario 6 — Indoor wird übersprungen**
- **GIVEN** eine `indoor`-Site
- **WHEN** `compute_irrigation_demand` läuft
- **THEN** wird **kein** `IrrigationDemand` erzeugt; die Gieß-Logik bleibt rein intervallbasiert (REQ-022).

**Szenario 7 — Volumen-Empfehlung**
- **GIVEN** `net_demand_mm_capped = 4` und `irrigated_area_m2 = 5`
- **WHEN** das Volumen berechnet wird
- **THEN** ist `recommended_volume_liters == 20.0` (1 mm = 1 L/m²).

**Szenario 8 — Überlauf: Regen über die Kapazität hinaus geht verloren**
- **GIVEN** ein Freiland-Beet mit der Bodenart `sand` und 30 cm Wurzeltiefe (`capacity_mm = 15`), `store_start_mm = 9`, gemessener Regen 12 mm und `ETc = 3.5 mm`
- **WHEN** die Bodenwasser-Bilanz berechnet wird
- **THEN** ist `store_end_mm == 15` (9 + 12 − 3,5 = 17,5 wird auf die Kapazität begrenzt), `effective_precipitation_mm == 12` (ungekürzt, die hauseigene Regel wirkt nicht), der Regen-Eingang trägt `origin = measured` und `credited = true`, und es gibt keinen Bedarf. Der Folgetag beginnt bei 15 mm, nicht bei 17,5 mm.

**Szenario 9 — Bedarf erst ab der Schwelle**
- **GIVEN** `capacity_mm = 15` (Schwelle 0,40 × 15 = 6 mm Entleerung)
- **WHEN** der Speicher am Tagesende bei 9,1 mm, bei 9 mm oder bei 8,9 mm steht
- **THEN** ist bei 9,1 mm (Entleerung 5,9 mm) `net_demand_mm == net_demand_mm_capped == 0` und `recommended_volume_liters == 0`; bei 9 mm (Entleerung 6 mm) ist der Bedarf 6 mm; bei 8,9 mm ist er 6,1 mm.

**Szenario 10 — Rückfall: gemessener Vortag und laufender Tag zählen zusammen**
- **GIVEN** ein Freiland-Ort ohne Speicherkapazität (`balance_tier = fallback`, `fallback_reason = no_capacity`), gemessener Regen des Vortags 3 mm und ein höchstens 6 Stunden alter Messwert des laufenden Tages von 3 mm
- **WHEN** die Tagesbilanz berechnet wird
- **THEN** ist `effective_precipitation_mm == 4.8` (hauseigene Regel auf die Summe 6 mm), `rain_inputs` trägt zwei Einträge (Vortag und laufender Tag, beide `measured`, beide `credited = true`), und `capacity_mm`, `store_start_mm` und `store_end_mm` sind leer; es entsteht kein Folgetag.
- **AND** ohne Messwert des Vortags trägt `rain_inputs` nur den Eintrag des laufenden Tages (ein vorhergesagter Wert für den Vortag zählt nicht); ein frischer Messwert von 0 mm neben einer Prognose von 10 mm zählt als 0 mm.

**Szenario 11 — Regen unter Glas zählt nicht**
- **GIVEN** ein Beet an einem Standort vom Typ `greenhouse`, `rain_exposed` nicht gesetzt, gemessener Regen 12 mm
- **WHEN** der Bedarf berechnet wird
- **THEN** trägt der Regen-Eingang `amount_mm = 12` und `credited = false`, `effective_precipitation_mm == 0`, und der Speicher steigt durch den Regen nicht; dasselbe gilt im Rückfall und für vorhergesagten Regen.
- **AND** setzt die Leitung `rain_exposed = true` am Ort, zählt der Regen (`credited = true`).

**Szenario 12 — Gießen ohne Menge füllt den Speicher**
- **GIVEN** ein Ort mit Speicher und eine nicht stornierte Gießbestätigung (`care_events`, Kategorie `watering`) ohne Menge am Bilanztag
- **WHEN** die Bodenwasser-Bilanz berechnet wird
- **THEN** ist `store_end_mm == capacity_mm`, `balance_notes` enthält `filled_without_volume`, und es gibt keinen Bedarf.
- **AND** ein `rainfall`-Pflegeereignis am selben Tag, mit oder ohne Menge, ändert die Bilanz nicht.

**Szenario 13 — Zwei Berechnungen am selben Tag liefern dasselbe**
- **GIVEN** ein Ort mit Speicher und ein Datensatz des Vortags
- **WHEN** `compute_irrigation_demand` am selben Tag zweimal mit denselben Eingängen läuft
- **THEN** tragen beide Läufe denselben `store_start_mm`, denselben `store_end_mm` und denselben Bedarf; der Speicher wird nicht zweimal aufgezehrt.
- **AND** liegt beim zweiten Lauf für den Vortag ein Messwert vor, wo der erste noch die Prognose nahm, ist der Endstand des Vortags neu gerechnet und der laufende Tag setzt darauf auf.

### Definition of Done

- [ ] `aquacropeto` (PyPI; Import `aquacrop_eto`) als pip-Dependency in `pyproject.toml`, Lizenz BSD-3-Clause dokumentiert; Python-3.14-Kompatibilität geprüft (sonst vendored mit erhaltener „Mark Richards"-Copyright-Notice).
- [ ] `EvapotranspirationCalculator` mit `calculate_et0` (PM + Hargreaves-Fallback) und `calculate_water_balance` implementiert und unit-getestet (deterministisch, keine I/O).
- [ ] `IrrigationDemand`-Modell + Collection `irrigation_demands` + Edges `has_irrigation_demand`/`demand_for_run` im named graph.
- [ ] `GrowthPhase.crop_coefficient_kc` + `Species.default_crop_coefficient_kc` + `KC_DEFAULTS`-Tabelle + `resolve_kc`-Kaskade.
- [ ] Celery-Task `compute_irrigation_demand` wird nach jedem erfolgreichen Wetterabruf eingereiht (REQ-046 §3.6a, #2934) und läuft täglich um 06:40 UTC sowie in der morgendlichen Kette (Start 06:05 UTC, Zeitgrenze 06:25 UTC; §3.3), läuft nur für `outdoor`/`greenhouse`/`balcony` mit GPS.
- [ ] Ohne Bedarf (gerechnet ohne vorhergesagten Regen) wird die offene Gieß-Erinnerung (REQ-022) verschoben, trägt einen Vermerk und lässt sich zurückholen (§3.4); je Morgen gibt es genau einen Versand und eine Tagesübersicht.
- [ ] Von den Gießaufgaben aus dem Gießplan eines Runs werden nur reine Wassergaben verschoben; ein Kanal mit Dünger, CalMag oder einem anderen Zusatz bleibt fällig, und am Zieltag steht je Kanal eine Aufgabe (§3.4).
- [ ] Frontend: Wasserbilanz-Widget auf der Standort-Detailseite (Speicherstand, Folgetage, Hinweis bei Abweichung ab 10 mm; kein Dashboard-Widget) mit Lese-Endpunkt, Kc-Feld im Expertenmodus, DE/EN-i18n vollständig.
- [ ] Alle 13 Akzeptanz-Szenarien als Tests grün; ruff/ESLint/TypeScript clean.
- [ ] Doku-Hinweis (REQ-005/022 Cross-Refs) ergänzt; Caveats (Kc-Beschaffung, Fallback-Genauigkeit, Indoor-Ausschluss) dokumentiert.
