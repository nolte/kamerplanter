---
id: F-47
title: Mastodon-Konto verknüpfen
status: draft
roadmap_item: R-25
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
---

## Description

Nach F-46 kann Kamerplanter die Erlaubnis eines fremden Dienstes sicher
aufbewahren, aber es gibt noch keinen Weg, eine solche Erlaubnis von einem
Mastodon-Server zu bekommen.

Nach dieser Änderung kann ein Gärtner das Mastodon-Konto seiner Pflanze
verknüpfen: Er nennt den Server, wird dorthin weitergeleitet, stimmt dort zu
und kehrt zurück. Kamerplanter bittet nur um das Nötigste — Beiträge und
Fotos veröffentlichen, nicht lesen, nicht folgen — und sieht das Passwort
nie. Die Rückkehr gilt nur in dem Browser, in dem die Verknüpfung begonnen
wurde, und nur einmal. Erst wenn die Person, die begonnen hat, Konto und
Server bestätigt, ist die Verknüpfung aktiv. Vor dem ersten Verknüpfen fragt
Kamerplanter nach dem Einverständnis, Beiträge an einen fremden Anbieter zu
senden. Wer trennt, widerruft die Erlaubnis auch beim Server.

Dieses Feature liefert den Ablauf im Hintergrund; die Bildschirme dazu
kommen mit F-48.

## Acceptance criteria

- [ ] **acceptance-1** Kamerplanter bittet beim Verknüpfen nur um die Rechte, ein Konto zu erkennen sowie Beiträge und Bilder zu veröffentlichen — nie um Lesen, Folgen oder Verwalten. Je Mastodon-Server gibt es genau eine Anmeldung von Kamerplanter mit eigener Rückkehradresse (PS-MAS-012, PS-MAS-021, PS-MAS-026).
- [ ] **acceptance-2** Die Rückkehr vom Mastodon-Server wird nur in der Browser-Sitzung angenommen, die die Verknüpfung begonnen hat, und nur einmal. Dabei werden Rolle, Einverständnis, Profil und Sperren erneut geprüft, und die Antwort ist immer eine Weiterleitung in die App ohne Erlaubnis oder Code in der Adresse (PS-SEC-001, PS-SEC-016).
- [ ] **acceptance-3** Eine neue Verknüpfung wartet, bis die Person, die sie begonnen hat, Konto und Server bestätigt; niemand sonst kann bestätigen. Ist das Konto nicht als „automatisch“ gekennzeichnet, wartet die Verknüpfung auf die Kennzeichnung oder auf die Wahl, nur selbst zu posten (PS-SEC-016, PS-MAS-022, PS-MAS-025).
- [ ] **acceptance-4** Vor dem ersten Verknüpfen ist das Einverständnis zum Senden an einen fremden Anbieter nötig. Wird es zurückgezogen, werden die eigenen Verknüpfungen für Pflanzen getrennt; eine selbst angelegte Verknüpfung des ganzen Gartens pausiert, und die übrigen Leitungen werden benachrichtigt (PS-PRI-050, PS-PRI-054).
- [ ] **acceptance-5** Trennen widerruft die Erlaubnis auch beim Mastodon-Server — auch dann, wenn der Betreiber das Veröffentlichen angehalten hat. Ist der Server nicht erreichbar, wird lokal trotzdem getrennt, mit dem Hinweis, wie sich die Erlaubnis in Mastodon von Hand widerrufen lässt (PS-MAS-024, PS-SEC-012).
- [ ] **acceptance-6** Verlässt die Person, die verknüpft hat, den Garten oder verliert sie die Gärtner-Rolle, pausiert die Verknüpfung sofort; wartende Beiträge bleiben liegen, und die Leitung wird benachrichtigt (PS-SEC-036).
- [ ] **acceptance-7** Verknüpfen ist je Person und je Garten begrenzt. Angaben, die der Mastodon-Server liefert, gelten als Daten: Sie werden nie als Formatierung dargestellt und auf plausible Werte begrenzt. Für Cannabis-Pflanzen und im einfachen Betriebsmodus ist das Verknüpfen gesperrt (PS-SEC-037, PS-SEC-006, PS-SEC-038, PS-PRI-040, PS-SEC-033).

## Test hooks

- **acceptance-1** — integration test against the Mastodon mock after PS-ACC-040 (`authorization_url` with `scope = "read:accounts write:statuses write:media"`, `redirect_uri` carrying the provider-app key, PKCE S256); second connect to the same server reuses the app registration; a callback on another app's path is refused — pending
- **acceptance-2** — integration tests after PS-ACC-041 (302 without token or code, cookie deleted, second call with the same state refused) and PS-ACC-052 (no cookie or foreign cookie → `result=state_invalid`, no token exchange; role lowered between connect and callback → `result=forbidden`); test that the Redis key is `sha256(state)` for `purpose = social_connect` and that the login flow's keys are unchanged — pending
- **acceptance-3** — integration tests: connection is `pending_confirmation` after the callback; confirm by another lead 403 `connection.not_initiator`; `bot = false` → `pending` with `bot_flag_required` and `verify` after the flag → `active` (PS-ACC-042); choice `manual_only` → `active`, automatic modes act as "erst fragen" — pending
- **acceptance-4** — integration tests after PS-ACC-035 (no consent → 403 `social.consent_required`; withdrawal → identity connections revoked, mock received `POST /oauth/revoke`); tenant connection of the withdrawing lead → `paused(owner_withdrew_consent)` and a notification to the other leads — pending
- **acceptance-5** — integration tests after PS-ACC-044 (mock receives revoke with client id, client secret and token; record `revoked`) and PS-ACC-084 (revoke reaches the mock while `SOCIAL_PUBLISHING_PAUSED`); mock unreachable → local `revoked` with `remote_revoke_failed` — pending
- **acceptance-6** — integration test after PS-ACC-068 (member removed → `paused(owner_left)`, due post not sent, notification `social.connection_owner_left`); same for a role change below grower — pending
- **acceptance-7** — integration tests after PS-ACC-082, first half (sixth new server of a day in one tenant → 429 without an outgoing call; eleventh connect of one person in an hour → 429), PS-ACC-081, first half (`javascript:` URL dropped, capabilities clamped), PS-ACC-009 (Cannabis → 422) and PS-ACC-059 (light mode → 403 `social.light_mode`) — pending

## Consistency notes

Konsistenzlauf steht aus.

**Abhängigkeiten und Reihenfolge.** Nach F-46 (Aufbewahrung der Erlaubnis,
Schnittstelle, Test-Dienst). Vor F-48 (Bildschirme) und F-50 (Senden).

**Vorhandener Zustandsspeicher.** Der Speicher für die Anmeldung über fremde
Anbieter legt seinen Zustand unter dem rohen `state` ab
(`src/backend/app/data_access/external/redis_oauth_state.py:27-29`,
Schlüssel `kp:oauth:state:{state}`). REQ-055 verlangt für das Verknüpfen den
Hash des `state` als Schlüssel (PS-MAS-020). Das Feature ergänzt eine
gehashte Variante für das Verknüpfen und lässt die Anmeldung unberührt; ein
Test hält fest, dass sich an den Schlüsseln der Anmeldung nichts ändert.

**Eigene Routen.** Das Verknüpfen nutzt das Muster der vorhandenen
Anmeldung, aber eigene Routen: Die Rückkehr der Anmeldung setzt
Sitzungs-Cookies, die Rückkehr des Verknüpfens nicht (PS-MAS-020). Die
Rückkehr-Route ist nicht an einen Garten gebunden; der Garten steht im
Zustand. Sie bleibt auch bei abgeschalteter Funktion erreichbar und
antwortet dann mit einer abweisenden Weiterleitung (REQ-055 §27).

**Kennzeichen „automatisch“ setzen.** Die Wahl „Kamerplanter soll das für
mich einstellen“ braucht ein zusätzliches Recht und damit eine zweite
Zustimmung beim Mastodon-Server; das neue Recht ersetzt die alte Erlaubnis,
die widerrufen wird (PS-SEC-040). Der Weg gehört zu `acceptance-3`; die
vollständige Übertragung des Profils nach Mastodon bleibt in R-26.

**Zustandsmeldungen.** Die Benachrichtigungen dieses Features (Leitung bei
Austritt, übrige Leitungen bei zurückgezogenem Einverständnis) sind neue
Benachrichtigungstypen nach REQ-030.

**Gelesen, nicht geprüft.** Ob ein Mastodon-Server den Zustimmungsdialog bei
bereits erlaubter App überspringt und ab welcher Version er PKCE kennt
(REQ-055 O-02, Verifikationsaufgabe der Umsetzung); ob der Hook am Ende
einer Mitgliedschaft alle drei Wege (Austritt, Entfernung, Rollenwechsel)
an einer Stelle sieht.

## Risks

- Sieben Kriterien an der oberen Grenze; der Ablauf ist sicherheitskritisch (der kritische Befund S-001 des Security-Reviews liegt hier). Ein Zerlegen würde die Sitzungsbindung von der Bestätigung trennen, die zusammen erst schützen.
- Die Sitzungsbindung hängt an einem Cookie, das die Rückkehr aus einem anderen Ursprung überleben muss; Browser mit strengen Einstellungen können es verwerfen. Dann endet der Versuch sauber mit „bitte erneut verknüpfen“, nicht mit einer halben Verknüpfung.
- Das Erkennen einer Sperre beim Mastodon-Server stützt sich auf Fehlertexte und ist eine Heuristik (O-02).
- Die Prüfungen laufen gegen einen nachgebauten Server; Abweichungen echter Server zeigen sich erst im Betrieb.

## References

- REQ-055 v1.6 §13.2, §13.3, §17.6, §18, §23.5, §27; Issue #2140 (Umfeld); Roadmap-Eintrag R-25
