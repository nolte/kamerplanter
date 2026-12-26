---
number: 16
status: planned
started: null
ended: null
value_statement: Wer ein Mastodon-Konto für seine Pflanze hat, verknüpft es, sieht Konto und Server zur Bestätigung und kann es jederzeit trennen.
artifact_ref: null
last_commit: null
roadmap_items: [R-25]
features: [F-46, F-47, F-48]
---

## Goal

Kamerplanter kann heute im Namen einer Pflanze nichts nach außen senden.
Nach diesem Sprint lässt sich das Mastodon-Konto einer Pflanze verknüpfen:
Die Erlaubnis des Mastodon-Servers liegt nur verschlüsselt vor, die
Verknüpfung gilt erst nach einer Bestätigung von Konto und Server, und sie
lässt sich jederzeit trennen. Gesendet wird in diesem Sprint noch nichts
(R-25, REQ-055 Welle 3, Issue #2140).

Der Sprint enthält drei Features in dieser Reihenfolge:
[F-46](../features/social-credential-store.md) (Aufbewahrung der
Zugangsdaten, setzt #2140 vollständig um),
[F-47](../features/mastodon-connect.md) (Ablauf im Hintergrund) und
[F-48](../features/mastodon-connect-ui.md) (Bildschirme). Alle Features stehen auf `draft`; ihre Konsistenzläufe stehen aus. Der Sprint kann erst starten, wenn sie `ready` sind.

**Der Wertsatz ist ein Vorschlag der Planung vom 2026-12-26** und vom Betreiber noch nicht im Wortlaut bestätigt. Bis zum Start des Sprints ist er änderbar, danach nicht mehr.

Der value-verifizierende Nachweis ist **F-48 `acceptance-1`**: vom
erklärenden ersten Bildschirm über den Mastodon-Server zurück zur
bestätigten Konto-Karte. „Jederzeit trennen“ steht in F-48 `acceptance-3`
und F-47 `acceptance-5`.

**Betreiberentscheidungen.** R-25 wird jetzt im Detail geplant und ist MVP
(2026-12-26). Wer verknüpfen darf, folgt REQ-055 §21 — Gärtner und Leitung
für eine Pflanze, die Leitung mit erneuter Anmeldebestätigung für den ganzen
Garten —, nicht dem Verwaltungsbereich „Technik“ (2026-11-27, Issue #2140).
Verknüpfte Konten bleiben aus dem Garten-Archiv (2026-12-26).

**Reihenfolge der Sprints.** Sprint 16 kann erst starten, wenn Sprint 15
abgeschlossen ist; ein Konto für eine Pflanze hängt an ihrem Profil (F-39).

## Features

- [F-46](../features/social-credential-store.md) — status: draft
- [F-47](../features/mastodon-connect.md) — status: draft
- [F-48](../features/mastodon-connect-ui.md) — status: draft

## Out of scope

- Beiträge senden, Obergrenzen, Anhalten durch den Betreiber — Sprint 17 (F-49, F-50).
- Automatische Beiträge, Freigabe-Regel des Gartens, „Wartet auf dein OK“ — Sprint 18 (F-51, F-52).
- Das Profil der Pflanze nach Mastodon übertragen (Name, Bild, Beschreibung) — R-26.
- Andere Dienste als Mastodon — R-26; die Schnittstelle dafür entsteht hier, ein zweiter Anschluss nicht.
- Der nur lesende Plattform-Betrachter — spezifiziert, nicht umgesetzt (#2179).

## Risks

- **Stoppbedingungen vor der Umsetzung (Go des Betreibers nötig).** Dieser Sprint führt Rechte ein, die von Daten abhängen — wer hat verknüpft, Konto der Pflanze oder des Gartens — und nicht in der statischen Matrix stehen (`src/backend/app/core/permissions.py`), zwei neue Step-up-Aktionen für das Verknüpfen und Trennen eines Garten-Kontos (`src/backend/app/domain/services/step_up_service.py`, geschlossenes `Literal`) und eine Rückkehr-Route, die nicht an einen Garten gebunden ist. Die Routen ohne Anmeldung und die einmalige Adresse aus Sprint 14 gelten fort. Diese Punkte ändern Auth- und RBAC-Semantik; ohne ausdrückliches Go des Betreibers beginnt die Umsetzung nicht.
- **Nicht die Berechtigung der InvenTree-Anbindung.** Das technische Muster ist dasselbe, die Berechtigung ausdrücklich nicht (`require_admin_scope(AdminScope.TECHNICAL)` in `src/backend/app/api/v1/inventree/tenant_router.py`); F-46 `acceptance-2` hält das mit einem Negativtest fest.
- **Klartext ohne Schlüssel.** `EncryptionEngine.encrypt()` gibt ohne Schlüssel den Klartext zurück (`src/backend/app/domain/engines/encryption_engine.py:74-76`); F-46 `acceptance-1` bricht deshalb den Start ab.
- **Zustandsspeicher der Anmeldung.** Er legt seinen Zustand unter dem rohen `state` ab; F-47 ergänzt eine gehashte Variante und lässt die Anmeldung unberührt.
- **Nachgebauter Mastodon-Server.** Alle Prüfungen laufen gegen einen Nachbau; Abweichungen echter Server zeigen sich erst im Betrieb (REQ-055 O-02).
- **Der Nachweis deckt das Verknüpfen**, nicht das Trennen; beide Tests müssen grün sein, bevor der Sprint schließt.
- **Schlüsselwechsel.** Die Geheimnisse hängen an einem aus `FERNET_KEY` abgeleiteten Schlüssel (Festlegung der Planung, widerruflich); ein Wechsel ohne Übergang macht alle Verknüpfungen unbrauchbar.

## Review notes

_Populated by `sprint-review` at closure._
