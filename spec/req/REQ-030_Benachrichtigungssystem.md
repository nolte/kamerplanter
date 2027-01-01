# Spezifikation: REQ-030 - Benachrichtigungssystem mit Home Assistant Integration

```yaml
ID: REQ-030
Titel: Multi-Kanal-Benachrichtigungssystem mit Home Assistant als primaerem Zustellkanal
Kategorie: Pflege & Kommunikation
Fokus: Beides
Technologie: Python, FastAPI, Celery, Redis, ArangoDB, React, TypeScript, MUI, Home Assistant
Status: Entwurf
Version: 1.22 (#3503: der mobile Push nennt beim Antippen eines Knopfs seine Benachrichtigung und Aufgabe, §3.2); 1.21 (F-9: „Erledigt“ steht in der Transaktion der Bestätigung, begrenzte Wartezeit, §3.8a); 1.20 (F-9: im Abschluss-Übergang steht der Nachzug in der Transaktion, §3.8a); 1.19 (ADR-008 Phase 2 abgeschlossen: Schreibgrenze als Pflicht-Prüfung, §3.8a); 1.18 (#3473: `task.due` erscheint am Fälligkeitstag, für jeden Weg, auf dem eine Aufgabe entsteht, §3.8b); 1.17 (#3466: Pflege-Zusammenfassung in Home Assistant ab zwei Pflanzen, §3.2); 1.16 (#3426: Aufbewahrung der Benachrichtigungen, §7); 1.15 (#3397: bestätigte Pflege-Benachrichtigung bleibt gelesen, bis die nächste Fälligkeit eintritt, §7); 1.14 (#3397: Aktion eines Rückrufs wird geprüft und gespeichert, §7); 1.13 (ADR-008 Accepted: §3.8a Zuständigkeitsgrenzen — ein Propagationspfad über `NotificationPropagationService`, kein direkter Notification-Write aus Task-/Care-Services; Task-Abschluss als ein Übergang mit `care_event`, REQ-053 §12/§13); 1.12 (#2249: Web-Push folgt keiner Weiterleitung, 10-s-Zeitlimit, Rebinding bleibt Restrisiko); 1.11 (#2117: ein Push-Endpunkt je Konto, Abmelden entfernt die Registrierung); 1.10 (#2112 / MT-015: HA-Benachrichtigungsziele nur mit Freigabe des Mandanten); 1.9 (#2113 umgesetzt: Apprise-URLs Fernet-verschlüsselt gespeichert, API maskiert); 1.8 (REQ-055: Typen `social.*`); 1.7 (#1948 umgesetzt: E-Mail-Kanal liest den Bestätigungsnachweis `email_confirmed_at`); 1.6 (#1996 umgesetzt: private Apprise-Ziele nur mit Betreiber-Schalter)
Abhaengigkeit: REQ-022 v2.4 (Pflegeerinnerungen), REQ-006 v2.7 (Aufgabenplanung), REQ-018 v1.0 (Umgebungssteuerung), REQ-024 v1.3 (Mandantenverwaltung), REQ-023 v1.7 (Service Accounts)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.22 | 2027-01-01 | **#3503.** §3.2: Ein mobiler Push mit Knöpfen trägt zusätzlich `notification_key`, `tag` und `action_data`, damit ein Tipp genau diese Benachrichtigung und ihre Aufgabe bestätigen kann. Zwei Wege, weil die Companion App auf iOS und Android verschiedene Felder zurückgibt. Aktionsname und Zusammenfassung bleiben unverändert. |
| 1.21 | 2026-12-31 | **Nachschärfung zu F-9 (#1061).** §3.8a: „Erledigt“ an der Benachrichtigung und die Bestätigung stehen in einer Transaktion. Lesen, Schließen und Bestätigen warten höchstens rund zwei Sekunden auf eine gleichzeitige Änderung und antworten dann 409. Eine nicht lesbare Benachrichtigung ist für ihren Empfänger ein 409, für alle anderen „nicht gefunden“. |
| 1.20 | 2026-12-31 | **ADR-008 Grenze 4 (F-9, #1061).** §3.8a: Wird etwas erledigt, übersprungen oder bestätigt, steht der Nachzug der Benachrichtigung in der Transaktion des Übergangs und nimmt ihn bei einem Fehler zurück. Überall sonst bleibt er best-effort. |
| 1.19 | 2026-12-31 | **ADR-008 Phase 2/4 (F-8, F-10, F-37, #1061).** §3.8a: Kein Schreibzugriff auf Benachrichtigungen geht mehr am Propagationsdienst vorbei; ein Prüfer im Pflicht-Job hält das. Verschieben, Phasenwechsel und gelerntes Intervall ziehen die Pflege-Benachrichtigung nach (REQ-022 v3.6). Fehlerpolitik der Propagation beschrieben. |
| 1.18 | 2026-12-31 | **#3473, Betreiberentscheidungen 2026-12-30/31.** §3.8b neu: `task.due` erscheint am Fälligkeitstag statt beim Anlegen, für jede Aufgabe gleich, auf welchem Weg sie entsteht. Empfänger ist die handelnde Person, sonst die zugewiesene, sonst jedes Mitglied, das Aufgaben bearbeiten darf. §3.9: `notifications.dispatch_due_care` kündigt sie an. Clients, die den Posteingang lesen, sehen eine künftige Aufgabe erst an ihrem Fälligkeitstag. |
| 1.17 | 2026-12-30 | **#3466, Betreiberentscheidung 2026-12-30.** §3.2: Ab zwei faelligen Pflanzen eine Zusammenfassung (`kamerplanter_care_summary`) ohne Bestaetigungs-Aktion; eine einzelne Pflanze behaelt ihre. Der Schalter "Zusammenfassung" schaltet sie ab. Inhalt des Events, Kennung der persistenten Benachrichtigung und Zustellergebnis je Benachrichtigung festgelegt; Szenario 9 angepasst. |
| 1.16 | 2026-12-30 | **#3426, Betreiberentscheidung 2026-12-30.** §7: Gelesene Benachrichtigungen werden 90 Tage nach dem Lesen, ungelesene 180 Tage nach dem Anlegen endgültig gelöscht (NFR-011 R-48); Zeilen, die eine laufende Erinnerung tragen, bleiben. |
| 1.15 | 2026-12-29 | **#3397, Betreiberentscheidung 2026-12-29 „Gelesen bis fällig“.** §7: Nach dem Bestätigen bleibt die Pflege-Benachrichtigung gelesen und bearbeitet; die nächste Fälligkeit übernimmt die Zeile erst, wenn sie eintritt, und macht sie dann ungelesen und bestätigbar. §3.9: der Tagesversand kündigt jede fällige offene Pflegeaufgabe auf der Zeile ihrer Pflanze an, nur für aktive Mitglieder. Über eine Benachrichtigung ist nur eine fällige Aufgabe bestätigbar (sonst 422 `reminder_not_due`). Eine bei der ersten Ankündigung schon überfällige Aufgabe löst keine rückwirkenden Eskalationen aus (Betreiberentscheidung 2026-12-29). Ersetzt die Regel aus 1.14, nach der die Zeile sofort die nächste Fälligkeit trug und ungelesen blieb. |
| 1.14 | 2026-12-29 | **#3397.** §7: Der Rückruf `POST /{key}/act` prüft die Aktion gegen die Benachrichtigung (unbekannt → 422) und speichert sie als `acted_action_id`; optionaler `task_key` bindet den Aufruf an die gezeigte Aufgabe, höchstens eine Bestätigung je Aufgabe; Tagesversand und Propagationspfad teilen `data` und `actions`. |
| 1.13 | 2026-10-15 | **ADR-008 Accepted (REQ-053 E-02):** neuer §3.8a „Zuständigkeitsgrenzen (ADR-008)". Grenze 3: jede Quelländerung (Aufgabe verschoben, zugewiesen, erledigt, gelöscht; Erinnerung bestätigt, übersprungen, umgeplant) erreicht die In-App-Benachrichtigung ausschließlich über den `NotificationPropagationService` (`notification_propagation_service.py`, #742) — idempotent über `group_key` je Quelle, Fail-Closed-Mandantenregel; kein Aufrufer schreibt Notification-Repositories direkt. Grenze 1: Terminmechanik für Erinnerungs-Fälligkeiten liegt in der `RecurrenceEngine` (RRULE), nicht in der `NotificationEngine`. Grenze 4: der Task-Abschluss ist ein Übergang (REQ-006 v3.5) und schreibt atomar einen `care_event` (REQ-053 §12.3 GP-FR-083, §13); die Notification-Seite dieses Übergangs wird über Grenze 3 nachgezogen. REQ-053 Welle 4 setzt nur die Task-Seite um; der eine offene Notification-Write außerhalb des Propagationspfads (Phase-0-Inventar 2026-09-01) bleibt ein eigener ADR-008-Strang. Kanalzustellung (HA, E-Mail, Web Push, Apprise) bleibt asynchron und unverändert. |
| 1.12 | 2026-10-11 | **#2249 §3.5 Web-Push:** Die Zustellung folgt **keiner** Weiterleitung mehr (`requests` folgte 3xx zu jedem ungeprüften Ziel); ein 3xx gilt als fehlgeschlagene Zustellung. Jeder Push-Aufruf hat ein Zeitlimit von 10 s (vorher keins). Der Fehlertext einer unerwarteten Ausnahme nennt nur noch Host und `delivery failed`, nicht den Ausnahmetyp (der Typ verriet, ob eine interne Adresse:Port offen ist); der Typ steht nur im Betreiber-Log. **Verbleibendes Risiko, nicht behoben:** Der Endpunkt wird beim Speichern und vor jedem Senden aufgelöst und geprüft, `requests` löst beim Verbinden aber erneut auf (DNS-Rebinding). Weil nur `https` mit gültigem Zertifikat für den Namen angenommen wird, endet ein umgebogener Name im TLS-Handshake: Kamerplanter öffnet eine TCP-Verbindung und sendet ein ClientHello an die interne Adresse, aber keinen HTTP-Request. Das Anheften der Verbindung an die geprüfte Adresse (wie bei Home Assistant und InvenTree) ist für Web-Push außerhalb des Umfangs von #2249. |
| 1.11 | 2026-10-05 | **#2117 (MT-020) §3.5:** Ein Web-Push-Endpunkt gehört genau einem Konto. `subscribe_pwa` entfernt ihn aus den Einstellungen jedes anderen Kontos (eine AQL-Aktualisierung je betroffenem Dokument, nur `channels.pwa.config.subscriptions`); gemessen vorher: auf einem gemeinsam genutzten Gerät behielt Konto A den Endpunkt, nachdem B ihn abonniert hatte, und das Gerät erhielt die Pushes beider Konten. Das Frontend entfernt beim Abmelden die Registrierung des Geräts — zuerst serverseitig (`POST …/pwa/unsubscribe`, solange das Access Token gilt), dann im Browser; bei einem erzwungenen Abmelden (Sitzung anderswo beendet) nur im Browser, der Server-Eintrag fällt beim nächsten Versand mit „gone" weg. |
| 1.10 | 2026-10-05 | **#2112 / MT-015 umgesetzt — die offene Frage aus v1.4 entschieden.** §3.2 *Welchen* `notify.*`-Dienst und welche `tts`/`media_player`-Entität der einen Betreiber-Instanz eine Benachrichtigung ansprechen darf, entscheidet die Freigabeliste des Plattform-Admins je Mandant (`tenant_ha_entity_grants`, REQ-005 §4c; ein Dienst als `notify.<dienst>`). **Speichern:** ein *geänderter* `notify_service` oder `tts_entity_id` muss im Mandanten freigegeben sein, unter dessen Pfad die Präferenzen gespeichert werden → sonst `422 HA_ENTITY_NOT_GRANTED`; ein unveränderter Bestandswert blockiert das Speichern anderer Felder nicht. **Senden:** geprüft gegen den **Mandanten der Benachrichtigung** (Präferenzen sind nutzerweit, MT-055) — auch der Standarddienst `notify.notify` (Push an alle Geräte) braucht eine Freigabe; ohne Freigabe kein Aufruf, der Versand meldet einen Fehler, das Log zählt nur. Eine Benachrichtigung ohne Mandant erreicht kein HA-Ziel. HA-Events und persistente Benachrichtigungen sind nicht betroffen. Bestandsziele aktivierter Kanäle gibt Migration v0084 allen Mandanten frei, in denen der Nutzer aktives Mitglied ist. |
| 1.9 | 2026-10-05 | **#2113 umgesetzt.** §3.6 Eine Apprise-URL trägt das Geheimnis des Diensts in sich (Bot-Token, Webhook-Pfad). Sie wird **Fernet-verschlüsselt** gespeichert (`channels.apprise.config.urls_encrypted`, ein Token je URL, `FERNET_KEY` wie die übrigen Integrations-Geheimnisse); `urls` existiert nur im Speicher, entschlüsselt für den sendenden Kanal. Bestandswerte verschlüsselt Migration v0083 einmal beim Start (idempotent); ein Lesezugriff schreibt nie (GET-Routen persistieren nicht), ein danach noch klarer Wert wird beim nächsten Speichern versiegelt. Ohne `FERNET_KEY` (nur `DEBUG=true`) bleiben sie Klartext mit Log-Warnung. **API:** `GET`/`PUT …/notifications/preferences` antworten je URL mit einem Platzhalter `<schema>://****#<position>`; ein unverändert zurückgeschickter Platzhalter behält die gespeicherte URL, ein Platzhalter ohne passende URL → `422 APPRISE_URL_MASK_UNKNOWN`; ein vom Client gesendetes `urls_encrypted` wird verworfen. **Export (REQ-025 Art. 15):** nur die Anzahl (`urls_configured`), nie Klar- oder Chiffretext. |
| 1.8 | 2026-10-04 | **REQ-055 Plant Identity / Plant Social:** Neue Benachrichtigungstypen `social.review_pending` (gebündelt, höchstens eine je Tag, nennt Entwürfe, die in ≤ 2 Tagen ablaufen — REQ-055 PS-UX-032), `social.post_published` (optional, Default aus), `social.post_failed` (nach Erschöpfung der Wiederholungen, mit handlungsleitendem Text PS-UX-007), `social.identity_paused` (Burst-Pause, an die Leitung), `social.connection_created` (an Leitung und verknüpfende Person, mit Mastodon-Name und Server — PS-SOC-081), `social.connection_owner_left` (Mitglied ausgetreten, Verknüpfung pausiert — PS-SEC-036), `social.connection_revoked` (Token von Mastodon widerrufen oder Konto gesperrt). HA-Event-Typ `kamerplanter_social`. Keine Änderung an Kanälen, Registry oder Präferenzmodell. |
| 1.7 | 2026-10-04 | **#1948 umgesetzt.** §3.4 `resolve_email_recipient` verlangt zusätzlich `email_confirmed_at` (REQ-023 v1.38): die Adresse gilt erst als bestätigt, wenn ihr Inhaber einen Link bestätigt hat (oder ein OIDC-Provider sie behauptet). `email_verified` allein genügt nicht mehr, weil die Registrierung mit `REQUIRE_EMAIL_VERIFICATION=false` es ohne Bestätigung setzt. Test über den Dispatch-Pfad: ein ohne Bestätigung registriertes Konto bekommt keine Mail, bis es den Link bestätigt hat. Bestehende verifizierte Konten behalten ihre Mail (Migration v0080). |
| 1.6 | 2026-10-03 | **#1996 umgesetzt (Betreiberentscheidung, Variante A).** §3.6 Apprise-Hostziele (`gotify(s)`, `matrix(s)`, `ntfy(s)` mit Topic-Pfad oder `?to=`/`?mode=`) in **privaten Netzen** — `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10`, `fc00::/7`, auch eingebettet in IPv6 (IPv4-mapped, NAT64, 6to4) — sind nur erlaubt, wenn der eine Schalter `APPRISE_ALLOW_PRIVATE_TARGETS` es zulässt. **Standard:** ungesetzt entscheidet der Betriebsmodus — **aus im `full`-Modus, an im `light`-Modus**; `true`/`false` überschreibt den Modus in beide Richtungen. Keine CIDR- und keine Port-Positivliste. **Begründung:** im `full`-Modus läuft Kamerplanter mehrbenutzerfähig im Cluster; eine private Adresse ist dort nicht das Heimnetz eines Nutzers, sondern der API-Server (`10.96.0.1:443`), ArangoDB (`:8529`) und Valkey (`:6379`) auf Pod-IPs — ein blinder POST mit festem Pfad-Suffix und JSON-Körper aus Backend- und Worker-Pods. Die Egress-NetworkPolicy des Charts verhindert das nur, wo sie durchgesetzt wird; Docker Compose hat keine. Im `light`-Modus (ein Nutzer, kein Login) bleibt der dokumentierte LAN-Gotify/-ntfy ohne Einstellung nutzbar. **`100.64.0.0/10`** (Shared Address Space, RFC 6598) gehört dazu: Die Python-Stdlib zählt es weder zu `is_private` noch zu `is_global`; manche Cluster legen Pod-Adressen dorthin (z. B. EKS Custom Networking, CGNAT-Overlays); die Egress-Ausnahmeliste des Charts enthält es nicht, also ist die Prüfung im Backend dort die einzige Schranke; und die OIDC-Prüfung im selben Modul behandelt es schon als intern. Die Regel gilt beim Speichern (422, wertfreie Meldung „private network address“) und beim Senden (die URL wird verworfen). Literale nur bei hostadressierten URLs: `tgram://167772161:TOKEN/…` (die Zahl ergibt `10.0.0.1`) ist kein Host. IPv6-Literale scheitern schon an der Klammer-Regel; private IPv6-Ziele kommen nur über AAAA-Antworten an und werden dort geprüft. Loopback, Link-Local, reservierter Raum und Metadaten-Adressen bleiben in jedem Modus gesperrt; `DEBUG` lockert nichts. Der Zwischenspeicher hält rohe Adresslisten und urteilt beim Lesen, eine geänderte Einstellung wirkt daher sofort. **Mitbehoben:** `ntfy://name?to=…` und `?mode=…` gelten nun als Server-Adresse (`name` wird angewählt), nicht mehr als ntfy.sh-Topic: ein nicht auflösbarer Name wird dort abgelehnt, ein Literal wie bei `ntfy://host/topic` beurteilt. |
| 1.5 | 2026-10-03 | **#1995 umgesetzt.** §3.6 Die Auflösung der Apprise-Hostnamen ist **je Nutzer begrenzt**, damit ein Nutzer mit nie antwortenden Namen Speichern und Senden anderer nicht mehr blockiert. Speichern und Senden lösen in **getrennten Pools** zu je 8 Threads auf. Je Pool hat ein Nutzer (beim Speichern der speichernde Nutzer, beim Senden der Empfänger, ersatzweise der Mandant) höchstens **3 laufende Auflösungen**; eine Auflösung belegt ihren Platz, bis ihr Thread zurückkehrt, also auch über die Frist von 3 s hinaus. Ist der Anteil eines Nutzers belegt, wird jeder weitere Host **sofort** abgelehnt, nicht eingereiht; die Ablehnung lautet wie eine Zeitüberschreitung (fail closed, keine neue Unterscheidung nach außen). Mehr verschiedene Hostnamen als 3 in einer Liste werden nacheinander auf den frei werdenden Plätzen desselben Aufrufs aufgelöst, innerhalb derselben Frist. Ein Pool reiht nie ein: sind alle 8 Threads belegt, wird ebenfalls sofort abgelehnt. Antworten des Auflösers **beim Speichern** werden je Hostname zwischengespeichert und vom nächsten Speichern wiederverwendet: eine Adressliste 60 s, ein Fehlschlag (NXDOMAIN, Auflöserfehler) 10 s, höchstens 1024 Namen. Eine **Zeitüberschreitung wird nie zwischengespeichert**, sie sagt nichts über den Namen; was eine hängende Auflösung nach der Frist doch noch liefert, wird mit diesen Fristen gespeichert. **Beim Senden** übernimmt die Prüfung aus dem Zwischenspeicher nur ein Ergebnis „gesperrt“ (das kann nur ablehnen); eine erlaubte Adresse und jeden Fehlschlag löst sie **frisch** auf und schreibt nichts zurück. Sonst läge zwischen Prüfung und Verbindungsaufbau bis zu 60 s: ein nach dem Speichern auf `127.0.0.1` umgebogener Name käme durch, und eine abgelaufene Auflösung, die später mit einem Fehler endet, gälte bei `ntfy://topic` als tolerierter Fehlschlag. Der Nutzerschlüssel erscheint in keiner Logzeile. **Verbleibende Grenze:** die Obergrenze gilt je Nutzer; mehrere Konten zusammen können einen Pool weiterhin füllen, dann wird fail closed abgelehnt. Die Grenzen sind feste Werte, keine Einstellung. |
| 1.4 | 2026-10-02 | **#1985 und #1986 umgesetzt.** §3.2 Die Home-Assistant-Verbindung ist plattformweit (`HA_URL`/`HA_TOKEN` des Betreibers, ein Client für alle Mandanten); die einzigen nutzergesteuerten Ziele sind `notify_service`, `tts_entity_id` und `tts_service` aus den Präferenzen. Entscheidung: `notify_service` muss `notify.<slug>` (oder nur `<slug>`) sein, `tts_entity_id` eine `tts.*`- oder `media_player.*`-Entität, `tts_service` ein Slug der Domäne `tts`; Slug = `[a-z0-9_]{1,64}`, nur ASCII. Geprüft **beim Speichern** (422, wertfreie Meldung, nichts gespeichert; leerer String = nicht gesetzt) und **erneut beim Senden** (ein abgelehntes Ziel wird nicht aufgerufen, der Versand meldet einen Fehler, das Log zählt nur). Das schließt Pfad-Injektion in `/api/services/{domain}/{service}` und Aufrufe anderer Domänen. **Nicht entschieden und offen:** *welchen* `notify.*`-Dienst der Betreiber-Instanz ein Nutzer ansprechen darf (etwa nur `mobile_app_*` des eigenen Geräts oder eine Betreiber-Positivliste); die Prüfung ist reine Formprüfung. Gespeicherte Werte außerhalb der Form werden nicht gesendet und nicht stillschweigend behalten: sie blockieren das nächste Speichern mit 422, bis der Nutzer sie korrigiert. §3.6 Bei den hostadressierten Apprise-Schemata (`gotify(s)`, `matrix(s)`, `ntfy(s)` mit Topic-Pfad) wird der **Hostname aufgelöst**; löst **irgendeine** Adresse in Loopback, Link-Local, reservierten, nicht spezifizierten oder Multicast-Raum auf (auch als IPv4-mapped IPv6, NAT64 und 6to4, dazu die Metadaten-Adressen `100.100.100.200` und `fd00:ec2::/32`), wird die URL abgelehnt; RFC1918 bleibt erlaubt. Ein nicht auflösbarer Host oder eine Antwort nach 3 s gilt als Ablehnung (fail closed). Geprüft beim Speichern und erneut beim Senden. **Verbleibende Lücke:** zwischen dieser Prüfung und dem Verbindungsaufbau, den Apprise selbst ausführt, kann sich die DNS-Antwort ändern (TOCTOU / DNS-Rebinding). **Im Prozess nicht erreichbar:** das Folgen von HTTP-Redirects und die Matrix-`.well-known`-Erkennung geschehen innerhalb von Apprise; das Paket ist keine Abhängigkeit und wird hier nicht gewrappt. Das ist Sache einer Egress-Policy des Betreibers (siehe Deployment-Dokumentation: das Helm-Chart beschränkt den Egress von Backend und Worker bereits auf Ports 80/443/465/587 und schließt `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` und `169.254.0.0/16` aus; ein LAN-Gotify braucht daher eine eigene Egress-Regel). Abgelehnt werden außerdem Schreibweisen, die `urlsplit` und Apprises eigener Parser unterschiedlich lesen (mehr als ein `@` in der Userinfo, Backslash, `#` bei `gotify`/`ntfy`, `?` hinter `#`), sowie `gotify`/`matrix` ohne Host; `ntfy://name` ohne Pfad gilt als ntfy.sh-Topic, dort ist ein nicht auflösbarer Name erlaubt, ein in gesperrten Raum auflösender nicht. Die Query-Parameter von Apprise werden weiterhin nur teilweise eingeschränkt (`cto`, `rto`, `verify`). Der Auflöser läuft in einem gemeinsamen Pool mit 8 Threads; ein Nutzer, der dort viele nie antwortende Namen speichert, kann Speichern und Senden anderer verzögern (fail closed) — Folge-Issue. |
| 1.3 | 2026-10-02 | **#1947 umgesetzt.** §3.6 Der Apprise-Kanal liefert nur an **Chat-/Push-Dienste auf einer Positivliste**: `tgram`/`telegram`, `slack`, `discord`, `ntfy`/`ntfys`, `gotify`/`gotifys`, `pover`/`pushover`, `matrix`/`matrixs`. Alles andere (`mailto://`, `json://`, `xml://`, `form://`, `http(s)://` und jedes weitere Apprise-Schema) wird abgelehnt, ebenso Einträge mit Nicht-ASCII-Zeichen, Whitespace jeder Art, Komma oder Klammern (Apprise teilt einen String unicode-bewusst in mehrere URLs), die Query-Parameter `cto`, `rto` und `verify`, mehr als 10 URLs sowie Loopback-, Link-Local- und reservierte Literal-Hosts. Private LAN-Adressen (RFC1918) bleiben erlaubt, weil ein selbst gehostetes Gotify/ntfy der dokumentierte Anwendungsfall ist; ein Hostname, der intern auflöst, wird nicht geprüft (offen, siehe Folge-Issue). Geprüft **beim Speichern** (`PUT /preferences` → 422, wertfreie Meldung, nichts gespeichert) und **erneut beim Senden** (abgelehnte URLs werden verworfen und gezählt, nie geloggt; bleibt keine übrig, schlägt der Versand fehl). Bereits gespeicherte URLs außerhalb der Liste werden nicht gesendet und nicht stillschweigend behalten: sie bleiben bis zum nächsten Speichern liegen, das mit 422 abgelehnt wird, bis der Nutzer sie entfernt. Web-Push-An-/Abmeldung schreibt die Präferenzen ohne diese Prüfung, damit ein Altbestand sie nicht blockiert. |
| 1.2 | 2026-10-02 | **#1885 umgesetzt (enge Lesart von Q-O4).** §3.4 Der E-Mail-Kanal sendet ausschließlich an die **verifizierte Konto-Adresse** (`users.email` mit `email_verified`, aktives Konto, `account_type = human`); der Empfänger wird von der `NotificationEngine` aus dem Konto aufgelöst (`resolve_email_recipient`), nie aus den Präferenzen. `channels.email.config.email` / `.address` werden nicht mehr akzeptiert: das Modell `NotificationPreferences` verwirft sie bei jedem Schreiben und Lesen, Migration v0065 löscht gespeicherte Werte. Ohne bestätigte Adresse wird nichts gesendet (kein Rückfall; Einzel-Mail, Test-Mail und Digest, Digest-Status `no_confirmed_address`). Die in 1.1 ebenfalls erlaubte **abweichende, per Mail-Link bestätigte Benachrichtigungs-Adresse** ist **nicht** umgesetzt (Folgeentscheidung, falls gewünscht). Frontend: Der Kanal zeigt die Konto-Adresse schreibgeschützt; `CHANNEL_CONFIG_KEYS.email` ist nur noch `digest`. |
| 1.1 | 2026-09-26 | **Datenschutzplan-Entscheidung Q-O4 (Betreiberentscheidung, #1885, #1856/#1848):** §3.4 Der E-Mail-Kanal darf nur an eine **bestätigte** Adresse senden — die verifizierte Konto-Adresse, oder eine davon abweichende Benachrichtigungs-Adresse erst nach einer eigenen Bestätigung per Mail-Link. Bisher sendete `EmailNotificationChannel` an jede in `channel_config.get("address")` eingetragene Adresse ungeprüft. **Noch nicht umgesetzt.** |

## 1. Business Case

**User Story (Zimmerpflanzen-Giessen):** "Als Zimmerpflanzen-Besitzerin moechte ich eine Push-Nachricht auf mein Handy bekommen, wenn meine Monstera gegossen werden muss — nicht erst sehen, dass es faellig war, wenn ich abends die App oeffne."

**User Story (HA-Benachrichtigung):** "Als Home-Assistant-Nutzer moechte ich, dass Kamerplanter-Erinnerungen als HA-Notifications auf meinem Handy und meinen Dashboards erscheinen — damit ich ein einziges Benachrichtigungszentrum fuer mein Smart Home habe, statt noch eine weitere App checken zu muessen."

**User Story (HA-Automation):** "Als Smart-Home-Enthusiast moechte ich auf Kamerplanter-Benachrichtigungen mit HA-Automationen reagieren koennen — z.B. bei 'Giessen faellig' automatisch die Bewaesserungsventile oeffnen oder bei 'Frostwarnung' die Gewaechshausheizung einschalten."

**User Story (Actionable Notification):** "Als Nutzer moechte ich direkt in der HA-Benachrichtigung einen Button 'Erledigt' haben — damit ich die Giesserinnerung mit einem Tap bestaetigen kann, ohne die Kamerplanter-App oeffnen zu muessen."

**User Story (Eskalation):** "Als vergesslicher Pflanzenpfleger moechte ich, dass ueberfaellige Erinnerungen nach 2 Tagen erneut gesendet werden und nach 4 Tagen als kritisch markiert werden — damit ich wirklich keine Pflanze verdursten lasse."

**User Story (Multi-Kanal):** "Als Nutzer ohne Home Assistant moechte ich Benachrichtigungen trotzdem per E-Mail oder PWA-Push erhalten koennen — die HA-Integration soll optional sein."

**User Story (HA-TTS):** "Als Nutzer mit smarten Lautsprechern moechte ich morgens eine Sprachansage hoeren: 'Heute muessen 3 Pflanzen gegossen werden: Monstera, Ficus und Basilikum' — damit ich beim Fruehstueck schon weiss, was ansteht."

**User Story (HA-Dashboard-Widget):** "Als HA-Nutzer moechte ich eine Kamerplanter-Benachrichtigungskarte auf meinem Dashboard sehen, die alle faelligen Pflegeaufgaben mit Dringlichkeit anzeigt — wie ein Mini-Pflege-Dashboard direkt in Home Assistant."

**Beschreibung:**

REQ-022 (Pflegeerinnerungen) generiert bereits taeglich Celery-Tasks fuer faellige Pflege-Aktionen. REQ-006 (Aufgabenplanung) hat ein vollstaendiges Task-System. Was fehlt: **der Zustellkanal zum Nutzer**. Die Erinnerungen existieren nur in der Datenbank — der Nutzer erfaehrt erst davon, wenn er die App aktiv oeffnet.

REQ-030 schliesst diese Luecke mit einem **Multi-Kanal-Benachrichtigungssystem**, das Home Assistant als **primaeren und leistungsfaehigsten Zustellkanal** integriert:

**Kernkonzepte:**

**Home Assistant als Notification Hub:**
HA ist fuer Smart-Home-Nutzer bereits das zentrale Benachrichtigungszentrum (Companion App Push, TTS, Dashboards, Actionable Notifications). Statt ein eigenes Push-System zu bauen, nutzt Kamerplanter die vorhandene HA-Infrastruktur:
- **HA Events** (`kamerplanter_notification`) — Notifications als Events feuern, die von HA-Automationen verarbeitet werden
- **HA Persistent Notifications** — Direkt im HA-Frontend sichtbar
- **HA Mobile Push** — Via HA Companion App (Android/iOS), mit Actionable Buttons
- **HA TTS** — Sprachansagen auf smarten Lautsprechern
- **HA Dashboard Cards** — Custom Lovelace-Card fuer Pflege-Uebersicht

**Adapter-Pattern fuer Kanaeale ohne HA:**
Fuer Nutzer ohne Home Assistant stehen alternative Kanaele bereit:
- **E-Mail** (SMTP) — Erweitert die bestehende `IEmailService`-Implementierung
- **PWA Push** (Web Push API / Service Worker) — Fuer Browser-Nutzer
- **Apprise** (Optional) — 100+ Dienste (Telegram, Slack, Pushover, Gotify, ntfy, Discord, etc.)

**Drei-Schichten-Architektur:**
```
REQ-022 CareReminderEngine ──┐
REQ-006 TaskEngine ──────────┼──▶ NotificationEngine ──▶ INotificationChannel
REQ-018 ActuatorEngine ──────┤       (Routing, Throttle,     ├── HomeAssistantChannel (primaer)
REQ-010 IPM Alerts ──────────┤        Eskalation, Batching)  ├── EmailChannel
REQ-005 Sensor Alerts ───────┘                                ├── PwaChannel
                                                              ├── AppriseChannel (optional)
                                                              └── InAppChannel (Fallback)
```

**Grundprinzipien:**

- **HA-First:** Home Assistant ist der bevorzugte Zustellkanal — reichste Interaktion (Actionable Buttons, TTS, Dashboard), keine zusaetzliche App noetig
- **Vollstaendig optional:** Ohne HA und ohne Kanal-Konfiguration funktioniert die App mit In-App-Notifications (Pflege-Dashboard REQ-022)
- **Adapter-Pattern:** Neue Kanaele durch Registrierung anbindbar (wie REQ-011 Source Adapters)
- **Batching:** Mehrere faellige Erinnerungen werden zu einer Nachricht zusammengefasst ("3 Pflanzen giessen heute")
- **Eskalation:** Ueberfaellige Aufgaben werden re-notifiziert mit steigender Dringlichkeit
- **Idempotenz:** Gleiche Notification wird nicht doppelt gesendet (Dedup via Redis)
- **Quiet Hours:** Keine Benachrichtigungen ausserhalb konfigurierter Zeiten

### 1.1 Notification-Typen

| Typ | Schluessel | Quelle | Dringlichkeit | HA-Event-Type | Beispiel |
|-----|-----------|--------|---------------|---------------|---------|
| Giess-Erinnerung | `care.watering` | REQ-022 | normal → high (nach 2d) | `kamerplanter_care_due` | "Monstera: Giessen faellig" |
| Duenge-Erinnerung | `care.fertilizing` | REQ-022 | normal | `kamerplanter_care_due` | "3 Pflanzen duengen (Maerz-Duengung)" |
| Umtopf-Erinnerung | `care.repotting` | REQ-022 | low | `kamerplanter_care_due` | "Ficus: Umtopfen empfohlen (18 Monate)" |
| Schaedlingskontrolle | `care.pest_check` | REQ-022 | normal | `kamerplanter_care_due` | "Schaedlingskontrolle: 5 Pflanzen pruefen" |
| Winterschutz | `care.winter_protection` | REQ-022 | critical | `kamerplanter_seasonal` | "ACHTUNG: 4 Pflanzen brauchen Winterschutz!" |
| Fruehlings-Auspacken | `care.spring_uncover` | REQ-022 | high | `kamerplanter_seasonal` | "3 Pflanzen koennen raus / abgedeckt werden" |
| Knollen ausgraben | `care.tuber_dig` | REQ-022 | critical | `kamerplanter_seasonal` | "DRINGEND: Dahlienknollen vor Frost ausgraben!" |
| Phasen-Uebergang | `phase.transition` | REQ-003 | normal | `kamerplanter_phase` | "Basilikum: Bluetephase erreicht" |
| Sensor-Alarm | `sensor.alert` | REQ-005 | high–critical | `kamerplanter_sensor_alert` | "Temperatur Gewaechshaus: 4°C (Frostgrenze!)" |
| IPM-Alarm | `ipm.alert` | REQ-010 | high | `kamerplanter_ipm_alert` | "Spinnmilben erkannt bei Monstera" |
| Karenz-Ablauf | `ipm.karenz_end` | REQ-010 | normal | `kamerplanter_ipm_alert` | "Karenzzeit abgelaufen: Tomate erntereif" |
| Tank leer | `tank.low` | REQ-014 | high | `kamerplanter_tank_alert` | "Tank A: Fuellstand unter 20%" |
| Ernte bereit | `harvest.ready` | REQ-007 | normal | `kamerplanter_harvest` | "Tomaten: Erntebereitschaft erkannt" |
| Task faellig | `task.due` | REQ-006 | normal | `kamerplanter_task_due` | "Aufgabe faellig: Obstbaumschnitt" |
| Frostwarnung | `weather.frost` | REQ-005 | critical | `kamerplanter_weather_alert` | "Frostwarnung morgen Nacht: -3°C erwartet" |
| Beitrag wartet auf OK | `social.review_pending` | REQ-055 | low | `kamerplanter_social` | "2 Beiträge von Mona warten auf dein OK (einer läuft in 2 Tagen ab)" |
| Beitrag veröffentlicht | `social.post_published` | REQ-055 | low | `kamerplanter_social` | "Mona hat auf Mastodon erzählt: Neues Blatt" |
| Beitrag nicht gesendet | `social.post_failed` | REQ-055 | normal | `kamerplanter_social` | "Monas Beitrag kam nicht an — Mastodon war nicht erreichbar" |
| Pflanzen-Profil pausiert | `social.identity_paused` | REQ-055 | high | `kamerplanter_social` | "Mona pausiert: zu viele Ereignisse in kurzer Zeit" |
| Mastodon-Konto verknüpft | `social.connection_created` | REQ-055 | normal | `kamerplanter_social` | "@monstera_mona@plants.example wurde mit Mona verknüpft" |
| Verknüpfung pausiert (Austritt) | `social.connection_owner_left` | REQ-055 | high | `kamerplanter_social` | "Lenas Mastodon-Konto für Mona ist pausiert — sie hat den Garten verlassen" |
| Verknüpfung aufgehoben | `social.connection_revoked` | REQ-055 | high | `kamerplanter_social` | "Mastodon hat die Verknüpfung für Mona aufgehoben" |

### 1.2 Eskalationsstufen

```
Tag 0 (faellig)     →  Normale Benachrichtigung
Tag +2 (ueberfaellig) →  Wiederholung, Dringlichkeit "high"
Tag +4 (kritisch)    →  Wiederholung, Dringlichkeit "critical"
Tag +7 (aufgegeben)  →  Letzte Warnung, danach Stille (Notification Fatigue vermeiden)
```

Eskalation ist **nur fuer Giess-Erinnerungen** aktiv — eine nicht gegossene Pflanze stirbt. Fuer andere Typen (Duengen, Umtopfen, Schaedlingskontrolle) wird maximal einmal erinnert.

## 2. Datenmodell-Erweiterung (ArangoDB)

### Neue Collections:

**`notifications` (Document Collection):**
```json
{
  "_key": "notif_20260321_abc123",
  "tenant_key": "tenant_personal_anna",
  "user_key": "user_anna",
  "notification_type": "care.watering",
  "title": "3 Pflanzen gießen",
  "body": "Monstera, Ficus und Basilikum brauchen heute Wasser.",
  "urgency": "normal",
  "data": {
    "plant_keys": ["plant_monstera_01", "plant_ficus_01", "plant_basilikum_01"],
    "task_keys": ["task_care_water_001", "task_care_water_002", "task_care_water_003"],
    "action_url": "/pflege"
  },
  "channels_sent": ["home_assistant", "email"],
  "channels_failed": [],
  "ha_event_type": "kamerplanter_care_due",
  "status": "delivered",
  "read_at": null,
  "acted_at": "2026-03-21T09:15:00Z",
  "acted_action_id": "confirm",
  "escalation_level": 0,
  "parent_notification_key": null,
  "created_at": "2026-03-21T06:00:00Z"
}
```

**`notification_preferences` (Document Collection):**
```json
{
  "_key": "notifpref_user_anna",
  "user_key": "user_anna",
  "channels": {
    "home_assistant": {
      "enabled": true,
      "priority": 1,
      "config": {
        "persistent_notification": true,
        "mobile_push": true,
        "tts_entity_id": "media_player.kueche",
        "tts_enabled": false,
        "actionable_buttons": true
      }
    },
    "email": {
      "enabled": true,
      "priority": 2,
      "config": {
        "digest": true
      }
    },
    "pwa": {
      "enabled": false,
      "priority": 3,
      "config": {}
    },
    "apprise": {
      "enabled": false,
      "priority": 4,
      "config": {
        "urls": []
      }
    }
  },
  "quiet_hours": {
    "enabled": true,
    "start": "22:00",
    "end": "07:00",
    "timezone": "Europe/Berlin"
  },
  "batching": {
    "enabled": true,
    "window_minutes": 30,
    "max_batch_size": 10
  },
  "escalation": {
    "watering_enabled": true,
    "escalation_days": [2, 4, 7]
  },
  "type_overrides": {
    "care.watering": { "channels": ["home_assistant", "email"] },
    "sensor.alert": { "channels": ["home_assistant"], "ignore_quiet_hours": true },
    "weather.frost": { "channels": ["home_assistant"], "ignore_quiet_hours": true },
    "care.repotting": { "channels": ["email"] }
  },
  "daily_summary": {
    "enabled": true,
    "time": "07:00",
    "channel": "home_assistant"
  }
}
```

Gespeichert wird `channels.apprise.config.urls` als Fernet-Chiffretext `urls_encrypted` (eine Liste, ein Token je URL; #2113); die Darstellung oben ist die im Speicher. Die API antwortet je URL mit einem Platzhalter `<schema>://****#<position>`.

### Neue Edges:

```aql
// Edge Collection: notification_for_task (notifications → tasks)
//   Verbindet Notification mit dem ausloesenden Task (REQ-006/REQ-022)
//   Felder: notification_type, created_at

// Edge Collection: notification_for_run (notifications → planting_runs)
//   Verbindet Notification mit betroffenen Runs (REQ-013 v2.0: Run-Level, ex notification_for_plant)

// Edge Collection: user_has_notification_prefs (users → notification_preferences)
//   1:1, Nutzer hat Benachrichtigungseinstellungen
```

## 3. Technische Umsetzung (Python)

### 3.1 Notification Channel Interface

```python
from abc import ABC, abstractmethod
from enum import StrEnum
from pydantic import BaseModel, Field


class NotificationUrgency(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationAction(BaseModel):
    """Actionable Button in einer Notification."""
    action_id: str             # z.B. "confirm_watering"
    title: str                 # z.B. "Erledigt"
    uri: str | None = None     # Deep-Link in die App


class Notification(BaseModel):
    """Kanal-unabhaengiges Notification-Objekt."""
    notification_key: str
    notification_type: str         # z.B. "care.watering"
    title: str
    body: str
    urgency: NotificationUrgency = NotificationUrgency.NORMAL
    data: dict = Field(default_factory=dict)
    actions: list[NotificationAction] = Field(default_factory=list)
    image_url: str | None = None   # Optionales Bild (z.B. Pflanzenfoto)
    group_key: str | None = None   # Fuer Batching
    ha_event_type: str | None = None


class ChannelResult(BaseModel):
    """Ergebnis eines Zustellversuchs."""
    channel_key: str
    success: bool
    error: str | None = None
    external_id: str | None = None  # z.B. HA Event-ID


class INotificationChannel(ABC):
    """Basis-Interface fuer Benachrichtigungskanaele.

    Adapter-Pattern analog zu ExternalSourceAdapter (REQ-011)
    und PlantIdentificationAdapter (REQ-029).
    """

    @property
    @abstractmethod
    def channel_key(self) -> str:
        """Eindeutiger Schluessel des Kanals (z.B. 'home_assistant')."""

    @property
    @abstractmethod
    def supports_actions(self) -> bool:
        """True wenn Kanal Actionable Buttons unterstuetzt."""

    @property
    @abstractmethod
    def supports_batching(self) -> bool:
        """True wenn Kanal mehrere Notifications zusammenfassen kann."""

    @abstractmethod
    async def send(
        self,
        notification: Notification,
        channel_config: dict,
    ) -> ChannelResult:
        """Sendet eine einzelne Notification.

        Args:
            notification: Die zu sendende Benachrichtigung
            channel_config: Nutzer-spezifische Kanal-Konfiguration

        Returns:
            ChannelResult mit Erfolg/Fehler
        """

    async def send_batch(
        self,
        notifications: list[Notification],
        channel_config: dict,
    ) -> ChannelResult:
        """Sendet mehrere Notifications als Batch (Default: einzeln senden)."""
        results = []
        for n in notifications:
            results.append(await self.send(n, channel_config))
        success = all(r.success for r in results)
        errors = [r.error for r in results if r.error]
        return ChannelResult(
            channel_key=self.channel_key,
            success=success,
            error="; ".join(errors) if errors else None,
        )

    async def health_check(self) -> bool:
        """Prueft ob der Kanal erreichbar ist."""
        return True
```

### 3.2 Home Assistant Notification Channel (Primaer)

```python
import structlog
from app.data_access.external.ha_client import HomeAssistantClient

logger = structlog.get_logger()


class HomeAssistantNotificationChannel(INotificationChannel):
    """Benachrichtigungen via Home Assistant.

    Nutzt drei HA-Mechanismen:
    1. HA Events — fuer Automationen (kamerplanter_care_due, kamerplanter_sensor_alert, ...)
    2. Persistent Notifications — sichtbar im HA-Frontend
    Ziele aus den Praeferenzen (#1985): notify_service (notify.<slug>),
    tts_entity_id (tts.* / media_player.*), tts_service (Slug) werden beim
    Speichern und erneut beim Senden auf ihre Form geprueft — und notify_service
    und tts_entity_id gegen die Freigaben des Mandanten (#2112, REQ-005 §4c).
    3. Mobile Push (via Companion App Service) — Actionable Notifications auf dem Handy

    Die HA Custom Integration (kamerplanter-ha) empfaengt die Events
    und kann sie per Automation an beliebige HA-Notify-Services weiterleiten
    (Companion App, TTS, Telegram Bot, Alexa, etc.).
    """

    channel_key = "home_assistant"
    supports_actions = True
    supports_batching = True

    def __init__(self, ha_client: HomeAssistantClient) -> None:
        self._ha = ha_client

    async def send(
        self,
        notification: Notification,
        channel_config: dict,
    ) -> ChannelResult:
        try:
            # 1. HA Event feuern (fuer Automationen)
            event_data = {
                "notification_key": notification.notification_key,
                "type": notification.notification_type,
                "title": notification.title,
                "body": notification.body,
                "urgency": notification.urgency.value,
                "data": notification.data,
                "actions": [a.model_dump() for a in notification.actions],
            }

            if notification.ha_event_type:
                await self._ha.fire_event(
                    notification.ha_event_type,
                    event_data,
                )

            # 2. Persistent Notification (im HA-Frontend sichtbar)
            if channel_config.get("persistent_notification", True):
                await self._ha.create_persistent_notification(
                    title=notification.title,
                    message=notification.body,
                    notification_id=f"kp_{notification.notification_key}",
                )

            # 3. Mobile Push via Companion App (wenn konfiguriert)
            if channel_config.get("mobile_push", True):
                push_data = {
                    "title": notification.title,
                    "message": notification.body,
                    "data": {
                        "group": notification.group_key or notification.notification_type,
                        "importance": self._map_urgency_to_importance(notification.urgency),
                        "channel": "kamerplanter",
                        "clickAction": notification.data.get("action_url", "/pflege"),
                    },
                }

                # Actionable Buttons (HA Companion App)
                if notification.actions and channel_config.get("actionable_buttons", True):
                    push_data["data"]["actions"] = [
                        {
                            "action": action.action_id,
                            "title": action.title,
                            "uri": action.uri,
                        }
                        for action in notification.actions
                    ]
                    # Wer angetippt wurde (#3503): iOS gibt action_data zurueck, Android tag.
                    push_data["data"]["notification_key"] = notification.notification_key
                    push_data["data"]["tag"] = notification.notification_key
                    push_data["data"]["action_data"] = {
                        "notification_key": notification.notification_key,
                        "task_key": notification.data.get("task_key"),
                    }

                if notification.image_url:
                    push_data["data"]["image"] = notification.image_url

                # Service-Call an alle HA Mobile-App-Notify-Services
                await self._ha.call_service(
                    "notify", "mobile_app_companion",
                    service_data=push_data,
                )

            # 4. TTS (optional)
            tts_entity = channel_config.get("tts_entity_id")
            if tts_entity and channel_config.get("tts_enabled", False):
                await self._ha.call_service(
                    "tts", "speak",
                    service_data={
                        "entity_id": tts_entity,
                        "message": notification.body,
                        "language": "de",
                    },
                )

            return ChannelResult(
                channel_key=self.channel_key,
                success=True,
                external_id=f"ha_event_{notification.notification_key}",
            )

        except Exception as exc:
            logger.error(
                "ha_notification_failed",
                notification_key=notification.notification_key,
                error=str(exc),
            )
            return ChannelResult(
                channel_key=self.channel_key,
                success=False,
                error=str(exc),
            )

    async def send_batch(
        self,
        notifications: list[Notification],
        channel_config: dict,
    ) -> ChannelResult:
        """Fasst Pflegeerinnerungen ab zwei Pflanzen zusammen, sonst einzeln (Regeln unten)."""
        ...

    @staticmethod
    def _map_urgency_to_importance(urgency: NotificationUrgency) -> str:
        return {
            NotificationUrgency.LOW: "low",
            NotificationUrgency.NORMAL: "default",
            NotificationUrgency.HIGH: "high",
            NotificationUrgency.CRITICAL: "high",
        }[urgency]
```

**Ein Tipp im mobilen Push nennt seine Benachrichtigung (#3503).** Traegt ein Push Knoepfe, stehen in seinen `data`
zusaetzlich drei Felder. Home Assistant bekommt beim Antippen das Event `mobile_app_notification_action`; was es
enthaelt, entscheidet die Companion App:

| Feld im Push | Inhalt | Kommt zurueck auf |
|--------------|--------|-------------------|
| `action_data` | `notification_key`, dazu `task_key`, wenn es eine Aufgabe gibt | iOS, und zwar als einziges der drei |
| `tag` | Schluessel der Benachrichtigung | Android, auf jedem Zustellweg |
| `notification_key` | derselbe Schluessel | Android nur bei lokaler Zustellung; der Push-Dienst von Home Assistant laesst nur bekannte Felder durch, `notification_key` und `task_key` gehoeren nicht dazu |

- **Der Schluessel genuegt**, um genau eine Aufgabe zu bestaetigen: Die zugestellte Zeile gehoert zu einer Aufgabe und
  wird nicht fuer die naechste wiederverwendet. `task_key` wird mitgesendet, wo er ankommt (§7 „Bindung an die Aufgabe“).
- **`tag` ersetzt** auf dem Geraet einen Push mit demselben `tag`. Er ist je Benachrichtigung verschieden, deshalb
  verdraengt keine die andere.
- **Der Aktionsname bleibt `confirm`.** Automationen hoeren darauf. Von Meldungen anderer Herkunft unterscheidet ihn
  `action_data.notification_key` (iOS) oder `channel: kamerplanter` (Android).
- **Kein Geheimnis:** Die Schluessel berechtigen zu nichts; `POST /{key}/act` verlangt den Empfaenger und seinen Rang.
- Ein Push ohne Knoepfe, also auch die Zusammenfassung, bleibt unveraendert.

**Pflege-Zusammenfassung (#3466, Betreiberentscheidung 2026-12-30).** Gilt nur fuer den Home-Assistant-Kanal und nur
fuer den Tagesversand (§3.9). Typen `care.*` sind an `CARE_TYPE_PREFIX` zu erkennen, nie an einer eigenen Schreibweise.

- **Ab zwei faelligen Pflanzen** bekommt Home Assistant **eine** Zusammenfassung statt der Einzelmeldungen. Sie hat
  keine Bestaetigungs-Aktion. Gezaehlt werden Pflanzen, nicht Aufgaben: Giessen und Duengen **derselben** Pflanze
  bleiben zwei Meldungen, jede mit ihrer Aktion. Eine Erinnerung ohne Pflanze zaehlt als eigene.
- **Eine einzelne Pflanze** behaelt je Erinnerung das Event `kamerplanter_notification` mit der Aktion `confirm`.
  Das Event nennt in `notification_key` den Schluessel der gespeicherten Benachrichtigung; er steht vor dem Senden fest.
- **Nie gemischt:** Eine Zusammenfassung gehoert genau einer Person in genau einem Mandanten. Die Freigabe der Ziele
  (REQ-005 §4c) wird gegen diesen Mandanten geprueft.
- **Text:** Sprache des Kontos (Deutsch oder Englisch), eine Zeile je Pflanze mit allen Aufgaben, die dringendsten
  zuerst, hoechstens zehn Pflanzen, danach "und N weitere". Die hoechste Dringlichkeit der Einzelnen gilt.
- **Event `kamerplanter_care_summary`** (`type: care_summary`), `data`: `count`, `plant_count`, `action_url`,
  `plant_keys`, `notification_keys` und `reminders`, eine Liste mit `notification_key`, `type`, `plant_key`,
  `plant_name`, `reminder_type`, `task_key`, `due_date`, `urgency`. Die Listen sind immer vollstaendig; der mobile Push
  laesst sie weg, weil Push-Dienste die Groesse begrenzen.
- **Persistente Benachrichtigung:** Die Kennung trennt Mandant und Person (gehasht). Eine neue Zusammenfassung ersetzt
  die vorige, eine Pflegeerinnerung die vorige derselben Pflanze und Art. Kommen Erinnerungen einzeln, wird die letzte
  Zusammenfassung entfernt. Umgekehrt bleiben einzelne neben einer neuen Zusammenfassung stehen, bis sie jemand schliesst.
- **Sprachansage:** nennt von einer Zusammenfassung nur den Titel und die Zahl der Pflanzen, nicht die Liste.
- **Zustellergebnis:** Jede Benachrichtigung wird einzeln gespeichert und traegt je Kanal ihr eigenes Ergebnis
  (`channels_sent`, `channels_failed`, `status`). Ein Kanal zaehlt als gescheitert, sobald ein Teil scheitert, etwa der
  mobile Push. Scheitert die Zusammenfassung, sind alle darin enthaltenen gescheitert.
- **Kein zweiter Versand wegen eines Speicherfehlers:** Laesst sich eine Benachrichtigung nach dem Versand nicht
  speichern, wird das geloggt; die uebrigen und die naechsten Personen laufen weiter, und der Morgenversand gilt als
  erledigt. Diese Benachrichtigung fehlt dann in der App, und ihre Bestaetigung aus Home Assistant ergibt `404`. Der
  Versand darf nur wiederholt werden, wenn er in jedem Mandanten bei jeder Person schon vor dem Senden abbrach, etwa
  weil ihre Einstellungen nicht lesbar waren.
- **Kein zweiter Versand nach einem Kanalausfall:** Ist ein Kanal nicht erreichbar, etwa Home Assistant, gilt die
  Person trotzdem als bedient. Der Kanal steht in `channels_failed`, der Morgenversand wird nicht wiederholt, und die
  Benachrichtigung steht in der App. Die Eskalation (§1.2) haengt nicht am Versand und geht weiter einzeln hinaus.
- **Schalter "Zusammenfassung"** (`batching.enabled`, ohne gespeicherte Einstellung an): Ausgeschaltet kommen in Home
  Assistant alle Erinnerungen einzeln, jede mit ihrer Aktion. E-Mail, Apprise und Browser-Push beachten ihn nicht.
- **Nicht umgesetzt:** Das Sammel-Zeitfenster (`batching.window_minutes`) und `max_batch_size` haben auf den Versand
  noch keinen Einfluss.

### 3.3 Home Assistant Client Erweiterung

```python
# Erweiterung von src/backend/app/data_access/external/ha_client.py

class HomeAssistantClient:
    """Erweiterter HTTP-Client fuer Home Assistant REST API.

    Bestehende Methoden (REQ-018):
    - list_sensor_entities()
    - get_state(entity_id)

    Neue Methoden (REQ-030):
    - fire_event(event_type, event_data)
    - create_persistent_notification(title, message, notification_id)
    - call_service(domain, service, service_data)
    - dismiss_persistent_notification(notification_id)
    """

    async def fire_event(
        self,
        event_type: str,
        event_data: dict,
    ) -> dict:
        """Feuert ein HA Event (POST /api/events/{event_type}).

        Events werden von HA-Automationen verarbeitet.
        Die Kamerplanter HA-Integration registriert Listener fuer:
        - kamerplanter_care_due
        - kamerplanter_seasonal
        - kamerplanter_sensor_alert
        - kamerplanter_ipm_alert
        - kamerplanter_tank_alert
        - kamerplanter_harvest
        - kamerplanter_task_due
        - kamerplanter_weather_alert
        - kamerplanter_phase
        """
        # POST /api/events/{event_type}
        ...

    async def create_persistent_notification(
        self,
        title: str,
        message: str,
        notification_id: str,
    ) -> None:
        """Erstellt eine persistente Notification im HA-Frontend.

        POST /api/services/persistent_notification/create
        """
        ...

    async def call_service(
        self,
        domain: str,
        service: str,
        service_data: dict,
    ) -> dict:
        """Ruft einen HA-Service auf (POST /api/services/{domain}/{service}).

        Wird fuer Mobile Push (notify.mobile_app_xxx) und TTS (tts.speak) genutzt.
        """
        ...

    async def dismiss_persistent_notification(
        self,
        notification_id: str,
    ) -> None:
        """Entfernt eine persistente Notification (nach Bestaetigung).

        POST /api/services/persistent_notification/dismiss
        """
        ...
```

### 3.4 Email Notification Channel

<!-- Quelle: Datenschutzplan Q-O4, #1885. Betreiberentscheidung 2026-09-26. Umgesetzt in 1.2 (enge Lesart). -->
**Nur an eine bestätigte Adresse (Q-O4, #1885, umgesetzt in 1.2 — enge Lesart).**
Bis 1.1 verwendete die Benachrichtigungs-Engine die in den Präferenzen eingetragene Adresse
(`channel_config`) ungeprüft — ein Mitglied konnte eine beliebige, frei eingetippte Adresse
eintragen, und der Kanal verschickte Titel und Text (frei gewählte Aufgaben-/Pflanzennamen)
dorthin, unter dem Absender-Ruf der Instanz. Beschlossen:

- Der E-Mail-Kanal sendet **nur** an eine bestätigte Adresse: entweder die verifizierte
  Konto-Adresse (REQ-023) — die funktioniert immer, ohne weiteren Schritt — oder eine davon
  **abweichende** Benachrichtigungs-Adresse, die zuvor über einen eigenen, per Mail
  zugestellten Bestätigungs-Link freigeschaltet wurde.
- Bis zur Bestätigung sendet der Kanal an eine solche abweichende Adresse **nichts** — kein
  automatischer Rückfall auf einen unbestätigten Wert in `channel_config`.
- Die Bestätigungs-Mail trägt keinen vom Anfragenden gewählten Text (analog #1856).

**Umsetzungsstand (1.2).** Umgesetzt ist die Konto-Adresse; eine separat bestätigte, abweichende
Benachrichtigungs-Adresse gibt es nicht. Konkret:

- Der Empfänger kommt aus `NotificationEngine.resolve_email_recipient(user_key)`: die Adresse des
  Kontos, nur wenn `email_verified`, `email_confirmed_at`, `is_active` und `account_type == "human"`. Sonst `None` —
  der Kanal meldet „No email address configured" und sendet nichts.
- `channels.email.config` kennt nur noch `digest`. `email` und `address` werden von
  `NotificationPreferences` bei jeder Konstruktion verworfen (Schreib- wie Lesepfad), Migration
  v0065 entfernt gespeicherte Werte. Wer die Adresse ändern will, nutzt den E-Mail-Wechsel
  (REQ-023, #1848), der die neue Adresse per Link bestätigt.
- „Bestätigt“ heißt `email_verified` **und** `email_confirmed_at` des Kontos (REQ-023 v1.38). Mit `REQUIRE_EMAIL_VERIFICATION=false` setzt die Registrierung `email_verified` ohne Bestätigung und lässt `email_confirmed_at` leer — dort ist die Adresse nicht belegt, und sie bleibt es auch nach dem Umstellen auf `true`, bis der Inhaber den Link bestätigt (`POST /auth/resend-verification`). Der Default ist seit Betreiberentscheidung #1948 `true` (REQ-023 v1.28); `false` setzt nur, wer ohne Mailversand betreibt. Beim Start warnt `email_channel_without_verification`, wenn ein Versender konfiguriert und die Bestätigung aus ist.
- Dieselbe Auflösung gilt für Einzel-Mail, Test-Mail (`send_test`) und Digest
  (`send_email_digest(user_key, since)` — ohne Adressparameter).

```python
class EmailNotificationChannel(INotificationChannel):
    """Benachrichtigungen per E-Mail.

    Erweitert die bestehende IEmailService-Implementierung (REQ-023)
    um Pflege-Notifications. Unterstuetzt Einzel-Mails und Daily Digest.
    """

    channel_key = "email"
    supports_actions = False  # E-Mail hat keine Actionable Buttons
    supports_batching = True

    def __init__(self, email_service) -> None:
        self._email = email_service

    async def send(
        self,
        notification: Notification,
        channel_config: dict,
    ) -> ChannelResult:
        # Vom Engine aus dem Konto aufgelöst (1.2), nie aus den Präferenzen.
        address = channel_config.get("email")
        if not address:
            return ChannelResult(
                channel_key=self.channel_key,
                success=False,
                error="No email address configured",
            )

        # Digest-Modus: Einzelne Notifications werden gesammelt
        digest_mode = channel_config.get("digest_mode", "immediate")
        if digest_mode == "daily":
            # In Redis-Queue fuer Daily Digest einreihen
            await self._enqueue_for_digest(address, notification)
            return ChannelResult(channel_key=self.channel_key, success=True)

        # Sofort senden
        await self._email.send_notification_email(
            to_email=address,
            subject=notification.title,
            body_html=self._render_html(notification),
        )

        return ChannelResult(channel_key=self.channel_key, success=True)

    async def send_batch(
        self,
        notifications: list[Notification],
        channel_config: dict,
    ) -> ChannelResult:
        """Sendet Batch als eine zusammengefasste E-Mail."""
        # Vom Engine aus dem Konto aufgelöst (1.2), nie aus den Präferenzen.
        address = channel_config.get("email")
        if not address:
            return ChannelResult(
                channel_key=self.channel_key,
                success=False,
                error="No email address configured",
            )

        subject = f"Kamerplanter: {len(notifications)} Pflegeaufgaben heute"
        body = self._render_digest_html(notifications)

        await self._email.send_notification_email(
            to_email=address,
            subject=subject,
            body_html=body,
        )

        return ChannelResult(channel_key=self.channel_key, success=True)
```

### 3.5 PWA Push Channel

**Ein Endpunkt, ein Konto (#2117):** Der Endpunkt benennt ein Browserprofil auf einem Gerät, nicht eine Person. Wer ihn abonniert, nimmt ihn jedem anderen Konto weg (`INotificationPreferenceRepository.remove_endpoint_from_other_users`); beim Abmelden entfernt das Frontend die Registrierung des Geräts (serverseitig, solange das Access Token gilt, dann im Browser).

```python
class PwaNotificationChannel(INotificationChannel):
    """Benachrichtigungen via Web Push API (Service Worker).

    Erfordert: VAPID-Key-Paar, Service Worker im Frontend,
    PushSubscription in notification_preferences gespeichert.
    """

    channel_key = "pwa"
    supports_actions = True   # Web Push unterstuetzt Actions
    supports_batching = False

    async def send(
        self,
        notification: Notification,
        channel_config: dict,
    ) -> ChannelResult:
        subscription = channel_config.get("push_subscription")
        if not subscription:
            return ChannelResult(
                channel_key=self.channel_key,
                success=False,
                error="No push subscription registered",
            )

        # pywebpush.webpush() mit VAPID-Credentials
        ...
```

### 3.6 Apprise Channel (Optional)

```python
class AppriseNotificationChannel(INotificationChannel):
    """Benachrichtigungen via Apprise (100+ Dienste).

    Apprise ist ein Python-Paket das eine einheitliche API fuer
    Telegram, Slack, Pushover, Gotify, ntfy, Discord, Matrix,
    XMPP, Webhook, und 100+ weitere Dienste bietet.

    Konfiguration: Der Nutzer hinterlegt eine oder mehrere
    Apprise-URLs in seinen Notification Preferences:
    - tgram://bottoken/chatid (Telegram)
    - slack://tokenA/tokenB/channel (Slack)
    - gotify://hostname/token (Gotify)
    - ntfy://topic (ntfy)
    - pover://user@token (Pushover)

    Abhaengigkeit: `pip install apprise` (optional dependency)

    Erlaubte Schemata (Positivliste, #1947): tgram/telegram, slack, discord,
    ntfy(s), gotify(s), pover/pushover, matrix(s). Die URLs stammen aus einem
    nutzereditierbaren Feld; jedes andere Apprise-Schema (mailto, json, http(s) ...)
    liesse den Backend-Server an beliebige Dritte senden. Pruefung beim Speichern
    und erneut beim Senden. Hostadressierte Schemata (gotify, matrix, ntfy mit
    Topic-Pfad): der Hostname wird aufgeloest und abgelehnt, wenn eine Adresse in
    Loopback/Link-Local/reserviertem Raum liegt (#1986); Redirects und
    Matrix-Discovery bleiben ausserhalb der Kontrolle (Egress-Policy).
    Die Aufloesung ist begrenzt (#1995): getrennte Pools fuer Speichern und
    Senden, je Pool hoechstens 3 laufende Aufloesungen pro Nutzer (darueber
    sofortige Ablehnung, wie eine Zeitueberschreitung), Frist 3 s,
    Zwischenspeicher je Hostname nur fuer das Speichern, 60 s (Adressen) bzw.
    10 s (Fehlschlag); beim Senden wird frisch aufgeloest, nur ein gesperrtes
    Ergebnis aus dem Zwischenspeicher gilt.
    Private Netze (10/8, 172.16/12, 192.168/16, 100.64/10, fc00::/7) nur mit
    APPRISE_ALLOW_PRIVATE_TARGETS (#1996): Standard aus im full-, an im
    light-Modus; beim Speichern und beim Senden geprueft.
    """

    channel_key = "apprise"
    supports_actions = False
    supports_batching = True

    async def send(
        self,
        notification: Notification,
        channel_config: dict,
    ) -> ChannelResult:
        urls = channel_config.get("urls", [])
        if not urls:
            return ChannelResult(
                channel_key=self.channel_key,
                success=False,
                error="No Apprise URLs configured",
            )

        import apprise

        apobj = apprise.Apprise()
        for url in urls:
            apobj.add(url)

        notify_type = {
            NotificationUrgency.LOW: apprise.NotifyType.INFO,
            NotificationUrgency.NORMAL: apprise.NotifyType.INFO,
            NotificationUrgency.HIGH: apprise.NotifyType.WARNING,
            NotificationUrgency.CRITICAL: apprise.NotifyType.FAILURE,
        }[notification.urgency]

        success = await apobj.async_notify(
            title=notification.title,
            body=notification.body,
            notify_type=notify_type,
        )

        return ChannelResult(
            channel_key=self.channel_key,
            success=success,
        )
```

### 3.7 Notification Channel Registry

```python
from typing import ClassVar


class NotificationChannelRegistry:
    """Registry fuer Benachrichtigungskanaele."""

    _channels: ClassVar[dict[str, type[INotificationChannel]]] = {}

    @classmethod
    def register(cls, channel_cls: type[INotificationChannel]) -> type[INotificationChannel]:
        cls._channels[channel_cls.channel_key] = channel_cls
        return channel_cls

    @classmethod
    def get(cls, channel_key: str) -> INotificationChannel:
        channel_cls = cls._channels.get(channel_key)
        if not channel_cls:
            raise KeyError(f"Unknown channel '{channel_key}'. Available: {list(cls._channels.keys())}")
        return channel_cls()

    @classmethod
    def all_keys(cls) -> list[str]:
        return list(cls._channels.keys())
```

### 3.8 Notification Engine

```python
from datetime import datetime, timezone

import structlog

logger = structlog.get_logger()


class NotificationEngine:
    """Orchestriert die Benachrichtigungszustellung.

    Verantwortlich fuer:
    - Routing: Welche Kanaele bekommt welcher Nutzer?
    - Batching: Mehrere Notifications zusammenfassen
    - Quiet Hours: Zeitfenster beachten
    - Eskalation: Ueberfaellige Re-Notification
    - Dedup: Keine doppelten Notifications (Redis)
    - Fallback: Wenn primaerer Kanal fehlschlaegt → naechster Kanal
    """

    def __init__(
        self,
        notification_repo,
        preference_repo,
        channel_registry: NotificationChannelRegistry,
        redis_client,
    ) -> None:
        self._notif_repo = notification_repo
        self._pref_repo = preference_repo
        self._registry = channel_registry
        self._redis = redis_client

    async def notify(
        self,
        user_key: str,
        tenant_key: str,
        notification: Notification,
    ) -> dict:
        """Sendet eine Notification an einen Nutzer ueber seine konfigurierten Kanaele."""

        # Dedup-Check (Redis, TTL 24h)
        dedup_key = f"notif:dedup:{user_key}:{notification.notification_type}:{notification.group_key}"
        if await self._redis.exists(dedup_key):
            logger.debug("notification_deduped", key=dedup_key)
            return {"status": "deduped"}

        # Preferences laden
        prefs = await self._pref_repo.get_by_user(user_key)
        if not prefs:
            prefs = self._default_preferences()

        # Quiet Hours pruefen
        if self._is_quiet_hours(prefs) and not self._ignores_quiet_hours(notification, prefs):
            # In Queue fuer naechsten Morning-Dispatch einreihen
            await self._enqueue_for_morning(user_key, tenant_key, notification, prefs)
            return {"status": "queued_quiet_hours"}

        # Kanaele bestimmen (Type-Override oder Default-Kanaele)
        channel_keys = self._resolve_channels(notification, prefs)

        # Senden (in Prio-Reihenfolge, mit Fallback)
        channels_sent = []
        channels_failed = []

        for channel_key in channel_keys:
            try:
                channel = self._registry.get(channel_key)
                channel_config = prefs["channels"].get(channel_key, {}).get("config", {})
                result = await channel.send(notification, channel_config)

                if result.success:
                    channels_sent.append(channel_key)
                else:
                    channels_failed.append(channel_key)
                    logger.warning(
                        "channel_failed",
                        channel=channel_key,
                        error=result.error,
                    )
            except KeyError:
                logger.warning("channel_not_registered", channel=channel_key)
                channels_failed.append(channel_key)

        # Notification persistieren
        doc = {
            "tenant_key": tenant_key,
            "user_key": user_key,
            "notification_type": notification.notification_type,
            "title": notification.title,
            "body": notification.body,
            "urgency": notification.urgency.value,
            "data": notification.data,
            "channels_sent": channels_sent,
            "channels_failed": channels_failed,
            "ha_event_type": notification.ha_event_type,
            "status": "delivered" if channels_sent else "failed",
            "escalation_level": 0,
            "created_at": datetime.now(tz=timezone.utc).isoformat(),
        }
        saved = await self._notif_repo.create(doc)

        # Dedup-Key setzen (24h TTL)
        await self._redis.setex(dedup_key, 86400, saved["_key"])

        return {
            "status": "delivered" if channels_sent else "failed",
            "notification_key": saved["_key"],
            "channels_sent": channels_sent,
            "channels_failed": channels_failed,
        }

    async def notify_batch(
        self,
        user_key: str,
        tenant_key: str,
        notifications: list[Notification],
    ) -> dict:
        """Sendet mehrere Notifications als Batch (wenn Kanal Batching unterstuetzt)."""
        prefs = await self._pref_repo.get_by_user(user_key)
        if not prefs:
            prefs = self._default_preferences()

        channel_keys = self._resolve_channels(notifications[0], prefs)

        for channel_key in channel_keys:
            try:
                channel = self._registry.get(channel_key)
                channel_config = prefs["channels"].get(channel_key, {}).get("config", {})

                if channel.supports_batching:
                    await channel.send_batch(notifications, channel_config)
                else:
                    for n in notifications:
                        await channel.send(n, channel_config)
            except Exception as exc:
                logger.warning("batch_channel_failed", channel=channel_key, error=str(exc))

        return {"status": "delivered", "count": len(notifications)}

    async def escalate_overdue(self, tenant_key: str) -> dict:
        """Prueft ueberfaellige Notifications und eskaliert.

        Wird taeglich via Celery aufgerufen.
        Nur fuer care.watering mit aktivierter Eskalation.
        """
        overdue = await self._notif_repo.find_overdue_watering(tenant_key)
        escalated = 0

        for notif in overdue:
            days_overdue = (datetime.now(tz=timezone.utc) - notif["created_at"]).days
            current_level = notif.get("escalation_level", 0)
            prefs = await self._pref_repo.get_by_user(notif["user_key"])
            escalation_days = (prefs or {}).get("escalation", {}).get("escalation_days", [2, 4, 7])

            next_level = None
            for i, day in enumerate(escalation_days):
                if days_overdue >= day and current_level <= i:
                    next_level = i + 1

            if next_level is not None and next_level <= len(escalation_days):
                urgency = [
                    NotificationUrgency.HIGH,
                    NotificationUrgency.CRITICAL,
                    NotificationUrgency.CRITICAL,
                ][min(next_level - 1, 2)]

                escalated_notif = Notification(
                    notification_key=f"{notif['_key']}_esc{next_level}",
                    notification_type="care.watering",
                    title=f"UEBERFAELLIG: {notif['title']}",
                    body=f"{notif['body']} (seit {days_overdue} Tagen ueberfaellig!)",
                    urgency=urgency,
                    data=notif.get("data", {}),
                    ha_event_type="kamerplanter_care_due",
                    actions=[
                        NotificationAction(
                            action_id="confirm_watering",
                            title="Jetzt erledigt",
                            uri="/pflege",
                        ),
                    ],
                )

                await self.notify(notif["user_key"], tenant_key, escalated_notif)
                await self._notif_repo.update(
                    notif["_key"],
                    {"escalation_level": next_level},
                )
                escalated += 1

        return {"escalated": escalated}

    def _resolve_channels(self, notification: Notification, prefs: dict) -> list[str]:
        """Bestimmt die Zustellkanaele basierend auf Type-Overrides und Default-Prio."""
        type_override = prefs.get("type_overrides", {}).get(notification.notification_type)
        if type_override:
            return type_override["channels"]

        # Default: Alle aktiven Kanaele in Prio-Reihenfolge
        active = [
            (k, v.get("priority", 99))
            for k, v in prefs.get("channels", {}).items()
            if v.get("enabled", False)
        ]
        active.sort(key=lambda x: x[1])
        return [k for k, _ in active]

    def _is_quiet_hours(self, prefs: dict) -> bool:
        """Prueft ob aktuell Quiet Hours gelten."""
        qh = prefs.get("quiet_hours", {})
        if not qh.get("enabled", False):
            return False
        # Zeitzone-aware Check gegen start/end
        ...
        return False

    def _ignores_quiet_hours(self, notification: Notification, prefs: dict) -> bool:
        """Bestimmte Typen ignorieren Quiet Hours (Frostwarnung, Sensor-Alarm)."""
        type_override = prefs.get("type_overrides", {}).get(notification.notification_type, {})
        return type_override.get("ignore_quiet_hours", False)

    @staticmethod
    def _default_preferences() -> dict:
        """Standard-Preferences fuer Nutzer ohne Konfiguration."""
        return {
            "channels": {
                "home_assistant": {"enabled": False, "priority": 1, "config": {}},
                "email": {"enabled": False, "priority": 2, "config": {}},
            },
            "quiet_hours": {"enabled": True, "start": "22:00", "end": "07:00"},
            "batching": {"enabled": True, "window_minutes": 30},
            "escalation": {"watering_enabled": True, "escalation_days": [2, 4, 7]},
            "type_overrides": {},
        }
```

### 3.8a Zuständigkeitsgrenzen (ADR-008, Accepted 2026-10-15 — REQ-053 E-02)

Benachrichtigungen behalten ihre Fachlichkeit (Routing, Batching, Quiet Hours, Eskalation, Dedup, Kanal-Fallback in §3.8), aber keinen eigenen Terminvorschub und keinen zweiten Propagationsweg (`spec/decisions/ADR-008-task-care-notification-consolidation.md`):

| Grenze | Was REQ-030 besitzt | Was REQ-030 **nicht** besitzt |
|--------|---------------------|-------------------------------|
| 1 — eine Recurrence-Engine | — | Den nächsten Fälligkeitstermin einer Erinnerung oder Aufgabe. Die `NotificationEngine` liest `due_date`/`scheduled_time` der Quelle; der Vorschub kommt aus der `RecurrenceEngine` (RRULE, REQ-006 v3.5). Eskalationsintervalle (`escalation_days`) sind Zustell-Logik, kein Kadenz-Vorschub. |
| 3 — ein Propagationspfad | Den **`NotificationPropagationService`** (`src/backend/app/domain/services/notification_propagation_service.py`, #742): der eine Weg, auf dem eine Quelländerung — Aufgabe verschoben, zugewiesen, erledigt, gelöscht; Erinnerung bestätigt, übersprungen, umgeplant — die zugehörige In-App-Benachrichtigung nachzieht. Idempotent über `group_key` je Quelle, Fail-Closed-Mandantenregel, synchron im Service-Layer (Alternative C in ADR-008 verworfen). | — Umgekehrt: **kein** Task-, Care- oder sonstiger Service schreibt Notification-Repositories direkt; eine neue Kante (Sukzession, Fruchtfolge, Überwinterung, Beetpflege) wird am Propagationsdienst angebunden, nicht als vierte Sonderlösung. |
| 4 — ein Abschluss-Übergang | Den Nachzug der Benachrichtigung („erledigt" → Notification geschlossen/aktualisiert) über Grenze 3, **in der Transaktion** des Übergangs (F-9) | Den Übergang selbst: `TaskService.complete_task` / `POST /tasks/{key}/complete` / `POST /tasks/batch/status` / `reopen` (REQ-006 v3.5) sind der eine Besitzer; er schreibt atomar einen `care_event` (REQ-053 §12.3 GP-FR-083, §13 Pflegehistorie) und ruft in derselben Transaktion den Propagationsdienst. |

**Abgrenzung zu REQ-053:** REQ-053 Welle 4 setzt Grenze 4 **nur für den Task-Abschluss** um. Phase 2 von ADR-008 ist seit dem 2026-12-31 abgeschlossen: Außerhalb des Propagationsdienstes gibt es keinen undeklarierten Schreibzugriff mehr, und `scripts/check_notification_write_boundary.py` hält das als Hook im Pflicht-Job `static / Static CI Tests`. Der Prüfer sieht einen Schreibzugriff am falschen Ort, nicht einen fehlenden Nachzug; den belegen Tests je Kante.

**Fehlerpolitik:** Die Propagation läuft nach dem Schreiben der Quelle und ist best-effort. Scheitert sie, bleibt die Quelländerung bestehen, der Fehler steht im Log, und der Morgenversand (§3.9) kündigt an, was am Tag fällig ist. **Ausnahme Abschluss (F-9):** Wo etwas erledigt, übersprungen oder bestätigt wird, schreibt der Dienst in der Transaktion des Übergangs (`NotificationPropagationService.within`). Scheitert der Nachzug dort, wird der ganze Übergang zurückgenommen. „Erledigt“ an der Benachrichtigung (§4.2) wird in derselben Transaktion gestempelt wie die Bestätigung: Scheitert sie, bleibt die Benachrichtigung offen. Hält eine andere Änderung die Zeile fest, warten Lesen, Schließen und Bestätigen rund zwei Sekunden und antworten dann 409; gespeichert ist nichts.
 Die Kanalzustellung (§3.2–§3.6, §3.9) ist von ADR-008 nicht berührt und bleibt asynchron.

### 3.8b Fällige Aufgaben ankündigen (#3473)

**Wann.** `task.due` erscheint am Fälligkeitstag, nicht beim Anlegen. Der Tag ist der UTC-Kalendertag wie in §7. Ist die Aufgabe beim Anlegen, Aktivieren oder Verschieben schon fällig, erscheint sie sofort. An allen anderen Tagen kündigt der Morgenversand (§3.9) sie an. Er betrachtet die offenen Aufgaben der letzten sieben Tage und holt damit einen ausgefallenen Morgen nach; ältere bleiben unberührt. Die Aufgaben kommen nach den Pflegeerinnerungen aller Mandanten an die Reihe, damit ein Lauf an seiner Zeitgrenze keine Pflegeerinnerung kostet.

**Für welche Aufgaben.** Für jede offene Aufgabe mit Fälligkeitsdatum, auf welchem Weg sie auch entsteht: einzeln angelegt, aus einem Workflow, geklont, vom Beet auf die Pflanzen verteilt, als nächste Wiederholung, durch einen Phasenwechsel aktiviert, als Vorschlag angenommen, wieder geöffnet oder von der Installation erzeugt (Tankwartung, Substratspülung, Gießplan, Schalten von Hand nach REQ-018). Jede Aufgabe hat ihren eigenen Eintrag, es gibt keinen Sammeleintrag. Ohne `task.due` bleiben:

- Aufgaben ohne Fälligkeitsdatum,
- Pflegeerinnerungen einer Pflanze mit bekannter Art (sie erscheinen als `care.<Art>`, §7). Eine Pflegeaufgabe ohne Art oder an einem Beet hat dort keine Zeile und bekommt deshalb `task.due`,
- ruhende Aufgaben bis zu ihrer Aktivierung,
- Vorschläge, solange sie niemand angenommen hat.

**An wen.** Gefragt wird bei jeder Ankündigung neu, in dieser Reihenfolge:

1. die handelnde Person: wer die Aufgabe angelegt, geklont, verteilt, angenommen oder den Workflow gestartet hat. Wird eine ruhende Aufgabe aktiviert, ist es die Person, die die Phase gewechselt hat, sofern die Aufgabe niemandem zugewiesen ist;
2. die Person, der die Aufgabe zugewiesen ist;
3. jedes aktive Mitglied, dessen Rolle Aufgaben bearbeiten darf (`lead`, `grower`).

Wer den Garten verlassen hat oder Aufgaben nicht mehr bearbeiten darf, wird übergangen. Ein deaktiviertes Konto und ein Service-Account werden ebenfalls übergangen, weil sie niemand liest. Eine spätere Bearbeitung ändert nicht, wer erinnert wird. Die handelnde Person steht als `Task.acting_user_key` an der Aufgabe. Nur der Server setzt das Feld, und keine API gibt es aus (NFR-011 R-22).

**Nachziehen.**

| Ereignis | Folge für `task.due` |
|----------|----------------------|
| Erledigt, übersprungen oder durch eine bestätigte Bewässerung beantwortet | bei allen Empfängern erledigt |
| Auf einen späteren Tag verschoben | erledigt bis zum neuen Fälligkeitstag, dann wieder ungelesen |
| Fälligkeitsdatum entfernt | erledigt |
| Wieder geöffnet | wieder ungelesen, wenn fällig |
| Neu zugewiesen, nachdem alle erinnert wurden | nur die zugewiesene Person behält den Eintrag |
| Phasenwechsel zurückgenommen (REQ-013 §4.3b) | entfernt, bis die Phase wieder erreicht ist |
| Gelöscht, auch zusammen mit der Pflanze oder der letzten Pflanze eines Durchlaufs | entfernt |

Je Aufgabe und Empfänger gibt es genau eine Zeile. Ihr Schlüssel folgt aus beiden, deshalb können zwei gleichzeitige Läufe sie nicht doppelt anlegen. Nach dem Schreiben liest der Morgenversand die Aufgabe noch einmal; hat sie sich inzwischen geändert, zieht er sofort nach.

**Einträge aus früheren Versionen.** Sie wurden schon beim Anlegen geschrieben. Ein ungelesener Eintrag bleibt stehen und wird am Fälligkeitstag weiterverwendet, ein gelesener wird dann wieder ungelesen. Wer ihn hat, gilt als handelnde Person. Eine Migration ist nicht nötig.

**Kanäle.** `task.due` erscheint im Benachrichtigungs-Center und in der täglichen E-Mail-Zusammenfassung, wenn die Person sie eingeschaltet hat (§3.4). Kein anderer Kanal stellt den Typ zu; Ruhezeiten wirken deshalb nicht auf ihn. In die Zusammenfassung kommen nur Aufgaben, die an ihrem Fälligkeitstag angekündigt wurden, keine nachgeholten. Sie fasst höchstens 100 Benachrichtigungen; `task.due` füllt nur den Platz, den alle anderen Arten lassen, und verdrängt damit keine Frostwarnung.

### 3.9 Celery-Tasks

```python
from celery import shared_task


@shared_task(name="notifications.dispatch_due_care")
def dispatch_due_care_notifications() -> dict:
    """Versendet Benachrichtigungen fuer faellige Pflegeaufgaben.

    Laeuft taeglich nach generate_due_care_reminders (REQ-022).
    Celery Beat: 06:05 UTC (5 Minuten nach REQ-022 Task-Generierung). Mit Wetterabruf und
    Bedarfsberechnung als Glied der morgendlichen Kette, spaetestens 06:25 UTC (REQ-037 §3.3).

    Logik:
    1. Lade alle bis heute faelligen offenen Tasks mit category='care_reminder'
    2. Kuendige jeden auf der Benachrichtigung seiner Pflanze an (ungelesen, §7 "Gelesen bis faellig")
    3. Gruppiere die heute faelligen nach User + Notification-Type
    4. Sende Batched Notifications via NotificationEngine

    Danach je Mandant: heute faellige Aufgaben als `task.due` ankuendigen (§3.8b). Ein Fehler dabei laesst den
    Pflegeversand unberuehrt.
    """
    ...


@shared_task(name="notifications.escalate_overdue")
def escalate_overdue_notifications() -> dict:
    """Prueft und eskaliert ueberfaellige Giess-Erinnerungen.

    Laeuft taeglich um 12:00 UTC (Mittags-Check).
    """
    ...


@shared_task(name="notifications.send_daily_summary")
def send_daily_summary() -> dict:
    """Sendet die taegliche Pflege-Zusammenfassung.

    Laeuft taeglich zur konfigurierten Zeit (Default 07:00 Nutzer-Zeitzone).
    Sammelt: Faellige Tasks + Ueberfallige + Wetter-Hinweise + Saisonale.
    """
    ...


@shared_task(name="notifications.send_email_digests")
def send_email_digests() -> dict:
    """Versendet gesammelte E-Mail-Digests.

    Laeuft taeglich zur konfigurierten Digest-Zeit.
    """
    ...
```

### 3.10 Celery Beat Schedule

```python
CELERY_BEAT_SCHEDULE = {
    # ... bestehende Tasks ...

    # REQ-030: Notifications
    "notifications-dispatch-care-daily": {
        "task": "notifications.dispatch_due_care",
        "schedule": crontab(hour=6, minute=5),
    },
    "notifications-escalate-overdue": {
        "task": "notifications.escalate_overdue",
        "schedule": crontab(hour=12, minute=0),
    },
    "notifications-daily-summary": {
        "task": "notifications.send_daily_summary",
        "schedule": crontab(hour=6, minute=30),
    },
    "notifications-email-digests": {
        "task": "notifications.send_email_digests",
        "schedule": crontab(hour=7, minute=0),
    },
}
```

### 3.11 REST-API Endpunkte

```python
from fastapi import APIRouter, Depends

router = APIRouter(
    prefix="/api/v1/t/{tenant_slug}/notifications",
    tags=["notifications"],
)


@router.get("/")
async def list_notifications(
    tenant_slug: str,
    limit: int = Query(50, ge=1, le=200),
    unread_only: bool = Query(False),
    user=Depends(get_current_user),
) -> list[dict]:
    """Liste der Benachrichtigungen eines Nutzers."""
    ...


@router.post("/{notification_key}/read")
async def mark_read(
    tenant_slug: str,
    notification_key: str,
    user=Depends(get_current_user),
) -> dict:
    """Markiert eine Notification als gelesen."""
    ...


@router.post("/{notification_key}/act")
async def mark_acted(
    tenant_slug: str,
    notification_key: str,
    action_id: str = Query(...),
    user=Depends(get_current_user),
) -> dict:
    """Markiert eine Notification als bearbeitet (Actionable Button).

    action_id: z.B. 'confirm_watering' → loest CareConfirmation aus (REQ-022);
    wird geprueft und als acted_action_id gespeichert (Abschnitt 7).

    Nur der bestaetigende Zweig ist rangpflichtig (Abschnitt 7): Gelesen- und
    Bearbeitet-Stempeln bleibt jedem Mitglied offen, das Bestaetigen einer
    Pflegeerinnerung verlangt lead oder grower.
    """
    ...


@router.get("/preferences")
async def get_preferences(
    tenant_slug: str,
    user=Depends(get_current_user),
) -> dict:
    """Benachrichtigungs-Einstellungen des Nutzers."""
    ...


@router.put("/preferences")
async def update_preferences(
    tenant_slug: str,
    preferences: dict,
    user=Depends(get_current_user),
) -> dict:
    """Aktualisiert Benachrichtigungs-Einstellungen."""
    ...


@router.get("/channels/status")
async def channel_status(
    tenant_slug: str,
    user=Depends(get_current_user),
) -> dict:
    """Status aller Benachrichtigungskanaele (verfuegbar? konfiguriert? gesund?)."""
    ...


@router.post("/test")
async def send_test_notification(
    tenant_slug: str,
    channel_key: str = Query(...),
    user=Depends(get_current_user),
) -> dict:
    """Sendet eine Test-Notification ueber einen bestimmten Kanal."""
    ...
```

## 4. Home Assistant Custom Integration Erweiterung

### 4.1 Neue HA Event-Typen

```python
# Ergaenzung in const.py
EVENT_CARE_DUE: Final = f"{DOMAIN}_care_due"
EVENT_SEASONAL: Final = f"{DOMAIN}_seasonal"
EVENT_SENSOR_ALERT: Final = f"{DOMAIN}_sensor_alert"
EVENT_IPM_ALERT: Final = f"{DOMAIN}_ipm_alert"
EVENT_TANK_ALERT: Final = f"{DOMAIN}_tank_alert"
EVENT_HARVEST: Final = f"{DOMAIN}_harvest"
EVENT_TASK_DUE: Final = f"{DOMAIN}_task_due"
EVENT_WEATHER_ALERT: Final = f"{DOMAIN}_weather_alert"
EVENT_PHASE: Final = f"{DOMAIN}_phase"
```

### 4.2 Neue HA Platform: `notify`

Die Kamerplanter HA-Integration registriert einen **Notify-Service**, ueber den HA-Automationen Kamerplanter-Aktionen bestaetigen koennen:

!!! warning "Rangbedingung"
    Der Rueckruf laeuft ueber `POST /{key}/act` und erbt dessen Rangbedingung
    (Abschnitt 7): das Bestaetigen einer Pflegeerinnerung verlangt **lead oder
    grower**. Ein Rueckruf im Namen eines `viewer` wird mit **403** abgewiesen —
    die HA-Automation muss diesen Fall behandeln, statt Erfolg anzunehmen.

```python
# notify.py (neue Platform in der HA-Integration)

class KamerplanterNotifyService(BaseNotificationService):
    """Empfaengt Actionable Notification Responses von der HA Companion App.

    Wenn der Nutzer in der HA-Notification auf 'Erledigt' tippt,
    sendet die Companion App ein Event. Diese Platform faengt es ab
    und ruft den Kamerplanter-Backend-Endpunkt auf, um die
    CareConfirmation (REQ-022) zu erstellen.
    """

    async def async_send_message(self, message: str, **kwargs) -> None:
        """Handle action callback from Companion App."""
        data = kwargs.get("data", {})
        action_id = data.get("action_id")
        notification_key = data.get("notification_key")

        if action_id == "confirm_watering":
            await self._api.async_confirm_care_reminder(
                notification_key=notification_key,
                action="confirmed",
            )
            # Persistent Notification entfernen
            await self.hass.services.async_call(
                "persistent_notification", "dismiss",
                {"notification_id": f"kp_{notification_key}"},
            )
```

### 4.3 Automation Blueprints

Die HA-Integration liefert vorgefertigte **Automation Blueprints** mit:

**Blueprint 1: Pflegeerinnerung an Companion App weiterleiten**
```yaml
# blueprints/automation/kamerplanter/care_notification.yaml
blueprint:
  name: "Kamerplanter: Pflegeerinnerung an Handy senden"
  description: >-
    Leitet Kamerplanter-Pflegeerinnerungen als Push-Notification
    an die Home Assistant Companion App weiter.
  domain: automation
  input:
    notify_service:
      name: Benachrichtigungsdienst
      description: "Welches Geraet soll benachrichtigt werden?"
      selector:
        target:
          entity:
            domain: notify
    urgency_filter:
      name: Mindest-Dringlichkeit
      description: "Nur Notifications ab dieser Dringlichkeit weiterleiten"
      default: "normal"
      selector:
        select:
          options:
            - "low"
            - "normal"
            - "high"
            - "critical"

trigger:
  - platform: event
    event_type: kamerplanter_care_due

condition:
  - condition: template
    value_template: >-
      {{ trigger.event.data.urgency in ['normal', 'high', 'critical']
         if states('input_select.kp_urgency_filter') == 'normal'
         else trigger.event.data.urgency in ['high', 'critical'] }}

action:
  - service: "{{ notify_service }}"
    data:
      title: "{{ trigger.event.data.title }}"
      message: "{{ trigger.event.data.body }}"
      data:
        actions:
          - action: "CONFIRM_KP_{{ trigger.event.data.notification_key }}"
            title: "Erledigt"
          - action: "SNOOZE_KP_{{ trigger.event.data.notification_key }}"
            title: "Spaeter"
        tag: "kp_{{ trigger.event.data.notification_key }}"
        group: "kamerplanter"
        importance: >-
          {{ 'high' if trigger.event.data.urgency in ['high', 'critical'] else 'default' }}
```

**Blueprint 2: Frostwarnung → Gewaechshausheizung einschalten**
```yaml
blueprint:
  name: "Kamerplanter: Frostwarnung → Heizung aktivieren"
  description: >-
    Schaltet bei einer Kamerplanter-Frostwarnung automatisch
    die Gewaechshausheizung ein.
  domain: automation
  input:
    heater_entity:
      name: Heizung
      selector:
        entity:
          domain: [switch, climate]
    target_temp:
      name: Zieltemperatur
      default: 5
      selector:
        number:
          min: 2
          max: 15

trigger:
  - platform: event
    event_type: kamerplanter_weather_alert
    event_data:
      type: "weather.frost"

action:
  - choose:
      - conditions:
          - condition: template
            value_template: "{{ states[heater_entity].domain == 'climate' }}"
        sequence:
          - service: climate.set_temperature
            target:
              entity_id: "{{ heater_entity }}"
            data:
              temperature: "{{ target_temp }}"
      - conditions:
          - condition: template
            value_template: "{{ states[heater_entity].domain == 'switch' }}"
        sequence:
          - service: switch.turn_on
            target:
              entity_id: "{{ heater_entity }}"
```

**Blueprint 3: Morgendliche TTS-Zusammenfassung**
```yaml
blueprint:
  name: "Kamerplanter: Morgendliche Pflegeansage"
  description: >-
    Spricht morgens eine Zusammenfassung der faelligen Pflegeaufgaben
    ueber einen smarten Lautsprecher.
  domain: automation
  input:
    tts_entity:
      name: Lautsprecher
      selector:
        entity:
          domain: media_player
    trigger_time:
      name: Uhrzeit
      default: "07:30:00"
      selector:
        time:

trigger:
  - platform: time
    at: !input trigger_time

condition:
  - condition: state
    entity_id: sensor.kp_tasks_due_today
    state: "> 0"

action:
  - service: tts.speak
    target:
      entity_id: !input tts_entity
    data:
      message: >-
        Guten Morgen! Heute stehen {{ states('sensor.kp_tasks_due_today') }}
        Pflegeaufgaben an.
        {{ state_attr('sensor.kp_tasks_due_today', 'summary') }}
```

### 4.4 Neue HA Sensor-Entities

| Entity | Typ | Beschreibung |
|--------|-----|-------------|
| `sensor.kp_tasks_due_today` | Sensor | Anzahl faelliger Tasks heute |
| `sensor.kp_tasks_overdue` | Sensor | Anzahl ueberfaelliger Tasks |
| `sensor.kp_next_watering` | Sensor | Naechste faellige Pflanze + Zeitpunkt |
| `binary_sensor.kp_care_overdue` | Binary Sensor | True wenn mindestens 1 Task ueberfaellig |

Attribute auf `sensor.kp_tasks_due_today`:
- `summary`: Text-Zusammenfassung ("Monstera giessen, Ficus duengen")
- `plants`: Liste der betroffenen Pflanzen mit Details
- `urgency_counts`: `{"overdue": 2, "due_today": 3, "upcoming": 5}`

### 4.5 Custom Lovelace Card: Pflege-Dashboard

```javascript
// www/kamerplanter-care-card.js
// MUI-inspirierte Karte fuer das HA Dashboard

class KamerplanterCareCard extends HTMLElement {
  /* Zeigt:
   * - Ueberfaellige Aufgaben (rot, oben)
   * - Heute faellig (orange)
   * - Kommende 3 Tage (grau)
   *
   * Jede Zeile: Pflanzenname + Icon + Aufgabentyp + "Erledigt"-Button
   * Erledigt-Button ruft kamerplanter.confirm_care Service auf
   */
}
```

## 5. Frontend-Integration

### 5.1 Notification-Einstellungen (Neue Seite)

**Route:** `/einstellungen/benachrichtigungen`

**Tab in AccountSettingsPage** (erweitert bestehende 5 Tabs um Tab 6: "Benachrichtigungen"):

| Sektion | Inhalt |
|---------|--------|
| **Kanaele** | Toggle pro Kanal (HA, E-Mail, PWA, Apprise). HA-Kanal zeigt Verbindungsstatus. E-Mail: Konto-Adresse schreibgeschuetzt mit Hinweis, wenn unbestaetigt (kein frei editierbarer Empfaenger, 1.2). Apprise-URLs als Textarea. |
| **Zeitplan** | Quiet Hours (Start/Ende), Daily Summary (Zeit + Kanal) |
| **Batching** | Toggle + Zeitfenster (Default 30 Min) |
| **Eskalation** | Toggle fuer Giess-Eskalation + Tage-Konfiguration |
| **Typ-Overrides** | Pro Notification-Typ: Kanal-Auswahl, Quiet-Hours-Override |
| **Test** | "Test-Notification senden"-Button pro Kanal |

### 5.2 In-App Notification Center

**Bell-Icon in der AppBar** mit Badge (ungelesene Count):
- Dropdown/Drawer mit Notification-Liste
- Swipe-to-dismiss oder "Alle gelesen"-Button
- Klick auf Notification navigiert zur relevanten Seite

### 5.3 Erfahrungsstufen-Integration (REQ-021)

| Element | Beginner | Intermediate | Expert |
|---------|----------|-------------|--------|
| Kanal-Konfiguration | Nur HA + E-Mail | Alle Kanaele | Alle + Apprise-URLs |
| Quiet Hours | Default (22-07) | Konfigurierbar | Konfigurierbar |
| Eskalation | Default (an) | Konfigurierbar | Konfigurierbar + Tage |
| Typ-Overrides | Ausgeblendet | Vereinfacht | Vollstaendig |
| Test-Button | Sichtbar | Sichtbar | Sichtbar + Response-Details |

## 6. Konfiguration & Deployment

### 6.1 Settings (Ergaenzung)

```python
class Settings(BaseSettings):
    # REQ-030: Notifications
    ha_url: str | None = None                # Home Assistant URL
    ha_token: str | None = None              # HA Long-Lived Access Token
    vapid_private_key: str | None = None     # VAPID fuer PWA Push
    vapid_public_key: str | None = None
    vapid_contact_email: str | None = None
    notification_quiet_hours_default: str = "22:00-07:00"
    notification_batch_window_minutes: int = 30
    notification_escalation_days: str = "2,4,7"
```

### 6.2 Kubernetes Secrets

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: kamerplanter-notifications
type: Opaque
stringData:
  HA_URL: "http://homeassistant.local:8123"   # Optional
  HA_TOKEN: "your-ha-long-lived-access-token"  # Optional
  VAPID_PRIVATE_KEY: "..."                     # Optional (fuer PWA Push)
  VAPID_PUBLIC_KEY: "..."
```

### 6.3 Feature-Toggle-Logik

```
HA_URL + HA_TOKEN gesetzt?
  ├── Ja → HomeAssistantChannel aktiv (Events, Persistent, Push, TTS)
  └── Nein → HA-Kanal deaktiviert

SMTP konfiguriert (bestehend aus REQ-023)?
  ├── Ja → EmailChannel aktiv
  └── Nein → E-Mail-Kanal deaktiviert

VAPID Keys gesetzt?
  ├── Ja → PwaChannel aktiv
  └── Nein → PWA-Push deaktiviert

Apprise installiert + URLs konfiguriert?
  ├── Ja → AppriseChannel aktiv
  └── Nein → Apprise deaktiviert

Kein Kanal aktiv?
  └── InApp-Notifications als Fallback (Pflege-Dashboard REQ-022)
```

## 7. Authentifizierung & Autorisierung

| Endpoint | Auth | Bemerkung |
|----------|------|-----------|
| `GET /notifications` | JWT + Tenant | Nur eigene Notifications |
| `POST /{key}/read` | JWT + Tenant | Nur eigene |
| `POST /{key}/act` | JWT + Tenant; bestaetigender Zweig zusaetzlich lead/grower | Loest CareConfirmation aus |
| `GET /preferences` | JWT + Tenant | Nur eigene |
| `PUT /preferences` | JWT + Tenant | Nur eigene |
| `GET /channels/status` | JWT + Tenant | — |
| `POST /test` | JWT + Tenant | Rate-Limited (5/Stunde) |

**Rangbedingung des Aktionsknopf-Rueckrufs (`POST /{key}/act`):**

Der Endpunkt hat zwei Wirkungen, und nur eine davon ist rangpflichtig:

- **Per-User-Zustand** (gelesen/bearbeitet stempeln) gehoert dem Adressaten der
  Benachrichtigung. Er bleibt jedem Mitglied offen, unabhaengig von der Rolle —
  auch einem `viewer`. Die Zeile gehoert ihm, nicht dem Mandanten.
- **Der bestaetigende Zweig** — eine `care.*`-Benachrichtigung mit einer
  Bestaetigungs-Aktion (`confirm`, `confirm_watering`, `done`) — legt eine
  `CareConfirmation` und einen `WateringLog` an. Das sind genau die Schreibvorgaenge,
  die `POST /watering-logs` einem `viewer` verweigert. Dieser Zweig verlangt deshalb
  denselben Rang wie die Direktroute: **lead oder grower**
  (`MembershipEngine.can_edit_resource`, REQ-049 §2.3).

Ein Mitglied ohne diesen Rang erhaelt **403** und es wird **nichts** gestempelt. Das
stille Ueberspringen der Bestaetigung waere die schlechtere Variante: die Erinnerung
verschwaende aus dem Ungelesen-Zaehler, waehrend die Pflege nicht dokumentiert ist.
Das Frontend blendet den Knopf fuer diese Aktionen ohne Schreibrecht aus — das ist
Komfort, die Grenze liegt im Backend.

**Aktion eines Rueckrufs (#3397):**

- **Erlaubt** sind die Aktionen, die die Benachrichtigung anbietet (`actions`), dazu immer
  `dismiss` (schliesst sie, ohne etwas zu tun) und bei `care.*` jede Bestaetigungs-Aktion. Alles
  andere wird mit **422** abgewiesen, es wird nichts gestempelt.
- **Gespeichert** wird die Aktion als `acted_action_id` und mit der Benachrichtigung ausgeliefert.
  `null` heisst: noch nichts getan, oder geschlossen, weil die Aufgabe anderswo erledigt wurde. Ein
  spaeteres `dismiss` ersetzt eine gespeicherte Aktion nicht.
- **Nichts zu bestaetigen:** Eine `care.*`-Zeile ohne `plant_key` oder ohne bekannten `reminder_type`
  weist jede Bestaetigungs-Aktion mit **422** ab; `dismiss` bleibt moeglich. `action_id` hat
  hoechstens 64 Zeichen.
- **Bindung an die Aufgabe:** Der optionale Parameter `task_key` nennt `data.task_key` der gezeigten
  Benachrichtigung. Clients senden ihn (Weboberflaeche: ja). Kuendigt die Zeile inzwischen eine andere
  Aufgabe an, aendert der Aufruf nichts und antwortet mit 200 und dem aktuellen Stand.
- **Zusicherung mit `task_key`:** hoechstens eine `CareConfirmation` je Aufgabe, auch bei
  gleichzeitigen Aufrufen und ueber mehrere Zeilen desselben Empfaengers zur selben Aufgabe
  (Tagesversand und Pflanzenzeile). Der Anspruch ist **ein** bedingter Schreibzugriff.
- **Zusicherung ohne `task_key`:** gleichzeitige Aufrufe ebenso; eine Bestaetigung binnen 5 Minuten nach
  der letzten fuer dieselbe Pflanze und denselben Typ gilt als Wiederholung (Home Assistant gibt nach
  30 s auf, keine Erinnerung kehrt in weniger als einem Tag wieder). Danach bestaetigt sie,
  was die Zeile dann ankuendigt.
- **Anderswo erledigt:** Ist die genannte Aufgabe (`data.task_key`) schon abgeschlossen, antwortet der
  Endpunkt mit 200, schliesst die Zeile und legt keine `CareConfirmation` an.
- **Nicht zugesichert:** ein gleichzeitiger Abschluss ueber einen anderen Weg (Pflege-Endpunkt,
  Aufgabenabschluss) und ein Prozessabbruch zwischen Anspruch und Bestaetigung; dann ist die Zeile
  geschlossen, die Aufgabe bleibt offen. Schlaegt die Bestaetigung mit einem Fehler fehl, wird der
  Anspruch zurueckgenommen.

**Gelesen bis faellig (Betreiberentscheidung 2026-12-29, #3397):**

- **Nach dem Bestaetigen** bleibt die Zeile gelesen und bearbeitet und nennt weiter die erledigte Aufgabe,
  auf jedem Weg (Benachrichtigung, Pflege-Dashboard, Giessprotokoll, Aufgabenliste). Die naechste Aufgabe
  wird sofort angelegt, aber noch nicht angekuendigt.
- **Am Faelligkeitstag** (UTC-Kalendertag) uebernimmt die naechste Aufgabe dieselbe Zeile: neuer
  `task_key` und `due_date`, `read_at`, `acted_at` und `acted_action_id` leer, "Erledigt" wieder da,
  Eskalationsstufe 0. Ist sie beim Anlegen schon faellig, geschieht das sofort. Titel, Text und Datum kommen aus
  der Aufgabe, wie sie dann ist; eine inzwischen verschobene oder erledigte Aufgabe und eine entfernte Pflanze
  werden nicht angekuendigt.
- **Zustaendig** ist allein der `NotificationPropagationService` (`announce_due_care_notification`). Ausloeser ist
  der Tagesversand (§3.9), der dafuer alle bis heute faelligen offenen Pflegeaufgaben liest, auch
  ueberfaellige und nicht zugewiesene; die taegliche Aufgabenerzeugung holt eine verlorene Ankuendigung nach.
- **Hoechstens einmal je Faelligkeit:** Wer die Zeile am Faelligkeitstag oder danach liest oder bearbeitet,
  bekommt sie fuer diese Faelligkeit nicht erneut ungelesen. Ein Lesen **vor** dem Faelligkeitstag zaehlt nicht.
  Eine Zeile, ueber die genau diese Aufgabe bestaetigt wurde, wird nicht geoeffnet: Sie ist der Nachweis.
- **Wieder geoeffnete Aufgabe:** Wird eine Aufgabe nach dem Bearbeiten der Zeile wieder geoeffnet (`reopened_at` >
  `acted_at`), kuendigt der naechste Tagesversand sie einmal neu an, und sie ist erneut bestaetigbar. Eine
  Bestaetigung von vor dem Oeffnen zaehlt nicht mehr als Nachweis.
- **Nicht vor der Faelligkeit bestaetigbar:** "Erledigt" steht nur an einer Zeile, deren Aufgabe faellig ist oder
  es vor einer Verschiebung durch Regen war (F-30). `POST /{key}/act` mit einer bestaetigenden Aktion fuer eine
  offene, noch nicht faellige Aufgabe antwortet mit 422 (`reminder_not_due`) und aendert nichts. Grund: Eine
  fruehe Bestaetigung schliesst die Aufgabe nicht, sie waere am Faelligkeitstag ein zweites Mal moeglich.
  `details[].due_date` nennt den Tag; die Weboberflaeche zeigt ihn statt "bitte erneut versuchen" und nimmt den
  Knopf von der Karte.
- **Verschieben im Aufgaben-Editor:** Nennt die Zeile der Pflanze die verschobene Aufgabe, folgt sie sofort: neuer
  Termin, "Erledigt" nur bei Faelligkeit. Lesezustand und Eskalationsstufe bleiben.
  Der Pflege-Endpunkt nimmt vorgezogene Pflege weiter an (201), denn er bezieht sich auf keine Aufgabe.
- **Empfaenger:** Bestaetigt ein Mitglied im Pflege-Dashboard, geht die Zeile auf dieses Mitglied ueber. Am
  Faelligkeitstag bekommt sie ihr Empfaenger, solange er aktives Mitglied des Mandanten ist, sonst die Person, der
  die Aufgabe zugewiesen ist. Ist auch das kein aktives Mitglied, wird nichts geschrieben; das Log nennt je Lauf
  und Mandant die Anzahl. Bestaetigt ein Service-Account (MCP, API-Schluessel), behaelt die Zeile ihren
  Empfaenger; ohne Zeile entsteht keine. Giessprotokoll und Aufgabenliste aendern den Empfaenger nicht.
- **Pflanze ohne Zeile:** Das Bestaetigen im Pflege-Dashboard legt eine bereits gelesene Zeile an, damit die
  Ankuendigung am Faelligkeitstag einen Empfaenger hat. Sie nennt keine Aufgabe und bietet keine Aktion an.
- **Schon ueberfaellig bei der ersten Ankuendigung** (auch nach verkuerztem Intervall): Die Zeile wird ungelesen, beginnt aber auf der
  Eskalationsstufe, die ihrem Alter entspricht (Tag 2, 4, 7). Fuer die Tage davor geht keine Eskalation hinaus;
  noch ausstehende Stufen folgen nach Plan (Betreiberentscheidung 2026-12-29).
- **Fehler:** Scheitert die Ankuendigung einer Aufgabe, wird sie gezaehlt und geloggt; die uebrigen und der
  Tagesversand laufen weiter. Der naechste Lauf holt sie nach.
- **Intervall-Aenderung:** Nennt die Zeile schon die offene Aufgabe, folgt sie deren neuem Termin, und der
  Lesezustand bleibt stehen. Nennt sie noch die erledigte Vorgaengerin, aendert sich an ihr nichts, bis die offene
  Aufgabe faellig ist.

Tagesversand und Propagationspfad schreiben dieselben `data`-Felder (`plant_key`, `reminder_type`,
`task_key`, `due_date`, `action_url`) und dieselben `actions`. Eine Pflegeaufgabe ohne Erinnerungstyp
wird als `care.reminder` ohne Bestaetigungs-Aktion zugestellt, wenn sie zugewiesen ist; zusaetzlich bekommt sie `task.due` (§3.8b).

**HA → Backend Kommunikation:**
Die HA-Integration nutzt den bestehenden **Service Account** (REQ-023 v1.7) oder **API-Key** fuer Rueckkanal-Calls (Actionable Button Callbacks → CareConfirmation). Der Rueckruf aus Abschnitt 4.2 laeuft ueber denselben Endpunkt und unterliegt damit derselben Rangbedingung.

**Aufbewahrung (#3426, NFR-011 R-48).** `retention.purge_notifications` löscht täglich um 05:35 UTC gelesene Benachrichtigungen 90 Tage nach `read_at` und ungelesene 180 Tage nach `created_at`. Eine Löschung darf keine Erinnerung verlieren, wiederholen oder wieder öffnen. Deshalb bleiben (Betreiberentscheidung 2026-12-30), auch wenn die Person den Mandanten verlassen hat:

- die Erinnerungszeile einer Pflanze (`care.<Art>:<Pflanze>`), solange die Pflanze nicht entfernt ist: Die nächste Fälligkeit verwendet sie wieder und findet nur über sie die Empfängerin oder den Empfänger;
- die Zeilen einer Aufgabe (`task.due:<Aufgabe>`, `task.assigned:<Aufgabe>`), solange die Aufgabe nicht abgeschlossen, übersprungen oder fehlgeschlagen ist: Die nächste Änderung legte sie sonst ungelesen neu an.

Ein Rückruf aus Home Assistant zu einer gelöschten Benachrichtigung ergibt `404`. Wird eine abgeschlossene Aufgabe nach dem Löschen ihrer Zeile wieder geöffnet, legt die nächste Änderung eine neue, ungelesene Benachrichtigung an.

## 8. Abhaengigkeiten

**Benoetigt:**
- **REQ-022** v2.4 (Pflegeerinnerungen) — Celery-Tasks als Notification-Quelle
- **REQ-006** v2.7 (Aufgabenplanung) — Task-System als Notification-Quelle
- **REQ-023** v1.7 (Auth) — JWT + Service Accounts fuer HA-Rueckkanal
- **REQ-024** v1.3 (Mandantenverwaltung) — Tenant-Scoping

**Stark integriert:**
- **REQ-018** v1.0 (Umgebungssteuerung) — HA-Client wird erweitert, Sensor/Aktor-Alerts als Notifications
- **REQ-005** (Sensorik) — Sensor-Alarme als Notification-Quelle
- **REQ-010** v1.0 (IPM) — IPM-Alerts als Notification-Quelle
- **REQ-014** v1.4 (Tankmanagement) — Tank-Alarme als Notification-Quelle

**Optional (Synergie):**
- **REQ-007** v1.0 (Ernte) — Ernte-Bereitschafts-Notifications
- **REQ-003** (Phasen) — Phasen-Transitions als Notifications
- **REQ-029** (Bilderkennung) — Krankheitsdiagnose-Ergebnis als Notification

**Systemabhaengigkeiten:**
- ArangoDB (Notification + Preference Persistenz)
- Redis (Dedup, Rate-Limiting, Batching-Queue, Quiet-Hours-Queue)
- Celery (Scheduled Dispatch, Eskalation, Daily Summary, Email Digest)
- httpx (HA REST API Calls)
- Pillow (optional, fuer Notification-Bilder)

**Optionale Abhaengigkeiten:**
- `apprise` (pip install apprise) — Fuer Apprise-Kanal
- `pywebpush` (pip install pywebpush) — Fuer PWA Push
- Home Assistant Instanz mit Long-Lived Access Token

**Wird benoetigt von:**
- Keine bestehende REQ haengt von REQ-030 ab

## 9. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **INotificationChannel Interface** implementiert
- [ ] **HomeAssistantChannel:** Events, Persistent Notifications, Mobile Push, TTS
- [ ] **EmailChannel:** Einzel-Mail und Daily Digest
- [x] **EmailChannel (Q-O4, #1885, 1.2):** sendet nur an die verifizierte Konto-Adresse; eine per Link bestätigte abweichende Benachrichtigungs-Adresse ist nicht implementiert
- [ ] **PwaChannel:** Web Push via Service Worker + VAPID
- [ ] **AppriseChannel:** 100+ Dienste via Apprise-URLs
- [ ] **InAppChannel:** Fallback wenn kein externer Kanal aktiv
- [ ] **NotificationEngine:** Routing, Batching, Quiet Hours, Dedup, Eskalation
- [ ] **Celery Tasks:** dispatch_due_care (06:05; mit morgendlicher Kette nach der Verschiebung, spaetestens 06:25, REQ-037 §3.3), escalate_overdue (12:00), daily_summary (06:30, mit Kette direkt nach dem Versand), email_digests (07:00)
- [x] **Fällige Aufgaben (§3.8b, #3473):** genau ein `task.due` je Aufgabe und Empfänger am Fälligkeitstag, auf jedem Weg, auf dem eine Aufgabe entsteht
- [ ] **HA Client Erweiterung:** fire_event, create_persistent_notification, call_service, dismiss
- [ ] **HA Custom Integration:** Neue Event-Typen, Sensor-Entities (tasks_due_today, tasks_overdue, next_watering, care_overdue)
- [ ] **HA Automation Blueprints:** Care Push, Frostwarnung→Heizung, TTS-Zusammenfassung
- [ ] **HA Lovelace Card:** kamerplanter-care-card mit Erledigt-Button
- [ ] **Frontend:** Notification-Tab in Einstellungen, Bell-Icon mit Badge, In-App Notification Center
- [ ] **REST-Endpunkte:** list, read, act, preferences, channel-status, test
- [ ] **i18n:** Alle Texte in DE und EN
- [ ] **Feature-Toggles:** Jeder Kanal unabhaengig aktivierbar, App funktioniert ohne jeden Kanal
- [ ] **Testabdeckung:** Unit-Tests fuer alle Channels (gemockt), Engine, Celery Tasks

### Testszenarien:

**Szenario 1: HA Push — Giess-Erinnerung mit Actionable Button**
```
GIVEN: Nutzer hat HA-Kanal aktiviert mit mobile_push=true und actionable_buttons=true
  AND: REQ-022 hat 3 faellige Giess-Tasks generiert
WHEN: Celery dispatch_due_care laeuft um 06:05
THEN:
  - HA Event 'kamerplanter_care_due' wird gefeuert
  - Persistent Notification im HA-Frontend erscheint
  - Mobile Push auf Companion App: "3 Pflanzen giessen heute"
    mit Buttons "Erledigt" und "Spaeter"
  - Nutzer tippt "Erledigt" → CareConfirmation wird erstellt (REQ-022)
  - Persistent Notification wird entfernt
```

**Szenario 2: HA TTS — Morgendliche Ansage**
```
GIVEN: Nutzer hat tts_enabled=true, tts_entity_id="media_player.kueche"
  AND: Daily Summary um 07:00 konfiguriert
WHEN: Celery daily_summary laeuft
THEN:
  - HA Service tts.speak wird aufgerufen
  - Lautsprecher sagt: "Guten Morgen! Heute stehen 5 Pflegeaufgaben an:
    Monstera, Ficus und Basilikum giessen. Calathea Schaedlingskontrolle.
    Orchidee umtopfen."
```

**Szenario 3: Eskalation — Vergessene Giess-Erinnerung**
```
GIVEN: Giess-Erinnerung fuer Monstera am 19.03. gesendet, nicht bestaetigt
WHEN: Celery escalate_overdue laeuft am 21.03. (Tag +2)
THEN:
  - Neue Notification: "UEBERFAELLIG: Monstera giessen (seit 2 Tagen!)"
  - Dringlichkeit: HIGH
  - HA Event mit urgency=high
WHEN: Immer noch nicht bestaetigt am 23.03. (Tag +4)
THEN:
  - Erneute Notification: Dringlichkeit CRITICAL
WHEN: Immer noch nicht bestaetigt am 26.03. (Tag +7)
THEN:
  - Letzte Warnung, danach keine weiteren Eskalationen
```

**Szenario 4: Frostwarnung → HA Automation**
```
GIVEN: REQ-005 Wetter-Integration erkennt Frost fuer morgen Nacht (-3°C)
  AND: HA Blueprint "Frostwarnung → Heizung" ist konfiguriert
WHEN: Kamerplanter sendet Event 'kamerplanter_weather_alert' mit type='weather.frost'
THEN:
  - HA Automation triggert
  - Gewaechshausheizung wird auf 5°C eingestellt
  - Nutzer erhaelt Push: "Frostwarnung morgen Nacht: -3°C erwartet"
  - Quiet Hours werden ignoriert (ignore_quiet_hours=true)
```

**Szenario 5: E-Mail Daily Digest**
```
GIVEN: Nutzer hat email.digest_mode="daily", email.digest_time="07:00"
  AND: 6 Notifications seit gestern gesammelt
WHEN: Celery email_digests laeuft um 07:00
THEN:
  - Eine zusammengefasste E-Mail wird gesendet
  - Betreff: "Kamerplanter: 6 Pflegeaufgaben heute"
  - Inhalt: Gruppiert nach Typ (Giessen, Duengen, etc.)
```

**Szenario 6: Quiet Hours**
```
GIVEN: Quiet Hours 22:00–07:00 konfiguriert
WHEN: Notification um 23:30 generiert wird (z.B. vorgezogene Celery-Task)
THEN:
  - Notification wird NICHT sofort gesendet
  - Eingereiht in Morning-Queue
  - Zustellung um 07:00 zusammen mit Daily Summary
ABER: sensor.alert mit ignore_quiet_hours=true wird sofort gesendet
```

**Szenario 7: Kein Kanal konfiguriert — Fallback**
```
GIVEN: Nutzer hat keine Kanaele aktiviert (weder HA noch E-Mail noch PWA)
WHEN: Pflegeerinnerung wird faellig
THEN:
  - InApp-Notification wird erstellt (notification in DB)
  - Bell-Icon im Frontend zeigt Badge
  - Pflege-Dashboard (REQ-022) zeigt Tasks wie bisher
  - Keine externe Zustellung — App funktioniert vollstaendig
```

**Szenario 8: HA Lovelace Care Card**
```
GIVEN: kamerplanter-care-card.js ist im HA Dashboard eingebunden
WHEN: Dashboard wird geoeffnet
THEN:
  - Karte zeigt:
    - 2 ueberfaellige Tasks (rot, oben)
    - 3 heute faellige Tasks (orange)
    - 5 kommende Tasks (grau)
  - Jede Zeile: Pflanzen-Icon + Name + Aufgabe + "Erledigt"-Button
  - Klick auf "Erledigt" → kamerplanter.confirm_care Service → Task bestaetigt
  - Karte aktualisiert sich automatisch (Coordinator Refresh)
```

**Szenario 9: Batching**
```
GIVEN: Batching aktiviert mit window_minutes=30
  AND: Um 06:05 werden 8 Giess-Erinnerungen generiert
WHEN: NotificationEngine verarbeitet die 8 Notifications
THEN:
  - Nicht 8 einzelne Pushes, sondern 1 Zusammenfassung ohne Bestaetigungs-Aktion:
    "Pflege-Zusammenfassung (8 Aufgaben)", eine Zeile je Pflanze
  - HA Event 'kamerplanter_care_summary' enthaelt alle 8 plant_keys und notification_keys
  - E-Mail enthaelt alle 8 in einer Mail
```

**Szenario 10: Apprise — Telegram**
```
GIVEN: Nutzer hat Apprise-URL "tgram://bottoken/chatid" konfiguriert
WHEN: Giess-Erinnerung wird faellig
THEN:
  - Apprise sendet Telegram-Nachricht an den konfigurierten Chat
  - Inhalt: "Kamerplanter: 3 Pflanzen giessen heute\n- Monstera\n- Ficus\n- Basilikum"
  - Dringlichkeit wird auf Telegram-Prioritaet gemappt
```

---

**Hinweise fuer RAG-Integration:**
- Keywords: Benachrichtigung, Notification, Push, Home Assistant, HA Events, TTS, Companion App, Actionable Notification, E-Mail Digest, Apprise, PWA Push, Eskalation, Quiet Hours, Batching
- Fachbegriffe: INotificationChannel, Adapter-Pattern, Dedup, Escalation, Persistent Notification, Automation Blueprint, Lovelace Card, VAPID, Service Worker
- Verknuepfung: Baut auf REQ-022 (Celery-Tasks) auf, nutzt REQ-018 (HA-Client), erweitert HA Custom Integration, synergiert mit REQ-005/REQ-010/REQ-014
