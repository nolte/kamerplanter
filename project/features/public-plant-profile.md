---
id: F-42
title: Öffentliches Profil unter /p/{slug}
status: in_progress
roadmap_item: R-24
sprint: 14
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@d9f59b2fc
  findings:
  - kind: prior-art
    target: src/backend/app/common/log_privacy.py
    resolution: proceed
    evidence: log_privacy.py:498-521 loggable_path replaces every non-literal segment with {} and the query with ?<redacted>; nginx.conf:25-30 logs any non-file path as /<spa-route>; guard test_nginx_access_log_is_redacted.py
    rationale: The log half of acceptance-2 already holds structurally ({slug}~{token} is one segment); the hook is a regression assertion through these two, not a new Uvicorn format.
  - kind: prior-art
    target: src/backend/app/api/v1/auth/router.py
    resolution: proceed
    evidence: auth/router.py:67-103 key is the resolved client address, :141 shared limiter; no /64 grouping anywhere in app/
    rationale: Per-sender limits reuse the limiter; IPv6 /64 grouping and the global budget are new work.
  - kind: prior-art
    target: src/frontend/nginx.conf
    resolution: proceed
    evidence: nginx.conf:76-77 'location /' serves the SPA, :83-84 only /api/ reaches the backend; AppRoutes.tsx:158, :185 routes outside ProtectedRoute (gate at :300)
    rationale: The SPA route /p/:slug has a pattern; the backend HTML shell on the same path needs a new nginx location in both config copies and a redirect target that does not loop.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SEC-012
    resolution: proceed
    evidence: REQ-055:1001 operator writes require require_admin_scope; auth.py:838-850 that is the tenant axis, auth.py:665 require_platform_admin is the platform gate
    rationale: acceptance-6 (platform admin) matches the code and §9.5; the spec sentence names the wrong dependency.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-NFR-045
    resolution: proceed
    evidence: REQ-055:1725 every operator action carries a reason text; :1072 audit details never hold free text
    rationale: acceptance-6 records suspend without any reason; the two spec sentences only agree on a fixed reason value. Open question for the operator.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-SEC-010
    resolution: proceed
    evidence: REQ-055:1401 POST /public/plants/{slug}/report takes no token; :999 unknown, internal and link-only-without-token must be indistinguishable
    rationale: acceptance-7 did not say what the form answers for an unknown or unshared address; a differing answer turns the report route into an existence oracle. Reworded.
  - kind: prior-art
    target: src/backend/app/config/settings.py
    resolution: proceed
    evidence: no OPERATOR_CONTACT_EMAIL in app/ (only vapid_contact_email, settings.py:1356); test_anonymous_mail_routes_bound_the_recipient.py:41-47 sees auth-router routes only
    rationale: The setting is new, so the planning default (hide the link without it) stands; the anonymous report mail is outside the existing mail guard and needs its own limit tests.
  - kind: prior-art
    target: src/backend/app/domain/services/step_up_service.py
    resolution: proceed
    evidence: step_up_service.py:166-171 platform-admin writes on tenants and memberships are step-up actions; collections.py:261 security_audit_log
    rationale: Suspending a profile is the same class of act but has neither step-up (PS-SEC-014 does not list it) nor a security-audit entry in acceptance-6; open question for the operator.
---

## Description

Kamerplanter hat heute keine Seite, die jemand ohne Anmeldung öffnen kann.
Wer einem Freund zeigen will, wie seine Pflanze wächst, muss Fotos einzeln
verschicken.

Nach dieser Änderung ist ein freigegebenes Profil unter einer eigenen Adresse
ohne Anmeldung erreichbar, auf einer schlichten Seite ohne die Navigation der
App. Bei „Jeder mit dem Link“ gehört zur Adresse ein geheimer Teil; wer ihn
nicht kennt, sieht nichts, und ein neu erzeugter Link macht den alten
ungültig. Profile, die es nicht gibt oder die nicht freigegeben sind,
antworten ununterscheidbar gleich. Ein geteilter Link zeigt im Messenger Name
und Bild der Pflanze. Der Betreiber kann alle öffentlichen Profile abschalten
und ein einzelnes Profil sperren; jedes öffentliche Profil trägt einen Link
„Problem melden“, der ein Formular an den Betreiber öffnet.

## Acceptance criteria

- [ ] **acceptance-1** Ein freigegebenes Profil ist ohne Anmeldung unter seiner Adresse erreichbar, in einem eigenen Layout ohne die Navigation der App; Suchmaschinen bleiben ausgeschlossen, bis der Nutzer das Auffinden ausdrücklich erlaubt (§23.6, PS-UX-011).
- [ ] **acceptance-2** Bei „Jeder mit dem Link“ gehört zur Adresse ein geheimer Teil; „Link neu erzeugen“ macht den alten Link ungültig. Der geheime Teil erscheint in keiner Protokollzeile von Webserver und Anwendung, und er wird beim Klick auf einen Link im Profil nicht an fremde Seiten weitergegeben (PS-PRI-016).
- [ ] **acceptance-3** Ein internes, gesperrtes oder gelöschtes Profil, das Profil einer gesperrten Art, ein falscher geheimer Teil, eine unbekannte Adresse und jedes Profil bei abgeschalteten öffentlichen Profilen antworten Byte für Byte gleich. Eine alte Adresse leitet nur weiter, wenn ihr Ziel selbst sichtbar ist. Abrufe sind je Absender und insgesamt begrenzt (PS-SEC-010).
- [ ] **acceptance-4** Ein geteilter Link zeigt in der Link-Vorschau Name und Bild der Pflanze; bei „Jeder mit dem Link“ erst, nachdem der Nutzer die Vorschau im Teilen-Dialog gesehen und bestätigt hat (PS-UX-019).
- [ ] **acceptance-5** Der Betreiber kann alle öffentlichen Profile abschalten; dann antwortet jedes wie ein nicht vorhandenes, und Profile lassen sich nur noch auf „Nur ich und mein Haushalt“ stellen. Schaltet er sie wieder ein, wird kein Profil von allein wieder öffentlich: Der Nutzer bestätigt die Stufe je Profil neu. Im einfachen Betriebsmodus sind öffentliche Profile aus, bis der Betreiber sie einschaltet (PS-SEC-033, PS-NFR-010, §27).
- [ ] **acceptance-6** Der Plattform-Admin kann ein einzelnes Profil nach erneuter Anmeldebestätigung sperren und wieder freigeben. Ein gesperrtes Profil antwortet wie ein nicht vorhandenes, seine Bilder ebenso; die gewählte Stufe bleibt gespeichert und gilt nach der Freigabe wieder. Hat die Pflanze den Bestand inzwischen verlassen, führt die Freigabe ins Archiv statt zurück zu „aktiv“. Hat die Leitung das gesperrte Profil gelöscht, hebt der Admin die Sperre am Sperrvermerk der Pflanze auf; ein danach angelegtes Profil beginnt aktiv (REQ-055 PS-PI-017). Sperren und Freigeben stehen mit einem Grund aus einer festen Liste im Protokoll, ohne Freitext (§9.5, §19.1, §21, PS-SOC-080, PS-NFR-045; Betreiberentscheidungen 2026-12-26).
- [ ] **acceptance-7** Jedes öffentliche Profil trägt den Link „Problem melden“. Er öffnet ein Formular mit festen Gründen und kurzem Text, das als reine Textnachricht an den Betreiber geht; Meldungen sind je Absender, je Profil und insgesamt begrenzt, und über die Nachricht hinaus wird nichts über die meldende Person gespeichert. Das Formular antwortet für jede Adresse gleich, ob es das Profil gibt oder nicht; eine Nachricht geht nur hinaus, wenn das Profil ohne geheimen Teil öffentlich erreichbar ist oder der geheime Teil mitgeschickt wurde (PS-SOC-064, PS-SEC-010, PS-SEC-037; Betreiberentscheidung 2026-12-26).

## Test hooks

- **acceptance-1** — integration test on `GET /api/v1/public/plants/{slug}` without credentials (200 for `public`); header test `X-Robots-Tag: noindex` until `allow_indexing`; vitest/E2E: route `/p/:slug` renders outside `ProtectedRoute` without app navigation (TC-REQ-055, case behind PS-ACC-071) — pending
- **acceptance-2** — integration test after PS-ACC-039 (no token 404, token 200, rotated token: old 404, new 200, `Referrer-Policy: no-referrer`); regression test through `loggable_path` (`src/backend/app/common/log_privacy.py:498-521`) and the nginx log guard (`test_nginx_access_log_is_redacted.py`): `{slug}~{token}` and the query parameter `t` never appear; separate hook, not checkable in this repository's tests: the ingress of the Helm chart masks the same part — pending
- **acceptance-3** — integration test after PS-ACC-058: byte-identical 404 without `ETag` for `internal`, `suspended`, `deleted`, regulated species, wrong token (PS-ACC-039), unknown slug and `SOCIAL_PUBLIC_PROFILES_ENABLED=false`, each compared against each other; old slug of a now internal profile 404 instead of 301; 61st request of one sender 429; global budget test — pending
- **acceptance-4** — integration test: `GET /p/{slug}` with `Accept: text/html` carries `og:title`, escaped `og:description`, `og:image` from F-41's media URL and the CSP header; for `unlisted` no image until `og_preview_enabled`; nginx test in both config copies: `/p/…` with `Accept: text/html` reaches the backend shell, the shell leads into the SPA without a loop, `Vary: Accept` is set; E2E share-dialog confirmation — pending
- **acceptance-5** — integration tests: `SOCIAL_PUBLIC_PROFILES_ENABLED=false` → public routes 404 and `PUT …/identity/visibility` above `internal` 422 `identity.public_profiles_disabled`; a level chosen before the switch was turned off does not apply after it is turned on again until somebody chooses it anew; light mode default off, `GET /p/{slug}` works after opt-in (PS-ACC-059, second half) — pending
- **acceptance-6** — router tests: suspend and unsuspend need the platform admin (tenant lead 403) and a step-up bound to the identity key (without it 403; `tests/unit/guards/test_step_up_targets_are_bound.py`); a reason outside the fixed list 422; suspended profile and its media URLs 404, byte-identical to unknown; `visibility` unchanged after unsuspend; a profile whose plant has left (`removed_on`) becomes `archived` (`plant_removed`); unsuspending a plant whose blocked profile was deleted clears `status_reason` of its tombstone (`lift_block_left_by_deletion` in `plant_identity_lifecycle.py`) and the next profile starts `active`; audit `operator.suspend` for both directions with the reason value, no free text in `details`, plus an entry in `security_audit_log` — pending
- **acceptance-7** — integration tests on `POST /api/v1/public/plants/{slug}/report`: unknown reason 422, message over 1 000 characters 422, mail is `text/plain` with no user content in subject or headers, limits 5 per day per sender, 20 per slug, 200 overall; no document stores the reporter; identical answer for an unknown slug, an internal profile and a link-only profile without the secret part, and no mail is sent in those three cases; vitest for `public-report` — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: keine Überschneidung, keine Doppelung;
nichts blockiert `ready`. Die Betreiberfrage des Laufs zum Sperren ist am
selben Tag entschieden: Sperren und Freigeben verlangen die erneute
Anmeldebestätigung und einen Grund aus einer festen Liste (`acceptance-6`).
Das ist eine weitere neue Step-up-Aktion (`step_up_service.py:152`,
geschlossenes `Literal`) und gehört zu den Stoppbedingungen unten. Die
Betreiber-Übersicht aus F-49 ergänzt dieses Feature und überschneidet es
nicht.

**Vorhandenes, das genutzt wird.** Der geheime Teil der Adresse steht schon
heute in keiner Protokollzeile: Die Anwendung ersetzt jedes nicht feste
Pfadsegment (`src/backend/app/common/log_privacy.py:498-521`), der Webserver
schreibt jeden Nicht-Datei-Pfad als Platzhalter
(`src/frontend/nginx.conf:25-30`). `acceptance-2` wird deshalb als
Regressionstest über diese zwei Stellen geprüft, nicht mit einem neuen
Protokollformat. Die Begrenzung je Absender nutzt den vorhandenen Rahmen
(`src/backend/app/api/v1/auth/router.py:67-103`, `:141`).

**Neue Arbeit, die der Lauf benannt hat.** Das Zusammenfassen von
IPv6-Absendern je /64 und die Gesamt-Obergrenze gibt es im Code nicht. Die
Seite `/p/{slug}` als Route der App hat ein Vorbild
(`src/frontend/src/routes/AppRoutes.tsx:158`, `:185`); die Hülle für die
Link-Vorschau auf demselben Pfad braucht eine neue Regel im Webserver in
beiden Kopien der Konfiguration und ein Ziel, das nicht im Kreis leitet.

**Stufen öffnen (Übergabe aus F-39, 2027-01-01).** F-39 lehnt jede Stufe über
`internal` ab, auch bei `SOCIAL_PUBLIC_PROFILES_ENABLED=true`: Sonst würde eine
früher gespeicherte Wahl mit dem Update öffentlich, das die Seite bringt.
F-42 öffnet die Stufen zusammen mit der Seite und liest den Schalter dann in
`get_plant_identity_service` (`src/backend/app/common/dependencies.py`), wo
heute ein fester Wert steht. Aus- und Wiedereinschalten darf nicht still
wieder veröffentlichen (`acceptance-5`); die gespeicherte Stufe allein reicht
dafür nicht, F-42 muss festhalten, dass sie nach dem Einschalten bestätigt
wurde.

**Übergabe aus F-41 (2027-01-01).** Die Bildroute `/api/v1/public/media/{opaque}`
hat noch keine Begrenzung je Absender und zählt nicht zur Gesamt-Obergrenze;
beides kommt hier dazu. Alte Bildadressen enden nur, wenn
`publication_epoch` steigt: Das Sperren durch den Betreiber und das Erneuern
des geheimen Links müssen den Zähler erhöhen. Die Bildroute entscheidet über
dieselbe Projektion wie die Seite und öffnet sich mit dem Schalter in
`get_plant_identity_service` von selbst. „Link rotiert“ aus F-41
`acceptance-3` wird hier geprüft.

**CORS für `/api/v1/public/*` (2027-01-01, PS-UX-019).** Heute gilt die
Einstellung der ganzen Anwendung mit `Access-Control-Allow-Credentials: true`
(`src/backend/app/main.py`). Die öffentlichen Routen dürfen diesen Header nicht
senden.

**Bild, das niemand gewählt hat (2027-01-01, PS-PRI-013).** Ein neues Profil
übernimmt das Titelfoto der Pflanze, und das erste hochgeladene Foto wird von
selbst zum Titelfoto (`src/backend/app/domain/services/plant_photo_service.py:168`).
Bevor mehr Leute das Profil sehen können, müssen F-42 und F-43 dieses Bild mit
dem Foto-Hinweis zeigen.

**Sperrvermerk (Betreiberentscheidung 2027-01-01, Issue #2141).** Ein
gesperrtes Profil darf die Leitung löschen. Die Sperre bleibt dann am
Tombstone (`status = deleted`, `status_reason = operator`) und geht auf ein
neues Profil derselben Pflanze über; je Pflanze trägt immer genau ein
Datensatz die Sperre. Die Übersicht des Betreibers und die Freigabe müssen
beide Formen kennen (`acceptance-6`).

**Plattform-Admin.** `acceptance-6` prüft mit `require_platform_admin`
(`src/backend/app/common/auth.py:665`). REQ-055 PS-SEC-012 nennt
`require_admin_scope`; das ist die Achse des Gartens (Spec-Nachzug, Liste in
F-39).

**Meldeformular.** Die Einstellung `OPERATOR_CONTACT_EMAIL` gibt es im Code
nicht (nur `vapid_contact_email`, `settings.py:1356`). Die anonyme Nachricht
liegt außerhalb des vorhandenen Prüftests für Mail-Routen
(`test_anonymous_mail_routes_bound_the_recipient.py:41-47`) und braucht eigene
Tests für ihre Begrenzungen.

**Widerspruch in der Spec.** PS-ACC-059 liest sich, als funktioniere
`GET /p/{slug}` im einfachen Betriebsmodus ohne Einschalten; PS-SEC-033
verlangt das Einschalten. `acceptance-5` folgt PS-SEC-033.

**Vom Lauf nicht geprüft.** Helm-Chart und Ingress (Maskierung,
vertrauenswürdige Proxy-Header), ob das Zugriffsprotokoll der Anwendung
ausgeschaltet ist, vorhandene Admin-Seiten als Ort der Sperraktion, der
Mailkanal nach REQ-030; drei Prüftests nur dem Namen nach
(`test_limited_routes_count_per_endpoint`, `test_rate_limit_settings_are_read`,
`test_router_tags_are_declared`).

**Abhängigkeiten und Reihenfolge.** Nach F-40 (die Projektion liefert den
Inhalt) und F-41 (Bildadressen). Vor F-43, dessen dritter Schritt den Link
dieser Seite ausgibt.

**Vorgezogen aus der Mastodon-Welle (Betreiberentscheidung 2026-12-26).**
REQ-055 §37 führte das Sperren eines einzelnen Profils durch den Betreiber
und das Meldeformular bis v1.5 in Welle 3. Beides liegt jetzt hier, weil
öffentliche Profile mit diesem Feature erreichbar werden und der Betreiber
sonst nur alle Profile auf einmal abschalten könnte. REQ-055 ist in v1.6
angeglichen. Die Übersicht des Betreibers über Beiträge je Garten und
Mastodon-Server (PS-SOC-065) bleibt in R-25 (F-49); das Sperren braucht hier
nur eine Aktion im vorhandenen Admin-Bereich, keine neue Übersichtsseite.

**Stoppbedingungen vor der Umsetzung.** Erste Routen, die ohne Anmeldung
Daten eines Gartens ausliefern; die Adresse ist über Gartengrenzen hinweg
einmalig; das Sperren ist eine neue schreibende Betreiberaktion. Das ändert
Auth- und RBAC-Semantik und braucht das Go des Betreibers vor der Umsetzung.

**Betreiber-Postfach.** Das Meldeformular braucht eine Empfängeradresse
(`OPERATOR_CONTACT_EMAIL`). Ist sie nicht gesetzt, darf der Link nicht ins
Leere führen: Dann erscheint er nicht, und der Betreiberleitfaden nennt die
Einstellung als Voraussetzung für öffentliche Profile. Festlegung der
Planung, widerruflich — REQ-055 regelt den Fall nicht.

**Gelesen, nicht geprüft.** Ob die Maskierung des geheimen Teils im Ingress
des Helm-Charts mit den vorhandenen Werten erreichbar ist; der Helm-Chart
und der Ingress wurden vom Konsistenzlauf nicht gelesen.

**Aus der Prüfung von F-40 (2027-01-01).** Vor der ersten öffentlichen Stufe
zu lösen: Benennt ein Garten seine eigene Art oder Sorte um oder ordnet er die
Pflanze einer anderen eigenen zu, während das Profil sichtbar ist, müssen die
Texthinweise auch dort fragen (PS-SOC-072). Die öffentliche Route leitet
`is_regulated` wie die Vorschau aus `PlantIdentityEngine.restriction` ab; ein
falsches `False` zeigte ein Cannabis-Profil.

## Risks

- „Byte für Byte gleich“ bricht leicht an einer einzelnen Kopfzeile oder an der Laufzeit eines Zweigs; der Test muss alle sechs Fälle gegeneinander vergleichen, nicht jeden gegen eine Vorlage.
- Der geheime Teil reist in der Adresse. Er landet im Browserverlauf und in Messenger-Vorschauen des Empfängers; „Link neu erzeugen“ ist die einzige Abhilfe.
- Das Meldeformular ist ein öffentlicher Weg, dem Betreiber Post zu schicken; die Begrenzungen mindern Massenmeldungen, verhindern sie nicht.
- Der nur lesende Plattform-Betrachter ist spezifiziert, aber nicht umgesetzt (#2179); die Sperraktion prüft deshalb nur „Plattform-Admin ja oder nein“.

## Open questions

- Die Gesamt-Obergrenze für Abrufe (`SOCIAL_PUBLIC_RATE_LIMIT_GLOBAL`) hat in REQ-055 keinen Standardwert; ohne Zahl ist „insgesamt begrenzt“ in `acceptance-3` nicht prüfbar. Der Wert ist vor der Umsetzung festzulegen.

## References

- REQ-055 v1.6 §9.5, §17.1, §18, §19.1, §19.2, §21, §23.6, §25.2, §27, §37; Roadmap-Eintrag R-24
