# Spezifikation: REQ-027 - Light-Modus (Anonymer Zugang)

```yaml
ID: REQ-027
Titel: Light-Modus (Anonymer Zugang)
Kategorie: Plattform & Deployment
Fokus: Beides
Technologie: Python, FastAPI, ArangoDB, React, TypeScript, MUI
Status: Entwurf
Version: 1.12 (§7.1: `/t/:slug/*` ist ein Link von außen, #3518); 1.11 (Externe Anreicherung im Light-Modus standardmäßig an, ein Schalter für beide Modi, #3472); 1.10 (§5.3: Oberfläche und Backend haben getrennte Bind-Variablen, #3425); 1.9 (Upgrade Light→Full umgesetzt: Moduserkennung, Versiegelung des System-Users, geführte Übernahme, #1855); 1.8 (`/api/v1/public/ai/*` nur im Light-Modus und an `get_current_user` gebunden); 1.7 (AI-Provider-Guard W-001 in der Form von v1.3 verworfen — er hätte einen Schlüssel geprüft, der das LLM nicht auswählt; Cloud-LLM im Light-Modus wird nicht abgewiesen, #2176); 1.6 (Umsetzungsstand: Moduswechsel §7a nicht implementiert #1855, AI-Provider-Guard W-001 nicht implementiert #2176, Plattform-Rolle im Light-Modus über den Modus statt über eine Mitgliedschaft; #2121); 1.5 (Rechte-Vokabular auf REQ-049 §3.1/§3.4 umgestellt)
Abhängigkeit: REQ-023 v1.6, REQ-024 v1.3, REQ-025, REQ-031
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.12 | 2027-01-02 | **#3518:** §7.1 zeigte die Seiten unter `/t/:slug/*`. Hinweis auf die umgesetzte Form (REQ-032 §2.7.1) ergänzt. |
| 1.11 | 2026-12-30 | **#3472 (Betreiberentscheidung 2026-12-30):** Der automatische Abgleich ist auch im Light-Modus standardmäßig an. Ein Schalter gilt für beide Modi (`ENRICHMENT_SCHEDULED_SYNC_ENABLED`); die nie umgesetzte Variable `ENABLE_ENRICHMENT_LIGHTMODE` und das Opt-in-Modal (UI-NFR-013 CB-001) entfallen. Grund: Gesendet werden nur Namen mitgelieferter Arten; die Quelle sieht wie im Full-Modus die IP-Adresse des Servers. |
| 1.10 | 2026-12-30 | **#3425:** §5.3 nennt, welcher Port für andere Geräte gedacht ist: nur die Oberfläche (`KAMERPLANTER_BIND_ADDRESS`); der Backend-Port bleibt über eine eigene Variable an `127.0.0.1` (REQ-023 v1.53). |
| 1.9 | 2026-10-11 | **#1855 (Upgrade Light→Full umgesetzt; Betreiberentscheidung 2026-10-09: das volle Zielbild nach §1.1 Szenario 5/6, kein engerer Betreiber-Weg).** Gemessen auf `develop` (`9c8965982`): kein Code las oder schrieb den Modus, der System-User blieb nach dem Wechsel aktiv, ein im Light-Modus ohne Authentifizierung ausgestellter `kp_`-Key authentifizierte weiter als `lead` mit beiden Zusatzberechtigungen. **Umgesetzt:** (1) **Moduserkennung (§7a.1, AK-15):** Seed-Job `deployment_mode` (fatal, nach dem Light-Seed, in beiden Modi, unter dem Migrations-Lock) → `ModeSwitchService.reconcile`; `system_meta.deployment_mode` wird verglichen und geschrieben. Fehlt der Eintrag (jede Installation vor v1.9), gilt der Vormodus als `light`, wenn `system-user` existiert — nur der Light-Seed legt ihn an. (2) **Versiegelung (§7a.2, AK-16, AK-35):** bei **jedem** Full-Start: System-User `is_active=false`, alle seine API-Keys `revoked`, alle Sitzungen beendet (`revoke_all_for_user`), seine Kalender-Feeds im System-Tenant gelöscht; idempotent, nur Lebendes wird angefasst. Damit ist auch die von #1844 entschiedene Ausnahme (`create_api_key`, Kalender-Feeds im Light-Modus) über den Wechsel hinaus geschlossen. (3) **Übernahme (§7a.2, §7a.4, AK-17–AK-21, AK-28):** `pending_takeover` beim ersten Full-Start nach Light (nur, solange die Mitgliedschaft des System-Users im System-Tenant aktiv ist); `GET /api/v1/system/takeover-status`, `POST /api/v1/system/takeover` `{accept}` (nur Full-Modus). **Berechtigt** ist der Plattform-Admin oder — ohne einen — das am frühesten angelegte aktive Personenkonto (nicht der System-User, kein Service-Account); andere erhalten `pending`, aber weder Name noch Zählung, und 403 beim Entscheiden; ein API-Key wird abgelehnt (403). Der Eintrag wird atomar beansprucht (zwei Entscheidungen können nicht beide gewinnen), ein Fehler öffnet ihn wieder. **Annehmen:** Mitgliedschaft des System-Users `is_active=false` (bleibt für den Downgrade), Aufrufer `lead` + `management`/`technical` durch die eine Beitrittstür (`_create_membership_unless_erasing`) bzw. Anhebung einer bestehenden Mitgliedschaft (Roundtrip), `owner_user_key` und `name` (= Anzeigename) des Tenants, **Slug bleibt**. Kein Ressourcendokument wird umgeschrieben (gemessen: gleiche `_rev`). Onboarding gilt als abgeschlossen. **Ablehnen:** System-Tenant bleibt aktiv mit `owner_user_key = system-user`. **Beide:** ohne aktiven Plattform-Admin wird der Aufrufer erster Plattform-Admin (Plattform-Tenant wird bei Bedarf angelegt). Sicherheits-Audit: `via: mode_switch` (Start) bzw. `light_mode_takeover`, neue Aktion `tenant_taken_over`. (4) **Downgrade teilweise (§7a.3, AK-22):** ein Light-Start reaktiviert den System-User und seine Mitgliedschaft (`lead` + beide Scopes) und verwirft eine offene Übernahme. **Abweichungen vom Zielbild:** Szenario 5 Schritt 5 — die Registrierung legt weiterhin den persönlichen Tenant an (die Registrierung kennt den Moduswechsel nicht; ablehnen heißt: in diesem weiterarbeiten); Schritt 7d — `is_active=false` statt `status: "left"` (das Modell kennt kein `status`); Schritt 7a — Name = Anzeigename statt „{display_name}s Garten“ (wie `create_personal_tenant`). Die Übernahme verlangt keinen Step-up (Bootstrap ohne Inhaber einer Rolle; begründet in `test_credential_changes_go_through_the_step_up`). **Weiter nicht implementiert:** AK-23 (gesperrten/gelöschten System-Tenant reaktivieren bzw. neu anlegen), AK-24 (Auto-Assign der Stammdaten beim Downgrade), AK-26 als E2E. **Security-Review (gleiche Version):** (SEC-002/008) Ohne Plattform-Admin entscheidet nur das früheste Konto, das **nach** dem Öffnen der Übernahme (`pending_takeover.created_at`) angelegt wurde, aktiv, kein Service-Account, mit `email_verified == true` (das Flag, nicht der Nachweis `email_confirmed_at` — sonst könnte auf einer Instanz ohne Mailversand niemand entscheiden) und einer aktiven Mitgliedschaft im eigenen persönlichen Tenant. (SEC-003) Annehmen und Ablehnen verlangen den Step-up des Kontos, neue Aktion `light_mode_takeover`, gebunden an `system-tenant` (`TARGETED_ACTIONS`); die Begründung „kein Step-up“ entfällt. (SEC-004) Kein „erst löschen, dann arbeiten“: Die Übernahme wird mit `claim_id`/`claimed_at` beansprucht (TTL 10 min), die Berechtigung nach dem Claim erneut geprüft (sonst freigegeben, 403), und `pending_takeover` erst nach Erfolg entfernt. Scheitert ein Schritt nach `take_over_light_mode_tenant`, macht `undo_light_mode_takeover` dessen Schreibvorgänge rückgängig (Quittung `TakeoverReceipt`); nur bei gelungener Rücknahme wird der Claim freigegeben, sonst bleibt er bis zum Ablauf der TTL stehen (Log `critical`). Der Dienst lehnt einen API-Key selbst ab, nicht nur die Route. (SEC-005) Neue Audit-Aktionen `takeover_accepted` / `takeover_declined` (Akteur, Tenant, `platform_admin_granted`), `takeover_reverted` und eine Sammelzeile `system_account_sealed` (`revoked_counts`, `via: mode_switch`); das AK-60-Inventar von REQ-024 nennt sie noch nicht (bräuchte eine REQ-024-Version, offen). (SEC-006) `FullAuthProvider`, `AuthService.authenticate_api_key` (Full-Modus) und der MCP-Authenticator lehnen `system-user` im Full-Modus unabhängig vom gespeicherten Zustand ab (`system_account_refused`). (SEC-007) Ein Light-Start mit aktiven Personenkonten außer dem System-User schreibt `light_mode_start_with_person_accounts` auf Stufe `critical` mit der Anzahl; **nicht fatal**, weil Szenario 7/8 und NK-01 den Downgrade als reinen Variablenwechsel festlegen — ein Schalter `KAMERPLANTER_ALLOW_DOWNGRADE` würde das brechen und ist nicht eingeführt. (SEC-001) Siehe Risiko-Hinweis in §7a. **Security-Review Runde 2 (gleiche Version):** (R2-001) Die Quittung `TakeoverReceipt` wird vor dem ersten Schreibvorgang angelegt und von `take_over_light_mode_tenant` und `grant_first_platform_admin` mit jedem Schreibvorgang gefüllt (beide nehmen sie vom Aufrufer entgegen); scheitert ein Schritt mittendrin — auch eine Audit-Zeile —, nimmt allein `ModeSwitchService` alles Geschriebene zurück, einschließlich der `platform`-Mitgliedschaft. Die Plattform-Tenant-Anlage wird nicht zurückgenommen (idempotent, ohne Mitgliedschaft wirkungslos). (R2-002) Scheitert das Zurücknehmen, speichert der Dienst die Restquittung am `pending_takeover`-Dokument (`needs_attention: true`, Audit `takeover_undo_failed`) und hält den Claim; wer ihn nach Ablauf der TTL beansprucht, nimmt zuerst die gespeicherte Quittung zurück und entscheidet erst danach (sonst 409). Ein Light-Start verwirft eine solche Übernahme erst, nachdem die Quittung zurückgenommen ist. (R2-003) Eine Entscheidung schreibt nur innerhalb der halben TTL (danach Zurücknahme und 409), nimmt nur zurück, solange sie den Claim noch hält, und gilt nur, wenn `complete_pending_takeover` ihren Claim tatsächlich entfernt (sonst 409, kein `takeover_accepted`). Zusätzlich: Abweisungen werden als `takeover_refused` mit Grund auditiert, die Entscheidung trägt die Step-up-Methode (`step_up_method`), und ein Step-up-Faktor für `light_mode_takeover` wird nur einem Konto ausgestellt, das entscheiden darf. (R2-004) Siehe offene Betreiberentscheidung in §7a. **Security-Review Runde 3 (gleiche Version):** (W-1) Die Absicht, eine `lead`- oder `platform`-Mitgliedschaft anzulegen, steht vor dem Insert in der Quittung; scheitert eine Prüfung nach dem Insert, findet das Undo die Mitgliedschaft über Konto und Tenant. (W-2) Das Undo prüft vor jedem Schritt, ob die Entscheidung den Claim noch hält; ist er weg oder lässt sich die Restquittung nicht speichern, schreibt der Dienst `takeover_undo_failed` mit Grund `undo_failed_receipt_not_stored` und loggt den Rest pseudonymisiert als `critical`. (W-3) Die gespeicherte Quittung enthält das entscheidende Konto nicht mehr (nur im Speicher); die Audit-Zeilen des Undo nennen den Akteur der laufenden Entscheidung bzw. das System-Konto. (W-4) Ein inzwischen gelöschter Tenant gilt beim Undo als „nichts mehr zurückzunehmen“ (`critical`-Log, kein dauerhafter 409), und solange eine Restquittung besteht, zählt der Light-Garten bei der Kontolöschung nicht als persönlicher Garten des Kontos. (W-5) `GET /system/takeover-status` und `POST /system/takeover` sind pro Konto auf `RATE_LIMIT_TAKEOVER` (Standard 10/Minute) begrenzt; ein 404 ohne offene Übernahme wird nicht mehr auditiert. |
| 1.8 | 2026-10-09 | **Betreiberentscheidung zu PR #2208 (REQ-031 v2.6 §5.3):** `/api/v1/public/ai/ask` und `/api/v1/public/ai/health` werden **nur im Light-Modus** registriert (§6.2) und hängen an `get_current_user`; im Light-Modus löst das den System-User auf, der Light-Frontend braucht also weiterhin kein Login. Im Full-Modus existieren die Pfade nicht mehr (`404`, BREAKING für Full-Modus-Aufrufer); die Wissensfrage dort ist `POST /api/v1/t/{slug}/ai/knowledge/ask` mit Consent `ai_knowledge_question`. Vorher in beiden Modi anonym — im Full-Modus ein LLM-Aufruf an Consent und Tagesbudget vorbei. §2.1 Matrix angepasst. |
| 1.7 | 2026-10-09 | **#2176 (W-001 korrigiert).** Gemessen gegen `develop` (`6f93331f2`): Das LLM wählt allein der Knowledge Service über seine eigene Umgebungsvariable `LLM_PROVIDER` (`src/knowledge-service/app/config.py:61`, Fabrik `create_llm_adapter` in `src/knowledge-service/app/llm/__init__.py`); die `/ask`-Anfrage des Backends nennt keinen Provider (`src/backend/app/data_access/external/knowledge_service_adapter.py:197`), und `ask_public` löst gar keinen Provider auf (`src/backend/app/domain/services/ai_assistant_service.py:505`). Der in v1.3 spezifizierte Guard `validate_light_mode_ai_config()` hätte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY` geprüft — einen Eintrag, der das tatsächlich angesprochene LLM nicht bestimmt. Er wäre auch umgesetzt wirkungslos gewesen: ein Backend mit lokalem Eintrag startet, während der Knowledge Service mit `LLM_PROVIDER=anthropic` jede Frage in die Cloud schickt. §2.1, §6.1, §6.1.1 und AK-29–AK-34 beschreiben deshalb den tatsächlichen Stand (keine Durchsetzung, Betreiberpflicht); der Entwurf von v1.3 ist **verworfen**, `AI_PUBLIC_PROVIDER_KEY` wird nicht eingeführt. Neues **AK-36** hält das eigentliche Ziel fest (kein Cloud-LLM im Light-Modus, geprüft am Knowledge Service) — nicht implementiert, Ort und Form der Prüfung sind eine offene Betreiberentscheidung. Audit-Marker in §2.1 an den Code angeglichen (`tenant_key="public"`, nicht `null`). Einzige Code-Änderung: Der Knowledge Service fiel bei einem unbekannten `LLM_PROVIDER` still auf den Anthropic-Adapter zurück; er verweigert jetzt den Start. |
| 1.6 | 2026-10-05 | **#2121 (MT-025, Umsetzungsstand markiert; reine Spec-Änderung).** Gemessen gegen `develop` (`b064e63b7`): (1) **Moduswechsel (§1.1 Szenarien 5–8, §7a, AK-15–AK-28) ist nicht implementiert** (#1855): kein Code liest oder schreibt `system_meta`, es gibt weder `POST /system/takeover` noch `GET /system/takeover-status`, der System-User bleibt nach einem Wechsel auf `full` aktiv; `OnboardingService` trägt nur ein `takeover_accepted`-Flag. Die Abschnitte bleiben als Zielbild, jeweils mit Status. Neues **AK-35**: ein im Light-Modus ausgestellter API-Key ist nach dem Wechsel auf `full` ungültig — heute bleibt er gültig (der Key prüft nur sich selbst und `is_active` des System-Users), ebenfalls #1855. (2) **AI-Provider-Guard (§6.1.1, AK-29–AK-34) ist nicht implementiert** (#2176): `validate_light_mode_ai_config` und `StartupConfigurationError` existieren nicht. (3) **§3.4/AK-12:** Der System-User erhält **keine** Mitgliedschaft im Platform-Tenant; Plattform-Admin ist er, weil `is_platform_admin` im Light-Modus immer wahr ist. Die Szenario-Rollen auf `lead` (+ Zusatzberechtigungen) nachgezogen (vorher `admin`). |
| 1.5 | (vorher) | Rechte-Vokabular auf REQ-049 §3.1/§3.4 umgestellt. |
| 1.4 | 2026-04-27 | **W-012 + W-015 + W-017:** §1 Klarstellungs-Tabelle „Was deaktiviert / was aktiv bleibt" — technische Datenschutz-Maßnahmen (GPS-Rundung, IP-Anonymisierung, EXIF-Strip, HTTPS, Rate Limiting) bleiben aktiv (W-012). Service Accounts in §2.1 als deaktiviert markiert; §1.1 Szenario 5 um Migrations-Hinweis für externe Integrationen erweitert (W-015). §6.1 Lifespan ruft `ensure_system_user_calendar_feed_token()` auf; §6.2 Klarstellung dass CalendarFeed-Endpunkt in beiden Modi aktiv ist (W-017). |
| 1.3 | 2026-04-27 | **W-001 Fix (AI-Provider-Guard):** Startup-Validierung `validate_light_mode_ai_config()` ergänzt (§6.1). Whitelist `LIGHT_MODE_ALLOWED_PROVIDER_TYPES = {'ollama', 'openai_compatible'}` + Loopback-Heuristik für `base_url` bei `openai_compatible`. Hard-Crash bei Cloud-Provider-Konfiguration im Light-Modus. Kein Override-Flag. Sechs neue Abnahmekriterien (AK-29 bis AK-34). |
| 1.2 | 2026-03-16 | **Bidirektionaler Moduswechsel:** Upgrade Light→Full (System-Tenant-Übernahme durch ersten registrierten User, Platform-Admin-Transfer), Downgrade Full→Light (Datenverlust akzeptabel, System-User/Tenant-Reaktivierung, Multi-Tenant-Daten verwaist). Neue Szenarien 5–8, Upgrade-/Downgrade-API, Abnahmekriterien. |
| 1.1 | 2026-03-16 | **Platform-Tenant im Light-Modus:** System-User erhält automatisch admin-Membership im Platform-Tenant. Alle globalen Stammdaten (Species, Pests, Diseases, Treatments, Fertilizers, NutrientPlans) werden via `tenant_has_access`-Kanten dem System-Tenant zugewiesen. Seed-Logik erweitert um Platform-Tenant-Erstellung und Auto-Assign. |
| 1.0 | 2026-02-27 | Erstversion — Light-Modus als Deployment-Option für lokale Instanzen |

## 1. Business Case

**User Story (Einzelnutzer ohne Login):** "Als Zimmerpflanzen-Besitzer mit 5 Pflanzen auf einem Raspberry Pi möchte ich die App einfach im Browser öffnen und sofort meine Pflanzen verwalten können — ohne mich registrieren, anmelden oder ein Passwort merken zu müssen."

**User Story (Heimnetzwerk):** "Als Hobby-Gärtner mit einem Home-Server möchte ich Kamerplanter im lokalen Netzwerk betreiben und von Laptop, Tablet und Handy darauf zugreifen — ohne dass jedes Gerät ein eigenes Login braucht."

**User Story (Schnelleinstieg):** "Als Erstnutzer möchte ich die App ausprobieren können, ohne vorher eine E-Mail-Adresse angeben zu müssen — damit ich sofort sehe, ob die App zu meinen Bedürfnissen passt."

**User Story (Kein Overhead):** "Als Einzelnutzer auf meinem eigenen Rechner will ich nichts von Tenants, Mitgliederverwaltung, DSGVO-Consent-Bannern oder Einladungssystemen sehen — weil diese Konzepte für mich als einzigen Nutzer irrelevant sind."

**User Story (Onboarding ohne Login):** "Als neuer Nutzer im Light-Modus möchte ich den Onboarding-Wizard (REQ-020) direkt beim ersten Start durchlaufen können — ohne vorher einen Account anlegen zu müssen."

**Beschreibung:**

Zwei Findings aus dem Casual-Houseplant-User-Review ([spec/analysis/casual-houseplant-user-review.md](../requirements-analysis/casual-houseplant-user-review.md)) motivieren diese Anforderung:

- **N-002 (Registrierung als Pflicht vor dem ersten Nutzen):** Bevor ein Casual User irgendetwas tun kann, muss er sich registrieren, E-Mail verifizieren und einen Tenant erstellen — das ist ein Dealbreaker für jemanden mit 3 Zimmerpflanzen auf der Fensterbank.
- **F-003 (Mandantenverwaltung und DSGVO-Formulare):** Concepts wie "Tenants", "Mitgliederverwaltung", "Consent-Banner" und "Datenschutz-Einstellungen" sind Overhead für Einzelnutzer auf lokalen Instanzen.

Der Light-Modus ist ein **Deployment-Modus** für geschlossene Netzwerke und lokale Instanzen (Raspberry Pi, Home-Server, einzelner PC, Docker Compose auf dem Laptop). Er deaktiviert Auth, Tenants und DSGVO-Consent auf Konfigurationsebene — die App funktioniert sofort nach dem Öffnen.

<!-- Quelle: Widerspruchsanalyse W-002 -->
**Rechtliche Abgrenzung — DSGVO-Haushaltsausnahme (Art. 2 Abs. 2 lit. c):**

Der Light-Modus stützt sich auf die **Haushaltsausnahme** der DSGVO: Die Verordnung findet keine Anwendung auf die Verarbeitung personenbezogener Daten durch natürliche Personen zur Ausübung ausschließlich persönlicher oder familiärer Tätigkeiten. Der Light-Modus ist daher **ausschließlich für private Deployments** vorgesehen:
- `localhost` / einzelner Rechner
- Geschlossenes Heimnetzwerk (hinter Router-Firewall)
- Raspberry Pi ohne Port-Forwarding
- VPN-geschütztes LAN

**Wenn der Light-Modus außerhalb der Haushaltsausnahme betrieben wird** (öffentlich erreichbar, gewerblicher Einsatz, Cloud-Hosting), MUSS der Betreiber auf den Full-Modus wechseln. Das System kann dies nicht automatisch erzwingen, aber die Deployment-Dokumentation MUSS diesen Sachverhalt prominent darstellen.

<!-- Quelle: Widerspruchsanalyse W-012 -->
**Was im Light-Modus deaktiviert ist (DSGVO-Mechanismen):**

| Mechanismus | Status |
|-------------|--------|
| Consent-Banner und Consent-Erfassung | Deaktiviert (kein User → kein Consent möglich) |
| DSGVO-Self-Service-Endpunkte unter `/api/v1/privacy/` | Nicht registriert |
| Erasure-Workflow (REQ-025 §3.1) | Inaktiv (kein User → keine Löschung) |
| Audit-Logs für personenbezogene Verarbeitung | Inaktiv |
| Passwort des System-Kontos setzen (`POST /api/v1/users/me/password`) | Abgewiesen (403): Das Konto wird von jeder Anfrage ohne Anmeldung benutzt, ein hier gesetztes Passwort wäre nach dem Wechsel in den Full-Modus eine gültige Anmeldung für den, der es gesetzt hat |
| Einladungen in den System-Tenant (`POST /api/v1/tenants/{slug}/invitations/{email,link}`) | Abgewiesen (403): Der Light-Modus kennt nur ein Konto; ein hier ausgestellter Einladungs-Token würde nach dem Wechsel in den Full-Modus eine Mitgliedschaft über die Betreiberdaten gewähren |

**Was im Light-Modus AKTIV BLEIBT (technische Datenschutz-Maßnahmen):**

| Maßnahme | Status | Begründung |
|----------|--------|-----------|
| **GPS-Rundung auf 2 Dezimalstellen** vor Wetter-API-Aufruf (REQ-025 DP-002) | **Aktiv** | Schützt vor Klartext-Standortübertragung an Drittland-Provider — implementierungsseitig, nicht consent-abhängig |
| **IP-Anonymisierung** in Logs (NFR-011 R-03) | **Aktiv** | Reduziert Log-Größe und respektiert Privacy auch im LAN-Betrieb |
| **EXIF-Strip beim Foto-Upload** (NFR-013 §6.4 Default) | **Aktiv** | Verhindert versehentliche Übertragung von GPS-/Geräte-Identifiern in Backups |
| **HTTPS-Enforcement** | **Aktiv** | Auch im LAN: schützt vor Mitlesen durch andere Geräte |
| **Rate Limiting** (slowapi) | **Aktiv** | Schutz vor Bot-Scans, falls Light-Modus aus Versehen exponiert wird |
| **Input-Validation** (Pydantic + ORM-Parameterisierung) | **Aktiv** | Generelle Sicherheit, unabhängig von DSGVO |

Begründung: Diese Maßnahmen sind **implementierungsseitig**, nicht consent-abhängig. Sie schützen vor Drittland-Datenübermittlung und passiven Mitlese-Angriffen unabhängig vom DSGVO-Consent-Mechanismus.
<!-- /Quelle: Widerspruchsanalyse W-012 -->

**Kernkonzepte:**

**Deployment-Modi — `KAMERPLANTER_MODE`:**

Eine einzige Environment-Variable steuert den Betriebsmodus:

| Modus | Wert | Zielgruppe | Netzwerk |
|-------|------|-----------|----------|
| **Full** (Standard) | `full` | Mehrbenutzerbetrieb, SaaS, Gemeinschaftsgärten | Öffentliches Internet, VPN |
| **Light** | `light` | Einzelnutzer, Familien, kleine Gruppen im LAN | Geschlossenes Heimnetzwerk, localhost |

**System-User — Impliziter Nutzer im Light-Modus:**

Beim ersten Start im Light-Modus erzeugt das System automatisch einen **System-User** und einen **System-Tenant**. Alle Aktionen werden diesem User zugeordnet, ohne dass eine Authentifizierung stattfindet.

**Auth-Adapter-Pattern — Austauschbare Authentifizierung:**

Die bestehende Architektur verwendet bereits das Adapter-Pattern (z.B. `IEmailService` → `ConsoleEmailAdapter`/`SmtpEmailAdapter`). Für den Light-Modus wird dieses Pattern auf die Authentifizierung angewendet:

```
IAuthProvider (ABC)
  ├── FullAuthProvider     → JWT + Login + Registrierung (REQ-023)
  └── LightAuthProvider    → System-User, kein Token, immer authentifiziert
```

### 1.1 Szenarien

**Szenario 1: Erster Start im Light-Modus — Raspberry Pi**
```
Voraussetzung: Docker Compose mit KAMERPLANTER_MODE=light

1. Nutzer öffnet http://raspberry:5173 im Browser
2. System erkennt: Erster Start (kein System-User in DB)
3. System erstellt automatisch:
   - System-User: display_name="Gärtner", email="system@local", status=active
   - System-Tenant: name="Mein Garten", slug="mein-garten", type=personal
   - Membership: System-User → System-Tenant, role=admin
4. Onboarding-Wizard (REQ-020) startet direkt (Schritt 1: Erfahrungsstufe)
5. Kein Login-Screen, kein Registrierungs-Formular, kein Consent-Banner
```

**Szenario 2: Mehrere Geräte im LAN — Familiennutzung**
```
Voraussetzung: Light-Modus auf Home-Server

1. Partnerin öffnet Kamerplanter auf dem Tablet
2. Kein Login nötig — System-User wird automatisch verwendet
3. Beide Geräte sehen dieselben Pflanzen (gleicher System-Tenant)
4. Alle Änderungen werden dem System-User zugeordnet
```

**Szenario 3: Onboarding ohne Login-Schritt**
```
Voraussetzung: Light-Modus, erster Start

1. Frontend erkennt: Modus = light
2. Onboarding-Wizard (REQ-020) startet bei Schritt 1 (Erfahrungsstufe)
   → Login-Schritt wird übersprungen (kein Schritt 0)
3. Nutzer wählt Erfahrungsstufe, Starter-Kit, Standort → fertig
4. Pflanzen sind sofort sichtbar
```

**Szenario 4: API-Zugriff ohne Token**
```
Voraussetzung: Light-Modus

1. Frontend sendet API-Request OHNE Authorization-Header:
   GET /api/v1/t/mein-garten/sites
2. get_current_user (LightAuthProvider) gibt System-User zurück
3. get_current_tenant löst "mein-garten" auf, prüft Membership → OK
4. Response: Sites des System-Tenants
```

<!-- Quelle: Bidirektionaler Moduswechsel v1.2 -->
> **Umsetzungsstand (v1.9, #1855):** Szenario 5 und 6 sind umgesetzt, Szenario 7 und 8 teilweise (§7a, Abweichungen im
> Changelog v1.9). Abweichend vom Text unten legt die Registrierung (Schritt 5) weiterhin den persönlichen Tenant an; die
> Systemmitgliedschaft wird mit `is_active=false` beendet (Schritt 7d); der Tenant erhält den Anzeigenamen (Schritt 7a).
> Beim Downgrade (Szenario 7) werden System-User und seine Mitgliedschaft reaktiviert; Schritte 4b und 6 sind
> **nicht implementiert**.

**Szenario 5: Upgrade von Light auf Full — System-Tenant-Übernahme**
```
Voraussetzung: Nutzer hat im Light-Modus 30 Pflanzen, 3 Standorte, 5 Nährstoffpläne angelegt

1. Nutzer möchte Kamerplanter mit Freund teilen
2. Ändert KAMERPLANTER_MODE=full, startet neu
3. Backend erkennt: Moduswechsel (vorher light, jetzt full)
   → System-User (system@local) wird auf status: "inactive" gesetzt
   → Platform-Tenant und System-Tenant bleiben bestehen
4. Beim nächsten Aufruf: Login-Screen erscheint
5. Nutzer registriert sich (REQ-023) → persönlicher Tenant wird NICHT erstellt
6. Stattdessen: System erkennt System-Tenant mit Daten
   → Übernahme-Dialog: "Es gibt bestehende Daten (30 Pflanzen, 3 Standorte).
      Möchten Sie diese in Ihr Konto übernehmen?"
7. Nutzer bestätigt → System-Tenant wird in-place übernommen:
   a) system-tenant.name → "{display_name}s Garten"
   b) system-tenant.type bleibt "personal"
   c) Neue Membership: registrierter User → system-tenant (role: lead, admin_scopes: [management, technical])
   d) System-User-Membership wird auf status: "left" gesetzt
   e) Neuer User erhält lead-Membership im Platform-Tenant (= erster KA-Admin)
8. Alle 30 Pflanzen, Standorte, Nährstoffpläne etc. gehören jetzt dem neuen User
9. Neuer User kann jetzt weitere Mitglieder einladen (REQ-024)
10. **Externe Integrationen (W-015):** Home Assistant, Grafana, CI/CD und ähnliche M2M-Clients riefen die API im Light-Modus ohne Auth auf. Nach dem Upgrade müssen sie auf **Service-Account-API-Keys** umgestellt werden (REQ-023 §3.7). Tenant-Admin generiert die Keys über die Settings → Integrationen-Sektion und konfiguriert sie in den externen Systemen. Bestehende HA-Konfigurationen funktionieren ohne Anpassung weiter, bis das nächste API-Polling den 401 zurückbekommt — dann ist Migration fällig.
```

**Szenario 6: Upgrade Light→Full — Übernahme ablehnen**
```
Voraussetzung: Wie Szenario 5

1-5. Wie Szenario 5
6. Nutzer lehnt Übernahme ab: "Nein, neu starten"
7. System erstellt persönlichen Tenant für den neuen User (Standard REQ-024)
8. System-Tenant bleibt mit status: "active" bestehen (verwaist)
   → Nur über KA-Admin-Panel einsehbar/löschbar
9. Neuer User erhält lead-Membership im Platform-Tenant (= KA-Admin)
10. KA-Admin kann System-Tenant später über Admin-Panel löschen oder
    einem anderen User zuweisen
```

**Szenario 7: Downgrade von Full auf Light**
```
Voraussetzung: Full-Modus mit 3 Usern, 2 Tenants, 50 Pflanzen verteilt

1. Admin ändert KAMERPLANTER_MODE=light, startet neu
2. Backend erkennt: Moduswechsel (vorher full, jetzt light)
3. System prüft: System-User vorhanden?
   a) Ja → System-User wird auf status: "active" gesetzt
   b) Nein → System-User + System-Tenant werden neu erstellt (Seed-Logik)
4. System prüft: System-Tenant vorhanden?
   a) Ja → System-Tenant wird reaktiviert (status: "active")
   b) Nein → System-Tenant wird neu erstellt
5. System-User erhält lead-Membership in System-Tenant + Platform-Tenant
6. Auto-Assign: Alle globalen Stammdaten → System-Tenant
7. Frontend: Kein Login-Screen, arbeitet als System-User im System-Tenant

WICHTIG — Datenverlust:
- Alle anderen Tenants und deren Daten bleiben in der DB, sind aber im
  Light-Modus nicht erreichbar (nur System-Tenant ist operativ)
- User-Accounts, Memberships, Einladungen sind nicht sichtbar
- Bei erneutem Upgrade auf Full sind die Daten wieder zugänglich
```

**Szenario 8: Roundtrip Light → Full → Light**
```
Phase 1 — Light:
  System-User hat 10 Pflanzen im System-Tenant

Phase 2 — Upgrade auf Full:
  Nutzer registriert sich als "Anna", übernimmt System-Tenant
  Anna hat jetzt 10 Pflanzen, lädt Freund "Max" ein
  Max erstellt eigenen Tenant mit 5 Pflanzen
  Anna erstellt 20 weitere Pflanzen → insgesamt 30

Phase 3 — Downgrade auf Light:
  System-User wird reaktiviert, System-Tenant wird reaktiviert
  System-User sieht die 30 Pflanzen im System-Tenant (Annas Daten)
  Max' separater Tenant (5 Pflanzen) ist nicht sichtbar, aber in DB erhalten
  Anna und Max können sich nicht anmelden (Auth deaktiviert)

Phase 4 — Erneuter Upgrade auf Full:
  Anna meldet sich an → System-Tenant-Übernahme-Dialog erscheint erneut
  Anna übernimmt → hat wieder 30 Pflanzen
  Max meldet sich an → sein Tenant mit 5 Pflanzen ist wieder da
```
<!-- /Quelle: Bidirektionaler Moduswechsel v1.2 -->

## 2. Deployment-Modi-Vergleich

### 2.1 Feature-Visibility-Matrix

| Feature | Light-Modus | Full-Modus |
|---------|:-----------:|:----------:|
| **Login-Screen** | Ausgeblendet | Sichtbar |
| **Registrierung** | Ausgeblendet | Sichtbar |
| **Passwort-vergessen** | Ausgeblendet | Sichtbar |
| **JWT-Token** | Nicht verwendet | Erforderlich |
| **Onboarding-Wizard** | Startet direkt (ohne Login) | Nach Login/Registrierung |
| **Tenant-Switcher** | Ausgeblendet | Sichtbar |
| **Mitgliederverwaltung** | Ausgeblendet | Sichtbar |
| **Einladungssystem** | Ausgeblendet | Sichtbar |
| **Standort-Zuweisungen** | Ausgeblendet | Sichtbar |
| **DSGVO-Consent-Banner** | Ausgeblendet | Sichtbar |
| **Datenschutz-Einstellungen** | Ausgeblendet | Sichtbar |
| **Account-Einstellungen** | Eingeschränkt (nur Sprache, Erfahrungsstufe) | Vollständig |
| **Pflanzen verwalten** | Vollständig | Vollständig |
| **Standorte verwalten** | Vollständig | Vollständig |
| **Pflegeerinnerungen** | Vollständig | Vollständig |
| **Düngung & Bewässerung** | Vollständig | Vollständig |
| **Erntemanagement** | Vollständig | Vollständig |
| **IPM/Pflanzenschutz** | Vollständig | Vollständig |
| **Aufgabenplanung** | Vollständig (ohne User-Zuweisung) | Vollständig |
| **Phasensteuerung** | Vollständig | Vollständig |
| **Stammdaten-Import** | Vollständig | Vollständig |
| **Externe Anreicherung** | Aktiv (Standard), abschaltbar mit `ENRICHMENT_SCHEDULED_SYNC_ENABLED=false`. Gesendet werden nur Namen mitgelieferter Arten; die Quelle sieht wie im Full-Modus die IP-Adresse des Servers (REQ-011 §1.3) | Wie im Light-Modus, derselbe Schalter; keine Einwilligungsabfrage (REQ-025 §3.6) |
| **KI-Glossar (REQ-035)** | Vollständig (kein Login, kein Consent) — wenn `AI_FEATURES_ENABLED=true` | Vollständig |
| **KI-Wissensfragen (`/api/v1/public/ai/ask`, REQ-031 v2.6 §5.3)** | Vollständig als System-User, ohne Login (Rate-Limit pro IP) — wenn `AI_FEATURES_ENABLED=true` | Nicht gemountet (`404`); Wissensfrage über `POST /t/{slug}/ai/knowledge/ask` mit Rolle, KI-Schaltern, Consent `ai_knowledge_question` und Tagesbudget |
| **KI-Tipp-Karten (REQ-031 §6.2)** | Ausgeblendet — braucht Tenant-Kontext | Vollständig |
| **KI-Daily-Tip (REQ-031 §6.3)** | Ausgeblendet — braucht Tenant-Kontext | Vollständig |
| **"Warum?"-Buttons (REQ-031 §6.4)** | Ausgeblendet | Vollständig |
| **KI-Chat-Drawer (REQ-031 §6.5)** | Ausgeblendet | Vollständig (ab Intermediate) |
| **KI-Diagnose-Assistent (REQ-036)** | Ausgeblendet — Hinweis "Anmelden, um Diagnose zu nutzen" | Vollständig |
| **KI-Provider-Settings (REQ-031 §6.6)** | Ausgeblendet (System-Default-Provider wird genutzt) | Vollständig (Tenant-Admin) |
| **Service Accounts (REQ-023 §3.7)** <!-- W-015 --> | Deaktiviert (im Light-Modus gibt es keine Auth — externe Integrationen wie Home Assistant rufen die API ohne Bearer-Token auf) | Vollständig (Tenant-Admin / Platform-Admin) |

<!-- Quelle: REQ-031 v2.0 -->

**KI-Verhalten im Light-Modus:** Im Light-Modus DARF keine KI-Anfrage ein Cloud-LLM erreichen, weil kein Nutzer einen Consent erteilen kann. Welches LLM antwortet, entscheidet allein der Knowledge Service über seine Umgebungsvariable `LLM_PROVIDER` (LLM-Adapter siehe REQ-031 §1.2); das Backend übergibt keinen Provider. Für den Light-Modus MUSS der Betreiber den Knowledge Service daher mit einem lokalen LLM betreiben (`LLM_PROVIDER=ollama` oder `openai_compatible` mit lokaler `LLM_API_URL`) — oder `AI_FEATURES_ENABLED=false` setzen. Der Knowledge-Service-Aufruf erfolgt strikt mit `context = null` (kein Tenant-Kontext). Audit-Eintrag wird mit `tenant_key="public"` und `user_key=null` geschrieben.

<!-- Quelle: Widerspruchsanalyse W-001 -->
**Enforcement (W-001) — nicht implementiert (v1.7, #2176):** Die Regel wird heute **nicht** technisch durchgesetzt; ein Knowledge Service mit `LLM_PROVIDER=anthropic` beantwortet auch im Light-Modus jede Frage über die Cloud. Der Entwurf aus v1.3 (Startup-Prüfung eines `ai_provider_configs`-Eintrags hinter `AI_PUBLIC_PROVIDER_KEY`) ist verworfen, weil dieser Eintrag das LLM nicht auswählt (§6.1.1). Das Ziel steht als AK-36.
<!-- /Quelle: Widerspruchsanalyse W-001 -->

### 2.2 Ausgeblendete UI-Elemente im Light-Modus

| Bereich | Element | Begründung |
|---------|---------|-----------|
| **Sidebar/Navigation** | "Mitglieder"-Menüpunkt | Kein Multi-User |
| **Sidebar/Navigation** | "Einladungen"-Menüpunkt | Kein Multi-User |
| **App-Bar** | Tenant-Switcher-Dropdown | Nur ein Tenant |
| **App-Bar** | User-Avatar + Logout-Button | Kein Login |
| **AccountSettingsPage** | Tab "Sicherheit" (Passwort ändern, Auth-Provider) | Kein Login |
| **AccountSettingsPage** | Tab "Sessions" (aktive Sitzungen) | Kein Login |
| **AccountSettingsPage** | Tab "Datenschutz" (DSGVO-Einstellungen) | Kein personenbezogener Datenschutz |
| **Aufgaben** | "Zuweisen an"-Dropdown bei Tasks | Nur ein User |
| **Standorte** | "Zuweisungen"-Tab auf Location-Detailseite | Kein Multi-User |
| **Routes** | `/login`, `/register`, `/forgot-password` | Nicht erreichbar |
| **Routes** | `/t/{slug}/members`, `/t/{slug}/invitations` | Nicht erreichbar |

## 3. System-User- und System-Tenant-Definition

### 3.1 System-User

Beim ersten Start im Light-Modus wird ein vordefinierter System-User erzeugt:

```python
SYSTEM_USER = User(
    key="system-user",
    email="system@local",
    display_name="Gärtner",       # i18n: "Gardener" (EN)
    status="active",
    email_verified=True,
    avatar_url=None,
    locale="de",
    timezone="Europe/Berlin",
    created_at=datetime.now(UTC),
    updated_at=datetime.now(UTC),
)
```

**Eigenschaften:**
- `_key: "system-user"` — Deterministisch, kein zufälliger Key
- `email: "system@local"` — Interne Kennung, wird nirgends angezeigt
- Kein Passwort-Hash (kein Login nötig)
- `email_verified: True` — Keine Verifizierung nötig
- `status: "active"` — Sofort einsatzbereit

### 3.2 System-Tenant

```python
SYSTEM_TENANT = Tenant(
    key="system-tenant",
    name="Mein Garten",           # i18n: "My Garden" (EN)
    slug="mein-garten",
    type="personal",
    description="",
    status="active",
    max_members=None,
    settings={"locale": "de", "timezone": "Europe/Berlin"},
    created_at=datetime.now(UTC),
    updated_at=datetime.now(UTC),
)
```

**Eigenschaften:**
- `_key: "system-tenant"` — Deterministisch
- `slug: "mein-garten"` — Wird in API-URLs verwendet (`/api/v1/t/mein-garten/...`)
- `type: "personal"` — Persönlicher Tenant, nicht organisatorisch
- Alle Ressourcen werden automatisch diesem Tenant zugeordnet

### 3.3 System-Membership

```python
SYSTEM_MEMBERSHIP = Membership(
    role="lead",
    admin_scopes=["management", "technical"],
    joined_at=datetime.now(UTC),
    status="active",
)
# Edge: has_membership: system-user → system-membership
# Edge: membership_in: system-membership → system-tenant
```

<!-- Quelle: Platform-Tenant & Auto-Assign v1.1 -->
### 3.4 Platform-Tenant-Membership im Light-Modus

> **Umsetzungsstand (v1.6, #2121):** Der Light-Seed (`seed_light_mode.py`) legt nur die Mitgliedschaft im System-Tenant an
> (`lead` + `management` + `technical`). Eine Mitgliedschaft im Platform-Tenant entsteht **nicht**; Plattform-Admin ist der
> System-User, weil `app.common.auth.is_platform_admin` im Light-Modus immer `True` liefert. Das Code-Beispiel unten ist Zielbild.

Im Light-Modus soll der System-User eine lead-Membership im Platform-Tenant erhalten (REQ-024 v1.3). Damit ist der System-User gleichzeitig:
- **KA-Admin** (via Platform-Tenant-Membership) → kann globale Stammdaten verwalten
- **Tenant-Admin** (via System-Tenant-Membership) → kann Pflanzen, Standorte etc. verwalten

```python
SYSTEM_PLATFORM_MEMBERSHIP = Membership(
    role="lead",
    admin_scopes=["management", "technical"],
    joined_at=datetime.now(UTC),
    status="active",
)
# Edge: has_membership: system-user → system-platform-membership
# Edge: membership_in: system-platform-membership → platform-tenant
```

### 3.5 Seed-Logik (Idempotent, erweitert)

```python
def seed_light_mode(db: StandardDatabase) -> None:
    """Erzeugt System-User + System-Tenant + Platform-Tenant + Auto-Assign.
    Idempotent — kann bei jedem Start aufgerufen werden."""
    users = db.collection("users")

    # 1. System-User erstellen
    if not users.has("system-user"):
        users.insert({**SYSTEM_USER.dict(), "_key": "system-user"})

    # 2. System-Tenant erstellen
    tenants = db.collection("tenants")
    if not tenants.has("system-tenant"):
        tenants.insert({**SYSTEM_TENANT.dict(), "_key": "system-tenant"})
        # Membership: system-user → system-tenant (admin)
        _create_membership(db, "system-user", "system-tenant", "lead", ["management", "technical"])

    # 3. Platform-Tenant erstellen (REQ-024 v1.3)
    if not tenants.has("platform"):
        tenants.insert({**PLATFORM_TENANT.dict(), "_key": "platform"})
        # Membership: system-user → platform (admin) → macht System-User zum KA-Admin
        _create_membership(db, "system-user", "platform", "lead", ["management", "technical"])

    # 4. Auto-Assign: Alle globalen Stammdaten → System-Tenant
    auto_assign_all_master_data("system-tenant", db)
```

**Schritt 4 (Auto-Assign)** erstellt `tenant_has_access`-Kanten für alle globalen Species, Pests, Diseases, Treatments, Fertilizers und NutrientPlans zum System-Tenant. Damit sieht der Light-Modus-Nutzer alle verfügbaren Stammdaten ohne manuelle Zuweisung.
<!-- /Quelle: Platform-Tenant & Auto-Assign v1.1 -->

- Wird beim App-Start aufgerufen, wenn `KAMERPLANTER_MODE=light`
- Idempotent: Doppelter Aufruf erzeugt keine Duplikate
- Bestehende Daten bleiben unverändert

## 4. Auth-Adapter-Interface

### 4.1 Interface-Definition (ABC)

```python
from abc import ABC, abstractmethod
from app.domain.models.user import User


class IAuthProvider(ABC):
    """Abstraktes Auth-Interface — austauschbar per Deployment-Modus."""

    @abstractmethod
    def resolve_user(self, authorization: str | None) -> User:
        """Gibt den authentifizierten User zurück.
        Wirft UnauthorizedError wenn Authentifizierung fehlschlägt."""
        ...

    @abstractmethod
    def is_authentication_required(self) -> bool:
        """Gibt True zurück wenn Endpoints einen Authorization-Header erwarten."""
        ...
```

Datei: `src/backend/app/domain/interfaces/auth_provider.py`

### 4.2 Full-Auth-Provider (REQ-023)

```python
class FullAuthProvider(IAuthProvider):
    """JWT-basierte Authentifizierung — Standard für Full-Modus."""

    def __init__(self, token_engine: TokenEngine, user_repo: IUserRepository):
        self._token_engine = token_engine
        self._user_repo = user_repo

    def resolve_user(self, authorization: str | None) -> User:
        if not authorization or not authorization.startswith("Bearer "):
            raise UnauthorizedError("Missing or invalid Authorization header.")
        token = authorization.removeprefix("Bearer ")
        payload = self._token_engine.decode_access_token(token)
        user = self._user_repo.get_by_key(payload["sub"])
        if not user or user.status != "active":
            raise UnauthorizedError("User not found or inactive.")
        return user

    def is_authentication_required(self) -> bool:
        return True
```

### 4.3 Light-Auth-Provider

```python
class LightAuthProvider(IAuthProvider):
    """Immer authentifiziert — gibt System-User zurück."""

    def __init__(self, user_repo: IUserRepository):
        self._user_repo = user_repo

    def resolve_user(self, authorization: str | None) -> User:
        user = self._user_repo.get_by_key("system-user")
        if not user:
            raise RuntimeError(
                "System user not found. Run light-mode seed first."
            )
        return user

    def is_authentication_required(self) -> bool:
        return False
```

### 4.4 Dependency-Integration

Die bestehende `get_current_user`-Dependency in `src/backend/app/common/auth.py` delegiert an den konfigurierten Provider:

```python
def get_auth_provider() -> IAuthProvider:
    """Factory — wählt Auth-Provider basierend auf KAMERPLANTER_MODE."""
    if settings.kamerplanter_mode == "light":
        return LightAuthProvider(get_user_repo())
    return FullAuthProvider(get_token_engine(), get_user_repo())


def get_current_user(
    authorization: str | None = Header(default=None),
    auth_provider: IAuthProvider = Depends(get_auth_provider),
) -> User:
    """Extract and validate user — delegiert an Auth-Provider."""
    return auth_provider.resolve_user(authorization)
```

**Auswirkung:** Bestehende Router, die `Depends(get_current_user)` verwenden, funktionieren unverändert — im Light-Modus wird der System-User zurückgegeben, im Full-Modus das JWT-basierte Verhalten.

### 4.5 Tenant-Context im Light-Modus

`get_current_tenant` funktioniert unverändert, da der System-User eine gültige Membership im System-Tenant hat. Der `tenant_slug` in der URL (`/api/v1/t/mein-garten/...`) wird wie gewohnt aufgelöst.

## 5. Settings / Environment-Variablen

### 5.1 Neue Settings

| Variable | Typ | Default | Beschreibung |
|----------|-----|---------|-------------|
| `KAMERPLANTER_MODE` | `Literal['light', 'full']` | `full` | Deployment-Modus |

### 5.2 Settings-Integration

```python
# src/backend/app/config/settings.py (Erweiterung)

class Settings(BaseSettings):
    # ... bestehende Settings ...

    # REQ-027 Deployment Mode
    kamerplanter_mode: Literal["light", "full"] = "full"
```

### 5.3 Docker Compose Beispiel

```yaml
# docker-compose.light.yml — Lokale Einzelnutzer-Instanz
services:
  backend:
    image: kamerplanter/backend:latest
    environment:
      KAMERPLANTER_MODE: light
      ARANGODB_HOST: arangodb
      # Kein JWT_SECRET_KEY nötig
      # Kein SMTP_* nötig
      # Kein OIDC_* nötig
    ports:
      - "127.0.0.1:8000:8000"

  frontend:
    image: kamerplanter/frontend:latest
    environment:
      VITE_KAMERPLANTER_MODE: light
    ports:
      - "127.0.0.1:5173:5173"

  arangodb:
    image: arangodb:3.11
    environment:
      ARANGO_ROOT_PASSWORD: rootpassword
    volumes:
      - arango-data:/var/lib/arangodb3
```

**Zugriff von anderen Geräten (#3425).** Beide ausgelieferten Compose-Dateien binden jeden Port an `127.0.0.1`. `KAMERPLANTER_BIND_ADDRESS` öffnet nur die Oberfläche (8080); über sie laufen auch API-Clients, weil ihr nginx `/api` weiterleitet. Der Backend-Port 8000 folgt dieser Variable nicht, sondern `KAMERPLANTER_BACKEND_BIND_ADDRESS` (Standard `127.0.0.1`). Begründung: REQ-023, „Voraussetzung: Weg über den Proxy".

### 5.4 Frontend Environment-Variable

| Variable | Typ | Default | Beschreibung |
|----------|-----|---------|-------------|
| `VITE_KAMERPLANTER_MODE` | `'light' \| 'full'` | `'full'` | Steuert UI-Visibility |

```typescript
// src/frontend/src/config/mode.ts
export const KAMERPLANTER_MODE = (
  import.meta.env.VITE_KAMERPLANTER_MODE || 'full'
) as 'light' | 'full';

export const isLightMode = KAMERPLANTER_MODE === 'light';
```

## 6. Backend-Anpassungen

### 6.1 App-Start (Lifespan)

```python
# src/backend/app/main.py (Erweiterung)

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.kamerplanter_mode == "light":
        seed_light_mode(get_db())                              # System-User + System-Tenant
        ensure_system_user_calendar_feed_token(get_db())       # W-017: iCal-Feed-Token
    yield
    close_connection()
```

<!-- Quelle: Widerspruchsanalyse W-001 -->
#### 6.1.1 AI-Provider-Guard (W-001)

> **Nicht implementiert (v1.7, #2176):** Ein Cloud-LLM im Light-Modus wird weder beim Start noch pro Anfrage
> abgewiesen. Der Entwurf aus v1.3 ist verworfen (Begründung unten); `validate_light_mode_ai_config`,
> `StartupConfigurationError` und `AI_PUBLIC_PROVIDER_KEY` werden nicht eingeführt.

Im Light-Modus existiert kein Consent-Mechanismus (REQ-025 deaktiviert). Ein Cloud-LLM darf daher keine KI-Anfrage beantworten, weil keine Einwilligung für `ai_cloud_processing` erteilt werden kann.

**Wer das LLM auswählt (gemessen an `develop` `6f93331f2`):**

| Stelle | Befund |
|--------|--------|
| `src/knowledge-service/app/config.py:61` | `llm_provider` (Umgebungsvariable `LLM_PROVIDER`, Default `ollama`) ist die einzige Auswahl des LLM. |
| `src/knowledge-service/app/llm/__init__.py` (`create_llm_adapter`) | Die Adapter-Fabrik liest nur `settings.llm_provider`. Bis v1.7 landete jeder Wert außer `ollama` und `openai_compatible` im `else`-Zweig beim Anthropic-Adapter — ein Tippfehler wählte still die Cloud. Seit #2176 verweigert ein unbekannter Wert den Start (`ValueError`). |
| `src/backend/app/data_access/external/knowledge_service_adapter.py:197` | Die `/ask`-Anfrage des Backends trägt Frage, `top_k`, Sprachen und Kontext — keinen Provider. |
| `src/backend/app/domain/services/ai_assistant_service.py:505` | `ask_public` (Light-Modus-Pfad) löst keinen Provider auf und liest keine `ai_provider_configs`. |
| `src/backend/app/domain/services/ai_assistant_service.py:142`–`146` | Auf den Mandanten-Pfaden dient der `ai_provider_configs`-Eintrag nur der **Einstufung** als Cloud-Verarbeitung (Consent-Gate, Audit-Label), nicht der Auswahl des LLM. |

**Warum der Entwurf aus v1.3 verworfen ist:** Er prüfte beim Backend-Start den `provider_type` und die `base_url` des `ai_provider_configs`-Eintrags hinter `AI_PUBLIC_PROVIDER_KEY` gegen eine Whitelist (`ollama`, `openai_compatible` mit lokaler URL). Dieser Eintrag bestimmt nicht, welches LLM antwortet. Der Guard wäre auch umgesetzt wirkungslos: Ein Backend mit lokalem Eintrag startet, während der Knowledge Service mit `LLM_PROVIDER=anthropic` jede Frage an Anthropic schickt; umgekehrt hätte ein falsch beschrifteter Eintrag einen lokalen Betrieb am Start gehindert.

**Heutiger Stand:** Die Regel ist eine **Betreiberpflicht**. Im Light-Modus mit `AI_FEATURES_ENABLED=true` MUSS der Knowledge Service mit `LLM_PROVIDER=ollama` oder `LLM_PROVIDER=openai_compatible` und einer lokalen `LLM_API_URL` (Loopback, privates Netz, Cluster-internes DNS) laufen. Wer ein Cloud-LLM braucht, nutzt den Full-Modus mit Consent-Mechanismus.

**Zielbild (AK-36, offen):** Eine wirksame Prüfung muss dort ansetzen, wo das LLM gewählt wird — am Knowledge Service (`LLM_PROVIDER`/`LLM_API_URL`), nicht an einem Backend-Eintrag. Ob der Knowledge Service den Betriebsmodus erfährt und selbst den Start verweigert, ob das Backend die Provider-Angabe des Knowledge Service abfragt (`/ask` und `/health` liefern heute keine) oder ob der Helm-Chart die Kombination ablehnt, ist eine offene Betreiberentscheidung.
<!-- /Quelle: Widerspruchsanalyse W-001 -->

### 6.2 Conditional Route Registration

Im Light-Modus werden Auth-spezifische Router nicht registriert:

```python
# src/backend/app/api/v1/router.py (Erweiterung)

if settings.kamerplanter_mode == "full":
    api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
    api_router.include_router(oidc_router, prefix="/admin/oidc-providers", tags=["admin"])
    api_router.include_router(privacy_router, prefix="/privacy", tags=["privacy"])
```

Alle anderen Router (sites, plants, tasks, ...) werden in beiden Modi registriert — mit einer Ausnahme in der Gegenrichtung: der KI-Wissensrouter `/public/ai/*` (REQ-031 §5.3) wird **nur im Light-Modus** registriert. Er verlangt `get_current_user` (Light-Modus: System-User, kein Login); im Full-Modus wäre er ein anonymer LLM-Aufruf an Consent und Tagesbudget vorbei, dort gilt `POST /t/{slug}/ai/knowledge/ask`.

```python
if settings.kamerplanter_mode == "light":
    api_router.include_router(ai_public_router)   # /public/ai/ask, /public/ai/health
```

<!-- Quelle: Widerspruchsanalyse W-017 -->
**Hinweis CalendarFeed (W-017):** Der iCal-Feed-Endpunkt (REQ-015 CF-007) ist NICHT in der Auth-Router-Deaktivierung enthalten — er nutzt ein eigenes Token-Schema (URL-basierte Capability, kein JWT) und wird in BEIDEN Modi registriert. Im Light-Modus bekommt der System-User automatisch ein Feed-Token (siehe `ensure_system_user_calendar_feed_token()` in §6.1).
<!-- /Quelle: Widerspruchsanalyse W-017 -->

**Hinweis API-Keys (REQ-033):** Die API-Key-Verwaltung (`POST/GET/DELETE /auth/api-keys`) ist nach demselben Muster ebenfalls in BEIDEN Modi registriert. Sie ist ein eigenständiges Credential-Schema (dauerhafter `kp_`-Key, kein JWT) und die einzige Authentifizierung, die der MCP-Server (REQ-033) akzeptiert — ohne sie liesse sich der MCP-Server im Light-Modus einschalten, aber niemals benutzen. Der Key gehört dem System-User, der Mitglied des Standard-Mandanten ist.

Sicherheitlich ändert das nichts: Wer eine Light-Instanz erreicht, hat ohnehin vollen, unauthentifizierten Zugriff auf alle Daten — der Key verleiht keine zusätzliche Autorität, sondern macht denselben Zugriff von einem externen Client aus nutzbar. Die Vertrauensgrenze bleibt das Netz (§1). Login, Registrierung, Sitzungen und OAuth bleiben dem Full-Modus vorbehalten:

```python
# API-Keys: in beiden Modi
api_router.include_router(api_keys_router)

if settings.kamerplanter_mode == "full":
    api_router.include_router(auth_router)   # Login, Registrierung, Sessions, OAuth
    ...
```

### 6.3 Mode-Informations-Endpoint

```python
@router.get("/mode")
def get_deployment_mode() -> dict:
    """Gibt den aktuellen Deployment-Modus zurück.
    Wird vom Frontend beim Start abgefragt."""
    return {
        "mode": settings.kamerplanter_mode,
        "features": {
            "auth": settings.kamerplanter_mode == "full",
            "multi_tenant": settings.kamerplanter_mode == "full",
            "privacy_consent": settings.kamerplanter_mode == "full",
        }
    }
```

Route: `GET /api/v1/mode` — Kein Auth erforderlich (public).

## 7. Frontend-Anpassungen

### 7.1 Mode-Aware Routing

> **Abweichung der Umsetzung (v1.12, #3518):** Die Seiten liegen in beiden Modi ohne `/t/{slug}` direkt unter `/` (Start: `/dashboard`). Die Route `/t/:slug/*` führt im Light-Modus ohne Rückfrage auf denselben Pfad ohne Garten, gleich welchen Slug die Adresse nennt (REQ-032 §2.7.1).

```typescript
// src/frontend/src/routes/AppRoutes.tsx (Erweiterung)

function AppRoutes() {
  if (isLightMode) {
    // Kein Login-Redirect, kein AuthGuard
    // System-Tenant-Slug wird als Default verwendet
    return (
      <Routes>
        <Route path="/" element={<Navigate to="/t/mein-garten/dashboard" />} />
        <Route path="/t/:slug/*" element={<TenantLayout />}>
          {/* Alle funktionalen Routen */}
        </Route>
        <Route path="/onboarding" element={<OnboardingWizard />} />
        {/* /login, /register sind nicht definiert → 404 */}
      </Routes>
    );
  }

  // Full-Modus: Bestehende Routing-Logik mit AuthGuard
  return ( /* ... bestehend ... */ );
}
```

### 7.2 Mode-Aware Sidebar

```typescript
// src/frontend/src/layouts/Sidebar.tsx (Erweiterung)

// Bestehende Navigation, aber im Light-Modus ohne:
// - Mitglieder-Link
// - Einladungen-Link
// - Tenant-Switcher

const navigationItems = useMemo(() => {
  const items = [ /* ... bestehende Items ... */ ];
  if (isLightMode) {
    return items.filter(item =>
      !['members', 'invitations', 'assignments'].includes(item.id)
    );
  }
  return items;
}, [isLightMode]);
```

### 7.3 Mode-Aware App-Bar

```typescript
// Im Light-Modus:
// - Kein Tenant-Switcher (nur ein Tenant)
// - Kein User-Avatar / Logout-Button
// - Kein Benachrichtigungs-Icon für Einladungen
// Stattdessen: Nur App-Titel + Sprach-Umschalter + Theme-Toggle
```

### 7.4 Mode-Aware AccountSettingsPage

```typescript
// Im Light-Modus zeigt AccountSettingsPage nur:
// - Tab "Allgemein" (Sprache, Zeitzone)
// - Tab "Erfahrungsstufe" (REQ-021)
// Ausgeblendet:
// - Tab "Sicherheit" (Passwort, Auth-Provider)
// - Tab "Sessions" (aktive Sitzungen)
// - Tab "Datenschutz" (DSGVO)
```

### 7.5 Mode-Aware Onboarding

```typescript
// Im Light-Modus:
// - OnboardingWizard startet direkt (kein Login-Redirect)
// - Schritt "Account erstellen" wird übersprungen
// - Onboarding-State wird dem System-User zugeordnet
```

### 7.6 API-Client ohne Auth-Header

```typescript
// src/frontend/src/api/client.ts (Erweiterung)

const apiClient = axios.create({ baseURL: '/api/v1' });

apiClient.interceptors.request.use((config) => {
  if (!isLightMode) {
    const token = store.getState().auth.accessToken;
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  // Im Light-Modus: Kein Authorization-Header → LightAuthProvider auf Backend
  return config;
});
```

### 7.7 Redux Store im Light-Modus

```typescript
// Im Light-Modus:
// - authSlice wird nicht initialisiert (kein Token-Management)
// - tenantSlice wird mit System-Tenant vorbelegt:
//   activeTenant: { slug: "mein-garten", role: "lead", adminScopes: ["management","technical"], type: "personal" }
// - Kein Token-Refresh-Interceptor
```

<!-- Quelle: Bidirektionaler Moduswechsel v1.2 -->
## 7a. Moduswechsel-Mechanik

> **Umsetzungsstand (v1.9, #1855):** Umgesetzt als `ModeSwitchService` (`app/domain/services/mode_switch_service.py`),
> aufgerufen vom fatalen Seed-Job `deployment_mode` bei jedem Start, und als Router `app/api/v1/system/router.py` (nur
> Full-Modus). Die Pseudocode-Funktionen unten sind das Zielbild; die Umsetzung weicht ab: Der System-User wird bei
> **jedem** Full-Start versiegelt (deaktiviert, API-Keys widerrufen, Sitzungen beendet, Kalender-Feeds gelöscht), nicht nur
> beim Wechsel; ein fehlender `deployment_mode` gilt als `light`, wenn `system-user` existiert; die Übernahme entscheidet der
> Plattform-Admin oder — ohne einen — das früheste aktive Personenkonto; die Übernahme ist atomar beansprucht. §7a.3:
> nur die Reaktivierung von System-User und Mitgliedschaft sowie das Verwerfen der offenen Übernahme sind umgesetzt.
> Die Entscheidung verlangt den Step-up des Kontos (`light_mode_takeover`) und wird beansprucht statt gelöscht (Changelog v1.9).
>
> **Risiko (Betreiberentscheidung, SEC-001):** Ohne Plattform-Admin wird das erste nach dem Umstieg registrierte,
> berechtigte Konto mit seiner Entscheidung Plattform-Admin — auch beim Ablehnen (Szenario 5 Schritt 7e, Szenario 6
> Schritt 9). Wer die Instanz bei offener Registrierung zuerst erreicht, kann das sein. Der Betreiber registriert
> sich deshalb, **bestätigt seine E-Mail-Adresse und entscheidet**, bevor die Instanz erreichbar ist (oder beschränkt
> `REGISTRATION_ALLOWED_DOMAINS`), oder legt vorher einen Plattform-Admin an (`python -m app.migrations.add_platform_admin`);
> dann entscheidet nur dieser. Das Verhalten bleibt spezifikationsgemäß; der User Guide sagt es deutlich.
>
> **Offene Betreiberentscheidung (R2-004, neben SEC-001):** Wählbar ist das früheste *berechtigte* Konto, nicht das
> früheste registrierte (SEC-008: bestätigte Adresse, eigener Garten). Wer sich als Erster registriert, aber seine
> Adresse später bestätigt als ein Zweiter, ist damit nicht mehr „das erste Konto“ — solange der Betreiber nicht
> registriert, bestätigt **und** entschieden hat, kann ihm eine später registrierte Person zuvorkommen. Das Verhalten
> bleibt unverändert; der User Guide verlangt deshalb alle drei Schritte, bevor die Instanz erreichbar ist.
>
> **Offene Punkte nach Review-Runde 3 (bewusst nicht umgesetzt):**
> - *Datenschutz (W-3 b/d):* Nach einem Roundtrip (Szenario 8) kann die gespeicherte Restquittung als
>   `previous_owner_key` und `previous_name` das Konto und den Anzeigenamen der Person enthalten, die den Garten
>   beim ersten Mal übernommen hat — beides braucht das Undo, um Besitzer und Namen zurückzugeben. Kontolöschung,
>   Art.-15-Export und Retention erreichen das Dokument nicht; es verschwindet erst mit der nächsten erfolgreichen
>   Entscheidung oder einem Light-Start. Ein Erasure-Hook und ein Retention-Alarm für alte `needs_attention`-Quittungen
>   fehlen.
> - *I-1:* Scheitert das Undo bei einem Light-Start mittendrin, bleibt die ursprüngliche (nicht die verkürzte)
>   Quittung gespeichert; der nächste Start spielt sie erneut ab und kann dabei eine inzwischen im Light-Modus
>   geänderte Rolle zurücksetzen.
> - *I-2:* `claimed_at` und die Prüfung auf einen veralteten Claim nutzen die Uhr des Backends, nicht die der
>   Datenbank. Sicher, solange Uhrabweichung zwischen Replicas plus längster Einzelaufruf unter der halben TTL
>   (300 s) bleiben. Ebenso: Light- und Full-Instanzen nie
> nebeneinander gegen dieselbe Datenbank betreiben (die Light-Instanz bedient weiter jeden ohne Anmeldung).

### 7a.1 Modus-Erkennung beim Start

Das Backend erkennt einen Moduswechsel durch Vergleich des gespeicherten Modus mit dem aktuellen:

```python
# src/backend/app/config/settings.py
class Settings(BaseSettings):
    kamerplanter_mode: Literal["light", "full"] = "full"

# Beim App-Start (lifespan):
def detect_mode_change(db: StandardDatabase, current_mode: str) -> str | None:
    """Erkennt Moduswechsel. Gibt vorherigen Modus zurück, oder None."""
    meta = db.collection("system_meta")
    prev = meta.get("deployment_mode")
    if prev is None:
        # Erster Start — kein Wechsel
        meta.insert({"_key": "deployment_mode", "mode": current_mode})
        return None
    if prev["mode"] != current_mode:
        old_mode = prev["mode"]
        meta.update({"_key": "deployment_mode", "mode": current_mode})
        return old_mode
    return None
```

**Neue Collection:** `system_meta` (Doc Collection, max. wenige Dokumente) — speichert systemweite Metadaten wie den zuletzt aktiven Deployment-Modus.

### 7a.2 Upgrade: Light → Full

Wird ausgeführt wenn `detect_mode_change()` den Wechsel `light → full` erkennt:

```python
def handle_upgrade_light_to_full(db: StandardDatabase) -> None:
    """Bereitet System für Full-Modus vor nach Light-Modus-Betrieb."""
    users = db.collection("users")

    # 1. System-User deaktivieren (kein Login im Full-Modus möglich)
    if users.has("system-user"):
        users.update({"_key": "system-user", "status": "inactive"})

    # 2. Platform-Tenant bleibt aktiv (wird vom ersten Admin übernommen)
    # 3. System-Tenant bleibt aktiv (wird vom ersten registrierten User übernommen)

    # 4. Setze Flag für Frontend: Übernahme-Dialog anzeigen
    meta = db.collection("system_meta")
    meta.insert_or_replace({
        "_key": "pending_takeover",
        "system_tenant_key": "system-tenant",
        "created_at": datetime.now(UTC).isoformat(),
    })
```

**Übernahme-Endpoint (nach Registrierung):**

```python
@router.post("/system/takeover")
def takeover_system_tenant(
    accept: bool,
    current_user: User = Depends(get_current_user),
    tenant_service: TenantService = Depends(get_tenant_service),
) -> dict:
    """Übernimmt oder verwirft den System-Tenant nach Upgrade.
    Nur aufrufbar wenn pending_takeover existiert."""

    if accept:
        # System-Tenant in-place übernehmen
        tenant_service.takeover_system_tenant(
            user=current_user,
            new_name=f"{current_user.display_name}s Garten",
        )
        # → Membership: current_user → system-tenant (admin)
        # → System-User-Membership: status → "left"
        # → Platform-Tenant: current_user → admin (= KA-Admin)
    else:
        # Standard: Persönlichen Tenant erstellen (REQ-024)
        tenant_service.create_personal_tenant(current_user)
        # → Platform-Tenant: current_user → admin (= KA-Admin)

    # Flag entfernen
    db.collection("system_meta").delete("pending_takeover")
    return {"takeover": accept, "tenant_slug": "mein-garten" if accept else ...}
```

**Route:** `POST /api/v1/system/takeover` — Erfordert Auth (Full-Modus), nur aufrufbar wenn `pending_takeover` in `system_meta` existiert.

**Frontend-Flow:**

```typescript
// Nach erfolgreicher Registrierung im Full-Modus:
// 1. Frontend prüft: GET /api/v1/system/takeover-status
// 2. Wenn pending_takeover vorhanden → Übernahme-Dialog anzeigen:
//    "Es gibt bestehende Daten (X Pflanzen, Y Standorte).
//     Möchten Sie diese in Ihr Konto übernehmen?"
//    [Ja, übernehmen] [Nein, neu starten]
// 3. POST /api/v1/system/takeover mit accept: true/false
// 4. Redirect zum Dashboard
```

### 7a.3 Downgrade: Full → Light

Wird ausgeführt wenn `detect_mode_change()` den Wechsel `full → light` erkennt:

```python
def handle_downgrade_full_to_light(db: StandardDatabase) -> None:
    """Bereitet System für Light-Modus vor nach Full-Modus-Betrieb.
    Datenverlust für Nicht-System-Tenant-Daten ist akzeptabel."""
    users = db.collection("users")
    tenants = db.collection("tenants")
    memberships = db.collection("memberships")

    # 1. System-User reaktivieren oder neu erstellen
    if users.has("system-user"):
        users.update({"_key": "system-user", "status": "active"})
    else:
        users.insert({**SYSTEM_USER.dict(), "_key": "system-user"})

    # 2. System-Tenant reaktivieren oder neu erstellen
    if tenants.has("system-tenant"):
        tenants.update({"_key": "system-tenant", "status": "active"})
    else:
        tenants.insert({**SYSTEM_TENANT.dict(), "_key": "system-tenant"})

    # 3. Platform-Tenant reaktivieren oder neu erstellen
    if tenants.has("platform"):
        tenants.update({"_key": "platform", "status": "active"})
    else:
        tenants.insert({**PLATFORM_TENANT.dict(), "_key": "platform"})

    # 4. System-User Memberships sicherstellen
    _ensure_membership(db, "system-user", "system-tenant", "admin")
    _ensure_membership(db, "system-user", "platform", "admin")

    # 5. Auto-Assign: Alle globalen Stammdaten → System-Tenant
    auto_assign_all_master_data("system-tenant", db)

    # 6. Aufräumen: pending_takeover entfernen falls vorhanden
    meta = db.collection("system_meta")
    if meta.has("pending_takeover"):
        meta.delete("pending_takeover")
```

**Verhalten anderer Tenants beim Downgrade:**

| Ressource | Verhalten | Begründung |
|-----------|----------|------------|
| Andere Tenants (personal, organization) | Bleiben in DB, nicht erreichbar | Kein Datenverlust, wiederherstellbar bei erneutem Upgrade |
| User-Accounts (außer System-User) | Bleiben in DB, nicht nutzbar | Auth ist deaktiviert im Light-Modus |
| Memberships anderer User | Bleiben in DB, inaktiv | Werden bei Upgrade reaktiviert |
| System-Tenant-Daten | Vollständig nutzbar | Gehören dem System-User |
| Daten anderer Tenants | In DB erhalten, nicht sichtbar | Light-Modus operiert nur auf System-Tenant |
| tenant_has_access-Kanten | Bleiben erhalten | Werden bei Upgrade wieder relevant |
| Overlay-Daten (tenant_*_config) | Bleiben erhalten | System-Tenant-Overlays sind nutzbar |

**Wichtig:** Es werden **keine Daten gelöscht**. Alle Tenants, Users, Memberships und Ressourcen bleiben in der Datenbank. Der Light-Modus kann sie nur nicht anzeigen, weil er ausschließlich mit dem System-User und System-Tenant arbeitet. Bei erneutem Upgrade auf Full sind alle Daten wieder zugänglich.

**Tatsächlicher Datenverlust tritt nur ein wenn:**
- Der System-Tenant im Full-Modus von einem User übernommen wurde (Szenario 5), dann beim Downgrade der System-User diesen Tenant mit den Daten des vorherigen Users sieht — aber keine Daten verloren gehen
- Ein User im Full-Modus Daten im System-Tenant ändert und dann downgraded — der System-User sieht die geänderten Daten

### 7a.4 Modus-Tracking Endpoint

```python
@router.get("/system/takeover-status")
def get_takeover_status() -> dict:
    """Gibt den Übernahme-Status zurück.
    Nur relevant nach Upgrade Light→Full."""
    meta = db.collection("system_meta")
    pending = meta.get("pending_takeover")
    if pending is None:
        return {"pending": False}

    # Zähle Ressourcen im System-Tenant
    stats = _count_system_tenant_resources(db)
    return {
        "pending": True,
        "system_tenant_key": pending["system_tenant_key"],
        "resource_counts": stats,  # {"plants": 30, "sites": 3, ...}
    }
```

**Route:** `GET /api/v1/system/takeover-status` — Im Full-Modus: Auth erforderlich. Im Light-Modus: nicht relevant (404).
<!-- /Quelle: Bidirektionaler Moduswechsel v1.2 -->

## 8. Abnahmekriterien

### Funktionale Kriterien:

| # | Kriterium | Prüfmethode |
|---|-----------|-------------|
| AK-01 | Bei `KAMERPLANTER_MODE=light` startet die App ohne Login-Screen | E2E |
| AK-02 | System-User und System-Tenant werden beim ersten Start automatisch erzeugt | Integration |
| AK-03 | Seed-Logik ist idempotent — mehrfacher App-Start erzeugt keine Duplikate | Unit |
| AK-04 | API-Requests ohne Authorization-Header geben im Light-Modus gültige Responses | Integration |
| AK-05 | API-Requests ohne Authorization-Header geben im Full-Modus 401 Unauthorized | Integration |
| AK-06 | Onboarding-Wizard startet im Light-Modus direkt ohne Login-Schritt | E2E |
| AK-07 | Pflanzen können im Light-Modus vollständig angelegt, bearbeitet und gelöscht werden | E2E |
| AK-08 | Pflegeerinnerungen (REQ-022) funktionieren im Light-Modus uneingeschränkt | Integration |
| AK-09 | Alle Ressourcen werden dem System-Tenant zugeordnet (`tenant_key: "system-tenant"`) | Integration |
| AK-10 | `GET /api/v1/mode` gibt den korrekten Modus und Feature-Flags zurück | Unit |
<!-- Quelle: Platform-Tenant & Auto-Assign v1.1 -->
| AK-11 | Platform-Tenant wird beim Light-Modus-Start automatisch erstellt (idempotent) | Integration |
| AK-12 | System-User ist KA-Admin — **anders umgesetzt** (v1.6): nicht über eine Mitgliedschaft im Platform-Tenant, sondern weil `is_platform_admin` im Light-Modus immer wahr ist | Integration |
| AK-13 | Alle globalen Stammdaten (Species, Pests, Diseases, Treatments, Fertilizers, NutrientPlans) haben `tenant_has_access`-Kanten zum System-Tenant | Integration |
| AK-14 | Light-Modus-Nutzer sieht alle verfügbaren Stammdaten ohne manuelle Zuweisung | E2E |
<!-- /Quelle: Platform-Tenant & Auto-Assign v1.1 -->
<!-- Quelle: Bidirektionaler Moduswechsel v1.2 -->
| AK-15 | **Umgesetzt (v1.9, #1855):** Moduswechsel wird erkannt: `system_meta.deployment_mode` wird beim Start verglichen und aktualisiert; fehlt er, gilt ein vorhandener `system-user` als Light-Vorgeschichte | Integration (`test_light_to_full_upgrade_reach.py`) |
| AK-16 | **Umgesetzt (v1.9, #1855):** **Upgrade Light→Full:** System-User wird deaktiviert (`is_active=false`), seine API-Keys widerrufen, Sitzungen beendet, Kalender-Feeds gelöscht — bei jedem Full-Start, idempotent | Integration |
| AK-17 | **Umgesetzt (v1.9, #1855):** **Upgrade Light→Full:** `pending_takeover` wird in `system_meta` gesetzt | Integration |
| AK-18 | **Umgesetzt (v1.9, #1855):** **Upgrade Light→Full:** Der Plattform-Admin oder — ohne einen — das früheste aktive Personenkonto kann den System-Tenant übernehmen (`POST /system/takeover`, accept=true); andere 403, API-Key 403 | Integration |
| AK-19 | **Umgesetzt (v1.9, #1855):** **Upgrade Light→Full:** Bei Übernahme erhält User lead-Membership (beide Scopes) im System-Tenant; ohne vorhandenen Plattform-Admin auch im Platform-Tenant | Integration |
| AK-20 | **Umgesetzt mit Abweichung (v1.9, #1855):** **Upgrade Light→Full:** Bei Ablehnung bleibt der System-Tenant verwaist (aktiv, Eigentümer `system-user`); der persönliche Tenant entsteht schon bei der Registrierung | Integration |
| AK-21 | **Umgesetzt (v1.9, #1855):** **Upgrade Light→Full:** `pending_takeover` wird nach Übernahme/Ablehnung entfernt (atomar beansprucht) und bei einem Fehler wieder geöffnet | Integration |
| AK-22 | **Teilweise umgesetzt (v1.9, #1855):** **Downgrade Full→Light:** System-User und seine Mitgliedschaft werden reaktiviert; ein fehlender System-User wird wie bisher vom Light-Seed neu erstellt | Integration |
| AK-23 | **Nicht implementiert (#1855):** **Downgrade Full→Light:** System-Tenant wird reaktiviert oder neu erstellt | Integration |
| AK-24 | **Nicht implementiert (#1855):** **Downgrade Full→Light:** Auto-Assign aller Stammdaten zum System-Tenant wird ausgeführt | Integration |
| AK-25 | **Umgesetzt (v1.9, #1855):** **Downgrade Full→Light:** Andere Tenants/Users bleiben in DB erhalten (kein Löschen) | Integration |
| AK-26 | **Nicht implementiert (#1855):** **Downgrade Full→Light:** App arbeitet sofort als System-User im System-Tenant | E2E |
| AK-27 | **Umgesetzt (v1.9, #1855):** **Roundtrip:** Light→Full→Light→Full: Alle Daten bleiben erhalten; nach erneutem Upgrade öffnet sich die Übernahme wieder, ein bestehendes Mitglied wird angehoben statt doppelt angelegt | Integration |
| AK-28 | **Umgesetzt (v1.9, #1855):** `GET /api/v1/system/takeover-status` gibt die Ressourcen-Zählung (lebende Pflanzen, Standorte, Durchläufe, Nährstoffpläne, Aufgaben) nur einem Berechtigten zurück | Integration |
<!-- /Quelle: Bidirektionaler Moduswechsel v1.2 -->
<!-- Quelle: Widerspruchsanalyse W-001 -->
| AK-29 | **Verworfen (v1.7, #2176):** prüfte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY`, der das LLM nicht auswählt (§6.1.1); ersetzt durch AK-36. Ursprünglicher Wortlaut: **Light-Modus + Cloud-Provider:** Wenn `KAMERPLANTER_MODE=light`, `AI_FEATURES_ENABLED=true` und der konfigurierte `AI_PUBLIC_PROVIDER_KEY` auf einen Provider mit `provider_type='anthropic'` zeigt, MUSS der Backend-Start mit `StartupConfigurationError` abgebrochen werden (Hard-Crash). | Integration |
| AK-30 | **Verworfen (v1.7, #2176):** prüfte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY`, der das LLM nicht auswählt (§6.1.1); ersetzt durch AK-36. Ursprünglicher Wortlaut: **Light-Modus + Ollama-Provider:** Wenn `KAMERPLANTER_MODE=light`, `AI_FEATURES_ENABLED=true` und ein Ollama-Provider (`provider_type='ollama'`) konfiguriert ist, MUSS der Backend-Start fehlerfrei durchlaufen — unabhängig davon, ob die `base_url` localhost oder ein internes Netz ist. | Integration |
| AK-31 | **Verworfen (v1.7, #2176):** prüfte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY`, der das LLM nicht auswählt (§6.1.1); ersetzt durch AK-36. Ursprünglicher Wortlaut: **Light-Modus + lokaler `openai_compatible`-Provider:** Wenn `provider_type='openai_compatible'` und die `base_url` auf `localhost`/`127.0.0.1`/`::1`/private IP/`*.local`/`*.internal`/`*.svc.cluster.local` zeigt, MUSS der Backend-Start fehlerfrei durchlaufen. | Integration |
| AK-32 | **Verworfen (v1.7, #2176):** prüfte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY`, der das LLM nicht auswählt (§6.1.1); ersetzt durch AK-36. Ursprünglicher Wortlaut: **Light-Modus + öffentlicher `openai_compatible`-Provider:** Wenn `provider_type='openai_compatible'` und die `base_url` auf einen öffentlichen Host zeigt (z.B. `api.openai.com`, `api.groq.com`, `api.together.xyz`), MUSS der Backend-Start mit `StartupConfigurationError` abgebrochen werden. | Integration |
| AK-33 | **Verworfen (v1.7, #2176):** prüfte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY`, der das LLM nicht auswählt (§6.1.1); ersetzt durch AK-36. Ursprünglicher Wortlaut: **Light-Modus + AI deaktiviert:** Wenn `KAMERPLANTER_MODE=light` und `AI_FEATURES_ENABLED=false`, MUSS der Backend-Start auch ohne `AI_PUBLIC_PROVIDER_KEY` fehlerfrei durchlaufen — der Validator wird kurzgeschlossen. | Integration |
| AK-34 | **Verworfen (v1.7, #2176):** prüfte einen `ai_provider_configs`-Eintrag hinter `AI_PUBLIC_PROVIDER_KEY`, der das LLM nicht auswählt (§6.1.1); ersetzt durch AK-36. Ursprünglicher Wortlaut: **Kein Override:** Es existiert KEIN Environment-Flag (z.B. `LIGHT_MODE_ALLOW_CLOUD_AI`), das `validate_light_mode_ai_config()` umgehen kann. Wer Cloud-AI braucht, muss in den Full-Modus wechseln. | Code-Review |
| AK-35 | **Light-Keys nach dem Wechsel — umgesetzt (v1.9, #1855):** Ein API-Key, der im Light-Modus für den System-User ausgestellt wurde, ist nach dem Wechsel auf `full` ungültig (401): der Full-Start widerruft ihn und deaktiviert den System-User | Integration (`test_a_key_minted_in_light_mode_does_not_survive_the_switch`) |
| AK-36 | **Nicht implementiert (v1.7, #2176):** **Kein Cloud-LLM im Light-Modus:** Wenn `KAMERPLANTER_MODE=light` und `AI_FEATURES_ENABLED=true`, erreicht keine KI-Anfrage ein Cloud-LLM. Ist der Knowledge Service mit einem Cloud-LLM konfiguriert (`LLM_PROVIDER=anthropic`, oder `openai_compatible` mit öffentlicher `LLM_API_URL`), wird das erkannt, bevor eine Frage gesendet wird, und die KI-Funktion steht nicht zur Verfügung. Ort der Prüfung (Knowledge Service, Backend oder Helm-Chart) ist offen (§6.1.1) | Integration |
<!-- /Quelle: Widerspruchsanalyse W-001 -->

### Frontend-Kriterien:

| # | Kriterium | Prüfmethode |
|---|-----------|-------------|
| FK-01 | Login-Screen, Registrierung und Passwort-vergessen sind im Light-Modus nicht erreichbar | E2E |
| FK-02 | Tenant-Switcher ist im Light-Modus nicht sichtbar | E2E |
| FK-03 | Mitglieder- und Einladungen-Menüpunkte sind im Light-Modus nicht sichtbar | E2E |
| FK-04 | AccountSettingsPage zeigt im Light-Modus nur Sprache + Erfahrungsstufe | E2E |
| FK-05 | DSGVO-Consent-Banner erscheint im Light-Modus nicht | E2E |
| FK-06 | Alle funktionalen Seiten (Pflanzen, Standorte, Düngung, IPM, Ernten) sind im Light-Modus vollständig nutzbar | E2E |
| FK-07 | `VITE_KAMERPLANTER_MODE` steuert die UI-Visibility korrekt | Unit |

### Nicht-funktionale Kriterien:

| # | Kriterium | Prüfmethode |
|---|-----------|-------------|
| NK-01 | Wechsel von `light` auf `full` erfordert nur das Ändern einer Environment-Variable + Neustart | Manuell |
| NK-02 | Bestehende Daten im System-Tenant bleiben bei Moduswechsel erhalten | Integration |
| NK-03 | Kein Code-Duplikat — Light-Modus nutzt denselben Code wie Full-Modus (nur Auth-Layer ist ausgetauscht) | Code-Review |

## 9. Abhängigkeiten

### Abhängig von (bestehend):

| REQ/NFR | Bezug |
|---------|-------|
| **REQ-023 v1.6** | Auth-Architektur — `get_current_user`-Dependency wird durch Adapter-Pattern erweitert. Platform-Admin-Rolle für System-User. |
| **REQ-024 v1.3** | Tenant-Architektur — System-Tenant + Platform-Tenant nutzen das bestehende Modell. `tenant_has_access`-Kanten für Auto-Assign. |
| **REQ-025** | DSGVO — Im Light-Modus deaktiviert (keine personenbezogenen Daten) |
| REQ-020 | Onboarding-Wizard — Startet im Light-Modus ohne Login-Schritt |
| REQ-021 | Erfahrungsstufen — Funktioniert unverändert (User-Preference am System-User) |
| NFR-001 | 5-Layer-Architektur — Auth-Adapter auf Domain-Interfaces-Ebene |

### Auswirkung auf bestehende Implementierung:

| Bereich | Änderung | Umfang |
|---------|---------|--------|
| `settings.py` | Neues Feld `kamerplanter_mode` | 1 Zeile |
| `auth.py` | `get_current_user` delegiert an `IAuthProvider` | ~15 Zeilen |
| `main.py` | Conditional `seed_light_mode()` bei App-Start | ~5 Zeilen |
| `router.py` | Conditional Router-Registration für Auth-Endpunkte | ~5 Zeilen |
| `Sidebar.tsx` | Navigation-Filter für Light-Modus | ~5 Zeilen |
| `AppRoutes.tsx` | Conditional Routing ohne AuthGuard | ~15 Zeilen |
| `api/client.ts` | Conditional Authorization-Header | ~3 Zeilen |
| Neue Dateien | `IAuthProvider` (ABC), `LightAuthProvider`, `FullAuthProvider`, `seed_light_mode`, `mode.ts` | ~100 Zeilen |

**Gesamtaufwand:** ~150 Zeilen neue/geänderte Code-Zeilen. Keine Datenbankschema-Änderungen. Keine neuen Collections.

## 10. Scope-Abgrenzung

**In Scope:**
- Environment-Variable `KAMERPLANTER_MODE` (light | full)
- System-User + System-Tenant bei erstem Start (idempotent)
- Auth-Adapter-Pattern (`IAuthProvider` → `FullAuthProvider` / `LightAuthProvider`)
- Feature-Visibility im Frontend (ausblenden von Auth/Tenant/DSGVO-UI)
- Mode-Informations-Endpoint (`GET /api/v1/mode`)
- Docker Compose Beispiel für Light-Modus

**Nicht in Scope (bewusst ausgeklammert):**
- **Nutzer-Umschaltung im Light-Modus** — Es gibt nur einen System-User. Für Multi-User: Full-Modus nutzen.
- **Granulares Feature-Toggling** — Kein "Light-Modus mit Auth aber ohne Tenants". Die Modi sind atomar: alles oder nichts.
- **Runtime-Umschaltung** — Moduswechsel erfordert Neustart. Kein Hot-Switching.
- **Reverse-Proxy-Auth** — Integration mit externem Auth (Authelia, Authentik Proxy) ist ein eigenes Thema.
- **Light-Modus mit mehreren Tenants** — Im Light-Modus existiert nur ein operativer Tenant (System-Tenant). Der Platform-Tenant dient ausschließlich der KA-Admin-Berechtigung.
- **Automatische Daten-Migration bei Downgrade** — Beim Downgrade Full→Light werden keine Daten aus anderen Tenants in den System-Tenant kopiert. Die Daten bleiben in der DB und sind beim nächsten Upgrade wieder zugänglich.
- **Selektive Tenant-Übernahme** — Beim Upgrade kann nur der System-Tenant übernommen werden. Andere verwaiste Tenants müssen über das KA-Admin-Panel verwaltet werden.

## 11. Sicherheitshinweis

Der Light-Modus ist **ausdrücklich nicht für öffentlich erreichbare Instanzen** gedacht. Ohne Authentifizierung hat jeder im Netzwerk vollen Lese- und Schreibzugriff.

**Empfohlene Einsatzszenarien:**
- `localhost` (einzelner Rechner)
- Geschlossenes Heimnetzwerk (hinter Router-Firewall)
- Docker auf einem Raspberry Pi ohne Port-Forwarding
- VPN-geschütztes Netzwerk

**Warnhinweis im Frontend:**
Wenn der Light-Modus aktiv ist und die App nicht über `localhost` oder eine private IP (10.x, 172.16–31.x, 192.168.x) aufgerufen wird, wird ein nicht-blockierender Hinweis angezeigt:

> "Kamerplanter läuft im Light-Modus ohne Authentifizierung. Dieser Modus ist nur für geschlossene Netzwerke gedacht."
