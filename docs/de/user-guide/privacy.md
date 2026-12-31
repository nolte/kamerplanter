# Datenschutz & DSGVO

!!! note "Teilweise verfügbar"
    Die DSGVO-Betroffenenrechte sind als **API-Self-Service unter `/api/v1/privacy/`** vollständig implementiert und produktiv nutzbar. Die **grafische Oberfläche** ist jetzt ebenfalls verfügbar — erreichbar über das Benutzermenü (Klick auf dein Profilbild oder deine Initialen) > **Datenschutz**, nur im Voll-Modus (nicht im anonymen [Light-Modus](light-mode.md)). Sie deckt die wichtigsten Klickstrecken ab: Datenexport anfordern, Konto löschen, E-Mail-Adresse ändern (in den Kontoeinstellungen), Verarbeitungseinschränkung anlegen, Einwilligungen einsehen und widerrufen. Einzelne Teilschritte (z. B. eine Einschränkung wieder aufheben) sind aktuell nur über die API möglich — an der jeweiligen Stelle dieser Seite markiert (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)). <!-- REQ-025 -->

Kamerplanter ist nach dem Prinzip **Datenschutz durch Technikgestaltung** (Privacy by Design) entwickelt. Du hast die volle Kontrolle über deine persönlichen Daten: Du kannst sie jederzeit exportieren, berichtigen oder löschen lassen. Alle Betroffenenrechte nach DSGVO Art. 15–21 sind als Self-Service-Funktionen erreichbar.

---

## Für technische Nutzer / Self-Hoster {#fuer-technische-nutzer-self-hoster}

Dieser Abschnitt richtet sich an technische Nutzer und Self-Hoster. Alle unten beschriebenen DSGVO-Funktionen stehen als REST-Endpunkte unter `/api/v1/privacy/` zur Verfügung. Ein Teil davon ist zusätzlich direkt in der grafischen Oberfläche nutzbar (siehe die jeweiligen Abschnitte weiter unten); einige Endpunkte — Widerspruch, Einwilligung per Klick erteilen/widerrufen, Einschränkung aufheben, Export-Status/-Download — sind aktuell ausschließlich über die API erreichbar. Eine angemeldete Sitzung (Bearer-Token) ist erforderlich, außer bei `GET /api/v1/privacy/policy` und den beiden E-Mail-Änderungs-Endpunkten, die per Token bestätigen (`confirm`, `revert`).

!!! info "Nur über API / Betreiber-Konfiguration"
    Am einfachsten lassen sich die Endpunkte über die interaktive API-Dokumentation unter `http://localhost:8000/api/v1/docs` (OpenAPI/Swagger) ausprobieren — dort können Anfragen direkt im Browser ausgeführt werden. Alternativ per `curl`, z.B. für den Datenexport:
    ```bash
    curl -X POST https://<deine-instanz>/api/v1/privacy/export \
      -H "Authorization: Bearer <dein-access-token>"
    ```

| Endpunkt | Zweck |
|----------|-------|
| `POST /api/v1/privacy/export` | Datenexport anfordern (Art. 15/20) |
| `GET /api/v1/privacy/export/{export_key}` | Export-Status abfragen |
| `GET /api/v1/privacy/export/{export_key}/download` | Export herunterladen |
| `POST /api/v1/privacy/email-change` | E-Mail-Änderung anfordern (Art. 16) — Step-up-Body `{password}`, `{step_up_code}` bzw. `{step_up_token}`, siehe unten |
| `POST /api/v1/privacy/email-change/confirm` | E-Mail-Änderung per Token bestätigen — Body `{token}`, kein Login nötig |
| `POST /api/v1/privacy/email-change/revert` | Eine bestätigte E-Mail-Änderung rückgängig machen — Body `{token}`, öffentlich, gedrosselt, nur innerhalb des Rückgängig-Fensters (siehe unten) |
| `POST /api/v1/privacy/erasure` | Account-Löschung anfordern (Art. 17) — Body `{confirm_email, password?}`, siehe unten |
| `GET /api/v1/privacy/erasure/{erasure_key}` | Löschstatus abfragen |
| `POST /api/v1/privacy/restrict` | Verarbeitung einschränken (Art. 18) |
| `DELETE /api/v1/privacy/restrict/{restriction_key}` | Einschränkung aufheben |
| `POST /api/v1/privacy/object` | Widerspruch einlegen (Art. 21) |
| `GET /api/v1/privacy/consents` | Einwilligungen auflisten (Art. 7) |
| `POST /api/v1/privacy/consents` | Einwilligung erteilen; `purpose_version` nennt die Fassung des Texts, die du gesehen hast (Pflicht bei `browser_error_reports`, sonst geprüft, wenn gesetzt). Ist der Text inzwischen ein anderer, antwortet der Server `409 CONSENT_TEXT_OUTDATED` und speichert nichts. |
| `DELETE /api/v1/privacy/consents/{purpose}` | Einwilligung widerrufen |
| `GET /api/v1/privacy/policy` | Datenschutzerklärung abrufen (kein Login nötig) |

---

## Datenschutz-Einstellungen öffnen

So öffnest du den Datenschutz-Bereich:

1. Oben rechts auf dein Profilbild oder deine Initialen klicken
2. Im Menü auf **Datenschutz** klicken

Der Datenschutz-Bereich hat vier Tabs: **Einwilligungen**, **Datenexport**, **Konto löschen** und **Verarbeitungseinschränkung**. Der gewählte Tab steht in der Adresse (z. B. `/privacy#export`), sodass Neuladen und der Zurück-Knopf ihn wieder öffnen; `/privacy` ohne Zusatz zeigt die Einwilligungen. <!-- Issue #3018 -->

!!! note "Nur im Voll-Modus"
    Der Menüpunkt **Datenschutz** erscheint nur im **Voll-Modus** mit registriertem Konto. Im anonymen [Light-Modus](light-mode.md) gibt es kein Benutzerkonto und damit keinen Datenschutz-Bereich.

---

## Meine Daten exportieren (Art. 15 & 20 DSGVO)

Du hast das Recht zu erfahren, welche Daten das System über dich gespeichert hat, und diese in einem maschinenlesbaren Format zu erhalten.

### Datenexport anfordern

1. Zu **Datenschutz** > Tab **Datenexport** navigieren
2. Auf **Export anfordern** klicken
3. Die Oberfläche bestätigt die Anfrage mit dem aktuellen Status

Der Export läuft danach asynchron im Hintergrund (dauert je nach Datenmenge 1–5 Minuten); der spätere Download-Link ist **72 Stunden** gültig.

!!! info "Nur über API: Status prüfen & Datei herunterladen"
    Den Fortschritt einer laufenden Export-Anfrage abzufragen und die fertige Datei herunterzuladen ist in der Oberfläche noch nicht verdrahtet — dafür aktuell nur über die API: `GET /api/v1/privacy/export/{export_key}` liefert den Status, `GET /api/v1/privacy/export/{export_key}/download` liefert die Download-Metadaten (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)).

Der Export enthält die Daten, die Kamerplanter dir als Person zuordnet:

- dein Konto: Profil, Anmeldeverfahren, Sitzungen, API-Schlüssel (ohne den geheimen Schlüssel selbst), persönliche Einstellungen, Einrichtungsstand, Favoriten
- deine Mitgliedschaften in Gärten, Einladungen und deinen persönlichen Garten
- deine Datenschutz-Vorgänge: Einwilligungen, Einschränkungen, Lösch-, Export- und E-Mail-Änderungsanfragen
- was du erfasst hast: Aufgaben und Kommentare, Tagebucheinträge, Ernten und Qualitätsbewertungen, Inspektionen und Behandlungen, Pflanzenbestimmungen und Diagnosen, Schädlingserkennungen, Anhänge und beigetragene Referenzbilder, Importe
- deine Gespräche mit dem KI-Assistenten, ausgeblendete Tipps und die zugehörigen Protokolle
- Benachrichtigungen — auch, was du damit gemacht hast (zum Beispiel **Erledigt**), wann, und zu welcher Aufgabe und Pflanze sie gehören — und deren Einstellungen, Kalender-Feeds, Wetterquellen und manuelle Eingriffe in Geräte
- **dein persönlicher Garten**: Standorte mit ihren GPS-Koordinaten, Beete und Stellplätze, Pflanzen, Pflanzdurchläufe, alle Aufgaben, das Tagebuch und die Angaben zu Fotos und Dateien (ohne die Dateien selbst) — auch Einträge, die andere Mitglieder in deinem persönlichen Garten angelegt haben, aber ohne deren Kontokennungen. <!-- Issue #2135 -->
- **Messwerte und Protokolle deines persönlichen Gartens**: Tanks mit ihren Messungen, Befüllungen und Wartungen, Gieß- und Düngeprotokolle, deine Sensoren und ihre Messwerte — die einzelnen Werte der letzten 90 Tage, Stundenmittel der letzten 2 Jahre und Tagesmittel der letzten 5 Jahre. Hat ein Abschnitt mehr als 100.000 Messwerte, enthält er die neuesten und nennt die Zahl der ausgelassenen älteren; die Stunden- und Tagesmittel decken denselben Sensor über den längeren Zeitraum ab. Messwerte, die die Home-Assistant-Anbindung vor dem 4. Oktober 2026 gespeichert hat, kommen mit, solange der Sensor noch in deinem Garten existiert. Notizen und Zusatzangaben, die eingeladene Mitglieder an diesen Einträgen hinterlassen haben, stehen unverändert darin — du siehst sie in der App ohnehin; wer sie geschrieben hat, nennt der Export nicht. <!-- Issue #2165 -->

Aus einer **Organisation** (Gemeinschaftsgarten) gehören Pflanzen, Standorte und Sensordaten der Gruppe, nicht einer einzelnen Person. Sie sind deshalb nicht im persönlichen Export enthalten — nur deine Mitgliedschaft und das, was du selbst erfasst hast. Die Standort-Zuweisungen hängen an deiner Mitgliedschaft; welche Standorte dir zugewiesen sind, kann dir die Leitung deines Gartens zeigen.

!!! tip "Datenportabilität"
    Die JSON-Export-Datei entspricht DSGVO Art. 20 (Datenportabilität). Du kannst sie nutzen, um deine Daten in ein anderes System zu übertragen.

---

## E-Mail-Adresse ändern (Art. 16 DSGVO) {#e-mail-adresse-andern-art-16-dsgvo}

Du hast das Recht, deine Daten berichtigen zu lassen.

### Ablauf der Änderung

1. In den Einstellungen die Gruppe **Profil & Konto** öffnen und im Abschnitt **E-Mail-Adresse ändern** die neue Adresse eintragen
2. Auf **Änderung anfordern** klicken und dich im Dialog bestätigen — mit deinem aktuellen Passwort, sofern dein Konto eines hat, sonst über eine frische Anmeldung beim verknüpften Anbieter oder, nur bei ausschließlich GitHub/Apple, über den per E-Mail zugeschickten Code
3. Die Oberfläche bestätigt, dass ein Bestätigungslink an die neue Adresse geschickt wurde
4. Den Link in der Mail an der **neuen** Adresse öffnen und dort auf **Neue Adresse bestätigen** klicken

Details zum Formular findest du unter [Konto & Anmeldung — E-Mail-Adresse ändern](account.md#e-mail-adresse-andern).

Wie bei der Kontolöschung verlangt die Anfrage einen Step-up: dein aktuelles Passwort, sofern dein Konto eines hat — sonst eine frische Anmeldung beim verknüpften Anbieter, oder, nur wenn du dich ausschließlich über GitHub/Apple anmeldest, der Bestätigungscode (siehe [API-Dokumentation](../api/authentication.md#erneut-anmelden-zur-bestatigung-oidc)). Deine **aktuelle** E-Mail-Adresse erhält bereits bei der Anfrage eine Benachrichtigung, dass eine Änderung angestoßen wurde.

Die neue Adresse ist erst nach dem expliziten Klick auf **Neue Adresse bestätigen** aktiv — das bloße Öffnen der Mail bestätigt nichts. Danach ist sie deine Anmeldeadresse, und alle aktiven Sitzungen werden beendet.

!!! note "Sicherheitshinweis"
    Nach der Bestätigung der neuen E-Mail werden alle offenen Sitzungen (Browser, App) beendet. Du musst dich neu anmelden. Deine alte E-Mail erhält eine Informations-Mail über die Änderung — mit dem Rückgängig-Link aus dem nächsten Abschnitt.

!!! warning "Ein Passwort-Reset oder eine Passwortänderung bricht eine offene Änderung ab"
    Setzt du dein Passwort zurück, änderst du es in den Kontoeinstellungen, oder meldest du dich überall ab, wird eine noch nicht bestätigte E-Mail-Änderung automatisch verworfen — der Link in der Verifikations-Mail funktioniert danach nicht mehr. Das schützt dich, falls jemand anderes in deinem Namen eine Änderung angestoßen hat.

!!! info "Auch über die API möglich"
    Dieselbe Änderung lässt sich auch direkt über die API auslösen: `POST /api/v1/privacy/email-change` (Step-up-Body) und `POST /api/v1/privacy/email-change/confirm` (`{token}`, kein Login nötig). Details siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster).

### Änderung rückgängig machen

War die Änderung nicht von dir, oder möchtest du sie zurücknehmen: Deine **vorherige** Adresse erhält nach der Bestätigung eine Mail mit einem Rückgängig-Link. Er ist **7 Tage** gültig (Standardwert, vom Betreiber über `RETENTION_EMAIL_CHANGE_REVERT_DAYS` konfigurierbar) und **einmalig** nutzbar.

Beim Öffnen des Links zeigt die Seite, was passiert, und verlangt einen expliziten Klick auf **Bisherige Adresse wiederherstellen** — auch hier bestätigt das bloße Öffnen der Mail nichts. Danach:

- Deine vorherige Adresse ist wieder deine Anmeldeadresse — sofern in der Zwischenzeit kein anderes Konto sie übernommen hat
- Alle Sitzungen des Kontos werden abgemeldet, auch auf fremden Geräten
- Ein Passwort-Reset-Link, der an die neue (jetzt verworfene) Adresse verschickt wurde, wird ungültig
- Eine noch offene E-Mail-Änderung wird ebenfalls widerrufen
- Anmeldeanbieter wie Google, GitHub oder Apple, die **seit der Anfrage der Änderung** neu mit deinem Konto verknüpft wurden, werden wieder getrennt — dein lokales Passwort bleibt davon unberührt
- API-Schlüssel, die **seit der Anfrage der Änderung** angelegt wurden, werden widerrufen — ältere API-Schlüssel bleiben aktiv
- Wurde die Änderung inzwischen erneut durchgeführt und danach bestätigt, wird deren eigener Rückgängig-Link ungültig — ein späterer Rückgängig-Vorgang kann diese Wiederherstellung nicht mehr überschreiben
- Die Adresse, die das Konto durch diese Wiederherstellung gerade wieder verlässt, erhält eine Mail mit festem Text darüber

!!! danger "Setze danach dein Passwort zurück"
    Ist die Änderung nicht von dir ausgegangen, kennt womöglich jemand anderes dein Passwort. Setze es nach der Wiederherstellung über **Passwort vergessen?** zurück (siehe [Passwort vergessen und zurücksetzen](account.md#passwort-vergessen-und-zurucksetzen)).

!!! warning "Ältere API-Schlüssel prüfen"
    Nur API-Schlüssel, die seit der Anfrage der E-Mail-Änderung angelegt wurden, werden automatisch widerrufen (siehe oben). Ältere, bereits vorher bestehende Schlüssel bleiben aktiv. Wurde dein Konto kompromittiert, prüfe sie in den Einstellungen unter **Sicherheit & Zugang** im Abschnitt **API-Schlüssel** und widerrufe unbekannte Schlüssel manuell (siehe [API-Dokumentation](../api/authentication.md)).

!!! warning "Restrisiko: Wer die vorherige Adresse mitlesen kann"
    Der Rückgängig-Link beweist nur den Zugriff auf die vorherige Adresse — nicht zwingend deine Identität. Wer diese Adresse innerhalb der 7 Tage mitlesen kann, kann das Konto damit zurückholen; die dann aktuelle (neue) Adresse wird darüber informiert.

Nach Ablauf des Rückgängig-Fensters funktioniert der Link nicht mehr — die vorherige Adresse wird dann aus dem Änderungs-Datensatz entfernt (siehe [Datenaufbewahrung — Rückgängig-Fenster](../guides/data-retention.md#ruckgangig-fenster-einer-bestatigten-e-mail-anderung-r-07a)). Übernimmt in der Zwischenzeit ein anderes Konto die vorherige Adresse, meldet die Seite das (`422`) statt die Wiederherstellung durchzuführen. Ist das Konto inzwischen geschlossen und zur Löschung vorgemerkt, meldet die Seite das ebenfalls (Fehler, kein Erfolg) — der Link selbst bleibt gültig und unverbraucht; wende dich in diesem Fall an den Betreiber der Instanz.

!!! info "Auch über die API möglich"
    `POST /api/v1/privacy/email-change/revert` mit `{token}` — öffentlich, gedrosselt, `401` bei ungültigem/bereits verwendetem/abgelaufenem Token, `422` wenn die vorherige Adresse inzwischen einem anderen Konto gehört, `409` (`ACCOUNT_BEING_ERASED`) wenn das Konto geschlossen und zur Löschung vorgemerkt ist — der Token bleibt in diesem Fall unverbraucht. Details siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster).

---

## Verarbeitung einschränken (Art. 18 DSGVO)

Du kannst die Verarbeitung deiner Daten für bestimmte Zwecke einschränken — zum Beispiel, wenn du die Richtigkeit deiner Daten bestreitest oder die Verarbeitung für unrechtmäßig hältst.

1. Zu **Datenschutz** > Tab **Verarbeitungseinschränkung** navigieren
2. Betroffenen Datenbereich eingeben (z. B. `sensor_data`, `harvest_records`, `treatment_records`) und Grund auswählen
3. Auf **Einschränken** klicken

Die angelegte Einschränkung erscheint danach in der Liste **Aktive Einschränkungen** auf demselben Tab. Während einer Einschränkung werden die betroffenen Daten nicht mehr aktiv verarbeitet.

!!! info "Nur über API: Einschränkung aufheben"
    Eine bestehende Einschränkung wieder aufzuheben ist in der Oberfläche noch nicht verdrahtet — dafür aktuell nur über die API: `DELETE /api/v1/privacy/restrict/{restriction_key}` (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)).

---

## Einwilligungen verwalten (Art. 7 DSGVO)

Für die Grundfunktionen des Systems ist keine optionale Einwilligung nötig. Einige Zusatzfunktionen erfordern jedoch deine Zustimmung.

### Einwilligungsarten

| Zweck | Typ | Widerrufbar |
|-------|-----|:-----------:|
| **Grundfunktionen** (Pflanzenverwaltung, Erinnerungen) | Pflicht | Nein |
| **Fehlerberichte meinem Konto zuordnen** (Sentry, Berichte des Servers, `error_tracking`) | Optional | Ja |
| **Fehlerberichte aus dem Browser senden** (`browser_error_reports`) | Optional | Ja |
| **Foto-Identifikation** (Pl@ntNet) | Optional | Ja |
| **Cloud-basierte Schädlingserkennung** (Kindwise plant.health) | Optional | Ja |
| **KI-Krankheitsdiagnose** (Bilderkennung für Krankheiten/Mängel) | Optional | Ja |
| **Foto-Beitrag zur Pflanzenerkennung** (eigene Referenzfotos, `reference_contribution`) | Optional | Ja |
| **Foto-Beitrag zur Schädlingserkennung** (freigegebene Schädlingsfotos, `pest_reference_contribution`) | Optional | Ja |
| **KI-Wissensfrage an die Wissensbasis** (`ai_knowledge_question`) | Optional | Ja |
| **KI-Zugriff auf deine Pflanzendaten** (`ai_tenant_data_access`) | Optional | Ja |
| **KI-Verarbeitung über Cloud-Provider** (`ai_cloud_processing`) | Optional | Ja |
| **Tagebuch-Einträge zur KI-Analyse freigeben** (`diary_ai_analysis`) | Optional | Ja |

!!! info "Was die Fehlerbericht-Zuordnung bewirkt"
    Hat der Betreiber Fehler-Tracking eingeschaltet und tritt bei einer deiner Anfragen ein Fehler auf, geht ein Fehlerbericht an den Tracker — ohne Anfrage-Inhalte, ohne IP-Adresse und ohne den aufgerufenen Pfad. Mit deiner Einwilligung trägt er zusätzlich ein Pseudonym deines Kontos und deines Gartens, nie Name oder E-Mail. So lässt sich ein Fehler, der dich betrifft, gezielt nachverfolgen. Widerrufst du, gilt das ab deiner nächsten Anfrage.

Eine Passwort-Prüfung gegen bekannte Datenlecks und eine Einwilligung für die externe Stammdatenanreicherung gibt es nicht mehr in der Liste: Die Passwort-Prüfung existiert nicht, und die Anreicherung von Arten-Stammdaten (GBIF, Perenual) überträgt nur die Namen mitgelieferter Arten, keine Daten über dich und keine Namen, die du eingegeben hast. Hattest du eine der beiden erteilt, bleibt der Eintrag in deinem Datenexport sichtbar und wird mit deinem Konto gelöscht.

### Fehlerberichte aus dem Browser

Ob dein Browser bei einem Fehler einen Bericht an den Fehler-Tracker des Betreibers schickt, ist eine eigene Einwilligung — getrennt von der Zuordnung oben. Der Hinweis dazu erscheint nur, wenn der Betreiber Fehler-Tracking eingeschaltet hat, und unten am Bildschirmrand mit **Alle akzeptieren**, **Nur Notwendige** und **Einstellungen**.

**Was ein Bericht enthält:** die Fehlermeldung mit Programmablauf, die aufgerufene Seite — Garten-Kurzname, Datensatzschlüssel, Suchbegriffe und andere Adressparameter durch Platzhalter ersetzt —, Browser, Betriebssystem und App-Version sowie die Schritte davor (Klicks auf Bedienelemente ohne deren Beschriftung, Seitenwechsel, Konsolenmeldungen, Adresse und Status von Anfragen an den Server). **Was er nicht enthält:** Formular- und Sucheingaben, Anfrage-Inhalte, Cookies, deine E-Mail-Adresse, Sprache und Zeitzone und ein Pseudonym deines Kontos. Nennt eine Fehler- oder Konsolenmeldung selbst einen Wert, etwa den Namen einer Pflanze, geht dieser mit. Beim Empfang sieht der Tracker die IP-Adresse deines Anschlusses. Der Hinweis nennt die Adresse des Trackers.

**Wo deine Entscheidung gilt:**

- **Nicht angemeldet:** Deine Entscheidung gilt nur für diesen Browser.
- **Angemeldet:** Gesendet wird nur, wenn du in deinem Konto zugestimmt hast **und** dieser Browser zugestimmt hat. Stimmst du im Hinweis zu, gilt das für dein Konto und für diesen Browser zugleich. Auf jedem weiteren Gerät fragt Kamerplanter einmal kurz: „Du hast Fehlerberichten in deinem Konto zugestimmt. Sollen sie auch von diesem Gerät gesendet werden?“ — so wird auf einem fremden oder geteilten Gerät nichts gesendet, ohne dass dort jemand zugestimmt hat. Eine Zustimmung, die du vorher ohne Anmeldung gegeben hast, übernimmt Kamerplanter **nicht** in dein Konto — es fragt dich nach der Anmeldung noch einmal. Eine Zustimmung, die du hier angemeldet gegeben hast, endet mit dem Abmelden — die nächste Person in diesem Browser wird neu gefragt, und nach deiner nächsten Anmeldung fragen wir dich einmal kurz.
- **Ohne Anmeldung abgelehnt:** Hat jemand in diesem Browser ohne Anmeldung **Nur Notwendige** gewählt, sendet dieser Browser keine Berichte, auch wenn du in deinem Konto zugestimmt hast. Deine Konto-Einwilligung bleibt dabei unverändert. Aufheben kannst du die Ablehnung im Tab **Einwilligungen** mit **Entscheidung dieses Browsers zurücksetzen**.
- **Ohne Anmeldung ändern:** Unten auf der Anmelde- und der Registrierungsseite steht **Entscheidung dieses Browsers zu Fehlerberichten ändern**, sobald dieser Browser entschieden hat. Ein Klick setzt die Entscheidung zurück, und der Hinweis fragt neu.

Hast du vor dieser Änderung nur im Browser zugestimmt, fragt Kamerplanter dich einmal neu. Eine frühere Ablehnung bleibt bestehen.

**Ändern** kannst du deine Entscheidung im Tab **Einwilligungen** im Abschnitt **Fehlerberichte aus dem Browser** mit dem Schalter **Für mein Konto erlauben** und, getrennt davon, mit **Von diesem Browser senden** — so kannst du zum Beispiel ein Familien-Tablet ausnehmen, ohne dein Konto zu ändern. **Entscheidung dieses Browsers zurücksetzen** führt wieder zur Nachfrage. Darunter steht, ob dieser Browser gerade Berichte sendet. Ein Widerruf wirkt sofort, auch in anderen offenen Tabs. Kann Kamerplanter deinen Stand nicht mit dem Server abgleichen, sendet der Browser keine Berichte, und der Abschnitt zeigt das mit **Erneut versuchen**. Erreicht ein Widerruf den Server nicht, gilt er in diesem Browser trotzdem sofort und wird beim nächsten Abgleich nachgeholt. Hat sich der Text der Einwilligung geändert, während deine Seite noch die alte Fassung zeigt, speichert Kamerplanter deine Zustimmung nicht und bittet dich, die Seite neu zu laden. Dein Browser sendet nur Fehlerberichte, keine Meldungen über Seitenaufrufe oder Sitzungen. Im Light-Modus erscheint der Hinweis nicht, und dein Browser meldet keine Fehler.

!!! info "Erteilt für eine frühere Fassung"
    Ändert sich der Text einer Einwilligung, steht bei einer älteren Zustimmung in der Liste **Für eine frühere Fassung erteilt**. Für Fehlerberichte aus dem Browser fragt Kamerplanter dich dann neu.

### Einwilligung widerrufen

Der Tab **Einwilligungen** im Datenschutz-Bereich zeigt eine Übersicht aller Verarbeitungszwecke mit deinem aktuellen Status (**Erteilt** / **Nicht erteilt**) und, bei Pflicht-Einwilligungen, der Kennzeichnung **Pflicht**.

Bei jeder erteilten optionalen Einwilligung steht die Schaltfläche **Widerrufen**. Ein Klick widerruft sie sofort; der Status wechselt auf **Nicht erteilt**. Pflicht-Einwilligungen haben keine solche Schaltfläche.

!!! info "Erteilen geschieht dort, wo du die Funktion nutzt"
    Im Tab selbst erteilst du keine Einwilligung. Das passiert an der Stelle, an der die Funktion sie braucht: beim ersten Foto der [Pflanzenerkennung](plant-identification.md), bei der ersten Frage auf der Seite [KI-Assistent](ai-assistant.md) oder mit dem Schalter **Als Referenzbild für die Erkennung nutzen** beim [Anlegen einer Pflanze](plant-identification.md#foto-der-neuen-pflanze-zuordnen). Für Einwilligungen ohne eine solche Stelle bleibt die API: `POST /api/v1/privacy/consents` erteilt, `DELETE /api/v1/privacy/consents/{purpose}` widerruft mit Zeitstempel. `GET /api/v1/privacy/consents` liefert dieselben Daten, die auch der Tab anzeigt (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)).

### Foto-Identifikation (plant_identification)

Die [Pflanzenerkennung per Foto](plant-identification.md) sendet dein Bild zur Analyse an Pl@ntNet (CIRAD/INRIA, Frankreich/EU). Die Einwilligung ist erforderlich, weil das Foto die Kamerplanter-Instanz kurzzeitig verlässt.

!!! note "Einwilligungs-Verhalten je Modus"
    **Full-Modus:** Die Einwilligung wird als Consent-Record im Backend gespeichert (Tabelle weiter unten) und bleibt über Browser und Geräte hinweg erhalten. Der Einwilligungen-Tab der Datenschutz-Oberfläche zeigt den aktuellen Status an; dort widerrufst du sie mit **Widerrufen** (siehe [Einwilligung widerrufen](#einwilligung-widerrufen)).

    **Light-Modus:** Das Consent-Subsystem steht im [Light-Modus](light-mode.md) nicht zur Verfügung. Die Einwilligung wird stattdessen **clientseitig im Browser** (localStorage) eingeholt und gespeichert. Der Einwilligungs-Dialog erscheint beim ersten Upload in der jeweiligen Browser-Sitzung. Dieselben Transparenzinformationen (Foto geht an Pl@ntNet/Frankreich, EXIF-Daten werden entfernt, keine dauerhafte Speicherung) werden in beiden Modi angezeigt.

**Was beim Widerruf passiert:**

- Alle Kamera-Schaltflächen werden sofort ausgeblendet
- Neue Foto-Anfragen werden mit HTTP 403 abgelehnt (Full-Modus) bzw. im Browser blockiert (Light-Modus)
- Dein Identifikations-Verlauf bleibt erhalten (er enthält keine Fotos, nur Ergebnisse)
- Die Einwilligung kann jederzeit erneut erteilt werden

**Datenfluss bei aktiver Einwilligung:**

| Datum | Speicherort | Aufbewahrung |
|-------|------------|-------------|
| Bilddaten | Nur im Arbeitsspeicher während des API-Aufrufs | Keine dauerhafte Speicherung |
| Bild-Prüfwert (SHA-256-Hash) | `identification_requests`-Collection | 90 Tage, dann automatisch gelöscht |
| Erkennungsergebnis (Artvorschläge) | `identification_requests`-Collection | 90 Tage, dann automatisch gelöscht |
| Ausgewählte Art | Verknüpfung mit der angelegten Pflanze | Lebenszeit der Pflanze |

Vor der Übertragung an Pl@ntNet werden alle EXIF-Metadaten entfernt (GPS-Koordinaten, Kameramodell, Aufnahmezeitpunkt).

### Cloud-basierte Schädlingserkennung (pest_detection_cloud)

Die [Schädlingserkennung per Foto](pest-detection.md) sendet dein Bild — je nach Betreiber-Konfiguration — entweder an eine self-hosted Erkennung (keine Einwilligung nötig) oder an den Cloud-Dienst Kindwise plant.health. Diese Einwilligung ist nur erforderlich, wenn der Cloud-Adapter aktiv ist. Wie bei der Pflanzenidentifikation wird das Foto vor dem Versand von EXIF-Metadaten bereinigt und nicht dauerhaft gespeichert.

### Foto-Beitrag zur Pflanzenerkennung (reference_contribution)

Der Schalter **Als Referenzbild für die Erkennung nutzen** beim [Anlegen einer Pflanze](plant-identification.md#foto-der-neuen-pflanze-zuordnen) ist diese Einwilligung: Schaltest du ihn ein und speicherst, erteilt Kamerplanter sie, bevor das Foto beigetragen wird. Ein Zahlenabdruck (Embedding) des Fotos kommt nach Prüfung durch die Administration in den gemeinsamen Erkennungsindex der Installation; das Foto selbst wird nicht gespeichert und verlässt die Installation nicht. Widerrufen kannst du sie hier im Tab **Einwilligungen**. Lässt sie sich nicht speichern, legt Kamerplanter die Pflanze nicht an und zeigt einen Fehler. Im Light-Modus erscheint der Schalter nicht. <!-- #2174 -->

### Foto-Beitrag zur Schädlingserkennung (pest_reference_contribution)

Ein Schädlingsfoto, das du auf der [Schädlings-Detailseite](pest-detail.md) beiträgst, bleibt zunächst privat in deinem Garten. Gibt eine Administratorin oder ein Administrator es für alle sichtbar frei, kann es zusätzlich als Referenz in den gemeinsamen Schädlings-Erkennungsindex der Installation einfließen — **aber nur mit dieser Einwilligung**. Gespeichert werden dann ein Zahlenabdruck (Embedding) des Fotos und seine Herkunft (welcher Beitrag, welcher Garten); das Foto selbst verlässt die Installation nicht. Ohne Einwilligung bleibt die Freigabe in der Galerie bestehen, das Foto fließt aber nicht in die Erkennung ein. Im Light-Modus wird nie indexiert.

Diese Einwilligung ist ein eigener Zweck und keine Erweiterung von „Foto-Beitrag zur Pflanzenerkennung“ (`reference_contribution`): Wer früher Referenzfotos seiner Pflanzen freigegeben hat, hat damit nicht dem Schädlingsindex zugestimmt und muss hierfür neu einwilligen. Eine eigene Stelle zum Erteilen gibt es in der Oberfläche noch nicht; erteilen kannst du sie über `POST /api/v1/privacy/consents` mit `purpose: pest_reference_contribution`, widerrufen im Tab **Einwilligungen**.

!!! note "Widerruf"
    Der Widerruf wirkt ab der nächsten Freigabe: Danach fließt kein weiteres deiner Schädlingsfotos in den Index. Einen schon erzeugten Zahlenabdruck entfernt der Widerruf nicht — das tut das Löschen deines Beitrags oder deines Kontos.

### KI-Wissensfrage an die Wissensbasis (ai_knowledge_question)

Stellst du im [KI-Assistenten](ai-assistant.md) in deinem Garten eine frei formulierte Wissensfrage, geht dein Text — deinem Konto zugeordnet — an die Wissensbasis und das dort angebundene Sprachmodell. Dafür ist diese Einwilligung nötig. Übermittelt wird der Text, den du selbst eingibst. Pflanzenwerte (Art, Phase, Substrat, EC/pH) gehen nur mit, wenn du sie selbst zur Frage angibst — dann ist zusätzlich die Einwilligung „KI-Zugriff auf deine Pflanzendaten“ (unten) nötig. Im Light-Modus gibt es keine Einwilligungen; die Wissensfrage funktioniert dort ohne.

Diese Einwilligung ist ein eigener Zweck und keine Erweiterung von `ai_tenant_data_access`: Wer früher „KI-Zugriff auf deine Pflanzendaten“ erteilt hat, hat damit nicht der Wissensfrage zugestimmt.

!!! note "Widerruf"
    Nach einem Widerruf lehnt Kamerplanter deine nächste Wissensfrage ab, bevor sie die Instanz verlässt. Tipp-Karten, „Warum?"-Erklärungen und der Chat hängen nicht an dieser Einwilligung.

### KI-Zugriff auf deine Pflanzendaten (ai_tenant_data_access)

Sobald eine Antwort deinen konkreten Pflanzenkontext nutzen soll — beim Chat, bei künftigen Tipp-Karten, dem Tipp des Tages, den „Warum?"-Erklärungen und bei einer Wissensfrage, zu der du selbst Pflanzenwerte angibst — ist diese Einwilligung erforderlich. Für die Wissensfrage ohne Pflanzenwerte reicht `ai_knowledge_question` (oben).

Übermittelt werden ausschließlich Stammwerte: wissenschaftlicher Pflanzenname, aktuelle Phase, Substrat, EC-/pH-Messwerte sowie aggregierte Kennzahlen (z. B. „3 überfällige Aufgaben"). Dein Name, deine E-Mail-Adresse und Freitext aus deinem Pflanztagebuch werden **nie** übermittelt.

!!! note "Widerruf"
    Nach einem Widerruf werden Tipp-Karten ausgeblendet, „Warum?"-Buttons unsichtbar und der Chat verweigert neue Nachrichten. Bereits geführte Chat-Verläufe bleiben sichtbar.

### KI-Verarbeitung über Cloud-Provider (ai_cloud_processing)

Zusätzlich zur vorherigen Einwilligung erforderlich, wenn deine Instanz einen externen Cloud-Provider (z. B. Anthropic, OpenAI) statt eines lokal betriebenen Modells (Ollama) für den KI-Assistenten einsetzt — das legt der Plattformbetreiber fest. Cloud-Provider können eine Drittland-Datenübermittlung bedeuten. Lokale Provider benötigen diese Einwilligung nicht.

Für die Wissensfrage zählt das Modell, mit dem die Wissensbasis antwortet — also das, was der Plattformbetreiber eingestellt hat, nicht der Provider deines Gartens. Ist das ein Cloud-Modell, brauchst du diese Einwilligung zusätzlich zu `ai_knowledge_question`, und dein Garten muss Cloud-Provider erlauben; sonst wird die Frage abgelehnt, bevor sie die Instanz verlässt.

### Tagebuch-Einträge zur KI-Analyse freigeben (diary_ai_analysis)

Erlaubt dir, einzelne [Tagebuch-Einträge](plant-diary.md) samt Freitext und Fotos zur Analyse freizugeben. Die Analyse führt ein KI-Agent aus, den **du selbst** betreibst und der die Daten über deinen eigenen API-Schlüssel abruft — Kamerplanter selbst ruft dabei **kein** Sprachmodell auf. Es wird nie automatisch etwas analysiert: Jeden einzelnen Eintrag musst du selbst markieren. Übertragen werden ausschließlich verkleinerte Bildfassungen ohne Aufnahmeort und Gerätekennung.

Dieser Weg ist von der Einwilligung `ai_tenant_data_access` oben **unabhängig**: `ai_tenant_data_access` betrifft ausschließlich Stammwerte, die serverseitig an die Wissensbasis gehen, und schließt Freitext aus deinem Tagebuch ausdrücklich aus. `diary_ai_analysis` ist der einzige Weg, über den Tagebuchinhalte überhaupt eine Kamerplanter-Instanz verlassen — und dabei gehen sie nicht an einen von Kamerplanter betriebenen Dienst, sondern an deinen eigenen Agenten.

!!! note "Widerruf"
    Ein Widerruf verhindert neue Markierungen; bereits vorliegende Analyse-Ergebnisse bleiben unberührt und weiterhin sichtbar.

### KI-Krankheitsdiagnose (plant_diagnosis) {#ki-krankheitsdiagnose-plant_diagnosis}

!!! note "Noch nicht in der Oberfläche verfügbar"
    Die CV-gestützte **Krankheits- und Mangeldiagnose** ist als Backend-Funktion umgesetzt, aber noch nicht über eine Schaltfläche in der Oberfläche erreichbar (interne Referenz: REQ-038). Die folgenden Angaben beschreiben, wie die Einwilligung wirkt, sobald die Funktion freigeschaltet ist.

Analysiert dein Blattfoto, um eine Verdachtsliste zu **Krankheiten und Nährstoffmängeln** zu erstellen — in Abgrenzung zur [Schädlingserkennung](pest-detection.md). Anders als bei der Pflanzenidentifikation und der Cloud-Schädlingserkennung läuft diese Analyse **ausschließlich self-hosted** in der eigenen Kamerplanter-Infrastruktur: Es gibt keinen Cloud-Adapter, dein Foto verlässt die Instanz zu keinem Zeitpunkt. Die Einwilligung wird trotzdem eingeholt, weil ein Foto von dir verarbeitet wird. Wie bei der Schädlingserkennung wird das Foto vor der Verarbeitung von EXIF-Metadaten bereinigt und **nicht dauerhaft gespeichert** — nur ein SHA-256-Fingerabdruck bleibt zur Nachvollziehbarkeit erhalten. Jedes Ergebnis ist ausdrücklich nur eine Hypothese; eine Behandlung wird nie automatisch ausgelöst.

!!! note "Einwilligungs-Verhalten je Modus"
    **Full-Modus:** Die serverseitige Einwilligungsprüfung ist Pflicht — ohne erteilte Einwilligung lehnt das Backend eine Diagnose-Anfrage ab.

    **Light-Modus:** Das Consent-Subsystem steht im [Light-Modus](light-mode.md) nicht zur Verfügung; die serverseitige Prüfung entfällt dort (wie bei der Pflanzenidentifikation).

---

## Widerspruch einlegen (Art. 21 DSGVO)

Du kannst der Verarbeitung deiner Daten zu bestimmten Zwecken widersprechen, wenn die Verarbeitung auf berechtigtem Interesse basiert.

!!! info "Nur über API: Widerspruch einlegen"
    Für den Widerspruch gibt es aktuell keinen eigenen Bereich in der Oberfläche — er lässt sich über `POST /api/v1/privacy/object` einlegen (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)).

Das System prüft den Widerspruch. Bei Verarbeitungen auf Basis von Art. 6(1)(f) DSGVO (berechtigtes Interesse) wird die Verarbeitung eingestellt, sofern keine zwingenden legitimen Gründe vorliegen.

---

## Account löschen (Art. 17 DSGVO)

Du hast das Recht auf Löschung deiner Daten.

!!! danger "Account-Löschung ist endgültig"
    Die Löschung kann nicht rückgängig gemacht werden. Lade vorher deinen Datenexport herunter, wenn du deine Daten sichern möchtest.

### Ablauf der Löschung

1. Zu **Datenschutz** > Tab **Konto löschen** navigieren
2. Auf **Konto löschen** klicken — schon im Tab und noch einmal im Dialog siehst du, welche persönlichen Gärten mit deinem Konto gelöscht werden und wie viele weitere Mitglieder das betrifft
3. Im Bestätigungsdialog deine **eigene E-Mail-Adresse** erneut eintippen. Hat dein Konto ein **lokales Passwort**, zusätzlich dein **aktuelles Passwort** eingeben (zur Autorisierung der Löschung). Meldest du dich über Google oder einen generischen OIDC-Anbieter an, klickst du stattdessen auf **Erneut anmelden** und bestätigst dich frisch beim Anbieter; nur wenn du dich ausschließlich über GitHub oder Apple anmeldest, klickst du auf **Code per E-Mail senden** und gibst den zugeschickten Bestätigungscode ein.
4. Im Bestätigungsdialog auf **Ja, Konto löschen** klicken

!!! info "Bestätigung per E-Mail und Passwort"
    Stimmt die eingetippte E-Mail-Adresse nicht mit deiner eigenen überein, meldet der Dialog einen Fehler. Für Konten mit lokalem Passwort ist zusätzlich die Eingabe des aktuellen Passworts verpflichtend — ist es falsch, bleibt der Dialog offen und zeigt einen Fehlerhinweis. In beiden Fällen wird das Konto **nicht** gelöscht.

!!! warning "Nach zu vielen Fehlversuchen gesperrt"
    Nach mehreren falschen Passworteingaben sperrt das System die Bestätigung für 15 Minuten — bei wiederholten Fehlversuchen verdoppelt sich die Wartezeit bis zu 4 Stunden; der Dialog zeigt die verbleibende Wartezeit an. Diese Sperre gilt kontoweit für alle Bestätigungen dieser Art (Konto löschen, Mandant löschen, Passwort ändern) gemeinsam, betrifft aber **nicht** die Anmeldung: Du kannst dich weiterhin normal anmelden, im Abschnitt **Sitzungen** der Gruppe **Sicherheit & Zugang** (siehe [Konto & Anmeldung](account.md#aktive-sitzungen-einsehen-und-beenden)) einzelne Sitzungen beenden oder dein Passwort per E-Mail zurücksetzen.

Der gleiche Vorgang lässt sich auch direkt über die API auslösen: `POST /api/v1/privacy/erasure` erwartet denselben Anfragekörper wie `DELETE /api/v1/users/me` (siehe [Konto löschen](account.md#konto-loschen)) — `{"confirm_email": "...", "password": "..."}`, wobei `password` nur bei lokalem Passwort nötig ist. `GET /api/v1/privacy/erasure/{erasure_key}` liefert den Status (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)).

Was dann passiert:

```
Sofort:
- Soft-Delete des Accounts (status: deleted)
- Alle aktiven Sitzungen werden beendet
- Du kannst dich nicht mehr anmelden
- Offene Einladungen in deinen persoenlichen Garten
  (E-Mail- und Link-Einladungen) werden widerrufen, neue lassen
  sich waehrend der 90 Tage nicht mehr anlegen oder einloesen;
  niemand kann ihm waehrend der 90 Tage mehr beitreten
- Warst du in einer Organisation die letzte Person mit
  Verwaltungsrecht, uebernimmt jetzt die dienstaelteste Leitung,
  oder die Organisation verwaist (Loeschung nach der Frist);
  die Mitglieder bekommen sofort eine E-Mail

Persoenliche Daten (Art. 17 DSGVO):
- Werden sofort anonymisiert oder nach 90 Tagen geloescht

Aufbewahrte Dokumentation:
- Ernte-Dokumentation und IPM-Behandlungsnachweise:
  Werden anonymisiert (Nutzer-Referenz entfernt),
  die Daten selbst bleiben erhalten (Gruende: siehe unten)

Nach 90 Tagen:
- Hard-Delete aller verbleibenden persoenlichen Daten
```

!!! note "Warum werden Erntedaten nicht vollständig gelöscht?"
    Manche Betreiber müssen Ernte- und Behandlungsdaten für Prüfungen aufbewahren: Anbauvereinigungen nach dem Konsumcannabisgesetz (§ 26 KCanG) und berufliche Anwender von Pflanzenschutzmitteln nach dem Pflanzenschutzgesetz (§ 11 PflSchG). Für sie erlaubt Art. 17 Abs. 3 lit. b DSGVO die Aufbewahrung. **Für deinen privaten Eigenanbau gilt keine solche Pflicht.** Kamerplanter unterscheidet das bisher nicht und behandelt alle Gärten gleich: Dein Name und deine Kontaktdaten werden entfernt, die Mengen- und Behandlungsdaten bleiben als anonymisierte Einträge erhalten. Ist auch der Garten gelöscht, verschwinden sie nach Ablauf der Frist.

!!! danger "Dein persönlicher Garten geht mit"
    Dein persönlicher Garten wird mit allem, was darin ist, unwiderruflich gelöscht — auch wenn weitere Mitglieder darin sind; ihre Einträge gehen dann mit. Diese Mitglieder bekommen eine E-Mail, sobald du die Löschung beantragst, und können bis zur endgültigen Löschung ihre Daten sichern. Die E-Mail nennt weder deinen Namen noch deine Adresse. Nur wenn nach deinem Antrag noch jemand neu beitritt, bleibt der Garten für diese Person erhalten, ohne deinen Namen. Details dazu: [Datenaufbewahrung — Was mit deinem persönlichen Garten passiert](../guides/data-retention.md#was-mit-deinem-personlichen-garten-passiert).

!!! info "Organisationen, die du verwaltest"
    Bist du in einer Organisation die letzte Person mit Verwaltungsrecht, wird das schon geregelt, wenn du die Löschung beantragst — nicht erst nach 90 Tagen: Die dienstälteste verbleibende Leitung übernimmt die Verwaltung, oder die Organisation verwaist, wenn keine Leitung mehr da ist, und wird nach der Frist der Mandantenlöschung gelöscht. Die Mitglieder bekommen dazu sofort eine E-Mail; sie nennt deinen Namen nicht. Welche Organisationen das betrifft, zeigt dir der Dialog vor der Bestätigung. Ein Löschantrag lässt sich nicht zurücknehmen, deshalb wird auch diese Übergabe nicht zurückgenommen. <!-- Issue #2166 -->

---

## Fotos und Anhänge (Object Storage)

Kamerplanter speichert Fotos und Dateien über einen Storage-Adapter, der vom Plattformbetreiber konfiguriert wird. Als Nutzer ist für dich relevant:

### EXIF-Daten

Beim Upload von Fotos entfernt das Backend standardmäßig alle EXIF-Metadaten, bevor die Datei im Storage abgelegt wird. Das umfasst:

- GPS-Koordinaten (Aufnahmeort)
- Kameramodell und Seriennummer
- Aufnahmezeitpunkt (aus dem EXIF-Header)

Der Betreiber kann die EXIF-Beibehaltung pro Kategorie aktivieren — in diesem Fall wird darauf in den Datenschutzhinweisen der Instanz hingewiesen.

### Fotos und Nutzerlöschung (Account löschen)

Wenn du deinen Account löschst, unterscheidet das System zwischen zwei Foto-Typen:

| Foto-Typ | Was passiert |
|----------|-------------|
| **Persönliche Fotos** (Profilbild, private Notizen) | Hart gelöscht — die Originaldatei, ihre erzeugten Vorschaubilder (WebP, 128/512/1280 px) und der Metadateneintrag werden entfernt |
| **Dokumentierende Fotos** (Tagebucheinträge, IPM-Inspektionen, Erntefotos, Pflanzenfotos) | Bleiben erhalten, werden aber von deinem Account entkoppelt — `erstellt von` wird auf `_anonymized` gesetzt. Sind EXIF-Daten vorhanden, werden sie in diesem Schritt ebenfalls entfernt. |

Die Dateien verbleiben, weil sie zum Pflanzendatensatz gehören und bei Anbauvereinigungen oder beruflichen Anwendern von Pflanzenschutzmitteln zu aufbewahrungspflichtigen Unterlagen gehören können. Dein Name ist nach der Anonymisierung nicht mehr mit den Fotos verknüpft.

!!! note "Wenn ein anderes Mitglied dieselbe Datei hochgeladen hat"
    Lädt ein anderes Mitglied deines Gartens exakt dieselbe Datei hoch (identischer Byte-Inhalt), bekommt jede Person einen eigenen Eintrag — gespeichert wird die Datei aber nur einmal und geteilt. Löschst du deinen Account, geht nur dein eigener Eintrag: Die gespeicherte Datei samt Vorschaubildern bleibt erhalten, solange noch mindestens ein Eintrag eines anderen Mitglieds darauf zeigt, und wird erst entfernt, wenn der letzte darauf zeigende Eintrag gelöscht wird. Deine eigenen Einträge erreicht die Account-Löschung dabei immer — unabhängig davon, wer die Datei zuerst hochgeladen hat.

!!! note "Reihenfolge der Löschung"
    Die Storage-Bereinigung (Schritt 0) erfolgt vor der Datenbankbereinigung. Nur so kann das System die Metadaten noch abrufen, die für die Zuordnung Datei ↔ Nutzer nötig sind.

Hast du eigene Fotos als [Referenzbild zur Bilderkennung beigetragen](plant-identification.md#foto-der-neuen-pflanze-zuordnen), werden auch diese Beiträge bei der Account-Löschung entfernt: Das System löscht den daraus berechneten Merkmalsvektor aus der Erkennungsbasis. Kuratierte Referenzbilder anderer Nutzer bleiben davon unberührt.

Dasselbe gilt für eigene [Schädlingsfotos, die du beigetragen hast](pest-detail.md#eigene-fotos-beitragen): Wurde ein solches Foto jemals von einem Platform-Admin für die Schädlingserkennung freigegeben, entfernt die Account-Löschung den daraus berechneten Erkennungsvektor — unabhängig davon, ob die Freigabe zum Zeitpunkt der Löschung noch aktiv war oder bereits zurückgenommen wurde.

### Was mit deinen Pflanzen geschah, nach der Account-Löschung

Kamerplanter führt zu jeder Pflanze einen Index der Ereignisse: gepflanzt, gegossen, gedüngt, Phase gewechselt, geerntet und so weiter. Er entsteht aus den Einträgen, die du ohnehin anlegst, und enthält keine Texte daraus. Zu jedem Ereignis steht, wer es ausgeführt hat, soweit der Eintrag das sagt.

Löschst du deinen Account, bleiben die Ereignisse bei der Pflanze, aber der Verweis auf dich und dein Name daneben werden entfernt. Ereignisse aus deinen KI-Erkennungen (Schädling, Krankheit) werden zusammen mit der Erkennung gelöscht. In deiner Datenauskunft stehen alle Ereignisse, die du ausgeführt hast.

### Mandantenlöschung

Wenn ein Mandant gelöscht wird (durch den Platform-Admin oder durch ein Mitglied mit der Zusatzberechtigung Verwaltung), legt das System zuerst einen Löschungs-Datensatz an und deaktiviert sofort alle Mitgliedschaften — niemand hat danach noch Zugriff auf den Mandanten — und antwortet mit `202 Accepted`. Die eigentliche Löschung führt danach ein Hintergrund-Worker aus (Issue #1792), nicht mehr die Anfrage selbst. Dort werden alle von Mitgliedern dieses Mandanten beigetragenen Referenzbild- und Schädlingsbild-Vektoren aus der Erkennungsbasis entfernt, danach alle Binärdaten des Mandanten vollständig aus dem Storage — unabhängig vom verwendeten Backend (local-fs oder S3) — durch Löschen aller Objekte mit dem Präfix `t/{tenant_key}/` — sowie alle Sensor-Messwerte des Mandanten aus der Zeitreihen-Datenbank.

Danach entfernen mehrere kleine Datenbank-Transaktionen (höchstens 1000 Datensätze je Transaktion, pro Collection nacheinander) sämtliche fachlichen Daten des Mandanten: Standorte, Pflanzen, Pflanzdurchläufe, Tagebucheinträge, Aufgaben, Tanks, Sensoren, Dünge- und Gießprotokolle, Benachrichtigungen, Kalender-Feeds, eigene Stammdaten-Einträge (z. B. selbst angelegte Pflanzenarten, Dünger, Nährstoffpläne), Mitgliedschaften, Einladungen, Standort-Zuweisungen und auf den Mandanten beschränkte API-Schlüssel — zusammen mit jeder Verknüpfung zu einem gelöschten Datensatz — und zuletzt der Mandanten-Datensatz selbst.

Eine Ausnahme gilt für Ernte- und Behandlungsdokumentation (Erntechargen, Qualitätsbewertungen, Behandlungen, Inspektionen): Kamerplanter behält sie in allen Gärten einige Jahre, auch in privaten. Gesetzlich verlangt ist das nur für bestimmte Angaben von Anbauvereinigungen (§ 26 KCanG) und beruflichen Anwendern von Pflanzenschutzmitteln (§ 11 PflSchG) (siehe [Gesetzliche Mindestaufbewahrungsfristen](../guides/data-retention.md#gesetzliche-mindestaufbewahrungsfristen)). Auf diesen Datensätzen wird die Kontenreferenz jedes Mitglieds durch denselben Tombstone-Hash ersetzt, den auch die Konto-Löschung verwendet, und Namensfelder (Ernter, Anwender, Inspektor, Bewerter) werden geleert — die Datensätze selbst bleiben bestehen. Ebenfalls erhalten bleiben das KI-Aufruf-Protokoll und das MCP-Aufruf-Protokoll, bis ihre eigene Aufbewahrungsfrist abläuft.

Der Worker meldet zwischen den Stapeln ein Lebenszeichen am Löschungs-Datensatz; ein Worker, der abstürzt, wird nach sechs Stunden ohne Lebenszeichen vom täglichen Lauf abgelöst, ein langsamer, aber lebender nicht. Nach dem letzten Stapel prüft das System, ob wirklich nichts mehr auf den Mandanten verweist. Konnte nicht alles entfernt werden oder ist ein Schritt fehlgeschlagen (z. B. weil ein externer Dienst nicht erreichbar war), bleibt die Löschung vorgemerkt und wird automatisch täglich mit wachsendem Abstand erneut versucht, bis sie vollständig abgeschlossen ist; schon der dritte erfolglose Versuch löst einen Betreiber-Alarm aus (Log-Ereignis `tenant_erasure.escalated`, Zeitstempel `escalated_at` am Datensatz). Das Ergebnis wird im Löschungs-Datensatz dokumentiert.

Nicht betroffen sind die Konten der Mitglieder selbst — sie behalten ihr Konto und ihre Mitgliedschaften in anderen Mandanten. Der persönliche Mandant eines Mitglieds wird durch eine Mandantenlöschung nicht entfernt.

### Datenportabilität (Art. 20 DSGVO)

Dein Datenexport enthält alle gespeicherten Anhänge als ZIP-Archiv. Das Archiv enthält:

- Alle Dateien in der relativen Ordnerstruktur des Storage-Schemas
- Ein `manifest.json` mit Zuordnung `attachment_id → Dateipfad → Metadaten`

---

## Daten auf deinem Gerät {#daten-auf-deinem-geraet}

Damit du im Garten auch ohne Netz arbeiten kannst (siehe [Was geht ohne Netz](garden-plan.md#was-geht-ohne-netz)), legt Kamerplanter einige Daten in deinem Browser ab, in dessen eigener Datenbank (IndexedDB) und im Zwischenspeicher der App. Nichts davon geht an Dritte, und es gibt keine Funktion, die diese Daten aus dem Browser exportiert.

**Was auf deinem Gerät liegt:**

| Was | Inhalt | Wie lange |
|-----|--------|-----------|
| Gemerkter Stand | Gartenplan, Standortliste, Beetliste, Beetkopf und Beet-Blatt, so wie du sie zuletzt geladen hast. Ohne die Namen von Mitgliedern, ohne Zuweisungen und ohne Notizen und Beschreibungen von Beeten und Gartenobjekten. | Höchstens 15 Minuten nutzbar; ältere Stände löscht die App beim nächsten Start oder Lesen. |
| Offline-Einträge | Was du im Feldmodus ohne Verbindung erfasst: Erledigt, Notizen, Fotos, jeweils mit Zeitpunkt, deinem Konto und dem Garten. Fotos sind auf höchstens 1 920 Pixel verkleinert und ohne Standort- und Kameradaten (EXIF/GPS). | Bis sie übertragen sind. Wartende Einträge, die älter als ein Jahr sind, und nicht übertragene oder behaltene Einträge 90 Tage nach dem Erfassen löscht die App beim nächsten Start und sagt dir, wie viele es waren. |
| App-Dateien | Die Programmdateien der App, Sprachdateien und Symbole, damit sie ohne Netz startet. | Bis eine neue Version sie ersetzt. Enthält keine persönlichen Daten. |

**Wann Kamerplanter diese Daten löscht:**

- **Abmelden:** Der gemerkte Stand wird gelöscht. Offline-Einträge, die noch nicht übertragen sind, löscht die App nach deiner Bestätigung („Verwerfen und abmelden"); vorher kannst du sie übertragen.
- **Anderen Garten wählen:** Der gemerkte Stand wird gelöscht. Deine Offline-Einträge des bisherigen Gartens bleiben auf dem Gerät und werden gesendet, wenn du dorthin zurückkehrst.
- **Sitzung abgelaufen:** Lehnt der Server deine Anmeldung ab, löscht die App den gemerkten Stand. Deine Offline-Einträge bleiben erhalten und werden nur gesendet, wenn du dich wieder mit demselben Konto im selben Garten anmeldest.
- **Konto auf diesem Gerät löschen:** Gemerkter Stand und deine Offline-Einträge werden gelöscht.
- **Websitedaten im Browser löschen:** Alles ist weg, auch Einträge, die noch nicht übertragen sind.

!!! warning "Geteiltes Gerät: immer abmelden"
    Die Offline-Einträge liegen unverschlüsselt in deinem Browserprofil. Andere Personen sehen sie in Kamerplanter nicht und können sie nicht senden; wer aber dein Browserprofil benutzt, kann sie mit den Entwicklerwerkzeugen des Browsers lesen. Melde dich auf einem Gerät, das andere mitbenutzen, deshalb immer ausdrücklich ab.

!!! note "Konto auf einem anderen Gerät gelöscht"
    Löschst du dein Konto auf einem anderen Gerät, erfährt dieses Gerät davon nur, dass deine Anmeldung nicht mehr gilt. Offline-Einträge, die hier noch liegen, bleiben dann bis zum Ende ihrer Frist (90 Tage bzw. ein Jahr) oder bis du die Websitedaten löschst. Dasselbe gilt für Einträge eines Gartens, aus dem du entfernt wurdest. <!-- REQ-025 §10, NFR-011 §2.1, UI-NFR-012 R-060 -->

---

## Datenspeicherung und Aufbewahrungsfristen

Kamerplanter speichert verschiedene Datenkategorien mit unterschiedlichen Aufbewahrungsfristen:

| Datenkategorie | Aufbewahrungsfrist | Begründung |
|----------------|-------------------|-------------|
| Persönliche Profildaten | Bis zur Löschung + 90 Tage | DSGVO |
| Sensordaten (roh) | 90 Tage | Speicherbegrenzung |
| Sensordaten (stündlich aggregiert) | 2 Jahre | Speicherbegrenzung |
| Sensordaten (täglich aggregiert) | 5 Jahre | Speicherbegrenzung |
| IP-Adressen | 7 Tage, dann anonymisiert | Datensparsamkeit |
| Ernte-/Behandlungsdaten | Ernte 5 Jahre, Behandlung 3 Jahre; danach gelöscht, wenn der Garten nicht mehr besteht | Pflicht nur für Anbauvereinigungen (KCanG) und berufliche Anwender (PflSchG), angewendet auf alle Gärten |
| Einwilligungs-Log | 3 Jahre nach Widerruf | Nachweispflicht |
| Löschungs-Audit-Log | 3 Jahre nach Abschluss | Nachweispflicht |
| Benachrichtigungen | Gelesen: 90 Tage nach dem Lesen; ungelesen: 180 Tage. [Laufende Erinnerungen bleiben](notifications.md#wie-lange-benachrichtigungen-bleiben), auch wenn du den Garten verlässt | Speicherbegrenzung — täglicher Cleanup |
| KI-Chatverläufe | 90 Tage | Speicherbegrenzung — täglicher Cleanup |
| KI-Tipp-Karten (Cache) | 7 Tage | Speicherbegrenzung |
| KI-Aufruf-Protokoll (gehasht, kein Klartext) | 30 Tage | Speicherbegrenzung — täglicher Cleanup |

<!-- NFR-011 -->

### Sensor-Daten-Downsampling

Sensordaten werden automatisch in Stufen verdichtet:

```
0–90 Tage:     Rohdaten (jeder Messwert)
90 Tage–2 Jahre: Stündliche Aggregate (Min/Max/Avg)
2–5 Jahre:     Täglich Aggregate (Min/Max/Avg)
Nach 5 Jahren: Automatische Löschung
```

!!! info "Warum Downsampling?"
    Rohe Sensordaten können sehr viel Speicherplatz beanspruchen. Nach 90 Tagen sind Minutenwerte für die meisten Auswertungen nicht mehr relevant. Das Downsampling reduziert den Speicherverbrauch erheblich, ohne wichtige Langzeittrends zu verlieren.

---

## IP-Anonymisierung

IP-Adressen werden grundsätzlich nur für 7 Tage im Klartext gespeichert. Danach werden sie auf das /24-Subnetz anonymisiert (die letzten 8 Bits auf 0 gesetzt), sodass keine individuelle Zuordnung mehr möglich ist.

---

## Sensor-Daten und Privatsphäre (DSFA)

Bestimmte Sensor-Daten können Rückschlüsse auf Anwesenheitsmuster erlauben (CO₂-Konzentration, Bewegungsmelder, manuelle Übersteuerungen). Für solche Daten wurde eine **Datenschutz-Folgenabschätzung (DSFA)** durchgeführt. Die wesentlichen Maßnahmen:

- Sensordaten sind grundsätzlich **nicht** mit anderen Tenants oder Dritten geteilt
- Der Plattformbetreiber kann Sensordaten nur nach expliziter Support-Anfrage und mit deiner Zustimmung einsehen
- Aggregierte Statistiken (ohne Personenbezug) können zur Systemverbesserung genutzt werden — dies kannst du in den Einwilligungen deaktivieren

---

## Häufige Fragen

??? question "Werden meine Pflanzendaten für kommerzielle Zwecke genutzt?"
    Nein. Deine Pflanzendaten werden nicht an Dritte weitergegeben oder für kommerzielle Zwecke genutzt. Die Datenschutzerklärung regelt dies verbindlich.

??? question "Wie lange dauert ein Datenexport?"
    Je nach Datenmenge dauert der Export 1–5 Minuten. Den Status prüfst und die fertige Datei lädst du aktuell über die API ab (siehe [Für technische Nutzer / Self-Hoster](#fuer-technische-nutzer-self-hoster)). Der Download-Link ist 72 Stunden gültig.

??? question "Kann ich einzelne Pflanzendaten löschen, ohne den Account zu löschen?"
    Ja. Du kannst einzelne Pflanzen, Standorte und Aufgaben jederzeit löschen. Beim Löschen eines Standorts verschwinden auch seine Beete, Plätze und Gartenobjekte; Pflege- und Änderungsprotokoll bleiben bis zum Ablauf der Aufbewahrungsfrist oder bis zur Löschung des Mandanten erhalten. Ein Standort, auf dem noch Pflanzen wachsen, lässt sich nicht löschen. Die Account-Löschung ist nur nötig, wenn du alle deine Daten auf einmal entfernen möchtest.

??? question "Was passiert mit meinen Daten, wenn der Dienst eingestellt wird?"
    Du wirst mindestens 30 Tage vorher informiert und hast die Möglichkeit, alle deine Daten zu exportieren. Nach Abschaltung werden alle personenbezogenen Daten innerhalb von 90 Tagen gelöscht.

---

## Siehe auch

- [Konto & Anmeldung](account.md)
- [Mandanten & Gärten](tenants.md)
- [KI-Assistent](ai-assistant.md)
