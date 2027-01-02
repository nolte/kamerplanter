---
number: 15
status: closed
started: 2027-01-02
ended: 2027-01-02
value_statement: Wer ein Profil hat, bestimmt je Ereignis, ob es dort erscheint, und ein eben aufgenommenes Foto steht mit zwei Taps auf dem Profil.
artifact_ref: "develop@ea1804831 (PR #3526)"
last_commit: ea180483113a88145c8b60c2ebbf295722cc0eed
roadmap_items: [R-24]
features: [F-44, F-45]
---

## Goal

Nach Sprint 14 zeigt ein Profil Name, Art, „Seit …“, Beschreibung und
Profilbild, aber nichts von dem, was mit der Pflanze passiert. Nach diesem
Sprint bestimmt der Gärtner je Ereignis und je Art von Ereignis, was auf dem
Profil erscheint, und bringt ein eben aufgenommenes Foto mit zwei Taps
dorthin. Dazu kommen Aufrufzähler, Jahresrückblick und Vorher/Nachher (R-24,
REQ-055 Welle 2; die Sichtbarkeit je Ereignis ist aus R-23 hierher
verschoben).

Der Sprint enthält zwei Features in dieser Reihenfolge:
[F-44](../features/profile-event-visibility.md) und
[F-45](../features/profile-extras.md). Alle Features sind nach den Konsistenzläufen vom 2026-12-26 `ready`.

**Der Wertsatz ist ein Vorschlag der Planung vom 2026-12-26** und vom Betreiber noch nicht im Wortlaut bestätigt. Bis zum Start des Sprints ist er änderbar, danach nicht mehr.

Der value-verifizierende Nachweis ist **F-44 `acceptance-1`**: Die
Sichtbarkeit eines Ereignisses lässt sich im Verlauf ändern, und die Antwort
nennt die tatsächlich wirksame Stufe. Der zweite Halbsatz des Wertsatzes
(„mit zwei Taps“) steht in F-45 `acceptance-1`.

**Reihenfolge der Sprints.** Sprint 15 kann erst starten, wenn Sprint 14
abgeschlossen ist; F-44 braucht außerdem den Verlauf-Tab aus Sprint 10
(F-27). Mit diesem Sprint ist R-24 vollständig.

## Features

- [F-44](../features/profile-event-visibility.md) — status: done (PR #3526, develop@ea1804831)
- [F-45](../features/profile-extras.md) — status: done (PR #3530)

## Out of scope

- Der Wochenrückblick für Gießvorgänge — R-25 (F-51); dieser Sprint hält einzelne Gießvorgänge nur vom Profil fern (Festlegung der Planung, widerruflich).
- Die Garten-Einstellung „wer darf Beiträge freigeben“ — R-25 (F-51), Betreiberentscheidung 2026-12-26.
- Grenzen für Beiträge, Ruhezeiten, Hashtags — wirken erst mit einem verknüpften Konto (R-25).
- Entwürfe und „Wartet auf dein OK“ — R-25 (F-52); ohne verknüpftes Konto entsteht keine solche Liste.

## Risks

- **Stoppbedingungen vor der Umsetzung (Go des Betreibers nötig).** Dieser Sprint schreibt erstmals Ereignisse eines Gartens in eine Antwort ohne Anmeldung (über die Routen aus Sprint 14) und erweitert die Rechte der RBAC-Ressource aus Sprint 14 um das Ändern der Sichtbarkeit je Ereignis (`src/backend/app/core/permissions.py`). Neue Step-up-Aktionen (`src/backend/app/domain/services/step_up_service.py`) kommen hier nicht hinzu; die einmalige Adresse und die Routen ohne Anmeldung gelten aus Sprint 14 fort. Diese Punkte ändern Auth- und RBAC-Semantik; ohne ausdrückliches Go des Betreibers beginnt die Umsetzung nicht.
- **Der Nachweis deckt nur den ersten Halbsatz.** „Mit zwei Taps“ ist ein eigener Browser-Test (F-45 `acceptance-1`); beide müssen grün sein, bevor der Sprint schließt.
- **Wochenrückblick.** REQ-055 §27 und PS-ACC-079 beschreiben den Wochenrückblick schon ohne Mastodon auf dem Profil; die Planung liefert ihn erst in Sprint 18. Die Option „Einmal pro Woche“ für das Gießen hätte bis dahin keine sichtbare Wirkung (offene Frage in F-44).
- **Wenig zu sehen bei alten Pflanzen.** Nachgetragene Ereignisse bleiben intern; ein frisch geteiltes Profil einer alten Pflanze zeigt zunächst kaum Ereignisse.
- **Bestehende Profile** aus Sprint 14 bekommen ihre Erzähl-Einstellungen nachträglich mit dem Standard (F-44).

## Review notes

- **Wertsatz erfüllt.** Erster Halbsatz: F-44 `acceptance-1` ist als TC-055-048 im Browser grün (ohne Anmeldung 53287504646, mit Anmeldung 53287637352). Zweiter Halbsatz: „mit zwei Taps“ ist als TC-055-007 grün (ohne Anmeldung 53305502967, mit Anmeldung 53314504558).
- **Wertsatz nicht im Wortlaut bestätigt.** Er gilt so, wie ihn die Planung am 2026-12-26 vorgeschlagen hat.
- **„Einmal pro Woche“ fehlt noch.** Die Einstellung für das Gießen kommt mit dem Wochenrückblick (F-51); eine Auswahl ohne Wirkung gibt es nicht.
- **Nicht geprüft:** auf einem echten Telefon.
