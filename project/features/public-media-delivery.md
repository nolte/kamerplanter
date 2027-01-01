---
id: F-41
title: Öffentliche Bilder ohne Aufnahmedaten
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
    target: src/backend/app/domain/engines/storage/thumbnail_generator.py
    resolution: proceed
    evidence: thumbnail_generator.py:12-33 renditions never carry EXIF (three layers, fail-closed, also with STORAGE_KEEP_EXIF), :50 sizes (128, 512, 1280), :55 _RENDERABLE without HEIC, :45 decodes through open_bounded_image
    rationale: acceptance-2 and acceptance-4 are properties of the existing rendition generation; F-41 only has to serve renditions and never fall back to the original — no second strip or re-encode at delivery.
  - kind: prior-art
    target: src/backend/app/data_access/storage/local_fs_adapter.py
    resolution: proceed
    evidence: local_fs_adapter.py:364-368 token payload carries tenant_key, :501-504 body is base64 JSON
    rationale: Confirms why member URLs must never appear publicly (acceptance-1); the line reference 640-668 in PS-PRI-014 is stale.
  - kind: prior-art
    target: src/backend/app/api/v1/glossar/public_router.py
    resolution: proceed
    evidence: public_router.py:31-41 unauthenticated router with @limiter.limit on the shared limiter (auth/router.py:141)
    rationale: Pattern for the unauthenticated media route; it stays the first one serving tenant data, so the stop condition holds.
  - kind: drift
    target: spec/req/REQ-055_Plant-Identity-Plant-Social.md PS-PRI-017
    resolution: proceed
    evidence: REQ-055:922 pause raises the epoch; :366 a paused profile stays visible; :934 the media route refuses only deleted and suspended
    rationale: acceptance-3 was spec-conformant but read as if a paused profile lost its images; it only gets new addresses. Reworded.
  - kind: drift
    target: F-39
    resolution: proceed
    evidence: F-41 acceptance-5 (PS-SEC-008, REQ-055:997) vs REQ-055:1328 — F-39's POST/PATCH already accepts avatar_attachment_id
    rationale: Order F-39 → F-41 would leave the image field unchecked in between; settled in F-39 (refuses avatar/header until F-41).
---

## Description

Fotos einer Pflanze sind heute nur für angemeldete Mitglieder des Gartens
abrufbar. Die Adressen, über die Bilder ausgeliefert werden, enthalten
Angaben über den Garten und den Speicherort, und ein Foto kann Aufnahmedaten
wie den Aufnahmeort in sich tragen.

Nach dieser Änderung gibt es einen eigenen Weg für Bilder, die auf einem
öffentlichen Profil erscheinen. Die Bildadresse verrät nichts über Garten
oder Speicher. Ausgeliefert wird nie das Original, sondern eine verkleinerte,
neu erzeugte Fassung ohne Aufnahmeort und andere eingebettete Angaben. Wird
ein Profil zurückgezogen, pausiert, gesperrt oder gelöscht, funktioniert
sofort keine der früher ausgegebenen Bildadressen mehr. Als Profil- und
Titelbild lassen sich nur Fotos derselben Pflanze wählen.

Das Feature ist der Bild-Teil von Issue #2141 (MT-048).

## Acceptance criteria

- [ ] **acceptance-1** Bilder eines öffentlichen Profils haben eine Adresse, aus der sich weder der Garten noch der Speicherort ablesen lässt — auch nicht nach dem Dekodieren; die bisherigen Bildadressen für Mitglieder erscheinen in keiner öffentlichen Antwort (PS-PRI-014).
- [ ] **acceptance-2** Öffentlich ausgeliefert werden nur die verkleinerten Fassungen (512 und 1280 Pixel), neu kodiert und ohne EXIF-, XMP-, IPTC- und GPS-Angaben — auch dann, wenn die Installation das Entfernen von Aufnahmedaten beim Hochladen abgeschaltet hat (PS-PRI-015).
- [ ] **acceptance-3** Wird ein Profil zurückgezogen, pausiert, gesperrt oder gelöscht oder ändern sich seine Adresse oder sein Link, antwortet jede früher ausgegebene Bildadresse am Server sofort wie eine nicht vorhandene; ein pausiertes oder weiter freigegebenes Profil liefert danach neue Bildadressen, Bilder anderer Profile bleiben abrufbar (PS-PRI-017, PS-PRI-014).
- [ ] **acceptance-4** Ein Bild, zu dem es keine verkleinerte Fassung gibt — oberhalb der Pixelgrenze oder in einem nicht bereinigbaren Format (früher hochgeladenes HEIC) —, wird öffentlich nicht ausgeliefert; es gibt keinen Rückfall auf das Original (MT-048, MT-011, MT-043).
- [ ] **acceptance-5** Mit diesem Feature nimmt ein Profil Profil- und Titelbild an (F-39 weist beide bis dahin ab). Wählen lassen sich nur Fotos derselben Pflanze im selben Garten; ein Foto einer anderen Pflanze oder eines anderen Gartens antwortet wie ein nicht vorhandenes (PS-SEC-008).

## Test hooks

- **acceptance-1** — integration test after PS-ACC-030 (second half): every URL value of the public answer, base64- and URL-decoded, contains neither a tenant key, `t/`, `att_` nor `_key`; guard that no `/attachments/token/` or presigned URL appears in a public response — pending
- **acceptance-2** — byte test with a GPS-carrying fixture and `storage_strip_exif = False` after PS-ACC-033 (second half): the body from `GET /api/v1/public/media/{opaque_id}` has no EXIF/XMP/GPS segments and is at most 1280 px; the original size is never served; kept as a regression test over the existing rendition generation (`thumbnail_generator.py:12-33`) — pending
- **acceptance-3** — integration test after PS-ACC-038 for each trigger (visibility to internal, pause, suspend, delete, slug change, link rotation): old URL 404 at once when the server is hit directly (not through a cache), a paused profile hands out new URLs that work, another profile's URL still 200 — pending
- **acceptance-4** — unit tests: an attachment without a rendition — above `MAX_IMAGE_PIXELS` (`src/backend/app/common/image_bounds.py:35`) or a stored HEIC — yields 404 from the public endpoint; the endpoint has no code path that reads the original — pending
- **acceptance-5** — service tests on avatar/header assignment: attachment of another plant of the same tenant and of a foreign tenant → 404 — pending

## Consistency notes

**Konsistenzlauf 2026-12-26.** Lauf von `feature-consistency-reviewer` gegen
`d9f59b2fc`, nur lesend. Verdikt: keine Überschneidung, keine Doppelung;
nichts blockiert `ready`.

**Vorhandenes, das genutzt wird.** Die verkleinerten Fassungen tragen schon
heute nie Aufnahmedaten, auch wenn das Entfernen beim Hochladen abgeschaltet
ist (`src/backend/app/domain/engines/storage/thumbnail_generator.py:12-33`,
Größen 128/512/1280 in `:50`, HEIC nicht darstellbar in `:55`). `acceptance-2`
und `acceptance-4` sind damit Eigenschaften der vorhandenen Erzeugung: F-41
liefert nur verkleinerte Fassungen aus und fällt nie auf das Original zurück;
ein zweites Bereinigen beim Ausliefern entsteht nicht. Das Muster für eine
Route ohne Anmeldung ist `src/backend/app/api/v1/glossar/public_router.py:31-41`.

**Warum die Bildadressen für Mitglieder nie öffentlich erscheinen dürfen.**
Ihr Inhalt ist lesbar und nennt den Garten
(`src/backend/app/data_access/storage/local_fs_adapter.py:364-368`, `:501-504`).
Die Zeilenangabe `640-668` in PS-PRI-014 ist veraltet.

**Reihenfolge mit F-39.** F-39 weist Profil- und Titelbild ab, bis dieses
Feature die Prüfung „nur Fotos derselben Pflanze“ liefert (`acceptance-5`).

**Ort der Zuordnung.** Liegt die Zuordnung von Bildadresse zu Bild in einer
ArangoDB-Collection, zwingen die Inventar-Prüftests sie in Löschung und
Export; ein Schlüssel in Redis mit Verfall vermeidet das (abgeleitet, nicht
geprüft).

**Vom Lauf nicht geprüft.** `tasks/storage_tasks.py` (wann verkleinerte
Fassungen fehlen), der S3-Adapter, ob verkleinerte GIFs einzelbildig sind,
NFR-013 im Volltext.

**Abhängigkeiten und Reihenfolge.** Nach F-39 (Profil mit Profil- und
Titelbild und dem Zähler, der bei jedem Rückzug steigt). Vor F-42, dessen
öffentliche Antworten diese Bildadressen enthalten, und vor F-50, das beim
Senden an Mastodon dieselbe Bereinigung ein zweites Mal anwendet.

**Stand im Code.** Die gemeinsame Pixelgrenze existiert
(`src/backend/app/common/image_bounds.py:35`, 40 Megapixel). HEIC und HEIF
werden beim Hochladen nicht mehr angenommen (`src/backend/app/config/settings.py:1477`,
#2139); früher hochgeladene HEIC-Dateien können aber noch im Bestand liegen.
Gelesen, nicht ausgeführt.

**Aufbewahrung.** Die Zuordnung von Bildadresse zu Bild verfällt 24 Stunden
nach der letzten Verwendung und sofort bei jedem Rückzug (REQ-055 R-37).

**Umsetzung (2027-01-01).** Es gibt keine gespeicherte Zuordnung: Die Adresse
ist verschlüsselt und enthält sie selbst (REQ-055 v1.16, PS-PRI-014). R-37 ist
damit gegenstandslos, und ein Ausfall von Redis ändert nichts an den Bildern.

**Erst mit F-42 prüfbar (2027-01-01).** „Link rotiert“ aus `acceptance-3` hat
noch keine Route. Ob die alten Bildadressen dann enden, prüft F-42.

**Stoppbedingung vor der Umsetzung.** Dies ist — zusammen mit F-42 — die
erste Route, die ohne Anmeldung Daten eines Gartens ausliefert. Das braucht
das Go des Betreibers vor der Umsetzung.

## Risks

- Die verkleinerten Fassungen entstehen im Hintergrund. Fehlt eine Fassung zum Zeitpunkt des Abrufs, darf der öffentliche Weg nicht auf das Original zurückfallen; das Bild fehlt dann vorübergehend auf dem Profil.
- Eine öffentliche Bildadresse ohne Anmeldung ist ein neues Ziel für massenhafte Abrufe; die Begrenzung je Absender liegt in F-42.
- Zwischenspeicher zwischen Nutzer und Server können ein Bild bis zu fünf Minuten weiter ausliefern, nachdem das Profil zurückgezogen wurde (REQ-055 PS-PRI-014, `max-age=300`).

## References

- REQ-055 v1.6 §17.2, §18, §23.6; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048, MT-011, MT-043; NFR-013; Issue #2141; Roadmap-Eintrag R-24
