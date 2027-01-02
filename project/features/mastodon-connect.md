---
id: F-47
title: Mastodon-Konto verknüpfen
status: ready
roadmap_item: R-25
sprint: 16
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: overlap
    target: F-46
    resolution: proceed
    evidence: F-47 acceptance-5 and F-46 acceptance-5 both check the disconnect after PS-MAS-024 / PS-ACC-044 (REQ-055:1795).
    rationale: Split as recorded for F-46. Paragraph in '## Consistency notes'.
  - kind: overlap
    target: F-49
    resolution: proceed
    evidence: F-47 acceptance-5 ('auch dann, wenn der Betreiber das Veröffentlichen angehalten hat', hook PS-ACC-084) and F-49 acceptance-3 ('Trennen von Konten … laufen weiter', hook PS-ACC-084) ran the same test. The switch SOCIAL_PUBLISHING_PAUSED arrives with F-49 (sprint 17).
    rationale: Not testable in sprint 16; the clause was dropped here, F-49 acceptance-3 carries it. Paragraph in '## Consistency notes'.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:731
    resolution: proceed
    evidence: 'PS-MAS-021: write:accounts ''nur auf Nutzerwunsch … als zweiter Consent-Schritt''; never read, follow, push, admin:*. acceptance-1 said ''nie um Lesen, Folgen oder Verwalten'', while F-48 acceptance-2 offers ''Kamerplanter soll das für mich einstellen'' via write:accounts (PS-SEC-040 :1012).'
    rationale: acceptance-1 contradicted acceptance-3; reworded.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:733
    resolution: proceed
    evidence: 'PS-MAS-022: the bot-flag blocker applies when ''scope = identity oder irgendeine auto/digest-Regel'' and under SOCIAL_REQUIRE_BOT_FLAG (:1383). acceptance-3 stated it unconditionally.'
    rationale: A garden-wide account without automatic rules does not wait; condition named.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1008
    resolution: proceed
    evidence: 'PS-SEC-036: ''betroffene Posts bleiben queued''. acceptance-6 repeated it, the hook said ''due post not sent''; social_posts arrives with F-50.'
    rationale: Not testable in sprint 16; moved to F-50.
  - kind: prior-art
    target: src/backend/app/data_access/external/redis_oauth_state.py:27
    resolution: proceed
    evidence: 'save_state uses the passed string as key suffix (:27-29, prefix kp:oauth:state: at :11); get_and_delete is GET plus DEL in one pipeline (:32-43). The login callback checks provider_slug only (auth_service.py:1711-1719); abandon_oauth_state deletes any supplied key (:1705-1709, called from auth/router.py:686). A purpose field already exists in the step-up variant (:1773-1787).'
    rationale: '''Hashed variant, login untouched'' is feasible as written; the social entry needs a purpose check on take and no provider_slug of a sign-in provider.'
  - kind: prior-art
    target: src/backend/app/domain/engines/consent_engine.py:65
    resolution: proceed
    evidence: No purpose social_publishing in app/ (catalogue PURPOSES at :65). ConsentGuard.require_consent is generic (consent_guard.py:50-53) and raises CONSENT_REQUIRED 403 (exceptions.py:1171-1185). revoke_consent has no follow-up action (privacy_service.py:1970-1996).
    rationale: Purpose and a withdrawal hook are new; the hook now expects the existing CONSENT_REQUIRED with the purpose instead of a new code.
  - kind: prior-art
    target: src/backend/app/domain/services/tenant_service.py:3831
    resolution: proceed
    evidence: _end_membership (:3831-3839) runs after every membership delete (:3331, :3521, :3804, :3828, :4542). A role change does not delete the membership (change_member_role :3547) and does not pass through it.
    rationale: 'Answers the feature''s open point: two hook points, not one — _end_membership and the role-change paths.'
  - kind: prior-art
    target: src/backend/app/common/auth.py:644
    resolution: proceed
    evidence: refuse_in_light_mode exists (:644), written for credentials and tokens (#1844); PS-SEC-033 (REQ-055:1137) reuses the name for all /social write routes.
    rationale: Reusable; whether it answers 403 social.light_mode as the hook expects is unestablished.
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

- [ ] **acceptance-1** Kamerplanter bittet beim Verknüpfen nur um die Rechte, ein Konto zu erkennen sowie Beiträge und Bilder zu veröffentlichen. Das Recht, Name, Beschreibung und Kennzeichnung des Kontos zu ändern, erbittet es nur auf ausdrücklichen Wunsch in einem zweiten Zustimmungsschritt — nie Lesen, Folgen, Benachrichtigungen oder Verwaltungsrechte. Je Mastodon-Server gibt es genau eine Anmeldung von Kamerplanter mit eigener Rückkehradresse (PS-MAS-012, PS-MAS-021, PS-MAS-026).
- [ ] **acceptance-2** Die Rückkehr vom Mastodon-Server wird nur in der Browser-Sitzung angenommen, die die Verknüpfung begonnen hat, und nur einmal. Dabei werden Rolle, Einverständnis, Profil und Sperren erneut geprüft, und die Antwort ist immer eine Weiterleitung in die App ohne Erlaubnis oder Code in der Adresse (PS-SEC-001, PS-SEC-016).
- [ ] **acceptance-3** Eine neue Verknüpfung wartet, bis die Person, die sie begonnen hat, Konto und Server bestätigt; niemand sonst kann bestätigen. Ist das Konto einer Pflanze — oder ein Konto des Gartens mit automatischen Regeln — nicht als „automatisch“ gekennzeichnet, wartet die Verknüpfung auf die Kennzeichnung oder auf die Wahl, nur selbst zu posten (PS-SEC-016, PS-MAS-022, PS-MAS-025).
- [ ] **acceptance-4** Vor dem ersten Verknüpfen ist das Einverständnis zum Senden an einen fremden Anbieter nötig. Wird es zurückgezogen, werden die eigenen Verknüpfungen für Pflanzen getrennt; eine selbst angelegte Verknüpfung des ganzen Gartens pausiert, und die übrigen Leitungen werden benachrichtigt (PS-PRI-050, PS-PRI-054).
- [ ] **acceptance-5** Trennen widerruft die Erlaubnis auch beim Mastodon-Server. Ist der Server nicht erreichbar, wird lokal trotzdem getrennt, mit dem Hinweis, wie sich die Erlaubnis in Mastodon von Hand widerrufen lässt (PS-MAS-024).
- [ ] **acceptance-6** Verlässt die Person, die verknüpft hat, den Garten oder verliert sie die Gärtner-Rolle, pausiert die Verknüpfung sofort, und die Leitung wird benachrichtigt (PS-SEC-036).
- [ ] **acceptance-7** Verknüpfen ist je Person und je Garten begrenzt. Angaben, die der Mastodon-Server liefert, gelten als Daten: Sie werden nie als Formatierung dargestellt und auf plausible Werte begrenzt. Für Cannabis-Pflanzen und im einfachen Betriebsmodus ist das Verknüpfen gesperrt (PS-SEC-037, PS-SEC-006, PS-SEC-038, PS-PRI-040, PS-SEC-033).

## Test hooks

- **acceptance-1** — integration test against the Mastodon mock after PS-ACC-040 (`authorization_url` with `scope = "read:accounts write:statuses write:media"`, `redirect_uri` carrying the provider-app key, PKCE S256); second connect to the same server reuses the app registration; a callback on another app's path is refused — pending
- **acceptance-2** — integration tests after PS-ACC-041 (302 without token or code, cookie deleted, second call with the same state refused) and PS-ACC-052 (no cookie or foreign cookie → `result=state_invalid`, no token exchange; role lowered between connect and callback → `result=forbidden`); test that the Redis key is `sha256(state)` for `purpose = social_connect` and that the login flow's keys are unchanged — pending
- **acceptance-3** — integration tests: connection is `pending_confirmation` after the callback; confirm by another lead 403 `connection.not_initiator`; `bot = false` on an identity connection → `pending` with `bot_flag_required` and `POST …/connections/{key}/verify` after the flag → `active` (PS-ACC-042); a tenant connection without automatic rules does not wait; with `SOCIAL_REQUIRE_BOT_FLAG=false` no connection waits; choice `manual_only` → `active`, automatic modes act as "erst fragen" — pending
- **acceptance-4** — integration tests after PS-ACC-035 (no consent → 403 `CONSENT_REQUIRED` with `details[0].purpose = social_publishing`, the existing consent-guard answer; withdrawal → identity connections revoked, mock received `POST /oauth/revoke`); tenant connection of the withdrawing lead → `paused(owner_withdrew_consent)` and a notification to the other leads — pending
- **acceptance-5** — integration tests after PS-ACC-044 (mock receives revoke with client id, client secret and token; record `revoked`); mock unreachable → local `revoked` with `remote_revoke_failed` — pending
- **acceptance-6** — integration test after PS-ACC-068 (member removed → `paused(owner_left)`, notification `social.connection_owner_left`) through `_end_membership`; same for a role change below grower through the role-change path — pending
- **acceptance-7** — integration tests after PS-ACC-082, first half (sixth new server of a day in one tenant → 429 without an outgoing call; eleventh connect of one person in an hour → 429), PS-ACC-081, first half (`javascript:` URL dropped, capabilities clamped), PS-ACC-009 (Cannabis → 422) and PS-ACC-059 (light mode → 403 `social.light_mode`) — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: zwei Überschneidungen, beide mit `proceed`
begründet (die zwei folgenden Absätze); nichts blockiert `ready`.

**Überschneidung mit F-46 (proceed).** Beide prüfen das Trennen nach
PS-MAS-024. F-46 besitzt das lokale Vernichten der Erlaubnis, den Datensatz
mit seiner Frist und den Widerruf-Aufruf an der Schnittstelle gegen den
Test-Dienst. F-47 besitzt die Widerruf-Anfrage an den Mastodon-Server und den
Fall, dass der Server nicht erreichbar ist.

**Überschneidung mit F-49 (proceed).** Dass das Trennen auch bei angehaltenem
Veröffentlichen weiterläuft, prüft F-49 `acceptance-3` (PS-ACC-084). Den
Schalter dafür gibt es erst mit F-49 in Sprint 17; der Halbsatz stand hier
und ist gestrichen. Ebenso gestrichen ist „wartende Beiträge bleiben liegen“
in `acceptance-6`: Beiträge gibt es erst mit F-50.

**Aus dem Review von F-46 (2027-01-02).** Der Zustand des Verknüpfens muss
Geltung (`scope`), Profil, Garten, Person und Server tragen, und die Rückkehr
darf nur diese Werte verwenden. `SocialConnectionService.link()` prüft Rechte
und Besitz selbst, kann aber nicht wissen, was `authorize_link()` gefragt
wurde: Ein Step-up für den ganzen Garten ist dort schon vorbei. Außerdem kann
die Registrierung bei einem Server fehlen: Der nächtliche Lauf entfernt sie
nach 30 Tagen ohne Verbindung, im Grenzfall auch während jemand gerade
zustimmt. Dann registriert sich Kamerplanter neu, und der Versuch beginnt von
vorn.

**Rückkehr-Route.** Die Rückkehr vom Mastodon-Server leitet in die App auf
`…/social/connections/{key}?result=…` (REQ-055 §23.5). F-48 liefert genau
diese Route der App; die Liste der Konten unter `/social/konten` (§25.2) ist
eine andere Seite. Dieses Feature landet vor F-48 und sendet die
Weiterleitung schon.

**Zustandsspeicher, bestätigt.** Die gehashte Variante ist wie geplant
machbar. Der Eintrag für das Verknüpfen braucht eine Prüfung des Zwecks beim
Abholen und darf nicht den Namen eines Anmelde-Anbieters tragen, weil die
Anmeldung nur diesen prüft
(`src/backend/app/domain/services/auth_service.py:1711-1719`). Ein Feld für
den Zweck gibt es in der Variante für die Anmeldebestätigung schon
(`:1773-1787`).

**Einverständnis.** Den Zweck `social_publishing` gibt es im Code nicht
(Katalog in `src/backend/app/domain/engines/consent_engine.py:65`); die
Wache ist allgemein und antwortet mit 403 `CONSENT_REQUIRED`
(`src/backend/app/domain/guards/consent_guard.py:50-53`). Der Test-Hook
erwartet diese vorhandene Antwort mit dem Zweck, keinen neuen Code. Der
Widerruf eines Einverständnisses hat heute keine Folgeaktion
(`privacy_service.py:1970-1996`); die ist neu.

**Ende einer Mitgliedschaft: zwei Stellen.** Austritt und Entfernung laufen
über eine gemeinsame Stelle
(`src/backend/app/domain/services/tenant_service.py:3831-3839`), ein
Rollenwechsel nicht (`:3547`). `acceptance-6` hängt deshalb an zwei Stellen.

**Einfacher Betriebsmodus.** `refuse_in_light_mode` gibt es
(`src/backend/app/common/auth.py:644`) und ist wiederverwendbar.

**Bestätigen der Kennzeichnung.** Die Route `…/connections/{key}/verify`
gehört zu `acceptance-3`; Pausieren und Fortsetzen gehören zu F-46.

**Vom Lauf nicht geprüft.** `OAuthEngine` (PKCE, Discovery), die beiden
Rückkehr-Pfade der Anmeldung im Detail, die Benachrichtigungstypen nach
REQ-030 im Code, der Text von REQ-025 zu `social_publishing`.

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
(REQ-055 O-02, Verifikationsaufgabe der Umsetzung); ob die
Antwort im einfachen Betriebsmodus den im Test-Hook erwarteten Code trägt.

## Risks

- Sieben Kriterien an der oberen Grenze; der Ablauf ist sicherheitskritisch (der kritische Befund S-001 des Security-Reviews liegt hier). Ein Zerlegen würde die Sitzungsbindung von der Bestätigung trennen, die zusammen erst schützen.
- Die Sitzungsbindung hängt an einem Cookie, das die Rückkehr aus einem anderen Ursprung überleben muss; Browser mit strengen Einstellungen können es verwerfen. Dann endet der Versuch sauber mit „bitte erneut verknüpfen“, nicht mit einer halben Verknüpfung.
- Das Erkennen einer Sperre beim Mastodon-Server stützt sich auf Fehlertexte und ist eine Heuristik (O-02).
- Die Prüfungen laufen gegen einen nachgebauten Server; Abweichungen echter Server zeigen sich erst im Betrieb.

## References

- REQ-055 v1.6 §13.2, §13.3, §17.6, §18, §23.5, §27; Issue #2140 (Umfeld); Roadmap-Eintrag R-25
