---
number: 5
status: closed
started: 2026-11-28
ended: 2026-12-10
value_statement: Plattform-Admins stellen einen Garten aus seinem Archiv vollständig wieder her – samt Sensor-Historie im Rahmen der Aufbewahrungsfristen, nach einer Vorprüfung mit Mitgliederzuordnung per E-Mail und bis zu einer Archivgröße von etwa 500 MiB.
artifact_ref: "develop@4a4c84b8 (PR #3245)"
last_commit: 4a4c84b8f118a90fe8502ba5b017255eb6d0dc96
roadmap_items: [R-19]
features: [F-32, F-17, F-33, F-16, F-34]
---

## Goal

Export und Import eines Mandanten sind geliefert, stellen einen Garten aber
nur bis rund 50 MiB und ohne Sensor-Historie wieder her; die Mitglieder ordnet
der Admin über abgetippte Schlüssel zu, und ein verändertes Archiv kann Werte
einspielen, die spätere Lesezugriffe brechen. Nach diesem Sprint kommen
Archive bis etwa 500 MiB durch (F-15), der Hintergrundprozess prüft jeden
Datensatz gegen das Datenmodell (F-32), der Admin sieht vor dem Import eine
Vorschau und ordnet die Mitglieder per E-Mail zu (F-17), findet frühere
Importe in einer Liste (F-33), und die Sensor-Historie wird im Rahmen der
Aufbewahrungsfristen der Installation mit wiederhergestellt: Rohwerte (F-16)
sowie Stunden- und Tageswerte (F-34) (R-19, Issue #3140). Was älter ist als
die Fristen (Rohwerte 90 Tage, Stundenwerte 2 Jahre, Tageswerte 5 Jahre),
kommt nicht zurück; der Importbericht nennt die Zahl.

Umsetzungsreihenfolge: **F-15 → F-32 → F-17 → F-33 → F-16 → F-34**, streng
seriell; alle sechs ändern `tenant_export_service.py`. Begründung aus den
Abhängigkeiten der Feature-Dateien:

- F-15 hängt von keinem der anderen ab und liefert, worauf die übrigen bauen:
  die Prüfung nur noch im Hintergrundprozess, die Ablehnungsdetails am
  Import-Datensatz, den Audit-Eintrag früher Ablehnungen und die Größenwerte.
- F-32 fügt der Hintergrundprüfung die Dokumentprüfung hinzu und schreibt ihre
  Befunde in das Detailfeld aus F-15. Es steht vor F-17, weil die Vorprüfung
  sein Ergebnis zeigen soll und ein Lauf mit einem echten Garten vor dem
  Merge von F-32 klärt, ob eigene Archive bestehen.
- F-17 baut auf der Hintergrundprüfung aus F-15: Vorschau, Bestätigung,
  Zuordnung, Start.
- F-33 listet die Datensätze, die F-17 anlegt, und regelt ihren Ablauf; es
  kann nicht vor F-17 stehen.
- F-16 braucht die Vorprüfung (eine falsche Prüfsumme des Messwert-Teils
  scheitert dort) und die Liste aus F-33 für die Phase „Messwerte“. Es
  schreibt die Rohwerte, lässt ihren Zeitraum neu berechnen und behebt die
  Lücke beim Löschen von Messwerten (Entscheidung F).
- F-34 schreibt mit der Sensor-Zuordnung aus F-16 die älteren Stunden- und
  Tageswerte, lässt die Tageswerte ihres Zeitraums neu berechnen und steht
  zuletzt; es trägt den Rundlauf.

Der value-verifizierende Nachweis ist **F-34 `acceptance-6`**: Ein Garten mit
Datensätzen, Fotos, Mitgliedern, Sensoren und Messwerten wird exportiert, das
Archiv hochgeladen, vorgeprüft, die Mitglieder per E-Mail zugeordnet und aus
der Vorprüfung importiert; der erneute Export des neuen Gartens enthält
dieselben Daten einschließlich der Sensor-Historie im Rahmen der
Aufbewahrungsfristen. Das Kriterium liegt im letzten Feature der
Kette und läuft durch alle sechs. Ein früheres Kriterium wiese die
Vollständigkeit nicht nach, weil bis F-34 die Stunden- und Tageswerte fehlen.
Nicht nachgewiesen wird damit die Größe von rund 500 MiB.

**Verpflichtender Handlauf (Betreiberentscheidung 2026-11-28).** Der Teil
„bis zu einer Archivgröße von etwa 500 MiB“ des Wertsatzes bleibt (der Satz
ist durch E um die Aufbewahrungsfristen präzisiert); die Größe weist der
Handlauf zu F-15 `acceptance-1` nach.
Der Sprint schließt nicht ohne bestandenen Handlauf: Der Hook zu F-15
`acceptance-1` darf nur mit `passing` enden, nie mit `skipped`. Der Betreiber
(oder die Hauptsitzung in seinem Auftrag) startet dazu den
`workflow_dispatch`-Lauf gegen die Testinstallation, mit den mitgelieferten
Helm-Werten: Export eines fotolastigen Gartens von rund 500 MiB mit
realistischer Objektzahl (einige Hundert Fotos von je rund 1 MiB), Import des
Archivs, einmal über die Admin-Seite hochgeladen. Der Import braucht eine
zweite ArangoDB-Datenbank oder einen Quell-Garten ohne eigene Arten, weil ein
Import neben dem Original an eigenen Arten scheitert. Dieselbe Voraussetzung
(zwei ArangoDB-Datenbanken) gilt für den Wertnachweis F-34 `acceptance-6`.

**Nachtrag 2026-12-10 (Betreiberentscheidung).** Der Betreiber schließt den
Sprint, obwohl der Handlauf nicht gelaufen ist: Er hat ihn verschoben. F-15
ist deshalb am 2026-12-10 aus der Feature-Liste dieses Sprints genommen und
zieht als offener Übertrag in Sprint 6; es bleibt `in_progress` und schließt
weiter nur mit `passing`. Der Satz „Der Sprint schließt nicht ohne
bestandenen Handlauf“ (Entscheidung vom 2026-11-28) ist damit für den
Sprintabschluss ersetzt. Der Teil „bis zu einer Archivgröße von etwa
500 MiB“ des Wertsatzes ist nicht nachgewiesen (siehe „Review notes“). Wo
dieser Abschnitt F-15 als Teil des Sprints beschreibt, gibt er den Stand
der Planung vom 2026-11-28 wieder.

Betreiberentscheidungen vom 2026-11-27:

- **Sprint 5 enthält nur R-19.**
- **D1:** Archivfehler erscheinen als fehlgeschlagene Vorprüfung in der
  Importliste (F-33); Ablehnungen vor dem Speichern (Rolle, Größe, Step-up)
  stehen nur im Audit. Das stimmt seit der Entscheidung C vom 2026-11-28, mit
  der F-15 diese Ablehnungen auditiert; ausgenommen bleiben Anfragen, die
  schon Proxy oder Middleware mit 413 abweist oder die nicht angemeldet sind.
- **D2:** Die Step-up-Bestätigung der Vorprüfung gilt eine Stunde für den
  anschließenden Import und ist an denselben Admin gebunden; danach oder für
  einen anderen Admin ist ein neuer Step-up nötig (F-17).
- **Dokumentvalidierung nach REQ-056 §12.4:** eigenes kleines Feature in R-19
  (F-32). Die Prüfung läuft im Hintergrundprozess, die Vorprüfung zeigt das
  Ergebnis, ein manipulierter Wert wird abgelehnt statt geschrieben.
- **F-15 Kriterium 4, Option B:** Synchron bleiben Rolle, Größe, Step-up,
  „Plan vorhanden“ und E-Mail → Konto; alles Übrige läuft asynchron; die
  Ablehnungsdetails werden am Import-Datensatz gespeichert; REQ-056 §8.4,
  AK-34, AK-46 und die Runbook-Tabelle werden nachgezogen.
- **Upload-Temp-Speicher:** `/tmp` des Backends liegt auf Disk (Volume im
  Helm-Chart) und wird nicht speicherbasiert vergrößert.
- **Reihenfolge:** F-15 → Dokumentvalidierung → F-17 → F-16 (am 2026-11-28
  durch die Teilung zu sechs Features verfeinert, Abfolge unverändert).
- Weiter gültig aus derselben Runde: nur eine Installation, der 500-MiB-Test
  läuft nur manuell (`workflow_dispatch`), das Speicherlimit des Workers von
  rund 2 GiB ist akzeptabel, die Datenschutz-Befunde zum Archiv laufen in
  einer eigenen Lane.

Betreiberentscheidungen vom 2026-11-28:

- **Messwerte ohne zuordenbaren Sensor** werden ausgelassen und gezählt, auch
  die Stunden- und Tageswerte eines solchen Sensors (F-16, F-34).
- **`/tmp` des Workers** liegt auch auf Disk (F-15).
- **Archivierte Stunden- und Tageswerte werden direkt geschrieben** (F-34).
  Der Zusatz „nichts wird neu berechnet“ ist durch D ersetzt.
- **Sprintwert:** Der 500-MiB-Teil des Satzes bleibt, der Handlauf mit rund
  500 MiB ist verpflichtend (oben); präzisiert durch E.
- **A — Teilung:** F-17 in „Vorprüfung und Start“ (F-17) und „Importliste und
  Ablauf“ (F-33); F-16 in „Rohwerte und Bericht“ (F-16) und „Stunden- und
  Tageswerte“ (F-34).
- **B — Zweiter Admin:** Wer startet, handelt (Audit-Akteur,
  Ersatz-Eigentümer); der Hochladende bleibt am Datensatz. Die
  Mitgliedernamen sieht jeder Admin nur nach eigener, frischer Bestätigung
  (höchstens eine Stunde) für dieses Archiv, über eine eigene Route nur zum
  Bestätigen (F-17).
- **C — Audit für früh abgelehnte Uploads:** ja, als Teil von F-15.
- **D — Der Import lässt am Ende gezielt neu berechnen:** genau die
  eingespielten Zeiträume, erst Stunden-, dann Tageswerte (F-16, F-34).
- **E — Sprintwert präzisiert:** „samt Sensor-Historie im Rahmen der
  Aufbewahrungsfristen“; der Handlauf bleibt Pflicht.
- **F — Die Löschlücke wird in F-16 mit behoben:** Jedes Löschen von
  Rohwerten (Sensor, Mandant, Rückrollen eines Imports, Aufräumen
  abgebrochener Importe) berechnet seinen Zeitraum unmittelbar gezielt neu,
  an einer Stelle im Datenzugriff.

Vorgaben der Hauptsitzung vom 2026-11-28, nach ihren Messungen gegen
TimescaleDB 2.32.1-pg16: Was älter ist als die Aufbewahrungsfrist seiner
Ebene (Rohwerte, Stundenwerte, Tageswerte), wird nicht eingespielt, sondern
gezählt, mit Schnitt an einer Tagesgrenze (F-16, F-34); Stundenwerte
werden nur innerhalb der Rohwert-Frist neu berechnet, Tageswerte nur
innerhalb der Stundenwert-Frist, vom Import wie von den Löschwegen (F-16,
F-34): Die Aufbewahrung der Rohwerte hinterlässt selbst Vormerkungen, und
ein Neuberechnen der Stundenwerte jenseits der Rohwert-Frist löscht die
Stundenwerte aller Mandanten (gemessen); ungültige Angaben in `tenant.json` werden abgelehnt
statt ersetzt (F-32).

Festlegungen der Planung vom 2026-11-28, nicht vom Betreiber entschieden und
vor dem Start des jeweiligen Features widerrufbar (Einzelheiten unter „Offene
Punkte“ der Feature-Dateien): der Upload-Pfad bleibt, neu sind die Routen zum
Bestätigen und Starten (F-17) und die Liste (F-33); die Mitgliedervorschau
liegt am Import-Datensatz; eine Vorprüfung bleibt nach einem gescheiterten
Lauf bis zu ihrem Ablauf startbar (F-17); jedes an eine Collection gebundene
Modell muss einen Datensatz annehmen (F-32); eine falsche Prüfsumme des
Messwert-Teils scheitert schon in der Vorprüfung (F-16); das Neuberechnen
des Rohwert-Zeitraums liegt schon in F-16, abweichend von der Vorgabe der
Hauptsitzung, damit zwischen F-16 und F-34 keine Vormerkung offen bleibt
(F-16); die Grenze von 1 MiB für `manifest.json` bleibt, der Export lehnt
ab (F-15).

Der sichere Weg für die älteren Stunden- und Tageswerte ist gemessen:
direkt schreiben, die Stundenwerte dort nie neu berechnen, die Tageswerte
nur über den eingespielten Stundenwert-Zeitraum. Die eingespielten Werte
sind damit so dauerhaft wie die eigene Historie der Installation. Dass ein
Neuberechnen jenseits der Rohwert-Frist die ältere Historie aller Gärten
löscht, ist ein bestehendes Risiko außerhalb dieses Sprints (Issue #3172:
Runbook-Warnung und Guard); F-16 und F-34 bauen ihre Aufrufe so, dass der
Guard sie zuließe. Noch nicht gemessen, durch Integrationstests zu klären
(F-34 `acceptance-3`, `-4`): das Neuberechnen der Tageswerte über einen
langen Zeitraum und eine leere Zielinstallation. Offen für den Betreiber, ohne
ein Feature zu blockieren: ob die Grenze für `manifest.json` steigen soll
(F-15).

## Features

- [F-32](../features/tenant-import-document-validation.md) — status: done
- [F-17](../features/tenant-import-preflight.md) — status: done
- [F-33](../features/tenant-import-list.md) — status: done
- [F-16](../features/tenant-readings-import.md) — status: done
- [F-34](../features/tenant-readings-aggregates-import.md) — status: done

F-15 (`tenant-archive-size-limits`) gehörte bis zum 2026-12-10 zu diesem Sprint und ist als offener Übertrag nach Sprint 6 gezogen (`in_progress`, offen: `acceptance-1` und `acceptance-8`).

Nachtrag 2026-12-10 (zweite Runde, Betreiberentscheidung): F-15 fährt nicht in Sprint 6 mit, sondern liegt in einem eigenen Sprint 7 (`0007-garten-von-500-mib-exportieren-und-importieren.md`). Wo diese Datei „Sprint 6“ als Ziel von F-15 oder R-19 nennt, gilt Sprint 7.

## Out of scope

- R-27 (gemessener Regen und Bewässerung, F-28 bis F-31) — kommt in Sprint 6.
- Kc-Tabelle (#3160) — danach.
- Heben älterer Archive durch Migrationen (REQ-056 §8.4 Schritt 1) — hat keinen Besitzer; nach F-32 werden solche Archive abgelehnt statt fehlerhaft importiert.
- Messwerte außerhalb der Aufbewahrungsfristen der Zielinstallation (Rohwerte 90 Tage, Stundenwerte 2 Jahre, Tageswerte 5 Jahre) — werden gezählt, nicht eingespielt.
- Eine höhere Grenze für `manifest.json` (Gärten mit vielen Tausend Dateien).
- Die Datenschutz-Befunde zum Archiv (Abgleich mit abgeschlossenen Löschungen, `anon_`-Pseudonyme, GPS-Genauigkeit) — eigene Lane.
- Umzug eines Mandanten zwischen Installationen; es gibt nur eine Installation.
- Ein automatischer 500-MiB-Test je Pull Request oder nachts.

## Review notes

**Abschluss (sprint-review, 2026-12-10): `closed`, mit nur teilweise nachgewiesenem Wertsatz.**
Entscheidung des Betreibers vom 2026-12-10: Sprint 5 wird geschlossen, obwohl
F-15 nicht fertig ist. Der Übergang lief über `review` nach `closed`.

**Der Wertsatz ist nur zum Teil nachgewiesen.** Nicht nachgewiesen ist der
Teil „bis zu einer Archivgröße von etwa 500 MiB“: Der Handlauf zu F-15
`acceptance-1` (Export und Import eines fotolastigen Gartens von rund 500 MiB
gegen die Testinstallation) ist nicht gelaufen, sein Hook steht auf `pending`.
Bis er besteht, ist nur belegt, was die automatischen Tests von F-15 zeigen
(Grenzen, Ablehnung, Größenwerte), nicht, dass ein Archiv dieser Größe
tatsächlich durchkommt. Ebenfalls offen ist F-15 `acceptance-8` (Review von
Runbook und Spec). Einen `workflow_dispatch`-Workflow für den Handlauf gibt
es unter `.github/workflows` nicht; der Lauf ist von Hand zu fahren.

**Abweichung von der Regel und ihr Weg.** `sprint-review` schließt keinen
Sprint, solange ein Feature seiner Liste nicht `done` ist. Der Betreiber hat
F-15 verschoben und als Übertrag bestimmt; F-15 ist deshalb vor dem Abschluss
aus der Liste dieses Sprints genommen und Sprint 6 zugeordnet (die Sprint-Spec
erlaubt das Entfernen eines Features aus einem aktiven Sprint, die
Roadmap-Spec verlangt für ein nicht aufgenommenes Feature das Umzielen). Der
Wertsatz blieb unverändert, wie es die Spec nach dem Start verlangt; er nennt
deshalb weiter die 500 MiB, die dieser Sprint nicht nachgewiesen hat. Die
Entscheidung vom 2026-11-28 („Der Sprint schließt nicht ohne bestandenen
Handlauf“) hat der Betreiber am 2026-12-10 für den Sprintabschluss ersetzt;
für F-15 gilt sie weiter: Der Hook zu `acceptance-1` endet nur mit `passing`,
nie mit `skipped`, und F-15 wird weder als fertig noch als übersprungen
geführt.

**Artefakt-Validierung (Schritt 3).** Projekttyp `python-application` (Override
`.github/release-skill-layer.yml`); self-hosted Anwendung mit kontinuierlichem
Deploy aus `develop`, kein Release-Cut pro Sprint. Artefakt-Konvention wie in den
Sprints 1 bis 4 (`develop@<sha> (PR #N)`).
- `artifact_ref: develop@4a4c84b8 (PR #3245)` ist der Squash-Merge des letzten
  Sprint-Codes (F-34).
- `git rev-parse 4a4c84b8f` löst auf `4a4c84b8f118a90fe8502ba5b017255eb6d0dc96`
  auf, gleich `last_commit`; `git merge-base --is-ancestor 4a4c84b8f origin/develop`
  liefert Exit 0 (**REACHABLE**), geprüft am 2026-12-10 gegen `8ed73f4c1`.

**Mehrwert-Verifizierer (Schritt 4).** Genau ein `verifies_sprint_value` über die
fünf verbliebenen Features: **F-34 (`features/tenant-readings-aggregates-import.md`)
`acceptance-6`**, der Rundlauf Export → Vorprüfung → Zuordnung per E-Mail →
Import → erneuter Export mit denselben Daten einschließlich der Sensor-Historie
im Rahmen der Aufbewahrungsfristen. Der Bullet ist `[x]`. Geprüft wurde hier der
Stand der Feature-Dateien, kein Test ist in dieser Sitzung gelaufen. Das
Kriterium weist die Vollständigkeit nach, nicht die Größe; das sagt schon der
Abschnitt „Goal“. Die fünf Features sind `done` (F-32 #3205, F-17 #3208,
F-33 #3240, F-16 #3242, F-34 #3245), ohne offene Kriterien und ohne `pending`-
oder `failing`-Hooks.

**Release-Verkettung (Schritt 5): übersprungen.** Grund: self-hosted Anwendung
mit kontinuierlichem Deploy aus `develop` und ohne eigenen Release-Cut pro
Sprint. `release-notes-curate` und `release-publish-trigger` wurden nicht
angestoßen; über die Veröffentlichung (offener Draft `v0.6.0`) entscheidet der
Betreiber gesondert.

**Roadmap.** (Stand der ersten Planungsrunde; seit der zweiten Runde vom 2026-12-10 liegt F-15 in Sprint 7 und R-19 zielt auf Sprint 7, siehe Nachtrag unter „Features“.) R-19 bleibt `active` und ist auf Sprint 6 umgezielt: F-32, F-17,
F-33, F-16 und F-34 sind `done`, F-15 ist offen. R-19 geht erst auf `done`,
wenn F-15 `done` ist und sein Sprint geschlossen ist.

**Offen über den Sprint hinaus.**
- F-15 `acceptance-1` (Handlauf mit rund 500 MiB) und `acceptance-8`, jetzt in
  Sprint 6. F-15 kann erst auf `done` gehen, wenn Sprint 6 `active` oder
  `review` ist; Sprint 6 schließt nicht, solange F-15 in seiner Liste offen ist.
- Der Hook zu F-15 `acceptance-8` nennt REQ-056 v1.9, die Spec steht bei v1.18;
  AK-51 verlangt inzwischen auch die Datensatzprüfung (Befund des
  Konsistenzlaufs vom 2026-12-10 in der Feature-Datei).
- Ob die Grenze für `manifest.json` steigen soll (F-15, offen für den Betreiber).

**Blog-Trigger-Deferrals.** Keine offenen (`project/blog-triggers/` nicht vorhanden).
