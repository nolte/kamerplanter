# Spezifikation: REQ-037 - Evapotranspiration & bedarfsgerechte Bewässerung

```yaml
ID: REQ-037
Titel: Evapotranspiration (ET₀/ETc) & bedarfsgerechte Bewässerungsberechnung
Kategorie: Bewässerung & Düngung
Fokus: Beides
Technologie: Python 3.14+, PyETo, FastAPI, ArangoDB, Celery, React, TypeScript, MUI
Status: Entwurf
Version: 1.5 (Pflanzentyp an der Art, Zuordnung Kernrolle → Saisonstufe, Rechenregel der Spätstufe, Geltungsbereich der Typ-Tabelle, `kc_source` und Vermerke am Bedarfsdatensatz; F-36, #3002); 1.4 (Kc-Tabelle nach FAO-56 Tab. 12 mit Fundstelle je Zeile, Code folgt der Tabelle; #3160); 1.3 (Bewässerungsbedarf nach jedem erfolgreichen Wetterabruf und täglich um 06:40; #2934); 1.2 (Abschnitt Autorisierung nach REQ-049 §3.3, gegen den Code gemessen; #2121); 1.1
Abhängigkeit: REQ-004 (Dünge-Logik), REQ-005 (Hybrid-Sensorik/Wetter), REQ-022 (Pflegeerinnerungen), REQ-002 (Standort), REQ-019 (Substrat)
```

## Versionshistorie

| Version | Datum | Änderung |
|---------|-------|----------|
| 1.0 | 2026-06-19 | Initialer Entwurf — Integration von PyETo (awesome-agriculture). Berechnung der Referenz-Evapotranspiration ET₀ → ETc → Netto-Gießbedarf für Freiland- und Gewächshaus-Standorte. |
| 1.1 | 2026-06-20 | Lizenz-Schärfung: aquacropeto (BSD-3) als Dependency, pyTSEB (GPL-3.0) als Dependency ausgeschlossen |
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
- **Als Sparsamer** möchte ich, dass der berechnete Gießbedarf durch die Wasserhaltefähigkeit meines Substrats gedeckelt wird, **damit** mir nicht mehr Wasser empfohlen wird, als der Boden überhaupt speichern kann.

### Was ist PyETo und welche Lücke schließt es?

**PyETo** ist eine kleine, fokussierte Python-Bibliothek zur Berechnung der **Referenz-Evapotranspiration ET₀** (auch potenzielle Evapotranspiration / PET) aus meteorologischen Standarddaten. Sie implementiert drei etablierte agrarwissenschaftliche Verfahren:

- **FAO-56 Penman-Monteith** (Allen et al., 1998) — der internationale Referenzstandard; benötigt Temperatur, Luftfeuchte, Windgeschwindigkeit und Strahlung.
- **Hargreaves** (Hargreaves & Samani, 1982/1985) — robuster Fallback, der nur Min-/Max-Temperatur und extraterrestrische Strahlung (aus Breitengrad + Tag des Jahres) benötigt.
- **Thornthwaite** (1948) — rein temperaturbasiert, monatliche Auflösung (für unsere Zwecke nur als grober Notnagel relevant).

Die **Evapotranspiration** ist die Summe aus Bodenverdunstung und Pflanzentranspiration — also der reale Wasserverlust eines Bestands an die Atmosphäre. Aus ET₀ wird über den **Kulturkoeffizienten Kc** (crop coefficient, pro Art und Wachstumsphase) die **kulturspezifische Evapotranspiration ETc = ET₀ × Kc** berechnet. Der **Netto-Gießbedarf** ergibt sich aus `ETc − effektiver Niederschlag`, begrenzt durch die Wasserhaltefähigkeit des Substrats.

**Geschlossene Lücke:** REQ-004 (Dünge-/Bewässerungs-Logik) und REQ-022 (Pflegeerinnerungen) arbeiten heute mit **festen Gießintervallen** (z. B. `watering_interval_days`) plus saisonalen Multiplikatoren und einer einfachen Regen-Unterdrückung aus REQ-005. Es fehlt eine **physikalisch fundierte Bedarfsberechnung** für Freiland- und Gewächshaus-Kulturen. REQ-037 schließt diese Lücke: Es nutzt die in REQ-005 bereits beschafften `weather_forecasts` als **Input** und speist die berechnete Wasserbilanz **zurück** in die adaptiven Gießerinnerungen (REQ-022) und die Aufgabenplanung (REQ-006).

**Abgrenzung Indoor vs. Outdoor:** ET₀ ist primär **outdoor-relevant** (und für Gewächshäuser mit Wetterbezug bedingt nutzbar). Für reine **Indoor-Kulturen** ohne Wetterdaten ist die Penman-Monteith-/Hargreaves-Berechnung nicht sinnvoll — dort bleibt die Transpirations-/VPD-basierte Logik aus REQ-005 (`vpd`, Leaf-VPD) bzw. das feste Intervall aus REQ-022 maßgeblich. REQ-037 ist deshalb **nur für `Site.type ∈ {'outdoor', 'greenhouse'}`** aktiv.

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
    """Tages-Wasserbilanz pro Outdoor-/Gewaechshaus-Standort.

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
        ge=0, description="Effektiver Niederschlag (aus weather_forecasts.precipitation_mm, abzgl. Abfluss/Interzeption)."
    )

    # Wasserbilanz
    net_demand_mm: float = Field(
        description="Netto-Gießbedarf = ETc - effektiver Niederschlag (kann negativ sein = Wasserüberschuss)."
    )
    net_demand_mm_capped: float = Field(
        ge=0, description="Auf Substrat-Wasserhaltefaehigkeit begrenzter, nicht-negativer Netto-Bedarf."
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
```

**Herkunft und Vermerke des Kc.** `kc_source` nennt die Stufe der Kaskade (§3.2), aus der `kc_used` stammt. `kc_notes` ist eine Liste aus einem festen Vokabular mit genau drei Einträgen; gespeichert werden die englischen Schlüssel, in dieser Reihenfolge:

| Schlüssel | Bezeichnung | Gesetzt, wenn |
|-----------|-------------|---------------|
| `stage_assumed` | Stufe angenommen | der Kc aus der Typ-Tabelle stammt (`kc_source='plant_type_default'`) und die Stufe `mid` angenommen wurde, weil die Phase fehlt, sich nicht auflösen lässt oder ihre Kernrolle unbekannt ist (§2.1). Nicht bei einem Kc der Phase oder der Art und nicht an einem Zelt-Ort. |
| `unsourced` | unbelegt | der Kc aus einem Wert ohne Quelle stammt: aus einer der Typzeilen `herb`, `cannabis`, `shrub`, `green_manure`, aus einem Wert je Pflanzenkategorie oder aus dem Globaldefault. |
| `open_field_kc` | Freiland-Kc | der Kc aus der Typ-Tabelle stammt und der Run in einem Gefäß steht (§3.2). Die Tabellenwerte sind Freilandwerte für einen geschlossenen Bestand im gewachsenen Boden. |

Die Liste wird bei jedem Lauf vollständig geschrieben, auch leer: Der Upsert führt Felder zusammen, und ein ausgelassenes Feld ließe die Vermerke des vorigen Laufs stehen. Ein Datensatz aus der Zeit vor Version 1.5 hat das Feld nicht und liest sich als leere Liste. Einen Endpunkt, der `kc_source` oder `kc_notes` ausgibt, beschreibt diese Version nicht; wo der Nutzer die Herkunft sieht, ist offen.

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
  FILTER site.type IN ['outdoor', 'greenhouse']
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
        water_holding_capacity_mm: Optional[float] = None,
        irrigated_area_m2: Optional[float] = None,
    ) -> dict:
        """ETc, Netto-Bedarf und (optional) empfohlenes Volumen."""
        etc_mm = et0_mm * kc

        # Effektiver Niederschlag: grobe FAO-Faustregel (Abfluss/Interzeption bei Starkregen).
        eff_precip = precipitation_mm * 0.8 if precipitation_mm > 5 else precipitation_mm

        net_mm = etc_mm - eff_precip
        net_capped = max(0.0, net_mm)

        # Deckelung durch Substrat-Wasserhaltefaehigkeit (REQ-019): mehr Wasser kann der Boden
        # ohnehin nicht halten (Rest versickert).
        if water_holding_capacity_mm is not None:
            net_capped = min(net_capped, water_holding_capacity_mm)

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
    """Taeglich nach Wetter-Update: ET0/ETc/Wasserbilanz je Outdoor-/GH-Site & aktivem Run."""
    calc = EvapotranspirationCalculator()
    written = 0

    for site in irrigation_repo.iter_outdoor_and_greenhouse_sites():  # type in {'outdoor','greenhouse'}
        if not site.gps_coordinates:
            continue  # ohne GPS keine ET0-Berechnung -> ueberspringen, Log-Hinweis
        lat, lon = site.gps_coordinates

        for forecast in weather_repo.get_upcoming_forecasts(site.key, horizon_days=3):
            et0, method, reason = calc.calculate_et0(
                latitude_deg=lat,
                target_date=forecast.forecast_date,
                temp_min_c=forecast.temp_min_c,
                temp_max_c=forecast.temp_max_c,
                humidity_percent=forecast.humidity_percent,
                wind_speed_m_s=(forecast.wind_speed_kmh / 3.6) if forecast.wind_speed_kmh else None,
            )
            for run in planting_run_repo.active_runs_for_site(site.key):
                kc = kc_service.resolve_kc(run)
                whc_mm = substrate_service.water_holding_capacity_mm(run)   # aus REQ-019
                balance = calc.calculate_water_balance(
                    et0_mm=et0, kc=kc,
                    precipitation_mm=forecast.precipitation_mm,
                    water_holding_capacity_mm=whc_mm,
                    irrigated_area_m2=run.irrigated_area_m2,
                )
                irrigation_repo.upsert_demand(IrrigationDemand(
                    demand_id=generate_key(), site_key=site.key, planting_run_key=run.key,
                    target_date=forecast.forecast_date, et0_mm=round(et0, 2), kc_used=kc,
                    etc_mm=balance["etc_mm"], effective_precipitation_mm=balance["effective_precipitation_mm"],
                    net_demand_mm=balance["net_demand_mm"], net_demand_mm_capped=balance["net_demand_mm_capped"],
                    recommended_volume_liters=balance["recommended_volume_liters"],
                    et_method=method, method_reason=reason,
                    quality="high" if method == "fao56_penman_monteith" else "medium",
                    weather_source=forecast.source, computed_at=utcnow(),
                ))
                written += 1

    # Feedback an REQ-022: Gieß-Erinnerungen anhand der heutigen Wasserbilanz schaerfen/lockern
    care_reminder_service.apply_irrigation_demand()
    return {"demands_written": written}
```

**Beat-Schedule (Sicherheitsnetz, #2934):** `irrigation-demand-compute-daily` um **06:40 UTC** bleibt, damit jeder Tag einen Bedarf erhält, auch ohne Abruf an diesem Tag. Zusammen mit den Läufen nach jedem erfolgreichen Abruf schreiben bis zu fünf Läufe am Tag je Standort, Durchlauf und Tag denselben Datensatz neu (Upsert).

### 3.4 Service-Einbindung in REQ-022 (`CareReminderEngine`)

Die `CareReminderEngine` (REQ-022) erhält einen optionalen Übersteuerungs-Pfad: Existiert für den Standort/Run eine aktuelle `IrrigationDemand`, ersetzt sie die rein intervallbasierte Fälligkeit:

- `net_demand_mm_capped == 0` (genug Regen) → Gieß-Erinnerung **unterdrücken** (Hinweis: "Wasserbilanz gedeckt — heute kein Gießen nötig").
- `net_demand_mm_capped` hoch + Trockenheit → Erinnerung **vorziehen / Volumen-Hinweis** (`recommended_volume_liters`).
- Indoor-Standorte ohne `IrrigationDemand` → unveränderte Intervall-Logik aus REQ-022 (`watering_interval_days`, `winter_watering_multiplier`).

Dies ergänzt die bestehende, einfachere Regen-Unterdrückung aus REQ-005 (`>5mm Regen → Erinnerung verschieben`) um eine quantitative Bilanz.

## 4. Frontend-Integration

- **Standort-Detailseite (REQ-002):** Neues Widget **"Wasserbilanz"** für `outdoor`/`greenhouse`-Sites — zeigt für die nächsten 1–3 Tage: ET₀, ETc, effektiven Niederschlag, Netto-Gießbedarf (mm und L) sowie die verwendete Methode und Qualität (Tooltip "Penman-Monteith (hoch)" / "Hargreaves (geschätzt)").
- **Pflege-Dashboard (REQ-022, `PflegeDashboardPage`):** Gieß-Karten zeigen bei vorhandener Bilanz statt "fällig in X Tagen" den **Bedarf in Litern** und einen Badge "regenbedingt verschoben".
- **Kc-Pflege (Expertenmodus, REQ-021):** In den GrowthPhase-/Species-Editierdialogen erscheint hinter `ExpertiseFieldWrapper` (Stufe `expert`) ein Feld **"Kulturkoeffizient (Kc)"** mit Hinweis auf den FAO-56-Default; leeres Feld = Tabellen-Fallback.
- **MUI:** Wasserbilanz als kompakte `Card` mit `LinearProgress`/Sparkline; Methoden-Qualität als `Chip` (high=grün, medium=gelb, low=grau).

**i18n-Keys (DE/EN, `react-i18next`):**

```
pages.irrigation.waterBalance.title          // "Wasserbilanz" / "Water balance"
pages.irrigation.waterBalance.et0            // "Verdunstung (ET₀)" / "Evapotranspiration (ET₀)"
pages.irrigation.waterBalance.etc            // "Pflanzenbedarf (ETc)" / "Crop demand (ETc)"
pages.irrigation.waterBalance.netDemand      // "Netto-Gießbedarf" / "Net irrigation demand"
pages.irrigation.waterBalance.recommendedLiters
pages.irrigation.method.fao56               // "Penman-Monteith (präzise)"
pages.irrigation.method.hargreaves          // "Hargreaves (geschätzt)"
pages.irrigation.cappedBySubstrate          // Hinweis Deckelung durch Wasserhaltefähigkeit
enums.etMethod.fao56_penman_monteith
enums.etMethod.hargreaves
fields.cropCoefficientKc                     // "Kulturkoeffizient (Kc)"
```

## 5. Konfiguration, Deployment & Lizenz

- **pip-Dependency:** PyPI-Paket **`aquacropeto`** (`pip install aquacropeto`; Import-Name `aquacrop_eto`), der API-kompatible PyETo-Fork. Eintrag in `pyproject.toml` des Backends; Renovate hält die Version aktuell. (Original-PyETo ist **nicht** pip-installierbar und wird **nicht** verwendet.)
  - **Python-3.14-Vorbehalt:** Letztes `aquacropeto`-Release stammt aus 2022. Vor Produktiveinsatz die Lauffähigkeit unter Python 3.14 verifizieren; falls inkompatibel, den BSD-3-Clause-Source **vendored** ins Backend übernehmen und dabei die **Copyright-Notice „Mark Richards" erhalten**.
- **Lizenz-Verträglichkeit:** `aquacropeto` ist BSD 3-Clause — permissiv, kompatibel mit der MIT-lizenzierten Kamerplanter-Codebasis; keine Copyleft-Verpflichtung. Fallback-Option `evapotranspiration` (PyPI, MIT, Beta 2020) ist ebenfalls permissiv. **`pyTSEB` ist verifiziert GPL-3.0-or-later (starkes Copyleft) und als Dependency tabu** — ein Import würde die öffentlich verteilte MIT-Codebasis auf GPL zwingen (Outbound-Inkompatibilität); zulässig nur als eigenständiger Nachbau oder prozessgetrennter Microservice. Verifizierte Bewertung: `spec/analysis/awesome-agriculture-lizenz-und-nutzungsanalyse.md`.
- **Offline-Fähigkeit:** PyETo/`aquacropeto` ist **reine Berechnung** ohne Netzwerk-Calls. Alle Eingaben kommen aus `weather_forecasts` (REQ-005) und `Site`/`Substrate` (REQ-002/019). Damit kein zusätzlicher externer Dienst, kein API-Key, keine Rate-Limits, voll cluster-intern.
- **Konfig-Defaults (Env):**
  - `IRRIGATION_DEMAND_HORIZON_DAYS=3`
  - `IRRIGATION_EFFECTIVE_PRECIP_RUNOFF_FACTOR=0.8` (Abfluss-Faktor bei >5 mm)
  - `IRRIGATION_KC_GLOBAL_DEFAULT=0.8`
  - `IRRIGATION_DEMAND_ENABLED=true`
- **DSGVO (REQ-025):** ET₀-Berechnung verarbeitet **keine Personendaten**. Einziger personenbezogener Aspekt: der **GPS-Standortbezug** der Site (Breitengrad als Eingabe). Dieser ist bereits in REQ-002 (`gps_coordinates`) erfasst und durch dessen Consent-/Retention-Regeln abgedeckt; REQ-037 führt keine neue Personendaten-Kategorie ein. `irrigation_demands` enthält nur abgeleitete physikalische Größen und referenziert die Site per Key.

## 6. Abhängigkeiten

| REQ | Beziehung | Impact |
|-----|-----------|--------|
| REQ-005 (Hybrid-Sensorik/Wetter) | **benötigt** — liest `weather_forecasts` (`temp_min_c`, `temp_max_c`, `precipitation_mm`, `humidity_percent`, `wind_speed_kmh`, `source`); Task läuft nach `fetch_weather_forecasts` | **HOCH** — ohne Wetterdaten keine ET₀-Berechnung |
| REQ-004 (Dünge-/Bewässerungs-Logik) | **erweitert** — ergänzt die Freiland-Bewässerung um physikalische Bedarfsberechnung; ergänzt `WaterMixCalculator`/area-based dosing um Volumen-Empfehlung | **HOCH** |
| REQ-022 (Pflegeerinnerungen) | **erweitert / speist** — `CareReminderEngine` nutzt `IrrigationDemand` zur Schärfung/Unterdrückung der Gieß-Erinnerung (statt nur `watering_interval_days`) | **HOCH** |
| REQ-002 (Standortverwaltung) | **benötigt** — `Site.type ∈ {outdoor, greenhouse}`, `gps_coordinates` (Breitengrad), `total_area_m2`/Slot-`area_m2`, `hemisphere` | **HOCH** |
| REQ-019 (Substratverwaltung) | **benötigt** — `water_holding_capacity_percent` zur Deckelung des Netto-Bedarfs | **MITTEL** |
| REQ-003 (Phasensteuerung) | **erweitert** — `GrowthPhase.crop_coefficient_kc` je Phase | **MITTEL** |
| REQ-013 (Pflanzdurchlauf) | **nutzt** — `IrrigationDemand` optional je aktivem `PlantingRun` (`irrigated_area_m2`) | **MITTEL** |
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
| `irrigation_demands` (Wasserbilanz je Standort) | Alle Rollen — mittelbar über die Pflegeerinnerungen (REQ-022) | — (nur System) | — (nur System) | — (Mandantenlöschung) | **Kein eigener Endpunkt.** Geschrieben ausschließlich vom Celery-Task `compute_irrigation_demand` (Schalter `IRRIGATION_DEMAND_ENABLED`), gelesen vom `CareReminderEngine`; jede Zeile trägt den `tenant_key` ihres Standorts und fällt unter das Mandanten-Löschinventar. Das Widget „Wasserbilanz“ (§4) hat keine eigene Route |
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
- **GIVEN** `ETc = 3.5 mm` und `precipitation_mm = 12`
- **WHEN** die Wasserbilanz berechnet wird
- **THEN** ist `net_demand_mm < 0` und `net_demand_mm_capped == 0`; die REQ-022-Gieß-Erinnerung wird **unterdrückt**.

**Szenario 4 — Deckelung durch Substrat**
- **GIVEN** `net_demand_mm = 9` und `water_holding_capacity_mm = 6`
- **WHEN** die Bilanz berechnet wird
- **THEN** ist `net_demand_mm_capped == 6` (durch Wasserhaltefähigkeit begrenzt).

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

### Definition of Done

- [ ] `aquacropeto` (PyPI; Import `aquacrop_eto`) als pip-Dependency in `pyproject.toml`, Lizenz BSD-3-Clause dokumentiert; Python-3.14-Kompatibilität geprüft (sonst vendored mit erhaltener „Mark Richards"-Copyright-Notice).
- [ ] `EvapotranspirationCalculator` mit `calculate_et0` (PM + Hargreaves-Fallback) und `calculate_water_balance` implementiert und unit-getestet (deterministisch, keine I/O).
- [ ] `IrrigationDemand`-Modell + Collection `irrigation_demands` + Edges `has_irrigation_demand`/`demand_for_run` im named graph.
- [ ] `GrowthPhase.crop_coefficient_kc` + `Species.default_crop_coefficient_kc` + `KC_DEFAULTS`-Tabelle + `resolve_kc`-Kaskade.
- [ ] Celery-Task `compute_irrigation_demand` wird nach jedem erfolgreichen Wetterabruf eingereiht (REQ-046 §3.6a, #2934) und läuft täglich um 06:40 UTC, läuft nur für `outdoor`/`greenhouse` mit GPS.
- [ ] `CareReminderEngine` (REQ-022) nutzt `IrrigationDemand` zur Unterdrückung/Schärfung der Gieß-Erinnerung.
- [ ] Frontend: Wasserbilanz-Widget (Standort + Pflege-Dashboard), Kc-Feld im Expertenmodus, DE/EN-i18n vollständig.
- [ ] Alle 7 Akzeptanz-Szenarien als Tests grün; ruff/ESLint/TypeScript clean.
- [ ] Doku-Hinweis (REQ-005/022 Cross-Refs) ergänzt; Caveats (Kc-Beschaffung, Fallback-Genauigkeit, Indoor-Ausschluss) dokumentiert.
