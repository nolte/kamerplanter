# Backend Style Guide — Python / FastAPI

> Verbindlicher Style Guide fuer den Kamerplanter Python-Backend-Code.
> Wird durch **Ruff** (Linting + Formatting), **MyPy** (Typsicherheit) und **pytest** (Tests) automatisch geprueft.

**Scope:** `src/backend/`

---

## 1. Statische Analyse & Tooling

| Tool | Zweck | Config |
|------|-------|--------|
| **Ruff** | Linting + Import-Sortierung + Formatting | `pyproject.toml` → `[tool.ruff]` |
| **MyPy** | Statische Typanalyse (strict) | `pyproject.toml` → `[tool.mypy]` |
| **pytest** | Unit-/Integrationstests | `pyproject.toml` → `[tool.pytest]` |

### 1.1 Ruff-Konfiguration

```toml
[tool.ruff]
line-length = 120
target-version = "py314"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP", "B", "SIM"]
ignore = ["B008"]   # FastAPI Depends() in Default-Argumenten erlaubt
```

| Regel-Set | Zweck |
|-----------|-------|
| **E** | PEP 8 Errors |
| **F** | Pyflakes (unbenutzte Imports, undefinierte Namen) |
| **I** | isort-kompatible Import-Sortierung |
| **N** | pep8-naming (Namenskonventionen) |
| **W** | PEP 8 Warnings |
| **UP** | pyupgrade (moderne Python-Syntax erzwingen) |
| **B** | flake8-bugbear (haeufige Fehlerquellen) |
| **SIM** | flake8-simplify (unnoetige Komplexitaet) |

### 1.2 MyPy-Konfiguration

```toml
[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]
```

- **Alle** Funktionsparameter und Rueckgabewerte muessen typisiert sein.
- `# type: ignore[...]` nur mit spezifischem Error-Code, nie blanko.

### 1.3 CI-Pruefung

```bash
ruff check src/backend/        # Linting
ruff format --check src/backend/ # Formatting
mypy src/backend/app/           # Typpruefung
pytest src/backend/tests/       # Tests
```

---

## 2. Projektstruktur (5-Schichten-Architektur)

```
src/backend/app/
├── api/v1/                          # Schicht 1: Presentation (FastAPI Router)
│   └── {feature}/
│       ├── router.py                # Globale Endpunkte (/api/v1/...)
│       ├── tenant_router.py         # Tenant-scoped Endpunkte (/api/v1/t/{slug}/...)
│       └── schemas.py               # Request/Response Pydantic-Modelle
├── domain/                          # Schicht 2+3: Business Logic
│   ├── models/                      # Domain-Modelle (Pydantic BaseModel)
│   ├── services/                    # Orchestrierung (DB-Zugriff via Repos)
│   ├── engines/                     # Reine Geschaeftslogik (stateless, kein DB)
│   ├── calculators/                 # Berechnungsutilities
│   └── interfaces/                  # ABC-Interfaces fuer Repositories/Adapter
├── data_access/                     # Schicht 4: Data Access
│   ├── arango/                      # ArangoDB-Repositories
│   │   ├── base_repository.py
│   │   ├── collections.py           # Collection-Namen als Konstanten
│   │   └── {entity}_repository.py
│   └── external/                    # Externe Adapter (GBIF, Perenual, HA, ...)
├── common/                          # Cross-Cutting Concerns
│   ├── exceptions.py                # Alle Custom Exceptions
│   ├── enums.py                     # Alle StrEnum-Definitionen
│   ├── types.py                     # Type-Aliases
│   ├── dependencies.py              # FastAPI DI-Factories
│   ├── auth.py                      # Auth-Utilities
│   ├── middleware.py                # HTTP-Middleware
│   └── tenant_guard.py             # Multi-Tenancy Guard
├── config/
│   ├── settings.py                  # Pydantic BaseSettings
│   ├── constants.py                 # App-Konstanten
│   └── logging.py                   # structlog-Setup
├── tasks/                           # Celery Async Tasks
├── migrations/                      # Seed-Daten & Schema-Migrationen
└── main.py                          # FastAPI App-Initialisierung
```

### 2.1 Schichtenregeln

| Von → Nach | Erlaubt? |
|------------|----------|
| API → Service | Ja |
| API → Engine/Model | Ja (fuer einfache Validierung) |
| Service → Engine | Ja |
| Service → Repository (via Interface) | Ja |
| Engine → Repository | **Nein** (Engines sind stateless/pure) |
| Repository → Domain Model | Ja (Konvertierung dict → Model) |
| Alles → `common/` | Ja |

---

## 3. Namenskonventionen

### 3.1 Dateien

| Element | Konvention | Beispiel |
|---------|-----------|----------|
| Module | `snake_case.py` | `species_service.py` |
| Router | `router.py` / `tenant_router.py` | In Feature-Verzeichnis |
| Schemas | `schemas.py` | In Feature-Verzeichnis |
| Tests | `test_{modul}.py` | `test_care_reminder_engine.py` |

### 3.2 Klassen

| Typ | Konvention | Beispiel |
|-----|-----------|----------|
| Domain Model | PascalCase, Entitaetsname | `Species`, `Fertilizer`, `User` |
| Service | `{Entity}Service` | `SpeciesService`, `NutrientPlanService` |
| Engine | `{Feature}Engine` | `PhaseTransitionEngine`, `TankEngine` |
| Calculator | `{Feature}Calculator` | `VPDCalculator`, `NutrientSolutionCalculator` |
| Repository (konkret) | `Arango{Entity}Repository` | `ArangoSpeciesRepository` |
| Repository (Interface) | `I{Entity}Repository` | `ISpeciesRepository` |
| Adapter (konkret) | `{Service}{Type}Adapter` | `GbifAdapter`, `SmtpEmailAdapter` |
| Adapter (Interface) | `I{Type}Adapter` | `IEmailService`, `IEnrichmentAdapter` |
| Exception | `{Feature}Error` | `NotFoundError`, `PhaseTransitionError` |
| Schema (Request) | `{Entity}Create` / `{Entity}Update` | `SpeciesCreate`, `FertilizerUpdate` |
| Schema (Response) | `{Entity}Response` / `{Entity}ListResponse` | `SpeciesResponse` |

### 3.3 Funktionen & Variablen

| Element | Konvention | Beispiel |
|---------|-----------|----------|
| Oeffentliche Methoden | `snake_case` | `get_species()`, `validate_transition()` |
| Private Methoden | `_snake_case` | `_check_algae_risk()`, `_build_query()` |
| Boolean-Getter | `is_`, `has_`, `can_` Praefix | `is_active`, `has_cultivars` |
| Variablen | `snake_case` | `tank_state`, `fill_percent` |
| Private Attribute | `self._name` | `self._repo`, `self._db` |
| Konstanten | `UPPER_SNAKE_CASE` | `PH_RANGES`, `FILL_LEVEL_LOW_PERCENT` |

---

## 4. Typisierung

### 4.1 Allgemeine Regeln

```python
# RICHTIG: Moderne Union-Syntax (PEP 604)
def get_species(key: str) -> Species | None:

# FALSCH: Alte Optional-Syntax
def get_species(key: str) -> Optional[Species]:

# RICHTIG: Lowercase Generics (PEP 585)
items: list[Species]
mapping: dict[str, Any]
result: tuple[list[Species], int]

# FALSCH: typing-Modul Generics
items: List[Species]
mapping: Dict[str, Any]
```

### 4.2 Type-Aliases

```python
# In app/common/types.py — mit `type` Keyword (Python 3.12+)
type SpeciesKey = str
type FamilyKey = str
type DocumentKey = str
```

### 4.3 Keyword-Only Argumente

```python
# Fuer Klarheit: * erzwingt benannte Argumente
async def execute_transition(
    self,
    plant_key: str,
    target_phase_key: str,
    reason: str = "manual",
    *,                          # Alles danach ist keyword-only
    force: bool = False,
) -> PlantInstance:
```

---

## 5. Pydantic-Modelle

### 5.1 Domain Models

```python
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Self

class Fertilizer(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    product_name: str = Field(min_length=1, max_length=200)
    npk_ratio: tuple[float, float, float] = (0.0, 0.0, 0.0)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("npk_ratio")
    @classmethod
    def validate_npk(cls, v: tuple[float, float, float]) -> tuple[float, float, float]:
        for val in v:
            if val < 0:
                raise ValueError("NPK values must be non-negative")
        return v

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        # Cross-Field-Validierung
        return self
```

**Regeln:**
- `alias="_key"` fuer ArangoDB-Schluesselfelder
- `model_config = {"populate_by_name": True}` wenn Alias verwendet wird
- `@field_validator` fuer Einzelfeld, `@model_validator(mode="after")` fuer Cross-Field
- Rueckgabetyp `Self` bei `model_validator`
- `@classmethod` Dekorator bei `@field_validator`

### 5.2 Request/Response Schemas

```python
# In api/v1/{feature}/schemas.py — getrennt von Domain Models
class SpeciesCreate(BaseModel):
    scientific_name: str = Field(min_length=1, max_length=200)
    common_name: str | None = None

class SpeciesResponse(BaseModel):
    key: str
    scientific_name: str
    common_name: str | None = None

class SpeciesListResponse(BaseModel):
    items: list[SpeciesResponse]
    total: int
    offset: int
    limit: int
```

### 5.3 Beispiele an Request/Response-Schemas

**Regel:** Jedes **neue oder geänderte** Request-/Response-Schema traegt mindestens
ein Beispiel. Bestehende, unberuehrte Schemas werden **nicht** nachtraeglich
bestueckt.

```python
from pydantic import BaseModel, ConfigDict, Field

# RICHTIG — ein vollstaendiges Beispiel am Modell
class SpeciesCreate(BaseModel):
    scientific_name: str = Field(min_length=1, max_length=200)
    common_name: str | None = None

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "scientific_name": "Monstera deliciosa",
                    "common_name": "Fensterblatt",
                }
            ]
        }
    )

# AUCH RICHTIG — pro Feld, wenn nur einzelne Werte erklaerungsbeduerftig sind
class TankStateCreate(BaseModel):
    ec_ms_cm: float = Field(ge=0, examples=[1.8])
    ph: float = Field(ge=0, le=14, examples=[5.9])

# FALSCH — erfuellt die Pruefung, erklaert nichts
class SpeciesCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{}]})
```

Ein Beispiel ist ein **realistischer Wert aus der Domaene**, kein Platzhalter:
`"Monstera deliciosa"` statt `"string"`, `1.8` statt `0`. Es steht im
veroeffentlichten OpenAPI-Dokument und ist damit oft das Erste, was ein
Konsument von einem Endpunkt sieht.

**Warum kein Nachruesten des Bestands.** Beim Audit vom 2026-07-24 trugen 711
Request-/Response-Modelle in 72 Modulen **kein einziges** Beispiel. Ein Sweep
darueber waere in dem Moment veraltet, in dem sich das erste Schema aendert —
deshalb waechst die Abdeckung mit der normalen Arbeit am jeweiligen Feature.

> Der Audit-Bericht nennt 708. Die Zahl stammt aus einem `grep` nach
> `class …(BaseModel)` und uebersieht die drei Modelle, die von einem anderen
> Schema erben (`RequirementProfileResponse`, `NutrientProfileResponse`,
> `StarterKitTenantResponse`). Alle drei sind echte Response-Bodies im
> veroeffentlichten Dokument; massgeblich ist die AST-Zaehlung des Skripts.

**Durchsetzung.** `scripts/check_schema_examples.py` zaehlt die Modelle ohne
Beispiel gegen eine festgehaltene **Obergrenze** (`MAX_MODELS_WITHOUT_EXAMPLE`)
und laeuft als pre-commit-Hook in der required `static`-Lane. Die Pruefung wird
rot, wenn die Zahl ueber die Obergrenze steigt. Ein Sinken ist gruen und macht
keine Arbeit: Es blockiert kein Refactoring, das ein Schema-Modul nur loescht
oder umbenennt — und es verlangt seit #973 auch **nicht mehr**, die Konstante von
Hand nachzuziehen.

> **Warum nicht mehr nachziehen.** Bis 2026-08-07 meldete jedes Sinken die neue
> Zahl, und die Autoren trugen sie ein. Damit fasste jeder PR, der ein Schema
> dokumentierte, dieselbe Zeile derselben Datei an; zwei gleichzeitige PRs
> kollidierten auf einer Ganzzahl ohne Review-Wert — an einem Nachmittag vier
> Mal. Die Aufloesung hatte zudem eine Falle: Wer eine der beiden Seiten
> unveraendert uebernimmt, erhaelt eine **zu hohe** Grenze; die Pruefung bleibt
> gruen und laesst mehr undokumentierte Modelle durch, als sie soll.

Die Obergrenze zu senken bleibt moeglich, aber als **eigene** Aufraeum-Aenderung:
`task check:schema-examples` ausfuehren, die gedruckte Zahl uebernehmen, allein
mergen.

!!! warning "Ein gruenes Gate heisst nicht 'die API ist dokumentiert'"
    Die Obergrenze **stundet** die Beispiel-Schuld, sie tilgt sie nicht. Sie
    haelt nur fest, dass sie nicht weiter waechst. Wer wissen will, wie gut die
    API beschrieben ist, fuehrt `task check:schema-examples` aus und liest die
    **gedruckte** Zahl — nicht die Farbe des Gates und nicht die Konstante: Die
    ist eine festgehaltene Obergrenze und nach dem ersten Sinken keine Messung
    mehr. Der Abstand zwischen beiden (`Headroom`) steht in derselben Ausgabe und
    sagt, wie viele undokumentierte Modelle die Pruefung noch durchliesse.

### 5.4 Validierung gehoert an die Grenze, pro Endpunkt

**Regel:** Ein Request-Schema lehnt alles ab, was sein Domain-Modell ablehnen
wuerde. Was der Router in ein Domain-Modell hineinschuettet, ist zu diesem
Zeitpunkt bereits geprueft — das Domain-Modell ist die letzte Verteidigungslinie
fuer Nicht-HTTP-Aufrufer (Celery, MCP, Migrationen), nicht die erste fuer HTTP.

```python
# In api/v1/watering_logs/schemas.py
from app.common.enums import ApplicationMethod

# RICHTIG — die Grenze kennt denselben Wertebereich wie die Domaene
class WateringLogCreate(BaseModel):
    application_method: ApplicationMethod = ApplicationMethod.DRENCH

# FALSCH — nimmt jeden String an, das Domain-Modell nimmt ihn nicht
class WateringLogCreate(BaseModel):
    application_method: str = "drench"
```

Fuer Cross-Field-Regeln wird die Regel **nicht abgeschrieben**, sondern aus der
einen Stelle gelesen, die sie besitzt — sonst hat dieselbe Bedingung zwei
Zuhause und eines davon einen blinden Fleck. `find_watering_log_violations()`
ist das Muster: Die Funktion *meldet* Verstoesse, statt zu werfen, und jeder
Leser formt daraus seine eigene Fehlergestalt (422 an der Grenze, `ValueError`
im Domain-Modell).

**Regeln, die nur das Modell kennt: `as_strict_as`.** Wo das Modell mehr prueft als
das Schema (Cross-Field-Regel, Grenze, Laenge, Enum), traegt das Schema das
Modell, das sein Router daraus baut:

```python
class PhaseEntryCreate(BaseModel):
    ...
    _model_rules = as_strict_as(NutrientPlanPhaseEntry, lambda _: {"plan_key": "path"})
```

`app/api/mapping.py` baut das Modell dann schon bei der Pruefung des Bodys; seine
Ablehnung ist die des Schemas und steht am Feld, das sie meint. Das zweite Argument
ergaenzt, was erst der Router weiss; einen gesendeten Wert ersetzt es nie. Reicht der
Router einen Wert uebersetzt weiter, steht das in
`translate={"category": lambda sent: ...}`. Ein Wert, den der Aufrufer nicht geschickt
hat, und ein durchgelassenes `None` zaehlen nicht als sein Fehler und bleiben der 500er
(#966). Der Guard (unten) schickt jedem dieser Schemas einen gueltigen kleinsten und
einen gueltigen vollen Body; laesst der sich nicht ableiten, braucht es ein Beispiel in
`tests/support/request_model_rules.py`.
Braucht das Formular einen eigenen Code am Feld, gehoert die Regel weiterhin als
`find_…_violations()` ausgesprochen ins Schema. Die Paare leitet
`tests/unit/guards/test_request_schemas_refuse_what_their_model_refuses.py` aus den
Routern ab. Update-Schemas sieht dieser Guard nur, wenn der Router aus ihnen ein
Modell baut, nicht beim `setattr` im Service.

**Warum die Antwort sonst 500 lautet.** `main.py` registriert einen Handler fuer
`RequestValidationError` (→ 422) und einen fuer `Exception` (→ 500). Ein
Domain-Modell, das im Handler gebaut wird, wirft eine blanke
`pydantic.ValidationError` — das ist **keine** `RequestValidationError`. Sie
passt auf keinen der beiden Validierungs-Handler und faellt auf den
500er-Handler durch. Der Aufrufer hoert „bei uns ist etwas kaputt" fuer eine
Eingabe, die wir selbst fuer ungueltig halten.

**Warum kein globaler Handler.** Ein einzelner Handler
`pydantic.ValidationError` → 422 wuerde die Klasse an einer Stelle schliessen,
und genau deshalb wurde er verworfen: Dieselbe Exception bedeutet zwei
entgegengesetzte Dinge.

- Der Aufrufer hat etwas geschickt, das die Domaene ablehnt → **422 ist richtig**.
- *Wir* haben das Modell falsch zusammengebaut → **500 ist richtig**, und der
  Fehler muss ins Error-Tracking, statt als Schuld des Aufrufers zu erscheinen.

#966 war der zweite Fall: An der Anfrage war nichts falsch, der Router baute das
Modell falsch (`model_dump()` schickte ein `None` ueber ein nicht-nullable
Domain-Feld und schaltete damit dessen Default ab). Jede einzelne Anfrage an
`POST /nutrient-plans` antwortete mit 500 — **274 Tage lang**. Ein pauschaler
422er-Handler haette diesen Ausfall in einen leisen Strom von Client-Fehlern
verwandelt und ihn *schwerer* auffindbar gemacht, nicht leichter. Eine Variante
mit Marker (kaller- vs. intern verursacht) waere korrekt, kostet aber an jeder
Konstruktionsstelle eine Entscheidung — und wer sie vergisst, ist wieder bei 500.

**Durchsetzung.** `scripts/check_boundary_validation.py` laeuft als
pre-commit-Hook in der required `static`-Lane und zusaetzlich als Unit-Test
(`tests/unit/test_boundary_validation_check.py`). Es paart ein Request-Schema mit
dem Domain-Modell **nur dort, wo der Router das Modell an der Grenze baut**
(`DomainModel(**body.model_dump())`), und meldet zwei Formen — beide allein aus
den Annotationen entscheidbar:

| Form | Bestand | Verhalten |
|---|---|---|
| Enum zu `str` verbreitert | 54 | Shrink-only-Deckel, Wachstum wird rot |
| Nullable ueber nicht-nullable Domain-Feld | 0 | Keine Baseline, jeder Fall ist rot |

```bash
python3 scripts/check_boundary_validation.py --list
```

Update-Schemas werden ueber ihr Create-Geschwister mitgepaart, weil dort der
teurere Fehler sitzt: Der Service schreibt die Felder per `setattr` auf das
geladene Modell, Pydantic validiert bei Zuweisung nicht — ein unbekannter Wert
wird also **erst gespeichert und wirft danach**, bei jedem spaeteren Lesen.

**Was das Skript nicht sieht.** Cross-Field-Regeln, Grenzen und Laengen des
Domain-Modells stehen nicht in den Annotationen. Sie prueft der Guard zu
`as_strict_as` (oben) an den Klassen selbst.

**Der zweite blinde Fleck ist strukturell, nicht unentscheidbar.** Das Gate
paart auf **Konstruktionsstellen**. Ein Router, der das Domain-Modell nie baut,
sondern ein Dict direkt in eine Collection schreibt (`PATCH
/admin/platform/tenants/{key}` in #997), hat keine Konstruktionsstelle — er ist
hier **per Konstruktion unsichtbar**, und keine Zahl zusaetzlicher Paarungen
findet ihn. Ein gruenes Ergebnis heisst deshalb „die Schemas, die ein
Domain-Modell bauen, verbreitern es nicht", niemals „ueberall wird an der Grenze
validiert". Diese Dict-Writer-Klasse (#1020, #1019, #1018, #997) gehoert dem
Layer-Gate `scripts/check_layer_imports.py` (NFR-001): Ein Persistenz-Schreiben
braucht die `app.data_access`-Collection-Konstanten, und genau diesen Import
verweigert das Layer-Gate.

!!! warning "Ein gruenes Gate heisst nicht 'die Grenze validiert'"
    Der Deckel **stundet** die 54 verbreiterten Enum-Felder, er tilgt sie nicht.
    Wer eines dieser Schemas anfasst, zieht es bei der Gelegenheit gerade — so
    waechst die Abdeckung mit der normalen Arbeit am Feature, wie bei §5.3.

---

## 6. FastAPI-Patterns

### 6.1 Router-Setup

```python
from fastapi import APIRouter, Depends, Query

router = APIRouter(
    prefix="/species",
    tags=["species"],
)

@router.get("", response_model=SpeciesListResponse)
def list_species(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=1000),
    service: SpeciesService = Depends(get_species_service),
) -> SpeciesListResponse:
    items, total = service.list_species(offset, limit)
    return SpeciesListResponse(items=items, total=total, offset=offset, limit=limit)
```

**Regeln:**
- Router-Funktionen sind **synchron** (`def`, nicht `async def`)
- `response_model` immer explizit angeben
- Status-Codes: `201` fuer POST, `204` fuer DELETE, `200` Default
- Dependency Injection via `Depends()` Parameter
- Query-Parameter mit `Query()` fuer Validierung

### 6.2 Dependency Injection

```python
# In app/common/dependencies.py
def get_species_service() -> SpeciesService:
    repo = get_species_repo()
    graph_repo = get_graph_repo()
    return SpeciesService(repo, graph_repo)
```

- Factory-Funktionen in `dependencies.py`
- Repos und Services werden pro Request erzeugt

### 6.3 Tenant-Scoped Routing

Der `{tenant_slug}`-Praefix wird **einmal beim Mounten** gesetzt (in
`app/api/v1/tenant_scoped/router.py`), nicht im Feature-Router. Der
Feature-Router traegt nur seinen eigenen Praefix und loest den Mandanten pro
Handler ueber `get_current_tenant` auf.

```python
# In api/v1/{feature}/tenant_router.py
from app.common.auth import get_current_tenant, require_tenant_role
from app.common.enums import TenantRole
from app.domain.models.tenant_context import TenantContext

router = APIRouter(prefix="/equipment", tags=["equipment"])


@router.get("", response_model=list[EquipmentResponse])
def list_equipment(
    ctx: TenantContext = Depends(get_current_tenant),      # Lesen: Mitgliedschaft genuegt
    service: InvenTreeService = Depends(get_inventree_service),
):
    return [to_response(i, EquipmentResponse) for i in service.list_equipment(ctx.tenant_key)]


@router.post("", response_model=EquipmentResponse, status_code=201)
def create_equipment(
    body: EquipmentCreate,
    ctx: TenantContext = Depends(require_tenant_role(TenantRole.GROWER)),  # Schreiben: Rolle
    service: InvenTreeService = Depends(get_inventree_service),
):
    equipment = Equipment(**body.model_dump(), tenant_key=ctx.tenant_key)  # Stamping aus ctx
    return to_response(service.create_equipment(ctx.tenant_key, equipment), EquipmentResponse)
```

**Die realen Symbole** (`app/common/auth.py`) — es gibt kein
`require_tenant_membership` und kein `resolve_tenant_key`:

| Symbol | Achse | Wofuer |
|--------|-------|--------|
| `get_current_tenant` | — | Loest `tenant_slug` auf, prueft aktive Mitgliedschaft, liefert `TenantContext` |
| `require_tenant_role(min_role)` | Domaenenrolle (REQ-049 §2.3) | Schreibende Fachaktionen (`GROWER`), Leitungsaktionen (`LEAD`) |
| `require_admin_scope(scope)` | Admin-Scope (REQ-049 §2.4) | Mitglieder-, Integrations-, Sensorverwaltung — **unabhaengig** vom Rang |
| `require_platform_admin` | Plattform | KA-Admin-Flaechen ausserhalb eines Mandanten |

`require_permission()` aus `app/core/permissions.py` ist die geplante
Permission-Matrix (REQ-024 v1.4) und **in keinem Router verdrahtet**. Bis das
geschieht, ist sie kein Muster, das man abschreibt.

**Drei MUSS-Regeln.** Sie sind die Lehre aus Cluster A der Issue-Muster-Analyse
(#1000, #1003, #992, #952, #927, #719, #706):

1. **Jede Lese- oder Listenabfrage einer tenant-scoped Collection MUSS ein
   Tenant-Praedikat am Anker tragen.** Anker heisst: an dem Dokument, das den
   Mandanten tatsaechlich fuehrt. Bei `BaseRepository.get_all()` erledigt das
   `builder.filter("tenant_key", "==", tenant_key)`. Bei Traversierungen haengt
   das Praedikat an der Startvertex bzw. am Elterndokument, nicht am
   Ergebnisknoten — `Location` und `Slot` haben ein leeres `tenant_key` und sind
   ueber ihre Site tenant-verifiziert; ein `FILTER v.tenant_key == @tenant_key`
   auf der Location filtert deshalb nicht Fremde, sondern **alles** weg (stiller
   Datenverlust, #706). Referenzimplementierung:
   `ArangoSiteRepository.get_location_tree` und `.get_slot_for_plant`.
2. **`tenant_key` wird NIEMALS aus dem Request-Body akzeptiert.** Der Mandant
   kommt ausschliesslich aus dem Pfad (`{tenant_slug}`) ueber den Auth-Kontext.
   Ein `tenant_key`-Feld in einem Schema unter `api/**/schemas.py` ist ein
   Defekt — auch mit Default `""` (Bestandsfall:
   `api/v1/activity_plans/schemas.py`, `ActivityPlanApplyRequest`), weil der
   Aufrufer damit die Isolation selbst bestimmt.
3. **Jeder Create-Pfad stempelt `tenant_key` aus `ctx`.** Also
   `Model(**body.model_dump(), tenant_key=ctx.tenant_key)` bzw. die Uebergabe
   von `ctx.tenant_key` an den Service — nie aus dem Body uebernehmen, nie
   weglassen. Ein Dokument ohne `tenant_key` ist fuer jede spaetere gefilterte
   Abfrage unsichtbar und faellt erst Monate spaeter auf.

!!! note "Statisches Gate in Arbeit"
    Diese drei Regeln sind heute Prosa und werden von keinem Check erzwungen —
    genau die Fehlerklasse, die NFR-018 §2 katalogisiert. Ein Gate gegen
    `tenant_key` in Request-Schemas und ein fail-closed `is_tenant_scoped`
    entstehen in der Lane `ci/issue-pattern-gates` (Massnahmen P1.1/P1.2 der
    Issue-Muster-Analyse). Bis sie required sind, traegt der Review die Last.

### 6.4 Listen-Routen lesen ein begrenztes Fenster (MT-035, #2131)

Eine Route mit `response_model=list[...]` haengt von `get_pagination` ab
(`offset`, `limit` 1–200, Standard 50) oder — wenn ihre Liste nach `_key` sortiert
ist und schnell waechst — von `get_cursor_pagination` (zusaetzlich `after=<key>`).
Die Antwort bleibt ein Array ohne Gesamtzahl.

```python
@router.get("", response_model=list[PlantResponse])
def list_plants(
    pagination: CursorPaginationParams = Depends(get_cursor_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantInstanceService = Depends(get_plant_instance_service),
):
    items = service.list_plants_window(
        tenant_key=ctx.tenant_key, offset=pagination.offset, limit=pagination.limit, after=pagination.after
    )
```

- Das Fenster gehoert **in die Abfrage** (`LIMIT @offset, @limit`), nicht in ein
  Python-Slice nach dem Lesen.
- Eine Sortierung nach einem nicht eindeutigen Feld (`created_at`, `due_date`)
  bekommt `_key` als zweites Sortierkriterium (`tiebreak_key=True`), sonst kann ein
  Eintrag auf zwei Seiten erscheinen und ein anderer auf keiner.
- Ein Repository, dessen Aufrufer die Gesamtzahl verwirft, liest mit
  `list_window` statt `get_all` bzw. `get_page_window` statt `get_page` — die
  gezaehlten Methoden zaehlen bei jeder Seite alle Treffer. Eine handgeschriebene
  Abfrage bekommt eine `*_window`-Schwester mit demselben Seiten-Query ohne
  `COLLECT WITH COUNT`; die gezaehlte Methode bleibt fuer Aufrufer, die die Zahl
  wirklich lesen. Das ist die Form von `include_total=false`: die Listen-Antwort
  traegt keine Gesamtzahl, also gibt es keinen Query-Parameter dafuer. Eine Route,
  die `rows, _ = service.list_x(...)` entpackt, faellt durch den Guard
  `tests/unit/guards/test_list_routes_do_not_discard_a_paid_total.py` — ohne
  Ausnahme, auch Kataloge und Konfigurationslisten lesen das Fenster. Ausserhalb der
  Routen faellt dort jeder Aufruf einer gezaehlten Methode (Rueckgabe
  `tuple[list[...], int]`) auf, der die Zahl verwirft; die wenigen Ausnahmen stehen
  mit Grund in einer gezaehlten Tabelle.
- Eine Collection mit Cursor-Route traegt den Index `(tenant_key, _key)`
  (`KEYSET_PAGED_COLLECTIONS`).
- Ausnahmen (globale Kataloge, Kinder eines Elterndokuments, berechnete Listen fester
  Laenge) stehen mit Art und Grund in der Tabelle des Guards
  `tests/unit/guards/test_list_routes_are_bounded.py`; die Art `remaining` ist die
  gezaehlte Liste noch nicht begrenzter, wachsender Routen und darf nicht wachsen.

---

## 7. Service-Pattern

```python
class NutrientPlanService:
    def __init__(
        self,
        repo: INutrientPlanRepository,
        fert_repo: IFertilizerRepository,
        validator: NutrientPlanValidator,
    ) -> None:
        self._repo = repo
        self._fert_repo = fert_repo
        self._validator = validator

    def get_plan(self, key: str, tenant_key: str = "") -> NutrientPlan:
        plan = self._repo.get_by_key(key)
        if plan is None:
            raise NotFoundError("NutrientPlan", key)
        if tenant_key:
            verify_tenant_ownership(plan, tenant_key, "NutrientPlan")
        return plan
```

**Regeln:**
- Constructor Injection (Repos, Engines als Parameter)
- Private Attribute: `self._repo`
- Domain Exceptions werfen (`NotFoundError`, nicht `HTTPException`)
- `tenant_key` Parameter fuer Multi-Tenancy

---

## 8. Engine-Pattern

```python
class TankEngine:
    """Reine Geschaeftslogik — kein DB-Zugriff."""

    def check_alerts(self, tank: Tank, state: TankState) -> list[dict]:
        alerts: list[dict] = []
        if tank.current_volume_l and tank.capacity_l:
            fill_percent = (tank.current_volume_l / tank.capacity_l) * 100
            if fill_percent < FILL_LEVEL_LOW_PERCENT:
                alerts.append({"type": "low_fill", "severity": "warning"})
        return alerts
```

**Abgrenzung Service vs. Engine:**

| Aspekt | Service | Engine |
|--------|---------|--------|
| DB-Zugriff | Ja (via Repos) | **Nein** |
| State | Hat `self._repo` etc. | Stateless |
| Input | Keys/IDs | Vorgeladene Objekte |
| Output | Domain Models | Berechnungsergebnisse |
| Fehler | `NotFoundError` etc. | `ValueError`, Domain-Errors |

---

## 8a. Wiederholung und Propagation (ADR-008)

Zwei Mechaniken haben je genau einen Besitzer. Ein zweiter Weg ist ein Defekt, auch wenn er heute dasselbe Ergebnis liefert.

**a) Der naechste Termin kommt aus der `RecurrenceEngine`.** Eine Domaenen-Engine bestimmt das Intervall ("alle 6 Tage"), die `RecurrenceEngine` das Datum ("also am 14."). Kein Service rechnet eine Kadenz mit eigenem `timedelta(days=...)` weiter.

```python
# Good: the domain engine decides the interval, the recurrence engine the day
interval = self._get_interval_days(profile, reminder_type)
return RecurrenceEngine.after_interval(last.confirmed_at.date(), interval)

# Bad: a second place that turns a cadence into a date
return last.confirmed_at.date() + timedelta(days=interval)
```

| Frage | Aufruf |
|-------|--------|
| naechster Termin einer gespeicherten Regel | `next_occurrence(rule, after)` |
| ein Intervall nach einem Datum oder Zeitpunkt | `after_interval(start, interval_days)` |
| alle Termine eines Zeitraums, der erste Tag zaehlt mit | `occurrences(rule, start, before=...)`, `interval_dates(anchor, interval_days, start=..., before=...)` |

- Durchgesetzt vom Hook `recurrence-boundary` im Pflicht-Job `static / Static CI Tests`, Schwelle null (lokal: `task check:recurrence-boundary`). Er kennt `timedelta` (auch unter anderem Namen, multipliziert oder in einer Variablen), eine Zahl hinter einem Namen derselben Funktion (`n = s.interval_days`), `relativedelta`, gerechnete Kalenderteile (`replace(month=... + n)`, `fromordinal(... + n)`) und `DATE_ADD`/`DATE_SUBTRACT` in AQL. `dateutil.rrule` importiert nur die `RecurrenceEngine`.
- Eine Datumsrechnung, die nichts wiederholt (Frist, Suchfenster, Karenz) und trotzdem gemeldet wird, etwa weil die Funktion `next` oder `due` im Namen traegt, bekommt am Ort oder direkt darueber `# recurrence-owner-ok: <Grund>`. Steht der Grund ohne Rechnung da, ist er selbst ein Befund.
- Der Hook erkennt eine Kadenz an Namen (`interval`, `next`, `due`, `snooze`, ...). Er sieht sie nicht, wenn die Zahl als Parameter, Schleifenvariable, Attribut oder Dictionary-Eintrag mit nichtssagendem Namen ankommt; ein gruener Lauf ist kein Beweis. Die ganze Liste steht im Docstring von `scripts/check_recurrence_boundary.py`. Das Frontend prueft ein eigener Test (`src/frontend/src/test/guards/recurringDatesComeFromTheServer.test.ts`): Es zeigt den Termin des Servers und rechnet keinen. Wer einen Weg mit einer Kadenz ergaenzt, traegt ihn in `tests/unit/domain/engines/test_every_cadence_asks_the_engine.py` ein.

**b) Eine Quellaenderung erreicht ihre Benachrichtigung nur ueber den `NotificationPropagationService`.** Kein anderer Service, Task oder Router schreibt fuer sie in ein Notification-Repository.

```python
# Good: the source is written, then the owner of the propagation follows it
self._task_repo.update_task(task.key, task)
self._propagate(lambda p: p.sync_care_notification(...))

# Bad: a second way to the same row
self._notification_repo.update(row.key, {"data": {...}})
```

- Durchgesetzt vom Hook `notification-write-boundary` im Pflicht-Job `static / Static CI Tests`, Schwelle null.
- Kein Nachzug und deshalb am Ort zu erklaeren: `# notification-write-ok: event|user-action|retention: <Grund>`.
- Der Hook sieht einen Write am falschen Ort, nicht einen **fehlenden** Nachzug. Wer einen Weg ergaenzt, der ein Faelligkeitsdatum aendert, schreibt einen Test, der Aufgabe **und** Benachrichtigung prueft. Wer die Phase einer Pflanze schreibt, ruft danach `follow_phase_changes` auf, bei mehreren Pflanzen einmal fuer alle, wenn alles gespeichert ist.

**Regeln fuer jeden Nachzug:**

- **Idempotent** ueber `group_key`: derselbe Lauf ein zweites Mal aendert nichts.
- **Fail-closed je Mandant:** ohne aufloesbaren `tenant_key` wird nichts geschrieben.
- **Best-effort nach der Quelle** (ausser im Abschluss-Uebergang, siehe c): Der Nachzug laeuft synchron, nachdem die Quelle geschrieben ist. Scheitert er, bleibt die Quellaenderung bestehen und der Fehler steht im Log; er geht nie an den Aufrufer. `SoftTimeLimitExceeded` wird durchgereicht. Nachgeholt wird am Morgen: `dispatch_due_care` kuendigt an, was am Tag faellig ist.

**c) Erledigt, uebersprungen und bestaetigt ist ein Uebergang, und er ist atomar.** Aufgabe, Bestaetigung, Folgeaufgabe und Benachrichtigung schreibt eine Transaktion von `ITaskCompletionRepository` (`complete` bzw. `transition`).

Welche der zwei Fehlerpolitiken gilt, entscheidet die Kante, nicht der Aufrufer:

| Kante | Politik | Ein Fehler im Nachzug |
|---|---|---|
| erledigt, uebersprungen, bestaetigt | alles oder nichts: `self._notifications.within(context)` | nimmt den ganzen Uebergang zurueck |
| verschoben, zugewiesen, bearbeitet, geloescht, angelegt | best-effort: `self._propagate(...)` | steht im Log, die Quelle bleibt geaendert |

Der Grund: Eine erledigte Aufgabe, deren Erinnerung weiterlaeuft, fuehrt zu doppeltem Giessen. Ein verschobener Termin mit altem Hinweis ist am naechsten Morgen berichtigt.

```python
answer = self.prepare_care_task_skip(task, tenant_key=tenant_key)  # reads: before the transaction
with self.transition(tenant_key=tenant_key) as context:
    context.tasks.update_task(key, task)                           # writes: only through the context
    self._tell(context, lambda p: p.on_task_completed(task))
self.learn_from(answered)                                          # what may fail alone: after the commit
```

- **In der Transaktion wird nichts von aussen gelesen und nichts zugestellt.** Zeitbudget und Sperren laufen; Kanaele verschickt der taegliche Lauf aus gespeicherten Zeilen.
- **Viele Pflanzen, wenige Anfragen:** Eine Antwort fuer einen ganzen Durchlauf schreibt gesammelt (`create_many`, `insert_edges`, `complete_tasks_unless_settled`, `mark_done`). Auch gelesen wird gesammelt, vor der Transaktion und in ihr: Die Zahl der Anfragen waechst nicht mit den Pflanzen. Schreibt `create` eines Repositorys mehr als das Dokument (etwa eine Kante), braucht es ein eigenes `create_many`; das geerbte lehnt den Aufruf ab.
- **Ein Repository mit eigener Transaktion** tritt der offenen bei, wenn es auf ihrem Handle gebaut ist. Seine Collections muessen dort deklariert sein, sonst `ValueError`.
- **Ein Konflikt** (`WriteConflictError`, 409) hat nichts geschrieben. Darin wird nicht wiederholt, die Transaktion liest ihren eigenen Stand. Wer von aussen wiederholt, prueft „schon beantwortet“ in der Transaktion, nicht davor.
- **Ein nicht lesbares Dokument** haelt keine Antwort auf, die ohne es auskommt: ueberspringen und loggen. Braucht sie es, wird `naming_what_it_was_needed_for(...)` um das Lesen gelegt; daraus wird `StoredDocumentInvalidError` mit dem Namen der Aufgabe, nie ein roher 500er.
- **Erst der Mandant, dann das Modell:** Das Modell lehnt ein nicht lesbares Dokument ab, bevor der Aufrufer `tenant_key` vergleichen kann. Jedes Lesen per Schluessel aus einer mandanteneigenen Collection geht deshalb ueber `require_owned_document(...)` (404 fuer fremd und fehlend) oder `read_if_owned(...)` bzw. `owned_or_conflict(...)`: Alle fragen dann das gespeicherte Dokument (`stored_owner`; fuer weitere Collections desselben Repositorys `stored_<name>_owner`). Fuer Standorte und Plaetze ohne eigenen `tenant_key` gilt `location_ownership`, fuer Arten und Sorten `species_visibility`.
    - **Fremd ist wie fehlend:** gleicher Status, gleicher Code, gleicher Text, lesbar oder nicht. Die Antwort nennt das angefragte Dokument, nie sein Elterndokument („Naehrstoffplan nicht gefunden“ verriete, dass es den Eintrag gibt). Nur das eigene nicht lesbare ergibt 409 mit dem Feld.
    - **Filtert die Abfrage selbst nach dem Mandanten,** ist das Dokument immer das eigene; auch dort macht `owned_or_conflict(..., lambda: True, ...)` aus dem Modellfehler die 409.
    - Durchgesetzt von `tests/unit/guards/test_keyed_reads_compare_the_tenant_first.py` (leitet die Lesestellen aus dem Code ab; eine Ausnahme braucht einen Grund) und `tests/support/foreign_record_sweep.py` (fragt jede Route mit Schluessel; laeuft in `tests/integration/test_foreign_record_answers_part_<n>.py`).
- **Ohne Uebergang kein Dienst:** `TaskService`, `CareReminderService`, `WateringLogService` und `WateringService` lehnen den Bau ueber Datenbank-Repositories ohne `completion` bzw. `care_service` mit `ValueError` ab (`require_transition`). Einzelne Schreibzugriffe gibt es nur ueber Test-Doubles.
- Durchgesetzt von `tests/unit/guards/test_one_completion_transition.py`; ein neuer Weg oder Schreibzugriff kommt in die Tabelle von `tests/integration/test_atomic_completion_transition.py`.

---

## 9. Repository-Pattern

### 9.1 Interface (ABC)

```python
# In domain/interfaces/{entity}_repository.py
from abc import ABC, abstractmethod

class ISpeciesRepository(ABC):
    @abstractmethod
    def get_all(self, offset: int = 0, limit: int = 50) -> tuple[list[Species], int]: ...

    @abstractmethod
    def get_by_key(self, key: str) -> Species | None: ...

    @abstractmethod
    def create(self, model: Species) -> Species: ...
```

- Abstrakte Methoden verwenden `...` (Ellipsis), nicht `pass`
- Rueckgabetypen immer Domain Models

### 9.2 Konkrete Implementierung

```python
# In data_access/arango/{entity}_repository.py
class ArangoSpeciesRepository(ISpeciesRepository, BaseArangoRepository):
    def __init__(self, db: StandardDatabase) -> None:
        BaseArangoRepository.__init__(self, db, col.SPECIES)

    def get_by_key(self, key: str) -> Species | None:
        doc = self.collection.get(key)
        return Species(**self._from_doc(doc)) if doc else None
```

- Erbt von Interface **und** `BaseArangoRepository`
- Collection-Namen aus `collections.py` Konstanten
- Dict → Model Konvertierung: `Species(**doc)`

---

## 10. Fehlerbehandlung

### 10.1 Exception-Hierarchie

```python
# In app/common/exceptions.py
class KamerplanterError(Exception):
    def __init__(self, message: str, error_code: str, status_code: int, details: list[dict] | None = None):
        self.error_id = f"err_{uuid.uuid4()}"
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or []

class NotFoundError(KamerplanterError): ...       # 404
class DuplicateError(KamerplanterError): ...      # 409
class ValidationError(KamerplanterError): ...     # 422
class PhaseTransitionError(KamerplanterError): ... # 422
class KarenzViolationError(KamerplanterError): ... # 422
```

- **Alle** Exceptions erben von `KamerplanterError`
- Exception traegt HTTP-Details (wird vom Global Handler konvertiert)
- `error_id` (UUID) fuer Log-Korrelation

### 10.2 Global Handler

```python
# In main.py registriert
app.add_exception_handler(KamerplanterError, app_error_handler)
```

- Services/Engines werfen **nie** `HTTPException` direkt
- Nur der API-Layer (via Global Handler) konvertiert zu HTTP-Responses

---

## 11. Enums

```python
# In app/common/enums.py — ALLE Enums zentral
from enum import StrEnum

class PlantCategory(StrEnum):
    INDOOR_HOUSEPLANT = "indoor_houseplant"
    OUTDOOR_ORNAMENTAL = "outdoor_ornamental"
    BALCONY_PLANT = "balcony_plant"
```

- **Immer** `StrEnum` (Python 3.11+, JSON-serialisierbar)
- Werte: `lowercase_snake_case`
- Alle Enums in **einer** Datei: `common/enums.py`

---

## 12. Konstanten

```python
# Modul-Level, UPPER_SNAKE_CASE, explizite Typisierung
PH_RANGES: dict[TankType, tuple[float, float]] = {
    TankType.NUTRIENT: (5.5, 6.5),
    TankType.RECIRCULATION: (5.5, 6.3),
}

FILL_LEVEL_LOW_PERCENT = 20.0
```

- Definiert am Anfang des Moduls (nach Imports)
- Gruppiert mit Kommentaren bei > 3 Konstanten

---

## 12a. Zeit & Kalendertage — die Uhr ist UTC

**Regel:** Jeder Kalendertag, der gegen einen gespeicherten Zeitstempel verglichen
wird, kommt aus **UTC** — nie aus der lokalen Serverzeit.

```python
# RICHTIG
from app.common.datetimes import now_utc, today_utc

today = today_utc()                       # date, UTC
cutoff = now_utc() - timedelta(days=7)    # datetime, UTC-aware

# FALSCH
today = date.today()                      # lokale Serverzeit
```

`date.today()` ist im Anwendungscode nur dann zulässig, wenn das Ergebnis
**nirgends** gegen einen persistierten Zeitstempel oder gegen einen anderen
Tageswert verglichen wird — und dann mit einem Kommentar, der das begründet.

**Diese Regel wird geprüft, nicht nur behauptet.** `scripts/check_utc_calendar_day.py`
läuft als pre-commit-Hook in der required `static`-Lane und lehnt jedes nackte
`date.today()` unterhalb von `src/backend/app/` ab — in allen Schreibweisen
(`date.today()`, `_date.today()`, `datetime.date.today()`, auch bei Imports
innerhalb einer Funktion). Die Ausnahme aus dem Absatz darüber ist der einzige
Weg daran vorbei und muss **an Ort und Stelle** stehen, auf derselben oder der
Zeile darüber:

```python
# local-clock: Dateiname folgt der Wanduhr des Betreibers, wird nie verglichen
stamp = date.today()
```

Die Begründung ist Pflicht (`# local-clock:` allein genügt nicht) — sie ist der
Zweck der Ausnahme, nicht der Marker. Prüfen lässt sich das jederzeit von Hand:

```bash
python3 scripts/check_utc_calendar_day.py --list
```

Warum ein statisches Gate und kein Test: Auf einem UTC-Runner — und CI *ist*
UTC — kann **kein** Test diesen Fehler sehen (siehe Test-Hinweis unten). Das
Gate ist die einzige Stelle, an der er auf CI überhaupt auffällt. Es steht bei
null, ohne Alt-Bestand: Der Sweep aus #858 hat alle 18 verbliebenen Stellen
umgestellt.

Für **Tests** gilt die Regel nicht: Sie müssen die lokale Uhr lesen dürfen —
`tests/support/timezones.py` vergleicht sie gegen UTC, und genau das macht die
Abweichung überhaupt erst prüfbar. In einer *Assertion* ist `date.today()`
trotzdem fast immer falsch: Sie ist auf einem UTC-Runner grün, egal welche Uhr
der Produktivcode liest. Viermal ist genau dieser Fehler in dieser Codebasis
entstanden (#812, #858) — es wird gegen `today_utc()` geprüft.

**Warum das eine eigene Regel ist.** Sämtliche Zeitstempel dieser Anwendung
werden in UTC geschrieben. Auf einem UTC-Container liefert `date.today()`
dasselbe wie `datetime.now(UTC).date()` — die beiden gehen nur auf Hosts
auseinander, die nicht selbst auf UTC laufen, und dort auch nur für einen Teil
des Tages. Genau deshalb übersteht der Fehler jedes Review. Er ist dreimal
aufgetreten (#772, #812, #858) und hatte reale Folgen:

- Eine Dashboard-Antwort mischte **zwei Uhren**: die Zähler kamen aus
  `datetime.now(UTC)`, das „offene Aufgabe"-Kennzeichen je Pflanze aus einer
  `date.today()`-Abfrage. Der Warnpunkt auf einer Pflanzenkachel konnte damit
  einen anderen Tag meinen als die Zahl direkt darüber.
- Der Pflege-Erinnerungs-Produzent stempelte ein **lokales** Kalenderdatum mit
  UTC-Etikett, während die Dedup-Regel, die es zurückliest, bereits auf UTC
  umgestellt war — Erzeuger und Entdoppler liefen auf verschiedenen Tagen.

**Test-Hinweis (wichtig):** `freezegun` kann diesen Fehler **nicht** nachweisen.
Sein `tz_offset` verschiebt `date.today()` und `datetime.now(UTC)` um denselben
Betrag, sodass die Abweichung, um die es geht, gerade verschwindet. Die
Abweichung ist eine Eigenschaft der **Prozess-Zeitzone**; ein Test muss `TZ` +
`time.tzset()` real setzen. Die gemeinsame Harness dafür liegt in
`tests/support/timezones.py` und wählt zur Laufzeit eine Zone, die zu jeder
Tagesstunde jenseits der Datumsgrenze liegt.

Die Harness allein genügt aber nicht: Sie muss die Zone auch *treffen*.
`timezone_on_another_calendar_day()` liefert je nach UTC-Stunde UTC+14 **oder**
UTC−12, das lokale Datum liegt also mal vor und mal hinter dem UTC-Datum. Ein
Test, der eine Schwelle nur in *einer* Richtung überschreitet, ist die halbe Zeit
zufällig grün. Belege liegen in `tests/unit/common/test_utc_calendar_day_sweep.py`
— dort vergleicht jeder Fall entweder direkt gegen `today_utc()` (richtungsfrei)
oder pinnt beide Seiten der Grenze.

---

## 13. Import-Reihenfolge

Automatisch durch Ruff `I` (isort) erzwungen:

```python
# 1. Standardbibliothek
from datetime import UTC, datetime, timedelta
from abc import ABC, abstractmethod

# 2. Drittanbieter
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Query

# 3. Lokale Imports
from app.common.exceptions import NotFoundError
from app.domain.models.species import Species
```

- Alphabetisch innerhalb jeder Sektion
- Eine Leerzeile zwischen den Sektionen

---

## 14. Logging

```python
import structlog

logger = structlog.get_logger()

# Key-Value Logging (NIEMALS String-Interpolation)
logger.info("tank_filled", tank_key=tank.key, volume=volume_l)
logger.warning("ec_drift", delta=ec_delta, threshold=0.3)
logger.error("enrichment_failed", source="gbif", error=str(e))
```

- Modul-Level: `logger = structlog.get_logger()`
- Erster Parameter: Event-Name (snake_case)
- Weitere Parameter: Key-Value Paare
- **Keine** f-Strings oder `%`-Formatierung in Log-Calls

---

## 15. Celery Tasks

```python
@celery_app.task(name="notifications.dispatch_due_care")
def dispatch_due_care_notifications() -> dict:
    """Daily dispatch at 06:05 UTC."""
    # Lazy Imports vermeiden Circular Dependencies
    from app.common.dependencies import get_notification_service

    service = get_notification_service()
    count = service.dispatch_pending()
    return {"status": "ok", "count": count}
```

- `@celery_app.task(name="module.task_name")` — expliziter Name
- Rueckgabe: `dict` mit `status` und Metriken
- **Lazy Imports** innerhalb der Task-Funktion
- Beat-Schedule in `tasks/__init__.py`

---

## 16. Tests

### 16.1 Dateistruktur

```
src/backend/tests/
├── unit/
│   ├── domain/
│   │   ├── engines/
│   │   │   └── test_tank_engine.py
│   │   └── services/
│   │       └── test_species_service.py
│   ├── adapters/
│   │   └── test_gbif_adapter.py
│   └── tasks/
│       └── test_notification_tasks.py
└── conftest.py
```

### 16.2 Test-Muster

```python
class TestTankEngine:
    """Testklasse gruppiert verwandte Tests."""

    def test_low_fill_generates_alert(self):
        tank = _make_tank(current_volume_l=5, capacity_l=100)
        engine = TankEngine()
        alerts = engine.check_alerts(tank, _make_state())
        assert any(a["type"] == "low_fill" for a in alerts)

    def test_normal_fill_no_alert(self):
        tank = _make_tank(current_volume_l=80, capacity_l=100)
        alerts = TankEngine().check_alerts(tank, _make_state())
        assert not any(a["type"] == "low_fill" for a in alerts)
```

**Regeln:**
- Testklassen: `Test{Feature}`
- Testmethoden: `test_{szenario}` (beschreibend)
- Factory-Helpers: `_make_{entity}(**overrides)` als modulprivate Funktionen
- Assertions: einfache `assert`-Statements (pytest-Stil)
- Mocking: `unittest.mock.patch` mit vollem Modulpfad
- `pytest.ini`: `asyncio_mode = "auto"`

### 16.3 Credential-förmige Testwerte

Ein Testwert, der wie ein echtes Geheimnis aussieht — Fernet-Key, `kp_`-API-Key, JWT, Passwort in einer URL (`scheme://user:pass@host`), `password=…`-Beispiel —, steht **nie als Literal** im Repository. Er wird **zur Laufzeit zusammengesetzt** (#1838, #1837):

```python
# Richtig — kein Scanner-Treffer, derselbe Wert zur Laufzeit
_RAW_KEY = "kp_" + "a" * 32
_FERNET = base64.urlsafe_b64encode(bytes(range(32))).decode()
_PASSWORD = "-".join(["probe", "value", "only"])

# Falsch — ein Secret-Scanner (GitGuardian) meldet es, und nichts hindert
# jemanden daran, den Wert in eine echte Konfiguration zu kopieren
_FERNET = "<44 Zeichen URL-safe Base64, endend auf =>"
```

Gilt auch für Compose-Dateien und Fixtures: Ein Laufzeit-Stack bekommt seine Schlüssel pro Lauf erzeugt (`scripts/e2e_fernet_key.py` → `E2E_FERNET_KEY`), nicht eingecheckt. Klar erkennbare Platzhalter (`kp_live_xxxx…`, `e2e-test-password`) sind erlaubt, weil sie nicht das Format eines echten Schlüssels haben. `tests/unit/guards/test_no_committed_fernet_key.py` verweigert jeden echten Fernet-Key im Baum außerhalb einer begründeten Allow-List; `tests/unit/guards/test_no_committed_credential_shapes.py` tut dasselbe für `kp_`-API-Keys, JWTs und Passwörter in einer URL (#1860). Als Platzhalter gilt dort ein Wert mit Template-Markierung (`${…}`, `{…}`, `[…]`, `<…>`); bei Key und JWT außerdem ein Wert mit einer Entropie unter 3 Bit pro Zeichen (`kp_live_xxxx…`), bei einem URL-Passwort ein Platzhalter-Wort, auch mit Zahl (`pass`, `password`, `pw-1795`), oder ein wiederholtes Zeichen. Nicht maschinell erzwungen bleibt das `password=…`-Literal außerhalb einer URL.

---

## 17. Docstrings

```python
def validate_transition(self, plant_key: str, target_phase_key: str) -> list[str]:
    """Validate if phase transition is allowed.

    Args:
        plant_key: The plant to transition.
        target_phase_key: Target phase key.

    Returns:
        List of warning messages. Empty = OK.

    Raises:
        PhaseTransitionError: If transition is invalid.
    """
```

- **Google-Style** Format
- Pflicht fuer: oeffentliche Service-/Engine-Methoden, Celery Tasks
- Optional fuer: einfache Getter, private Hilfsfunktionen
- Einzeiler erlaubt: `"""Return species by key."""`

---

## 18. Zusammenfassung der Pruefkette

```
Code-Aenderung
    │
    ├─→ ruff check          → Import-Ordnung, Naming, Bugs, Vereinfachungen
    ├─→ ruff format --check → Formatierung (120 Zeichen, Black-Stil)
    ├─→ mypy --strict       → Typsicherheit, fehlende Annotationen
    └─→ pytest              → Fachliche Korrektheit
```

Alle vier Tools muessen in CI/CD **fehlerfrei** durchlaufen.
