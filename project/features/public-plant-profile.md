---
id: F-42
title: Öffentliches Profil unter /p/{slug}
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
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
- [ ] **acceptance-2** Bei „Jeder mit dem Link“ gehört zur Adresse ein geheimer Teil; „Link neu erzeugen“ macht den alten Link ungültig. Der geheime Teil erscheint weder in den Zugriffsprotokollen des Servers noch wird er beim Klick auf einen Link im Profil an fremde Seiten weitergegeben (PS-PRI-016).
- [ ] **acceptance-3** Ein internes, gesperrtes oder gelöschtes Profil, das Profil einer gesperrten Art, ein falscher geheimer Teil und eine unbekannte Adresse antworten Byte für Byte gleich. Eine alte Adresse leitet nur weiter, wenn ihr Ziel selbst sichtbar ist. Abrufe sind je Absender und insgesamt begrenzt (PS-SEC-010).
- [ ] **acceptance-4** Ein geteilter Link zeigt in der Link-Vorschau Name und Bild der Pflanze; bei „Jeder mit dem Link“ erst, nachdem der Nutzer die Vorschau im Teilen-Dialog gesehen und bestätigt hat (PS-UX-019).
- [ ] **acceptance-5** Der Betreiber kann alle öffentlichen Profile abschalten; dann antwortet jedes wie ein nicht vorhandenes, und Profile lassen sich nur noch auf „Nur ich und mein Haushalt“ stellen. Im einfachen Betriebsmodus sind öffentliche Profile aus, bis der Betreiber sie einschaltet (PS-SEC-033, PS-NFR-010, §27).
- [ ] **acceptance-6** Der Plattform-Admin kann ein einzelnes Profil sperren und wieder freigeben. Ein gesperrtes Profil antwortet wie ein nicht vorhandenes, seine Bilder ebenso; die gewählte Stufe bleibt gespeichert und gilt nach der Freigabe wieder. Sperren und Freigeben stehen im Protokoll (§9.5, §19.1, §21, PS-SOC-080; Betreiberentscheidung 2026-12-26).
- [ ] **acceptance-7** Jedes öffentliche Profil trägt den Link „Problem melden“. Er öffnet ein Formular mit festen Gründen und kurzem Text, das als reine Textnachricht an den Betreiber geht; Meldungen sind je Absender, je Profil und insgesamt begrenzt, und über die Nachricht hinaus wird nichts über die meldende Person gespeichert (PS-SOC-064, PS-SEC-037; Betreiberentscheidung 2026-12-26).

## Test hooks

- **acceptance-1** — integration test on `GET /api/v1/public/plants/{slug}` without credentials (200 for `public`); header test `X-Robots-Tag: noindex` until `allow_indexing`; vitest/E2E: route `/p/:slug` renders outside `ProtectedRoute` without app navigation (TC-REQ-055, case behind PS-ACC-071) — pending
- **acceptance-2** — integration test after PS-ACC-039 (no token 404, token 200, rotated token: old 404, new 200, `Referrer-Policy: no-referrer`); access-log test: the path part after `~` and the query parameter `t` are masked (Uvicorn log format and Helm values) — pending
- **acceptance-3** — integration test after PS-ACC-058: byte-identical 404 without `ETag` for `internal`, `suspended`, `deleted`, regulated species, wrong token and unknown slug; old slug of a now internal profile 404 instead of 301; 61st request of one sender 429; global budget test — pending
- **acceptance-4** — integration test: `GET /p/{slug}` with `Accept: text/html` carries `og:title`, escaped `og:description`, `og:image` from F-41's media URL and the CSP header; for `unlisted` no image until `og_preview_enabled`; E2E share-dialog confirmation — pending
- **acceptance-5** — integration tests: `SOCIAL_PUBLIC_PROFILES_ENABLED=false` → public routes 404 and `PUT …/identity/visibility` above `internal` 422 `identity.public_profiles_disabled`; light mode default off, `GET /p/{slug}` works after opt-in (PS-ACC-059, second half) — pending
- **acceptance-6** — router tests: suspend and unsuspend need the platform admin (tenant lead 403); suspended profile and its media URLs 404, byte-identical to unknown; `visibility` unchanged after unsuspend; audit `operator.suspend` for both directions, no free text in `details` — pending
- **acceptance-7** — integration tests on `POST /api/v1/public/plants/{slug}/report`: unknown reason 422, message over 1 000 characters 422, mail is `text/plain` with no user content in subject or headers, limits 5 per day per sender, 20 per slug, 200 overall; no document stores the reporter; vitest for `public-report` — pending

## Consistency notes

Konsistenzlauf steht aus.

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
des Helm-Charts mit den vorhandenen Werten erreichbar ist; ob der Rahmen für
Abruf-Begrenzungen (slowapi) IPv6-Absender je /64 zusammenfassen kann.

## Risks

- „Byte für Byte gleich“ bricht leicht an einer einzelnen Kopfzeile oder an der Laufzeit eines Zweigs; der Test muss alle sechs Fälle gegeneinander vergleichen, nicht jeden gegen eine Vorlage.
- Der geheime Teil reist in der Adresse. Er landet im Browserverlauf und in Messenger-Vorschauen des Empfängers; „Link neu erzeugen“ ist die einzige Abhilfe.
- Das Meldeformular ist ein öffentlicher Weg, dem Betreiber Post zu schicken; die Begrenzungen mindern Massenmeldungen, verhindern sie nicht.
- Der nur lesende Plattform-Betrachter ist spezifiziert, aber nicht umgesetzt (#2179); die Sperraktion prüft deshalb nur „Plattform-Admin ja oder nein“.

## References

- REQ-055 v1.6 §9.5, §17.1, §18, §19.1, §19.2, §21, §23.6, §25.2, §27, §37; Roadmap-Eintrag R-24
