# Fachprüfung: neun Gehölz-Steckbriefe (KI-Prüfung, nur Lesezugriff, keine Webrecherche)

> **Erstellt von:** Agrarbiologie-Agent (KI), 2026-12-30. Keine Prüfung durch eine Fachperson. Der Bericht beschreibt den Stand vor den Korrekturen.

Pfadbasis: `spec/knowledge/plants/`

Grundlage je Befund:
- **Q** = im Steckbrief zitierte Quelle. Ich habe keine Quelle selbst gelesen, nur deren Wiedergabe.
- **FW** = mein Fachwissen, nicht mit 3 Quellen verifiziert. Vor einer Übernahme nachprüfen.
- **C** = im Code gelesen.

**Gesamturteil:** Fachlich noch kein PASS. Kein Steckbrief stuft eine klar giftige Art als ungiftig ein. Zu korrigieren sind vor allem die Entwarnung bei Philadelphus, die Frühjahrs-Maßnahme bei Eibe und Kirschlorbeer und der Schweregrad beim Kirschlorbeer. 3 Steckbriefe sind freigabefähig, 6 nach Korrektur. Taxonomie (Familie, Ordnung), Lebenszyklus und Blütemonate zeigen keinen Befund (FW).

## Befunde

| Datei:Zeile | Wert | Befund | Korrektur | Schwere | Grundlage |
|---|---|---|---|---|---|
| philadelphus_coronarius.md:66-67 | Katze/Hund `false` | Entwarnung aus nur einer Quelle, auf Gattungsebene und unter dem Trivialnamen „Mock Orange“. Der Name wird auch für andere Gattungen verwendet (z. B. Murraya, Pittosporum). Ob die Quelle Philadelphus meint, konnte ich nicht prüfen. Zeile 68 und 71 führen Kinder und Schweregrad als unknown. | Beide auf `unknown`, bis eine zweite, artbezogene Fachquelle vorliegt | **hoch** | Q [6], FW |
| Buddleja :87-92, Spiraea :66-71, Betula :66-71, Crataegus :66-68, Philadelphus :68 | `unknown` | Im Dokument korrekt. `Toxicity.is_toxic_cats/dogs/children` sind aber `bool = False` (`app/domain/models/species.py:289-291`). Wird beim Übertrag ein Feld weggelassen, liest die App es als „ungiftig“. Allergene (:300-301) genauso. | Beim Übertrag keine `false` aus `unknown` erzeugen; „unbekannt“ braucht eine eigene Darstellung. Nicht geprüft habe ich, wie Oberfläche oder Import das heute lösen. | **hoch** (Übertrag) | C |
| prunus_laurocerasus.md:73, :80 | severity `moderate` | Die zitierten Quellen nennen „stark ++“ (VetPharm), „high“ (NC State) und „mäßig“ (Gesundheit.gv.at). Gewählt ist der niedrigste Wert. Für Kinder ist „moderate“ vertretbar, für Weidetiere und Hunde eher nicht. Das Feld gilt für alle. Die Warn-Flags stehen korrekt auf `true`. | `severe` (vorsorglich); „Quellen uneinheitlich“ beibehalten | mittel | Q, FW |
| prunus_laurocerasus.md:78 | „bis zu drei Beeren … Trinken genügt“ | Wirkt als Entwarnung zur Selbstbehandlung. Der Hinweis auf zerkaute Kerne steht erst am Ende und bezieht sich nur auf Blätter. | Ergänzen: gilt nur bei unzerkauten Kernen; im Zweifel und bei zerkauten Kernen oder Blättern immer den Giftnotruf anrufen | mittel | Q, FW |
| taxus_baccata.md:238-239 | prune, Monat 4 („nur bei Bedarf“) | Das Skript übernimmt `prune` und `4`, die Einschränkung „nur bei Bedarf“ geht verloren (`notes` wird nicht gelesen). Die Vorlage behauptet damit einen jährlichen Aprilschnitt. Hauptschnitt laut :87 und :229 ist Juli/August. | Beide Zeilen auf „—“ setzen wie bei Betula :264-265. Verjüngung bleibt in 1.5. | mittel | C, FW |
| prunus_laurocerasus.md:239-240 | prune, Monat 4 | Wie oben. Zusätzlich liegt der April in der Blüte (:53: 4, 5), und der Regelschnitt ist Juni/August (:88). Ein Aprilschnitt nimmt die Blüte. | Auf „—“ setzen | mittel | C, FW |
| prunus_laurocerasus.md:38 gegen :237 | frost `moderate` gegen rating `hardy` | Innerer Widerspruch mit Folgen. Die App bildet `moderate` auf `half_hardy` ab (Ampel gelb). Sie erzeugt Pflanzenprofile dann aus der Frostempfindlichkeit (needs_protection, mulch), nicht aus 4.3 `hardy/none`. | Entscheiden: entweder `hardy`, oder 4.3 auf `needs_protection` mit `mulch` | mittel | C (`winter_hardiness_engine.py:19-24, 92-95`; `overwintering_profile_service.py:71-75`) |
| thuja_occidentalis.md:234 (:255) | Miniermotte im Juli kontrollieren und ausschneiden | Im Juli ist Eiablage (so auch :255), Fraßbild ist dann noch nicht da. Die Braunfärbung wird im Spätwinter und Frühjahr sichtbar. Befallene Spitzen schneidet man vor dem Falterflug (etwa März bis Mai). | Aufgabe auf März–Mai legen; Juli höchstens „Flug beobachten“ | mittel | FW |
| spiraea_japonica.md:274 | Echter Mehltau, Auslöser „nasse Böden“ | Fachlich unplausibel. Echter Mehltau wird durch trockenen Boden, hohe Luftfeuchte oder starke Tag-Nacht-Wechsel und dichten Stand begünstigt. Crataegus :288 nennt „Trockenheit“. | „dichter Stand, Trockenstress, hohe Luftfeuchte“ oder „nicht belegt“ | mittel | FW; Q (Morton) sagt laut Text anderes, bitte nachlesen |
| crataegus_monogyna.md:71 | severity `mild` | Kinder, Katze, Hund und Inhaltsstoffe sind `unknown`, der Schweregrad ist trotzdem gesetzt. Beim Übertrag ergäbe das „false + mild“. | `unknown`, oder die Flags belegen und begründen | mittel | innerer Widerspruch |
| spiraea_japonica.md:275 | Feuerbrand | Spiraea ist keine der Hauptwirtspflanzen. Ohne Hinweis droht Fehlalarm. | Als „selten, Nebenwirt“ kennzeichnen oder streichen | niedrig | FW |
| thuja_occidentalis.md:107-108 | 'Smaragd' Breite 150–250 cm | Für eine schmale Säulenform unplausibel breit (üblich etwa 80–150 cm). | Gegen die RHS-Seite prüfen | niedrig | FW |
| hydrangea_paniculata.md:320; buddleja_davidii.md:330; philadelphus_coronarius.md:325 | CSV Breite 760 / 450 / 370 | Es sind Maximalwerte statt typischer Werte (Taxus und Thuja nutzen Mittelwerte). Eine Planung nähme bei der Hortensie 7,6 m Breite an. | Typische Breite eintragen, etwa 250 / 300 / 250 | niedrig | FW |
| Hydrangea :254, Buddleja :269, Spiraea :255, Betula :266, Crataegus :268, Philadelphus :263 | winter_watering `none` | Ohne Quellenangabe und wird in die Vorlage übernommen. Für frisch gepflanzte Gehölze bei trockenem Frostwetter falsch. | Feld leer lassen (wie Taxus :240) oder „nur eingewachsen“ belegen | niedrig | C, FW |
| betula_pendula.md:136, :157 | shade_tolerance `partial_shade` | Die zitierte LWF-Quelle nennt eine „ausgeprägte Lichtbaumart“. | `full_sun` | niedrig | Q [1] |
| buddleja_davidii.md:242, :125/:132 | care_style `mediterranean`, Topf/Balkon `limited` | Als eigene Einschätzung markiert, trotzdem als Wert gesetzt. Die anderen acht lassen den Pflege-Stil leer. „Mediterran“ passt nicht zur Herkunft China. | Pflege-Stil leer lassen | niedrig | FW, innere Konsistenz |

## Schnitt

- **Austrieb aus altem Holz:** Eibe ja, Lebensbaum nein, Kirschlorbeer ja. Alle drei sind richtig (FW, Q). Die Vorbehalte beim Kirschlorbeer können nach einer weiteren Fachquelle entfallen.
- **Saftfluss Birke** und **Feuerbrand Weißdorn** (Winterschnitt, Werkzeugdesinfektion, Pflanzenschutzdienst) sind schlüssig.
- **Schnittmonate** von Hydrangea, Buddleja, Spiraea und Philadelphus sind plausibel.

## Was das Skript tatsächlich ausliest

Aus dem Code abgeleitet (`scripts/extract_overwintering_templates.py`), nicht ausgeführt. Alle neun liefern einen Eintrag mit korrektem Binomen, ohne D5-Warnung.

| Art | rating / action | spring_action, Monat | winter_watering |
|---|---|---|---|
| Taxus | hardy / none | prune, 4 (Befund) | — |
| Thuja | hardy / none | — | reduced |
| Prunus | hardy / none | prune, 4 (Befund) | — |
| Hydrangea, Buddleja, Spiraea | hardy / none | prune, 3 (passt zu 1.5) | none |
| Betula, Crataegus, Philadelphus | hardy / none | — | none |

- **Erinnerungen:** Ohne `winter_action_month` liefert `_template_to_profile` (`care_reminder_service.py:336-347`) `None`. Auf diesem Weg entsteht also aus `prune` keine Erinnerung. Die Werte sind als Vorlagendaten trotzdem sichtbar und verknüpfbar, deshalb bleiben die beiden Befunde bestehen.
- **Seed-Datei:** `seed_data/overwintering_profiles.yaml` enthält die neun `_key` noch nicht. Sie muss nach den Korrekturen neu erzeugt werden.

## Urteil je Steckbrief

| Steckbrief | Urteil |
|---|---|
| hydrangea_paniculata | freigegeben als KI-geprüft (niedrige Hinweise offen) |
| buddleja_davidii | freigegeben als KI-geprüft (niedrige Hinweise offen) |
| betula_pendula | freigegeben als KI-geprüft (niedrige Hinweise offen) |
| taxus_baccata | nach Korrektur (spring_action). Die Giftigkeit ist korrekt, `severe` passt. |
| thuja_occidentalis | nach Korrektur (Miniermotte) |
| prunus_laurocerasus | nach Korrektur (spring_action, Schweregrad, Beeren-Satz, Frostwiderspruch) |
| spiraea_japonica | nach Korrektur (Mehltau-Auslöser) |
| crataegus_monogyna | nach Korrektur (Schweregrad) |
| philadelphus_coronarius | nach Korrektur (`false` auf `unknown`) |

Keiner ist „nicht freigegeben“. Die Freigaben gelten vorbehaltlich der Regel zum Übertrag von `unknown` (zweiter Befund).

## Muss eine menschliche Fachperson entscheiden

1. **Schweregrad Kirschlorbeer:** `severe` oder `moderate`, und ob das Feld Mensch und Tier gemeinsam abbilden soll.
2. **Fehlende Giftigkeitsbewertung** bei Buddleja, Spiraea, Betula, Crataegus und Philadelphus: toxikologisch nachrecherchieren (Giftzentrale, ASPCA). Nach meinem Fachwissen gelten Birke und Spierstrauch eher als wenig problematisch. Das reicht nicht für `false`.
3. **Winterhärte Kirschlorbeer** für Mitteleuropa: `hardy` oder schutzbedürftig, eventuell sortenabhängig.
4. **Thuja Hund/Katze `true`:** beruht laut :78 auf einer allgemeinen Tierwarnung. Ich würde es als vorsorglich richtig beibehalten.

## Offene Recherchepunkte

| Nr. | Aussage | Fehlt | Empfohlene Recherche |
|---|---|---|---|
| R-001 | „Mock Orange“ bei Pet Poison Helpline meint Philadelphus | Art-/Gattungszuordnung, zweite Quelle | Quelle selbst lesen, ASPCA, Giftzentrale |
| R-002 | Flug- und Fraßzeit der Thuja-Miniermotte | 3 Quellen | LWG, JKI, RHS |
| R-003 | Auslöser des Echten Mehltaus bei Spiraea | Primärquelle | Morton Arboretum erneut lesen, RHS |
| R-004 | Spiraea japonica als Feuerbrandwirt | Wirtsliste | EPPO Global Database, JKI |
| R-005 | Typische Breiten (Smaragd, Hortensie, Sommerflieder, Pfeifenstrauch) | 3 Quellen | RHS, Baumschulangaben |

Rechtliche Aussagen habe ich nicht bewertet, Dateien nicht geändert.
