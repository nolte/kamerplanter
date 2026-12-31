# ADR-013: Eine Stelle für Wiederholungen, ein Weg zur Benachrichtigung

**Status:** Akzeptiert
**Datum:** 2026-10-15
**Entscheider:** Betreiber (Entscheidung E-02 zu REQ-053)

!!! info "Nummerierung"
    Diese Seite spiegelt das interne ADR-008 aus `spec/decisions/`. Die Nummer 008 ist auf dieser Site schon vergeben.

## Kontext

Aufgaben, Pflegeerinnerungen und Benachrichtigungen tun zum Teil dasselbe: Etwas ist fällig, wird sichtbar, wiederholt sich und ändert sich mit seiner Quelle. Die drei Teilsysteme hatten dafür eigene Kopien. In dreißig Tagen entstanden daraus sieben Fehler derselben Art, zum Beispiel eine verschobene Aufgabe, deren Benachrichtigung noch den alten Termin nannte. Jeder wurde einzeln behoben, der nächste kam trotzdem.

## Entscheidung

Wiederholung und Nachzug haben je genau einen Besitzer. Aufgaben, Pflegeerinnerungen und Benachrichtigungen bleiben fachlich getrennt.

1. **Eine Recurrence-Engine.** Nur die `RecurrenceEngine` berechnet den nächsten Termin. Das Format ist die iCal-`RRULE`.
2. **Das Intervall bleibt in der Fachlogik.** Die Pflege-Engine sagt „alle 6 Tage“, die Recurrence-Engine „also am 14.“.
3. **Ein Propagationspfad.** Jede Änderung an einer Quelle erreicht ihre Benachrichtigung über den `NotificationPropagationService`. Ein wiederholter Lauf ändert nichts, und ohne Mandant wird nichts geschrieben.
4. **Ein Abschluss-Übergang.** Erledigt, übersprungen und bestätigt sind ein Übergang, der Aufgabe, Erinnerung und Benachrichtigung gemeinsam bewegt.

## Stand

| Grenze | Stand am 2026-12-31 |
|--------|---------------------|
| 1 — Recurrence-Engine | Umgesetzt. Ein Prüfer im Pflicht-Job lehnt die bekannten Schreibweisen einer eigenen Terminrechnung im Backend ab, ein Test im Frontend. Die Pflanzenseite zeigt den Gießtermin des Servers. |
| 2 — Intervall | Umgesetzt. |
| 3 — Propagation | Umgesetzt. Ein Prüfer im Pflicht-Job lehnt jeden Schreibzugriff am Dienst vorbei ab. |
| 4 — Abschluss | Umgesetzt für Aufgaben und Pflegeerinnerungen: Aufgabe, Bestätigung, Folgeaufgabe und Benachrichtigung stehen in einer Transaktion. Offen ist die Bestätigung eines Gießplan-Termins für einen ganzen Durchlauf. |

## Konsequenzen

### Positiv

- Eine Regel hat eine Stelle; eine Änderung wirkt überall.
- Neue Funktionen erben Wiederholung und Nachzug, statt sie mitzubringen.
- Ein Teil der Fehlerklasse lässt sich statisch prüfen.

### Negativ

- Der Umbau betrifft große Dateien und kollidiert mit paralleler Arbeit daran.
- Der Prüfer für Grenze 3 sieht einen Schreibzugriff am falschen Ort, aber keinen fehlenden Nachzug. Dafür braucht jede Kante einen Test.
- Der Prüfer für Grenze 1 erkennt eine Wiederholung an den Namen im Code. Eine Rechnung mit nichtssagenden Namen sieht er nicht.
- Außerhalb des Abschlusses ist der Nachzug best-effort: Scheitert er, bleibt die Benachrichtigung bis zum Morgenversand auf dem alten Stand.

## Bewertete Alternativen

- **Weiter jede Kante einzeln beheben:** verworfen. Jede neue Kante begann wieder bei null.
- **Ein gemeinsames „Fällig-Objekt“:** verworfen. Rechte, Lebensdauer und Löschung unterscheiden sich; sie wären als Schalter im Modell zurückgekehrt.
- **Asynchrone Ereigniskette über Celery:** verworfen. Du sähest nach dem Verschieben kurz den alten Termin, und neben der Kanalzustellung entstünde ein zweiter Zustellweg.
- **Nur im Code zusammenführen, ohne ADR:** verworfen. Zwei richtige Schritte ohne festgehaltene Entscheidung verhinderten die nächste Sonderlösung nicht.
