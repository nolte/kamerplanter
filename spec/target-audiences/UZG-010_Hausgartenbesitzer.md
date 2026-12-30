# UZG-010: Hausgartenbesitzer (Ziergarten und Gehölze)

**Version:** 0.1 (Entwurf, Annahmen nicht durch Interviews belegt)
**Datum:** 2026-12-30
**Kategorie:** Unterversorgte Zielgruppe (minimal adressiert)
**Quelle:** Betreiberauftrag vom 2026-12-30, `project/requirements/garden-shrub-care.md`

---

## 1. Profil

| Dimension | Beschreibung |
|-----------|-------------|
| **Bezeichnung** | Eigentümer oder Mieter eines Hauses mit Garten, der Hecken, Sträucher und Bäume in Ordnung halten will |
| **Altersgruppe** | 35-75 Jahre |
| **Bestand** | 1-4 Hecken, 5-30 Sträucher, 1-10 Bäume, 200-1.500 m² Grundstück |
| **Technische Affinität** | Gering bis Mittel |
| **Botanisches Vorwissen** | Gering bis Mittel; kennt oft die Pflanzennamen nicht |
| **Nutzungsrhythmus** | Selten und stoßweise: wenige Arbeitswochenenden im Jahr |
| **Primäre Nutzungsumgebung** | Smartphone im Garten, Benachrichtigung vor dem Wochenende |
| **Abdeckungsgrad** | Gering: Pflanzen lassen sich anlegen, Schnittplanung und Rechtslage fehlen |

## 2. Persona

**Name:** Martin, 47, Projektleiter
**Situation:** Hat vor drei Jahren ein Haus mit eingewachsenem Garten in Niedersachsen gekauft: 25 m Ligusterhecke zur Straße, Forsythie, Flieder, Hortensien, zwei Apfelbäume, eine große Birke. Die Vorbesitzer haben nichts dokumentiert. Im zweiten Jahr schnitt er die Forsythie im Herbst und hatte im Frühjahr keine Blüten. Im April wies ihn eine Nachbarin darauf hin, dass er die Hecke „jetzt nicht mehr schneiden" dürfe. Ob das stimmt, konnte er nicht klären.

**Motivation:**
- Wissen, was an welchem Wochenende zu tun ist, ohne Fachbuch
- Keinen Schnittfehler machen, der ein Jahr Blüte oder Ernte kostet
- Nicht versehentlich gegen Naturschutzrecht verstoßen
- Vögel und Igel im Garten nicht gefährden
- Einmal erfassen, dann jedes Jahr erinnert werden

## 3. Kernbedürfnisse

Die Kennungen GP-1 bis GP-10 verweisen auf den Funktionskatalog in `project/requirements/garden-shrub-care.md`.

1. **Bestand erfassen statt Anbau planen:** vorhandene, alte Gehölze ohne Pflanzdatum und notfalls ohne Art aufnehmen (GP-1).
2. **Richtiger Schnitt zur richtigen Zeit:** je Gehölz Schnittart und Zeitfenster mit Begründung (GP-2, GP-3).
3. **Verständliche Rechtsauskunft:** „Darf ich das heute?" mit Quelle, ohne Juristendeutsch (GP-4, GP-5).
4. **Brutschutz praktisch:** Nestkontrolle vor jedem Schnitt, Aufschub bei Fund (GP-6).
5. **Wenige, gebündelte Aufgaben:** Arbeitswochenenden statt täglicher Erinnerungen (GP-7).

## 4. Typische Workflows

### 4.1 Ersterfassung
1. Garten mit Land und Bundesland anlegen
2. Hecken, Sträucher und Bäume aufnehmen, bei Bedarf per Foto bestimmen
3. Jahresplan ansehen

### 4.2 Heckenschnitt im Juni
1. Benachrichtigung: „Formschnitt Liguster ist fällig"
2. Hinweis: nur den Zuwachs entfernen, Rückschnitt ins alte Holz ist bis 30. September untersagt
3. Hinweis auf die Nestkontrolle; bei einem Fund bietet die App einen späteren Termin an
4. Schneiden, abhaken, optional Foto

### 4.3 Verjüngung einer alten Hecke
1. Schnittart „auf den Stock setzen" wählen
2. Die App schlägt Termine von Oktober bis Ende Februar vor; bei einem anderen Termin erscheint der Rechtshinweis
3. Termin bestätigen, im Folgejahr Kontrolle des Austriebs

### 4.4 Baum fällen
1. Maßnahme „Fällen" wählen
2. Hinweis auf Schutzzeit, Nester und Höhlen sowie eine mögliche Baumschutzsatzung
3. Ergebnis der Rückfrage bei der Gemeinde als Notiz oder Dokument ablegen

## 5. Relevante Anforderungsdokumente

| REQ | Relevanz | Kernfunktion für diese Zielgruppe |
|-----|----------|-----------------------------------|
| REQ-001 | Kritisch | Schnittmonate und Schnittart je Art |
| REQ-002 | Kritisch | Standort; Land und Bundesland fehlen heute |
| REQ-006 / REQ-022 | Kritisch | Aufgaben, wiederkehrende Pflege, phänologische Trigger |
| REQ-015 | Hoch | Jahreskalender |
| REQ-029 | Hoch | Bestimmung unbekannter Gehölze per Foto |
| REQ-030 | Hoch | Benachrichtigung vor dem Arbeitswochenende |
| REQ-053 | Mittel | Hecken und Bäume im Gartenplan |
| REQ-010 | Mittel | Schädlinge an Gehölzen (z. B. Buchsbaumzünsler) |
| REQ-003, REQ-004, REQ-014 | Gering | Phasen, EC-Düngung und Tanks sind für diese Gruppe ausgeblendet |

## 6. Abgrenzung

| Merkmal | UZG-010 (Hausgarten) | ZG-002 (Freiland) | UZG-001 (Casual) |
|---------|:-:|:-:|:-:|
| Gegenstand | Bestand, mehrjährig | Kulturen, meist einjährig | Zimmer und Balkon |
| Ziel | Form, Blüte, Gesundheit | Ernte | Überleben der Pflanze |
| Nutzung | Wenige Wochenenden | Fast täglich in der Saison | Gelegentlich |
| Schnitt | Kernaufgabe | Randthema (Obst) | Irrelevant |
| Naturschutzrecht | Kritisch | Gering | Irrelevant |

Überschneidung: Wer Gemüsegarten **und** Hecke hat, gehört zu beiden Gruppen und nutzt beides in einem Mandanten.

**Nicht Teil dieser Zielgruppe:** gewerbliche Garten- und Landschaftsbauer, Baumpfleger und kommunale Grünflächenämter. Sie brauchen Kundenverwaltung, Baumkataster und Nachweise zur Verkehrssicherheit.

## 7. Evaluationskriterien

1. Lässt sich ein alter Strauch ohne Pflanzdatum und ohne bekannte Art erfassen?
2. Nennt die App für jedes Gehölz Schnittart, Zeitfenster und Begründung?
3. Unterscheidet sie Formschnitt und Rückschnitt ins alte Holz?
4. Zeigt sie bei einem Termin in der hinterlegten Verbotszeit einen Hinweis, ohne ihn zu sperren?
5. Zeigt jede Rechtsaussage Norm, Quelle und Prüfdatum?
6. Sagt sie offen, wenn für eine Region keine geprüfte Regel vorliegt?
7. Erscheint vor jedem Schnitt der Hinweis auf die Nestkontrolle, auch im Winter?
8. Lässt sich die Aufgabe nach einem Nestfund verschieben, ohne als überfällig zu gelten?
9. Sind Aufgaben zu Arbeitswochenenden gebündelt?
10. Bleiben Phasen, EC und Tanks für diese Gruppe unsichtbar?

## 8. Sprachstil und Fachbegriffe

Kurze Sätze, Alltagssprache, Fachbegriff in Klammern.

- **Formschnitt:** nur den neuen Zuwachs entfernen
- **Auslichten:** einzelne alte Triebe herausnehmen
- **Verjüngungsschnitt / auf den Stock setzen:** bis kurz über den Boden zurückschneiden
- **Altes Holz / einjähriges Holz:** Triebe früherer Jahre / Triebe der letzten Saison
- **Sommerblüher / Frühjahrsblüher:** entscheidet über den Schnittzeitpunkt
- **Brutzeit:** Zeit, in der Vögel nisten; rechtlich von der Verbotszeit zu unterscheiden
