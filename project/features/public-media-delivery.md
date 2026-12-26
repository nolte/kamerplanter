---
id: F-41
title: Öffentliche Bilder ohne Aufnahmedaten
status: draft
roadmap_item: R-24
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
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
- [ ] **acceptance-3** Wird ein Profil zurückgezogen, pausiert, gesperrt oder gelöscht oder ändern sich seine Adresse oder sein Link, antwortet jede früher ausgegebene Bildadresse sofort wie eine nicht vorhandene; Bilder anderer Profile bleiben abrufbar (PS-PRI-017, PS-PRI-014).
- [ ] **acceptance-4** Ein Bild oberhalb der Pixelgrenze oder in einem Format, das sich nicht bereinigen lässt (früher hochgeladenes HEIC), wird öffentlich nicht ausgeliefert (MT-048, MT-011, MT-043).
- [ ] **acceptance-5** Als Profil- und Titelbild lassen sich nur Fotos derselben Pflanze im selben Garten wählen; ein Foto einer anderen Pflanze oder eines anderen Gartens antwortet wie ein nicht vorhandenes (PS-SEC-008).

## Test hooks

- **acceptance-1** — integration test after PS-ACC-030 (second half): every URL value of the public answer, base64- and URL-decoded, contains neither a tenant key, `t/`, `att_` nor `_key`; guard that no `/attachments/token/` or presigned URL appears in a public response — pending
- **acceptance-2** — byte test with a GPS-carrying fixture and `storage_strip_exif = False` after PS-ACC-033 (second half): the body from `GET /api/v1/public/media/{opaque_id}` has no EXIF/XMP/GPS segments and is at most 1280 px; the original size is never served — pending
- **acceptance-3** — integration test after PS-ACC-038 for each trigger (visibility to internal, pause, suspend, delete, slug change, link rotation): old URL 404 at once, another profile's URL still 200 — pending
- **acceptance-4** — unit tests: an image above `MAX_IMAGE_PIXELS` (`src/backend/app/common/image_bounds.py:35`) and a stored HEIC attachment are refused by the public endpoint — pending
- **acceptance-5** — service tests on avatar/header assignment: attachment of another plant of the same tenant and of a foreign tenant → 404 — pending

## Consistency notes

Konsistenzlauf steht aus.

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

**Stoppbedingung vor der Umsetzung.** Dies ist — zusammen mit F-42 — die
erste Route, die ohne Anmeldung Daten eines Gartens ausliefert. Das braucht
das Go des Betreibers vor der Umsetzung.

## Risks

- Die verkleinerten Fassungen entstehen im Hintergrund. Fehlt eine Fassung zum Zeitpunkt des Abrufs, darf der öffentliche Weg nicht auf das Original zurückfallen; das Bild fehlt dann vorübergehend auf dem Profil.
- Eine öffentliche Bildadresse ohne Anmeldung ist ein neues Ziel für massenhafte Abrufe; die Begrenzung je Absender liegt in F-42.
- Zwischenspeicher zwischen Nutzer und Server können ein Bild bis zu fünf Minuten weiter ausliefern, nachdem das Profil zurückgezogen wurde (REQ-055 PS-PRI-014, `max-age=300`).

## References

- REQ-055 v1.6 §17.2, §18, §23.6; `spec/analysis/multi-tenant-saas-readiness-audit-2026-10-04.md` MT-048, MT-011, MT-043; NFR-013; Issue #2141; Roadmap-Eintrag R-24
