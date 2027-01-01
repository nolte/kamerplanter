"""The sweep of #3496: a record of another garden answers like one that does not exist, readable or not.

Measured over **every** route that takes a key, in its path or its body: the routes come from the application's own
OpenAPI document, the collections from the inventory of the tenant-scope guard. Nothing here is a list of routes.

For each key of each route the other keys name the caller's own records, and the key itself names in turn

* a record that does not exist,
* a readable record of another garden,
* a record of another garden whose model does not accept it,
* the caller's own record whose model does not accept it.

The first three must answer with the same status and the same body, once the key is taken out of it. The fourth must not
be a 500: it is a 409, or the answer of a route that does not build the record.

It takes four minutes, and CI distributes files: ``tests/integration/test_foreign_record_answers_part_<n>.py`` each run
one part.
:func:`part_of` gives every route exactly one, ``tests/unit/guards/test_foreign_record_sweep_covers_every_route.py``
holds that the files run all of them.

``tests/unit/guards/test_keyed_reads_compare_the_tenant_first.py`` proves the same for the code no request reaches.
"""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from collections.abc import Iterable
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from arango import ArangoClient

import app as app_package
from tests.support import record_variants as rv
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.tenant_collections import PARENT_CHAINS, application_placement

_DB_NAME = run_database_name("foreign_answers")
SLUG = "own"
_VARIANTS = (rv.MISSING, rv.FOREIGN, rv.FOREIGN_BROKEN, rv.OWN_BROKEN)
#: What differs between two answers that say the same.
_VOLATILE = ("error_id", "timestamp", "path")
_MOMENT = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+(Z|\+00:00)")
_NEW_KEY = re.compile(r"(?<=')\d{5,}(?=')")
_KEY = re.compile("|".join(sorted((rv.OWN, *_VARIANTS), key=len, reverse=True)))


def _openapi() -> dict[str, Any]:
    from app.main import app

    return app.openapi()


def _key_like(name: str) -> bool:
    return name in ("key", "ek", "fk", "pk", "sk", "skey", "cid") or name.endswith(("_key", "_keys", "_id", "_ids"))


class _Route:
    """One operation, and the places in its request that name a record."""

    def __init__(self, method: str, path: str, operation: dict[str, Any], defs: dict[str, Any]) -> None:
        self.method, self.path, self.defs = method.upper(), path, defs
        self.parameters = [p for p in operation.get("parameters", []) if p["name"] != "tenant_slug"]
        content = operation.get("requestBody", {}).get("content", {})
        self.media = next(iter(content), None)
        self.body = self._resolve(content[self.media].get("schema", {})) if self.media else {}
        self.places = [("path", p["name"]) for p in self._in("path") if _key_like(p["name"])]
        self.places += [("query", p["name"]) for p in self._in("query") if _key_like(p["name"])]
        self.places += [("body", name) for name in self.body.get("properties", {}) if name.endswith(("_key", "_keys"))]

        #: The name of its tests.
        self.name = f"{self.method} {path}"

    def _in(self, where: str) -> list[dict[str, Any]]:
        return [p for p in self.parameters if p["in"] == where]

    def _resolve(self, schema: dict[str, Any]) -> dict[str, Any]:
        while "$ref" in schema:
            schema = self.defs[schema["$ref"].rsplit("/", 1)[1]]
        return schema

    def request(self, place: tuple[str, str] | None, key: str) -> dict[str, Any]:
        """The request with *key* at *place*, and the caller's own record at every other."""
        values = {
            (where, p["name"]): rv.sample(p.get("schema", {}), self.defs, p["name"])
            for where in ("path", "query")
            for p in self._in(where)
            if p.get("required")
        }
        values |= {("path", p["name"]): rv.OWN for p in self._in("path") if _key_like(p["name"])}
        body = rv.sample_object(self.body, self.defs) if self.body else None
        where, name = place or ("", "")
        if where == "body":
            schema = self.body["properties"][name]
            is_list = any(arm.get("type") == "array" for arm in (schema, *schema.get("anyOf", ())))
            body[name] = [key] if is_list else key
        elif place:
            values[place] = key
        url = self.path.replace("{tenant_slug}", SLUG)
        for (kind, parameter), value in values.items():
            if kind == "path":
                url = url.replace("{" + parameter + "}", str(value))
        query = {parameter: value for (kind, parameter), value in values.items() if kind == "query"}
        payload = {} if body is None else {"json" if self.media == "application/json" else "data": body}
        return {"method": self.method, "url": url, "params": query, **payload}


def _routes() -> list[_Route]:
    document = _openapi()
    defs = document["components"]["schemas"]
    routes = [
        _Route(method, path, operation, defs)
        for path, operations in document["paths"].items()
        for method, operation in operations.items()
    ]
    return routes


ALL_ROUTES = _routes()
ROUTES = [route for route in ALL_ROUTES if route.places]
LISTS = [
    route for route in ALL_ROUTES if route.method == "GET" and not any(where == "path" for where, _ in route.places)
]

#: The first area of each part after the first, by name. Any bounds cover every route; these make the parts even.
_BOUNDS = ("g", "o", "q")
PARTS = range(1, len(_BOUNDS) + 2)


def part_of(route: _Route) -> int:
    """The part a route is measured in, by its area: ``tanks`` of ``/api/v1/t/{tenant_slug}/tanks/{key}``."""
    area = route.path.removeprefix("/api/v1/").removeprefix("t/{tenant_slug}/")
    return bisect_right(_BOUNDS, area) + 1


def _documents() -> dict[str, list[dict[str, Any]]]:
    """Every variant in every collection that belongs to a garden, and one shared record in every other."""
    inventory = application_placement(Path(app_package.__file__).parent)
    documents: dict[str, list[dict[str, Any]]] = {}
    for collection, models in inventory.collection_models.items():
        model = rv.load(*sorted(models)[0])
        if collection not in inventory.tenant_collections:
            documents[collection] = [rv.readable(model, rv.OWN, rv.OWN_TENANT)]
            continue
        keep = tuple(field for field, _parent in PARENT_CHAINS.get(collection, ()))
        own = rv.readable(model, rv.OWN, rv.OWN_TENANT)
        foreign = rv.readable(model, rv.FOREIGN, rv.FOREIGN_TENANT)
        unreadable = {
            **rv.broken(model, own, keep),
            # It hangs on no other record: a list of the children of one that is asked about would hold it, and fail.
            **{name: rv.MISSING for name, value in own.items() if value == rv.OWN and name not in (*keep, "_key")},
            "_key": rv.OWN_BROKEN,
        }
        documents[collection] = [
            own,
            foreign,
            unreadable,
            {**rv.broken(model, foreign, keep), "_key": rv.FOREIGN_BROKEN},
        ]
    return documents


class _World:
    def __init__(self, client: Any, db: Any, documents: dict[str, list[dict[str, Any]]]) -> None:
        self.client, self.db, self.documents = client, db, documents
        #: Keys whose own record a route answers and whose missing record it refuses, and own unreadable ones it names.
        self.served = self.conflicts = 0
        self.own_broken = True
        self.last_body = ""
        self.names = [entry["name"] for entry in db.collections() if not entry["system"]]
        self.name_by_id = {self.db.collection(name).properties()["global_id"]: name for name in self.names}
        self._allow_equal_records()
        self._put_back(self.names)

    def _allow_equal_records(self) -> None:
        """The variants of a collection differ in their key only, which a unique index on a name would refuse."""
        for name in self.names:
            collection = self.db.collection(name)
            for index in collection.indexes():
                if index["unique"] and index["type"] not in ("primary", "edge"):
                    collection.delete_index(index["id"])

    def hold(self, *, own_broken: bool) -> None:
        """With the caller's own unreadable records, or without: in a list beside it one fails every request."""
        if self.own_broken != own_broken:
            self.own_broken = own_broken
            self._put_back(self.names)

    def _written(self) -> set[str]:
        """The collections written to since the last time, from the log of the database.

        A third of the requests write, each could have written anywhere, and asking 130 collections for their revision
        after every one of them took longer than the requests.
        """
        written: set[str] = set()
        more = True
        while more:
            page = self.db.wal.tail(lower=self.tick)
            entries = [json.loads(line) for line in page["content"].splitlines()]
            written |= {self.name_by_id[e["cuid"]] for e in entries if e.get("cuid") in self.name_by_id}
            self.tick, more = page["last_included"] if entries else self.tick, page["check_more"]
        return written

    def restore(self) -> None:
        """Put back what a request changed."""
        self._put_back(self._written())

    def changed(self) -> list[str]:
        """The collections that do not hold the records they started with."""
        found = []
        for name in self.names:
            expected = {
                d["_key"]: d for d in self.documents.get(name, ()) if self.own_broken or d["_key"] != rv.OWN_BROKEN
            }
            held = {
                d["_key"]: {field: value for field, value in d.items() if field not in ("_id", "_rev")}
                for d in self.db.collection(name).all()
            }
            if held != expected:
                found.append(name)
        return found

    def _put_back(self, names: Iterable[str]) -> None:
        for name in names:
            collection = self.db.collection(name)
            collection.truncate()
            documents = [d for d in self.documents.get(name, ()) if self.own_broken or d["_key"] != rv.OWN_BROKEN]
            if documents:
                collection.import_bulk(deepcopy(documents), halt_on_error=True)
        self.tick = self.db.wal.last_tick()["tick"]

    def ask(self, route: _Route, place: tuple[str, str] | None, key: str) -> tuple[int, Any]:
        response = self.client.request(**route.request(place, key))
        if route.method != "GET" and response.status_code < 400:
            self.restore()
        try:
            body = response.json()
        except ValueError:
            body = response.text
        if isinstance(body, dict):
            body = {name: value for name, value in body.items() if name not in _VOLATILE}
        self.last_body = repr(body)
        return response.status_code, _NEW_KEY.sub("<new>", _MOMENT.sub("<moment>", _KEY.sub("<key>", repr(body))))


@pytest.fixture(scope="module")
def world():
    import socket

    from celery.app.task import Task
    from fastapi.testclient import TestClient

    from app.common import dependencies as deps
    from app.common.auth import get_current_user
    from app.config.settings import Settings
    from app.data_access.arango import collections as col
    from app.data_access.arango.connection import ArangoConnection
    from app.domain.models.membership import Membership
    from app.domain.models.tenant import Tenant
    from app.domain.models.user import User
    from app.main import app

    connection = ArangoConnection(Settings(arangodb_database=_DB_NAME))
    db = connection.connect()
    col.ensure_collections(db)
    documents = _documents()
    user = User(_key="u-own", email="someone@example.org", display_name="Own")
    people = [f"u-{key}" for key in (rv.OWN, rv.FOREIGN, rv.OWN_BROKEN, rv.FOREIGN_BROKEN)]
    documents[col.USERS] = [
        u.model_dump(by_alias=True, mode="json")
        for u in (user, *(User(_key=key, email=f"{key}@example.org", display_name=key) for key in people))
    ]
    documents[col.TENANTS] = [
        Tenant(_key=f"t-{slug}", name=slug, slug=slug, type="organization", owner_user_key=f"u-{slug}").model_dump(
            by_alias=True, mode="json"
        )
        for slug in (SLUG, "foreign")
    ]
    lead = Membership(
        _key="m-own", user_key="u-own", tenant_key=rv.OWN_TENANT, role="lead", admin_scopes=["management", "technical"]
    )
    for member in documents[col.MEMBERSHIPS]:
        member["user_key"] = f"u-{member['_key']}"
    documents[col.MEMBERSHIPS].append(lead.model_dump(by_alias=True, mode="json"))

    real_connect = socket.socket.connect
    database_port = int(ARANGO_URL.rsplit(":", 1)[1])

    def connect_to_the_database_only(self: socket.socket, address: Any) -> None:
        """No request of this sweep may reach a broker, a garden's devices or the internet."""
        if not isinstance(address, tuple) or address[1] != database_port:
            raise ConnectionRefusedError(f"not in this test: {address}")
        real_connect(self, address)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(deps, "_connection", connection)
        patch.setattr(socket.socket, "connect", connect_to_the_database_only)
        patch.setattr(Task, "apply_async", lambda *_args, **_kwargs: None)
        patch.setattr(app.state.limiter, "enabled", False)
        patch.setitem(app.dependency_overrides, get_current_user, lambda: user)
        sweep = _World(TestClient(app, raise_server_exceptions=False), db, documents)
        yield sweep

    system = ArangoClient(hosts=ARANGO_URL).db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    system.delete_database(_DB_NAME, ignore_missing=True)
    connection.close()


class ForeignRecordAnswers:
    """The measurements of one part. A file subclasses it once, with its ``part``."""

    part: int
    #: Floors of :meth:`test_the_sweep_reached_the_records`, below what the part measured when it was written.
    served_at_least: int
    conflicts_at_least: int

    @classmethod
    def pytest_generate_tests(cls, metafunc: pytest.Metafunc) -> None:
        if "route" in metafunc.fixturenames:
            routes = LISTS if metafunc.function.__name__ == "test_an_unreadable_record_is_in_no_list" else ROUTES
            mine = [route for route in routes if part_of(route) == cls.part]
            metafunc.parametrize("route", mine, ids=[route.name for route in mine])

    def test_another_gardens_record_answers_like_a_missing_one(self, world: _World, route: _Route) -> None:
        world.hold(own_broken=False)
        wrong = []
        for place in route.places:
            missing = world.ask(route, place, rv.MISSING)
            answers = {key: world.ask(route, place, key) for key in (rv.OWN, rv.FOREIGN, rv.FOREIGN_BROKEN)}
            world.served += answers[rv.OWN][0] < 400 <= missing[0]
            wrong += [
                (place, key, answers[key], "missing:", missing)
                for key in (rv.FOREIGN, rv.FOREIGN_BROKEN)
                if answers[key] != missing
            ]
        assert not wrong, "\n".join(map(str, wrong))

    def test_an_unreadable_record_is_in_no_list(self, world: _World, route: _Route) -> None:
        """It neither appears in a list of the caller nor makes it fail."""
        world.hold(own_broken=False)
        status, body = world.ask(route, None, rv.OWN)
        assert status != 500, body
        assert rv.FOREIGN not in world.last_body

    def test_the_own_unreadable_record_is_named_to_its_owner(self, world: _World, route: _Route) -> None:
        """Never the 500 of a model's error: a conflict that names the field, or the answer of a route without a model.

        A route that lists the children of the record next to it is measured against its answer for the readable one.
        """
        world.hold(own_broken=True)
        wrong = []
        for place in route.places:
            status, body = world.ask(route, place, rv.OWN_BROKEN)
            if status == 500 and world.ask(route, place, rv.OWN)[0] != 500:
                wrong.append((place, body))
            world.conflicts += status == 409 and "STORED_DOCUMENT_INVALID" in body
        assert not wrong, "\n".join(map(str, wrong))

    def test_the_sweep_reached_the_records(self, world: _World) -> None:
        """A refusal before the read answers the same for every key, and would prove nothing."""
        reached = (world.served, world.conflicts)
        assert world.served >= self.served_at_least and world.conflicts >= self.conflicts_at_least, reached
        assert world.changed() == [], "a request's writes were not put back, later answers were about another world"
