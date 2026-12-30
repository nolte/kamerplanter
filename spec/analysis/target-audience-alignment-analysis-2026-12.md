# Zielgruppen-Analyse: Kernbedürfnisse und No-Gos

**Datum:** 2026-12-30
**Geprüft:** 12 Dokumente in `spec/target-audiences/` (Stand `develop`) und UZG-010 aus PR #3458
**Status:** Analyse. Nach Betreiberentscheidung vom 2026-12-30 sind ZG-001 bis ZG-003 aktiv; ihre Einträge und der Review-Ablauf stehen in `spec/target-audiences/`, W-3 ist dort korrigiert. Die mit `A` markierten No-Gos dieser drei Gruppen hat der Betreiber am selben Tag bestätigt. Für alle anderen Gruppen bleibt §4 ein Vorschlag. Die Bewertung in §2 beschreibt den Stand davor.
**Belegstand:** Keine Persona ist durch Interviews belegt. Alle Bedürfnisse und No-Gos hier sind Annahmen, soweit keine Quelle genannt ist.

---

## 1. Ergebnis

| Frage | Antwort |
|---|---|
| Sind die Kernbedürfnisse benannt? | **Teilweise.** Jedes Dokument hat ein Kapitel „Kernbedürfnisse". In 12 von 13 Dokumenten stehen dort aber Funktionen („`SuccessionPlan`-Knoten mit Intervall"), nicht der Bedarf dahinter. Nur UZG-010 formuliert Bedürfnisse. |
| Sind No-Go-Kriterien benannt? | **Nein, in keinem Dokument.** Einzelne Ausschlussgründe stehen verstreut in anderen Dateien (§3.2). |
| Taugt der Bestand für regelmäßige Ausrichtungs-Reviews? | **Noch nicht.** Es fehlen Rangfolge, stabile Kennungen, No-Gos und eine Verbindung zur Planung. |

## 2. Bewertung je Zielgruppe

Bedarf: ● klar benannt · ◐ aus Motivation oder Persona ableitbar, aber als Funktionsliste geführt · ○ fehlt

| ID | Zielgruppe | Bedarf | Rangfolge | No-Gos | Wichtigste Schwäche |
|---|---|:-:|:-:|:-:|---|
| ZG-001 | Cannabis Indoor Grower | ◐ | ○ | ○ | Rechtsrahmen falsch zugeordnet (§3.4) |
| ZG-002 | Freilandgärtner | ◐ | ○ | ○ | 9 gleichrangige Bedürfnisblöcke |
| ZG-003 | Zimmerpflanzen-Enthusiast | ◐ | ○ | ○ | „Casual bis Sammler" überschneidet sich mit UZG-001 und UZG-004 |
| ZG-004 | Gemeinschaftsgarten | ◐ | ○ | ○ | Widerspricht dem gültigen Rollenmodell |
| ZG-005 | Cannabis Social Club | ◐ | ○ | ○ | Fordert Abgabe-Dokumentation, die laut Datenschutz-Spec außerhalb des Systems liegt |
| ZG-006 | Hydroponik-Betreiber | ◐ | ○ | ○ | Hobby und Gewerbe vermischt |
| UZG-001 | Casual Hobby-Nutzer | ◐ | ○ | ○ | Bedarf „ohne Login" im einzigen passenden Betriebsmodell ausgeschlossen |
| UZG-002 | Marktgärtner / CSA | ◐ | ○ | ○ | Verweist auf eine anders vergebene REQ-Nummer |
| UZG-003 | Bildungseinrichtungen | ◐ | ○ | ○ | Schutz Minderjähriger kommt nicht vor |
| UZG-004 | Pflanzensammler | ◐ | ○ | ○ | Datenübernahme aus 25 Jahren Bestand fehlt |
| UZG-005 | Gewächshaus-Betrieb | ◐ | ○ | ○ | Umfang entspricht einer Warenwirtschaft; keine Aussage, was bewusst nicht gebaut wird |
| UZG-006 | Microgreens-Produzent | ◐ | ○ | ○ | Klarster Kernbedarf (Rückwärtsplanung), aber zwischen 7 Blöcken versteckt |
| UZG-010 | Hausgartenbesitzer (Entwurf) | ● | ◐ | ○ | No-Gos nur indirekt, in den Evaluationskriterien 4 und 10 |

Die übrige Struktur ist durchgehend gut: Persona, Workflows, Abgrenzung, je 10 Prüffragen und Sprachstil sind überall vorhanden.

## 3. Befunde

### 3.1 Bedürfnis und Lösung sind vermischt

Beispiel ZG-002 §3.6: „SuccessionPlan-Knoten mit Intervall und Anzahl Durchgänge". Der Bedarf wäre: „durchgehend ernten statt alles auf einmal". An der Funktionsliste gemessen gilt ein Bedarf als erfüllt, sobald die Funktion existiert, auch wenn sie das Problem nicht löst.

### 3.2 No-Gos stehen verstreut

| Ausschlussgrund | Fundstelle |
|---|---|
| Lena betreibt nie einen eigenen Server | BM-003 §3 |
| Registrierungszwang vor dem ersten Nutzen, mehr als 5 Minuten Aufwand pro Woche | Agent `casual-houseplant-user-reviewer`, §2.1 und §2.6 |
| Grower und Social Clubs wollen Anbaudaten nicht bei Dritten | BM-001 §3 und §6.3 |
| Der Gartenstandort darf nie öffentlich werden | REQ-055, Persona Sabine |
| Fruchtfolge als Sperre statt als Hinweis | `outdoor-garden-planner-review-req-053.md` |
| Rechtshinweise dürfen nicht sperren | UZG-010 §7, Kriterium 4 |

„Irrelevant" in den Abgrenzungstabellen ist kein No-Go. Es heißt nur, dass eine Funktion nicht gebraucht wird. Ein No-Go vertreibt die Gruppe, auch wenn alle Bedürfnisse erfüllt sind.

### 3.3 Keine Verbindung zur Planung

- Keine Datei unter `project/features/` nennt eine ZG- oder UZG-Kennung. Dasselbe gilt für Roadmap und Sprints.
- `project/mission.md` und `project/goals.md` verwenden die Zielgruppen aus `AUDIENCES.md`. Dort sind Zimmerpflanzen-Besitzer, Gemüsegärtner und Grower **eine** Gruppe („Home grower / hobby gardener / houseplant owner").
- Ob eine Entwicklung ZG-002 oder ZG-003 dient, lässt sich damit heute nicht feststellen.

### 3.4 Inhaltliche Widersprüche

| Nr. | Befund | Beleg |
|---|---|---|
| W-1 | **Parzellenrechte:** ZG-004 (§3.1, Kriterium 7) und ZG-005 (§3.2, Kriterium 1) verlangen, dass Mitglieder nur Eigenes bearbeiten. Das Rollenmodell legt das Gegenteil fest: Zuweisungen sind Koordination, keine Schreibgrenze. | REQ-049 §3.5, AK-16 |
| W-2 | **Login:** UZG-001 verlangt Nutzung ohne Login. Die Gruppe ist nur über BM-001 erreichbar, und dort ist der Light-Modus ausgeschlossen. | BM-001 §7, `spec/betriebsmodelle/README.md` |
| W-3 | **Cannabis-Pflichten:** ZG-001 nennt „Hoch (CanG)" und CanG-Aufbewahrungsfristen. Die Datenschutz-Spec stellt fest, dass für privaten Eigenanbau **keine** Dokumentationspflicht gilt; sie trifft Anbauvereinigungen. | `spec/privacy/06-retention-and-legal-basis.md` (L-07) |
| W-4 | **Pflanzenzahl:** ZG-001 beschreibt 4–50 Pflanzen. Privat sind nach § 9 KCanG bis zu drei Pflanzen je erwachsener Person erlaubt (Sekundärquelle, Gesetzestext nicht im Wortlaut geprüft). Die Beschreibung braucht eine rechtliche Einordnung. | [anwalt.de](https://www.anwalt.de/rechtstipps/update-privater-cannabisanbau-in-deutschland-rechtliche-rahmenbedingungen-gemaess-konsumcannabisgesetz-kcang-225266.html) |
| W-5 | **Abgabe an Mitglieder:** ZG-005 §3.6 führt sie als Kernbedarf. Die Datenschutz-Spec ordnet Empfängerdaten außerhalb des Systems ein. | `spec/privacy/06-retention-and-legal-basis.md` (L-05) |
| W-6 | **REQ-Nummern:** UZG-002 empfiehlt REQ-031 für Deckungsbeiträge; das ist heute der KI-Assistent. ZG-005 empfiehlt REQ-032 für Behörden-Berichte; das ist heute Druck und Export allgemein. | `spec/req/` |
| W-7 | **Persona verwechselt:** REQ-054 nennt „Gärtnermeister Jonas, UZG-005". UZG-005 ist Stefan; Jonas ist der Schüler aus UZG-003. | REQ-054 §1 |
| W-8 | **Fehlende Dokumente:** UZG-007 bis UZG-009 kommen nur in der alten Analyse vor; UZG-003 verweist trotzdem auf UZG-007. | `target-audience-analysis.md` |

### 3.5 Abdeckungsgrad ist veraltet

Die Angaben stammen vom 2026-03-30. Stichprobe im Code vom 2026-12-30, ohne Prüfung der Qualität:

| Angabe | Tatsächlich |
|---|---|
| UZG-001: Foto-Erkennung „fehlend" | Seiten und Dienste zur Pflanzen- und Schädlingserkennung vorhanden |
| ZG-004: Gießdienst, Pinnwand, Einkaufsliste „noch nicht vollständig" | **Kein Code gefunden**, obwohl REQ-024 sie beschreibt. Das betrifft drei der sieben Kernbedürfnisse. |
| ZG-005: Ernteprotokoll als PDF | Der Druck-Router bietet Nährstoffplan, Pflege-Checkliste, Etiketten und Gartenplan, aber kein Ernteprotokoll |

## 4. Vorschlag: Bedürfnisse und No-Gos

**Regeln für die Formulierung**

- **Bedürfnis (K):** ein Ergebnis aus Sicht der Person, ohne Funktionsnamen. Höchstens fünf je Gruppe, nach Wichtigkeit sortiert. K1 ist der Grund, die App überhaupt zu nutzen.
- **No-Go (N):** ein beobachtbarer Zustand, bei dem die Person aufhört, egal was sonst funktioniert. Höchstens fünf je Gruppe.
- **Herkunft:** `D` = aus dem Zielgruppen-Dokument, `S` = aus einer anderen Datei im Repository, `A` = neue Annahme, von dir zu bestätigen.
- Kennungen lauten vollständig z. B. `ZG-001-K1` und werden nie neu vergeben.

### ZG-001 Cannabis Indoor Grower (Max)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Den ganzen Zyklus von Keimung bis Cure steuern, ohne Tabellen daneben | D | N1 | Anbaudaten verlassen ohne ausdrückliche Zustimmung die eigene Instanz | S |
| K2 | Nährlösung richtig mischen, ohne Ausfällung oder Überdüngung | D | N2 | Falscher EC- oder Mischwert ohne Warnung oder nachvollziehbare Rechnung | A |
| K3 | Den besten Erntezeitpunkt treffen | D | N3 | Automatik handelt, und er kann sie nicht sofort übersteuern | A |
| K4 | Durchgänge vergleichen und besser werden | D | N4 | Expertenwerte sind versteckt oder nicht änderbar | A |
| K5 | Abstammung der Klone nachvollziehen | D | N5 | Messwerte oder Historie gehen verloren | A |

### ZG-002 Freilandgärtner (Sabine)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Wissen, was wann in welches Beet kommt | D | N1 | Empfehlung passt nicht zu Klima und Frostlage vor Ort | A |
| K2 | Fruchtfolge über Jahre einhalten, ohne sie im Kopf zu haben | D | N2 | Eine Anbauregel sperrt, statt zu beraten | S |
| K3 | Pflanzen rechtzeitig vor Frost schützen | D | N3 | Eingabe je Einzelpflanze, wo Reihe oder Beet genügt | A |
| K4 | Durchgehend ernten statt alles auf einmal | D | N4 | EC, VPD oder Tanks sind nötig, um weiterzukommen | D |
| K5 | Aus dem Vorjahr lernen | D | N5 | Der Gartenstandort wird öffentlich | S |

### ZG-003 Zimmerpflanzen-Enthusiast (Julia)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Jede Art richtig pflegen, ohne nachzuschlagen | D | N1 | Gießerinnerung nach starrem Plan, der die Pflanze schädigt | A |
| K2 | Im Winter nichts falsch machen | D | N2 | Tägliche Flut einzelner Erinnerungen statt Bündelung | A |
| K3 | Probleme früh erkennen und beheben | D | N3 | Bestätigen kostet mehr als einen Tap | D |
| K4 | Passend umtopfen | D | N4 | Profi-Funktionen verdecken die Pflege | D |
| K5 | Pflanzen vermehren und verschenken | D | N5 | Giftigkeit für Kind oder Haustier ist unbekannt, wird aber wie „ungiftig" dargestellt | S |

### ZG-004 Gemeinschaftsgarten (Tom, Aisha)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Gießen ist verlässlich und fair verteilt | D | N1 | Neue Mitglieder scheitern an der Anmeldung oder brauchen eine Schulung | D |
| K2 | Alle wissen, was ansteht, ohne Chat-Chaos | D | N2 | Es bleibt unklar, wer etwas geändert oder erledigt hat | A |
| K3 | Zuständigkeit für Parzellen ist sichtbar | D | N3 | Ein Mitglied kann gemeinsame Daten unwiderruflich löschen | S |
| K4 | Neulinge finden ohne Vorwissen hinein | D | N4 | Private Kontaktdaten sind ungefragt für alle sichtbar | A |
| K5 | Überschüsse und Bestellungen teilen | D | N5 | Mitglieder werden öffentlich verglichen oder bloßgestellt | A |

### ZG-005 Cannabis Social Club (Patrick, Lisa)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Eine Behördenkontrolle ohne Nacharbeit bestehen | D | N1 | Aufzeichnungen lassen sich spurlos ändern oder löschen | D |
| K2 | Jede Charge bis zum Ausgangsmaterial zurückverfolgen | D | N2 | Mitglieder- oder Anbaudaten liegen ungewollt bei Dritten | S |
| K3 | Rollen sauber trennen | D | N3 | Pflichtdaten verschwinden vor Ablauf der Frist | D |
| K4 | Mehrere Räume im Team führen | D | N4 | Die App stellt Anbau öffentlich dar (Werbeverbot, § 6 KCanG) | S |
| K5 | Mitgliederdaten rechtssicher verarbeiten | D | N5 | Die App behauptet Rechtskonformität, die sie nicht leistet | A |

### ZG-006 Hydroponik-Betreiber (Kai)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Nährlösung im Zielbereich halten | D | N1 | Ein Sensorausfall sieht aus wie ein normaler Wert | A |
| K2 | Abweichungen bemerken, bevor Pflanzen leiden | D | N2 | Automatik pendelt oder läuft bei HA-Ausfall ungesichert weiter | D |
| K3 | Ständig erntereife Ware haben | D | N3 | Werte müssen abgetippt werden, obwohl der Sensor sie liefert | A |
| K4 | Kosten und Ertrag je Einheit kennen | D | N4 | Bindung an einen Gerätehersteller | A |
| K5 | Rezepturen vergleichen | D | N5 | Rohdaten lassen sich nicht exportieren | A |

### UZG-001 Casual Hobby-Nutzer (Lena)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Pflanzen überleben | D | N1 | Registrierung vor dem ersten Nutzen | S |
| K2 | Wissen, welche Pflanze das ist | D | N2 | Selbst einen Server betreiben müssen | S |
| K3 | Gesagt bekommen, wann zu gießen ist | D | N3 | Fachbegriff ohne Erklärung | D |
| K4 | Bei Problemen eine einfache Antwort bekommen | D | N4 | Mehr als 5 Minuten Aufwand pro Woche | S |
| K5 | Sich über Erfolge freuen | D | N5 | Vorwürfe oder Schuldgefühle bei versäumter Pflege | A |

### UZG-002 Marktgärtner / CSA (Moritz)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Zugesagte Ware zuverlässig liefern | D | N1 | Auf dem Feld ohne Netz nicht nutzbar | A |
| K2 | Wissen, wann welches Beet frei wird | D | N2 | Erfassung hält in der Ernte auf | A |
| K3 | Wissen, welche Kultur sich lohnt | D | N3 | Pflanzen müssen einzeln statt als Satz geführt werden | A |
| K4 | Helfer ohne lange Erklärung einteilen | D | N4 | Ausfall oder Datenverlust in der Saison | A |
| K5 | Bio-Kontrolle ohne Zettelsuche bestehen | D | N5 | Helfer sehen Umsätze oder Kundendaten | A |

### UZG-003 Bildungseinrichtungen (Martina, Jonas)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Versuche wiederholbar durchführen | D | N1 | Schüler brauchen private E-Mail-Adresse oder Klarnamen | A |
| K2 | Eine Klasse schnell startklar haben | D | N2 | Daten oder Fotos Minderjähriger werden ohne Freigabe öffentlich | S |
| K3 | Messwerte fehlerfrei erfassen | D | N3 | Schüler können Daten anderer löschen | S |
| K4 | Daten im Unterricht auswerten | D | N4 | Einrichtung braucht mehr als eine Schulstunde | A |
| K5 | Jahrgänge vergleichen | D | N5 | Messreihen lassen sich nicht exportieren | D |

### UZG-004 Pflanzensammler (Brigitte)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Die Geschichte jedes Exemplars über Jahrzehnte bewahren | D | N1 | Historie geht verloren oder ist nicht exportierbar | A |
| K2 | Blüten dokumentieren und vergleichen | D | N2 | 180 vorhandene Pflanzen müssen einzeln abgetippt werden | A |
| K3 | Kreuzungen nachvollziehen | D | N3 | Botanischer Name wird vereinfacht oder falsch „korrigiert" | A |
| K4 | Herkunft und Artenschutz-Papiere belegen | D | N4 | Wert oder Standort der Sammlung wird sichtbar | A |
| K5 | Mit anderen Sammlern tauschen | D | N5 | Verspielte Darstellung statt sachlicher Dokumentation | S |

### UZG-005 Gewächshaus-Betrieb (Stefan)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Jede Charge von Aussaat bis Verkauf verfolgen | D | N1 | Doppelte Erfassung in App und Warenwirtschaft | A |
| K2 | Gesetzliche Nachweise ohne Zusatzarbeit erstellen | D | N2 | Pflanzenpass oder Nachweis ist formal ungültig | A |
| K3 | Kosten je Pflanze kennen | D | N3 | Ausfall in der Auslieferung ohne Support | A |
| K4 | Vorhandene Technik weiter nutzen | D | N4 | Umstellung erzwingt neue Steuerungshardware | A |
| K5 | Mitarbeiter ohne IT-Kenntnis einbinden | A | N5 | Keine Massenbearbeitung bei Tausenden Pflanzen | A |

### UZG-006 Microgreens-Produzent (Leonie)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Zum Liefertag die richtige Menge erntereif haben | D | N1 | Aussaattermin ist falsch, das Erntefenster wird verpasst | D |
| K2 | Regale ohne Leerlauf belegen | D | N2 | Planung nur in Wochen statt Tagen | A |
| K3 | Bestellungen und Produktion abgleichen | D | N3 | Anlegen eines Trays dauert länger als das Aussäen | A |
| K4 | Schimmel und Ausfälle früh erkennen | D | N4 | Klima-Alarm kommt zu spät oder gar nicht | D |
| K5 | Gewinn je Tray kennen | D | N5 | Mehrmonatiges Phasenmodell passt nicht auf 7 Tage | A |

### UZG-010 Hausgartenbesitzer (Martin, Entwurf in PR #3458)

| | Kernbedürfnis | | | No-Go | |
|---|---|:-:|---|---|:-:|
| K1 | Zur richtigen Zeit richtig schneiden | D | N1 | Die App sagt „erlaubt", obwohl die Regel ungeprüft ist | D |
| K2 | Wissen, ob etwas heute erlaubt ist | D | N2 | Ein Rechtshinweis sperrt die Arbeit | D |
| K3 | Alten Bestand ohne Vorwissen erfassen | D | N3 | Pflanzdatum oder Art ist Pflichtangabe | D |
| K4 | Tiere nicht gefährden | D | N4 | Tägliche Erinnerungen statt Arbeitswochenenden | D |
| K5 | Wenige Termine, gebündelt | D | N5 | Phasen, EC oder Tanks sind sichtbar | D |

## 5. Zielkonflikte zwischen den Gruppen

| Konflikt | Betroffen | Vorschlag |
|---|---|---|
| Einfachheit gegen Tiefe | UZG-001, ZG-003 ↔ ZG-001, ZG-006 | Erfahrungsstufen (REQ-021) und Modul-Sichtbarkeit (REQ-042). Jede neue Profi-Funktion prüft UZG-001-N3 und ZG-003-N4. |
| Fertiger Dienst gegen Datenhoheit | UZG-001 ↔ ZG-001, ZG-005 | **Entscheidung nötig.** Ohne BM-001 ist UZG-001 nicht erreichbar. |
| Offene Zusammenarbeit gegen strikte Trennung | ZG-004 ↔ ZG-005 | REQ-049 gilt; strenge Trennung über getrennte Mandanten |
| Hobby gegen Betriebssoftware | alle ZG ↔ UZG-002, UZG-005, UZG-006 | Festlegen, ob Kunden, Lieferung und Buchhaltung im Umfang liegen |

## 6. Vorschlag für den Ausrichtungs-Review

**Bei jedem neuen Feature oder REQ:**

1. Welche Gruppe ist gemeint? Eine Hauptgruppe nennen.
2. Welches Bedürfnis wird besser erfüllt? Kennung angeben. Ohne Kennung keine Umsetzung, außer bei Technik, Sicherheit oder Recht.
3. Welches No-Go könnte ausgelöst werden, auch bei **anderen** Gruppen?

**Regelmäßig,** etwa beim Sprint-Abschluss für berührte Gruppen und vierteljährlich für alle aktiven:

| Bewertung | Bedürfnis | No-Go |
|---|---|---|
| Grün | in der laufenden App erlebt | geprüft, nicht vorhanden |
| Gelb | nur teilweise oder umständlich | tritt in Randfällen auf |
| Rot | fehlt | vorhanden |
| Grau | nicht geprüft | nicht geprüft |

- Ein rotes No-Go bei einer aktiven Gruppe geht vor neue Funktionen.
- „Grün" braucht einen Beleg: Screenshot, E2E-Test oder Nutzeraussage. Ein vorhandenes REQ genügt nicht.
- Zusätzlich zählen: Wie viele Features je Gruppe seit dem letzten Review? So fällt Schieflage auf.

## 7. Empfohlene Reihenfolge

1. **Entschieden (2026-12-30):** Aktiv sind ZG-001, ZG-002 und ZG-003; alle übrigen werden beobachtet.
2. **Vom Betreiber bestätigt (2026-12-30):** die mit `A` markierten No-Gos der aktiven Gruppen. Offen bleibt der Abgleich mit je zwei bis drei echten Personen.
3. **Übernehmen:** Bedürfnisse und No-Gos in die Zielgruppen-Dokumente eintragen. Die bisherigen Funktionslisten bleiben als „Lösungsansätze" darunter.
4. **Korrigieren:** Widersprüche W-1 bis W-8 und die veralteten Abdeckungsangaben.
5. **Verbinden:** Zielgruppen-Kennung in Features aufnehmen und die Persona-Agenten auf die Kennungen verweisen.
6. **Ersten Review durchführen** und damit eine Ausgangslage schaffen.

## 8. Grenzen dieser Analyse

- Kein Interview, keine Nutzungsdaten, keine Prüfung der laufenden App.
- Der Umsetzungsstand in §3.5 ist eine Stichprobe per Textsuche.
- Rechtliche Aussagen stammen aus der Datenschutz-Spec und einer Sekundärquelle. Sie ersetzen keine Rechtsberatung.
