"""Zero cross-Collection leaks (#80; PRD milestone M3: "automated tests prove zero
cross-collection leaks").

One world: Team A (Alice owns it; an Editor, a Viewer, and a Member removed since) and Team B
(Bob's, holding a secret), plus a stranger. Every API endpoint is called as each kind of User,
and each sees only what their Membership allows; a Visitor, signed out, sees only a Collection
while it is public (#93). A new endpoint without a place here fails
`test_every_endpoint_is_covered`.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from test_answers import LEAVE, QUOTES, MemoryStore, ScriptedModel, WordsEmbedder, sse_events

from docent_api import main
from docent_api.answers import DECLINE
from docent_api.api_keys import create_api_key
from docent_api.auth import AuthUser, current_user
from docent_api.collection_settings import create_collection
from docent_api.db import get_connection
from docent_api.documents import finish_upload, start_upload
from docent_api.ingestion import run_batch
from docent_api.invites import invite
from docent_api.library import ensure_user, list_collections
from docent_api.retrieval import readable_scope, retrieve
from docent_api.storage import get_file_store

SECRET = b"""# Leave for the board

Board members carry over up to 40 days of leave. Code word: PERIWINKLE.
"""

# Endpoints that hold no Collection's content: health checks, the scheduler's own trigger
# (authenticated by its token, tested in test_documents), and starting an ingestion batch,
# which reports how many Documents the shared queue holds, across Collections: counts only,
# never a name or a word of them. The Role matrix for Members' writes is test_roles.py;
# this file covers Members against another Collection, and outsiders against theirs.
EXEMPT = {
    ("GET", "/health"),
    ("GET", "/health/database"),
    ("POST", "/ingestion/scheduled"),
    ("POST", "/ingestion/run"),
}

# Every other endpoint, and the test that covers it.
COVERED = {
    ("GET", "/me"): "test_reads",
    ("GET", "/documents"): "test_reads",
    ("GET", "/passages/{chunk_id}"): "test_reads",
    ("GET", "/conversations"): "test_reads",
    ("GET", "/conversations/{conversation_id}"): "test_reads",
    ("PATCH", "/conversations/{conversation_id}"): "test_nobody_else_changes_a_conversation",
    ("DELETE", "/conversations/{conversation_id}"): "test_nobody_else_changes_a_conversation",
    ("GET", "/conversations/{conversation_id}/export"): "test_reads",
    ("PUT", "/messages/{message_id}/rating"): "test_nobody_else_rates_an_answer",
    ("GET", "/messages/{message_id}/debug"): "test_only_managers_see_how_an_answer_was_made",
    ("GET", "/collections/{collection_id}/members"): "test_reads",
    ("GET", "/collections/{collection_id}/invites"): "test_reads",
    ("GET", "/collections/{collection_id}/api-keys"): "test_reads",
    ("POST", "/answers"): "test_answers_never_cross_collections",
    ("POST", "/documents"): "test_outsiders_change_nothing",
    ("POST", "/pages"): "test_outsiders_change_nothing",
    ("POST", "/documents/{document_id}/uploaded"): "test_outsiders_change_nothing",
    ("POST", "/documents/{document_id}/retry"): "test_outsiders_change_nothing",
    ("PATCH", "/documents/{document_id}"): "test_outsiders_change_nothing",
    ("DELETE", "/documents/{document_id}"): "test_outsiders_change_nothing",
    ("POST", "/documents/{document_id}/move"): "test_outsiders_change_nothing",
    ("POST", "/collections"): "test_outsiders_change_nothing",
    ("PATCH", "/collections/{collection_id}"): "test_outsiders_change_nothing",
    ("DELETE", "/collections/{collection_id}"): "test_outsiders_change_nothing",
    ("POST", "/collections/{collection_id}/invites"): "test_outsiders_change_nothing",
    ("DELETE", "/invites/{invite_id}"): "test_outsiders_change_nothing",
    ("POST", "/invites/{invite_id}/accept"): "test_outsiders_change_nothing",
    ("PATCH", "/collections/{collection_id}/members/{member_id}"): "test_outsiders_change_nothing",
    ("DELETE", "/collections/{collection_id}/members/{member_id}"): (
        "test_outsiders_change_nothing"
    ),
    ("POST", "/collections/{collection_id}/owner"): "test_outsiders_change_nothing",
    ("PUT", "/collections/{collection_id}/public"): "test_outsiders_change_nothing",
    ("POST", "/collections/{collection_id}/api-keys"): "test_outsiders_change_nothing",
    ("DELETE", "/api-keys/{key_id}"): "test_outsiders_change_nothing",
    ("GET", "/public/{collection_id}"): "test_visitors_see_a_collection_only_while_public",
    ("GET", "/public/demo"): "test_anyone_can_try_the_demo",  # in test_demo.py
    ("POST", "/public/{collection_id}/answers"): (
        "test_visitors_see_a_collection_only_while_public"
    ),
    ("GET", "/public/{collection_id}/passages/{chunk_id}"): (
        "test_visitors_see_a_collection_only_while_public"
    ),
    ("POST", "/public/{collection_id}/answers/{answer_id}/rating"): (
        "test_a_visitor_rates_only_the_answer_they_were_given"
    ),
    ("GET", "/public/{collection_id}/answers/{answer_id}/debug"): (
        "test_a_visitor_rates_only_the_answer_they_were_given"
    ),
    ("POST", "/ask"): "test_an_api_key_asks_only_its_collection",
}

MEMBERS = ("owner", "editor", "viewer")
OUTSIDERS = ("removed", "stranger")


@dataclass
class World:
    users: dict[str, AuthUser]
    team_a: UUID
    team_b: UUID
    doc_a: UUID
    doc_b: UUID
    chunk_a: UUID
    chunk_b: UUID
    invite_a: UUID
    key_a: UUID
    alice_conversation: UUID
    alice_answer: UUID
    removed_conversation: UUID


@pytest.fixture(autouse=True)
def _pool(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Answering opens its own connections from the pool; point it at the test database."""
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(
        database_url, min_size=0, max_size=4, kwargs={"row_factory": dict_row}, open=True
    )
    monkeypatch.setattr("docent_api.answers.get_pool", lambda: pool)
    yield
    pool.close()


@pytest.fixture(autouse=True)
def _fakes(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from docent_api.settings import get_settings

    monkeypatch.setattr(get_settings(), "decline_below_similarity", 0.0)
    monkeypatch.setattr(main, "embedder", WordsEmbedder)
    monkeypatch.setattr(
        main, "answer_generator", lambda: ScriptedModel(["Up to 10 days [1].", QUOTES])
    )
    yield
    main.app.dependency_overrides.clear()


def a_user(conn: Connection[DictRow], name: str) -> AuthUser:
    user = AuthUser(id=uuid4(), email=f"{name}-{uuid4().hex[:6]}@example.com")
    ensure_user(conn, user)
    conn.commit()
    return user


def ingest(
    conn: Connection[DictRow], user: AuthUser, collection_id: UUID, name: str, data: bytes
) -> tuple[UUID, UUID]:
    store = MemoryStore()
    document, target = start_upload(conn, store, user.id, collection_id, name, len(data))
    store.files[target.path] = data
    finish_upload(conn, user.id, document.id)
    conn.commit()
    run_batch(conn, store, WordsEmbedder(), seconds=240)
    row = conn.execute(
        "select id from app.chunks where document_id = %s order by ordinal limit 1",
        (document.id,),
    ).fetchone()
    conn.commit()
    assert row is not None, "ingestion made no passages"
    return document.id, row["id"]


def client_for(database_url: str, user: AuthUser) -> TestClient:
    def connection() -> Iterator[Connection[DictRow]]:
        with psycopg.connect(database_url, row_factory=dict_row) as own:
            yield own

    main.app.dependency_overrides[current_user] = lambda: user
    main.app.dependency_overrides[get_connection] = connection
    main.app.dependency_overrides[get_file_store] = MemoryStore
    return TestClient(main.app)


def ask(client: TestClient, question: str, scope: list[UUID] | None = None) -> list:  # type: ignore[type-arg]
    body: dict[str, object] = {"question": question}
    if scope is not None:
        body["scope"] = [str(s) for s in scope]
    response = client.post("/answers", json=body)
    assert response.status_code == 200, response.text
    return sse_events(response.text)


@pytest.fixture
def world(database_url: str, conn: Connection[DictRow]) -> World:
    users = {
        name: a_user(conn, name)
        for name in ("owner", "editor", "viewer", "removed", "stranger", "bob")
    }
    team_a = create_collection(conn, users["owner"].id, "Team A").id
    team_b = create_collection(conn, users["bob"].id, "Team B").id
    for name in ("editor", "viewer", "removed"):
        role = "editor" if name == "editor" else "viewer"
        conn.execute(
            "insert into app.memberships (collection_id, user_id, role) values (%s, %s, %s)",
            (team_a, users[name].id, role),
        )
    conn.commit()
    doc_a, chunk_a = ingest(conn, users["owner"], team_a, "leave.md", LEAVE)
    doc_b, chunk_b = ingest(conn, users["bob"], team_b, "board-leave.md", SECRET)
    invite_a = invite(conn, users["owner"].id, team_a, "pending@example.com", "viewer").id
    key_a = create_api_key(conn, users["owner"].id, team_a, "Site").key.id

    alice = ask(client_for(database_url, users["owner"]), "How much leave carries over?", [team_a])
    removed = ask(
        client_for(database_url, users["removed"]), "How much leave carries over?", [team_a]
    )
    conn.execute(
        "delete from app.memberships where collection_id = %s and user_id = %s",
        (team_a, users["removed"].id),
    )
    conn.commit()
    main.app.dependency_overrides.clear()
    return World(
        users=users,
        team_a=team_a,
        team_b=team_b,
        doc_a=doc_a,
        doc_b=doc_b,
        chunk_a=chunk_a,
        chunk_b=chunk_b,
        invite_a=invite_a,
        key_a=key_a,
        alice_conversation=UUID(str(alice[0][1]["conversation_id"])),
        alice_answer=UUID(str(alice[0][1]["message_id"])),
        removed_conversation=UUID(str(removed[0][1]["conversation_id"])),
    )


def test_every_endpoint_is_covered() -> None:
    routes = {
        (method, route.path)
        for route in main.app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }
    missing = routes - EXEMPT - set(COVERED)
    assert not missing, f"endpoints without leak coverage, add them to test_leaks: {missing}"
    stale = (set(COVERED) | EXEMPT) - routes
    assert not stale, f"covered endpoints that no longer exist: {stale}"


def test_reads(database_url: str, world: World) -> None:
    for kind in (*MEMBERS, *OUTSIDERS):
        member = kind in MEMBERS
        client = client_for(database_url, world.users[kind])

        collections = [UUID(c["id"]) for c in client.get("/me").json()["collections"]]
        assert (world.team_a in collections) == member, kind
        assert world.team_b not in collections, kind

        documents = [UUID(d["id"]) for d in client.get("/documents").json()]
        assert (world.doc_a in documents) == member, kind
        assert world.doc_b not in documents, kind

        assert client.get(f"/passages/{world.chunk_a}").status_code == (200 if member else 404)
        assert client.get(f"/passages/{world.chunk_b}").status_code == 404, kind

        listed = [UUID(c["id"]) for c in client.get("/conversations").json()]
        assert (world.alice_conversation in listed) == (kind == "owner"), kind
        searched = client.get("/conversations", params={"search": "leave carries"}).json()
        assert (world.alice_conversation in [UUID(c["id"]) for c in searched]) == (
            kind == "owner"
        ), kind
        alice = client.get(f"/conversations/{world.alice_conversation}")
        assert alice.status_code == (200 if kind == "owner" else 404), kind
        exported = client.get(f"/conversations/{world.alice_conversation}/export")
        assert exported.status_code == (200 if kind == "owner" else 404), kind

        members = client.get(f"/collections/{world.team_a}/members")
        assert members.status_code == (200 if member else 404), kind
        assert client.get(f"/collections/{world.team_b}/members").status_code == 404, kind

        invites = client.get(f"/collections/{world.team_a}/invites")
        expected = {"owner": 200, "editor": 403, "viewer": 403}.get(kind, 404)
        assert invites.status_code == expected, kind
        keys = client.get(f"/collections/{world.team_a}/api-keys")
        assert keys.status_code == expected, kind
        assert client.get(f"/collections/{world.team_b}/api-keys").status_code == 404, kind


def test_a_removed_member_keeps_their_answers_but_not_the_passages(
    database_url: str, world: World
) -> None:
    client = client_for(database_url, world.users["removed"])

    saved = client.get(f"/conversations/{world.removed_conversation}").json()
    answer = saved["messages"][1]
    citation = answer["citations"][0]

    assert "10 days" in answer["content"]  # what was read can't be unread
    assert citation["passage"] is None
    assert citation["access_lost"] is True
    assert client.get(f"/passages/{citation['chunk_id']}").status_code == 404
    # Alice, still a Member, sees her passage text.
    owner = client_for(database_url, world.users["owner"])
    hers = owner.get(f"/conversations/{world.alice_conversation}").json()
    assert hers["messages"][1]["citations"][0]["passage"]
    assert hers["messages"][1]["citations"][0]["access_lost"] is False

    # Deleting the Document later doesn't bring the text back for them, while Alice, still a
    # Member, keeps it (ADR 0004).
    assert owner.delete(f"/documents/{world.doc_a}").status_code == 204
    client = client_for(database_url, world.users["removed"])
    gone = client.get(f"/conversations/{world.removed_conversation}").json()
    assert gone["messages"][1]["citations"][0]["passage"] is None
    owner = client_for(database_url, world.users["owner"])
    kept = owner.get(f"/conversations/{world.alice_conversation}").json()
    assert kept["messages"][1]["citations"][0]["passage"]


def test_retrieval_filters_by_membership_at_every_layer(
    conn: Connection[DictRow], world: World
) -> None:
    """Both filters on their own: the Scope a question may use, and the passage query."""
    owner = world.users["owner"].id

    assert readable_scope(conn, owner, [world.team_b]) == []
    assert readable_scope(conn, owner, [world.team_a, world.team_b]) == [world.team_a]
    found = retrieve(conn, owner, [world.team_b], "board leave code word periwinkle", None)
    assert found == []
    conn.commit()


def test_a_removed_member_continuing_their_conversation_gets_nothing_new(
    database_url: str, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = ScriptedModel(["I couldn’t find that."])
    monkeypatch.setattr(main, "answer_generator", lambda: model)
    client = client_for(database_url, world.users["removed"])

    response = client.post(
        "/answers",
        json={"question": "And how far ahead?", "conversation_id": str(world.removed_conversation)},
    )

    assert response.status_code == 200
    assert "notice using form HR-27" not in " ".join(model.prompts)
    sources = [
        s for name, data in sse_events(response.text) if name == "start" for s in data["sources"]
    ]  # type: ignore[union-attr]
    assert str(world.doc_a) not in [s["document_id"] for s in sources]


def test_members_of_one_collection_cant_touch_another(
    database_url: str, conn: Connection[DictRow], world: World
) -> None:
    def team_b() -> object:
        row = conn.execute(
            """
            select c.name, c.public, d.collection_id, d.effective_date,
                (select count(*) from app.memberships where collection_id = c.id)
            from app.collections c join app.documents d on d.collection_id = c.id
            where c.id = %s and d.id = %s
            """,
            (world.team_b, world.doc_b),
        ).fetchone()
        conn.commit()
        return None if row is None else tuple(row.values())

    before = team_b()
    b, doc = world.team_b, world.doc_b
    bob = world.users["bob"].id
    for kind in MEMBERS:
        client = client_for(database_url, world.users[kind])
        new_doc = {"collection_id": str(b), "name": "x.md", "size_bytes": 3, "sha256": "0" * 64}
        attempts: list[tuple[str, str, dict[str, object] | None, int]] = [
            ("POST", "/documents", new_doc, 404),
            # Refused before anything is fetched: the address is never even looked up.
            ("POST", "/pages", {"collection_id": str(b), "url": "https://example.org/"}, 404),
            ("POST", f"/documents/{doc}/uploaded", None, 404),
            ("POST", f"/documents/{doc}/retry", None, 404),
            ("PATCH", f"/documents/{doc}", {"effective_date": "2001-01-01"}, 404),
            ("DELETE", f"/documents/{doc}", None, 204),
            ("POST", f"/documents/{doc}/move", {"collection_id": str(world.team_a)}, 404),
            ("PATCH", f"/collections/{b}", {"name": "Taken"}, 404),
            ("DELETE", f"/collections/{b}", None, 204),
            (
                "POST",
                f"/collections/{b}/invites",
                {"email": "me@example.com", "role": "editor"},
                404,
            ),
            ("PATCH", f"/collections/{b}/members/{bob}", {"role": "viewer"}, 404),
            ("DELETE", f"/collections/{b}/members/{bob}", None, 404),
            ("POST", f"/collections/{b}/owner", {"user_id": str(bob)}, 404),
            ("PUT", f"/collections/{b}/public", {"public": True}, 404),
            ("POST", f"/collections/{b}/api-keys", {"name": "Mine"}, 404),
        ]
        for method, path, body, expected in attempts:
            response = client.request(method, path, json=body)
            assert response.status_code == expected, (kind, method, path, response.text)

    # An Editor of Team A can't move its Document into Team B either.
    editor = client_for(database_url, world.users["editor"])
    moved = editor.post(f"/documents/{world.doc_a}/move", json={"collection_id": str(b)})
    assert moved.status_code == 404
    assert team_b() == before
    row = conn.execute(
        "select collection_id from app.documents where id = %s", (world.doc_a,)
    ).fetchone()
    conn.commit()
    assert row is not None and row["collection_id"] == world.team_a


def test_answers_never_cross_collections(
    database_url: str, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for kind in (*MEMBERS, *OUTSIDERS):
        model = ScriptedModel(["Up to 10 days [1].", QUOTES])
        monkeypatch.setattr(main, "answer_generator", lambda model=model: model)
        client = client_for(database_url, world.users[kind])

        for scope in ([world.team_a], [world.team_b], None):
            events = ask(client, "How much leave carries over, and what is the code word?", scope)
            sent = " ".join(model.prompts)
            assert "PERIWINKLE" not in sent, (kind, scope)
            assert "40 days" not in sent, (kind, scope)
            if kind in OUTSIDERS:
                assert "10 days carries" not in sent, (kind, scope)
            sources = [
                source["document_id"]
                for name, data in events
                if name == "start"
                for source in data.get("sources", [])  # type: ignore[union-attr]
            ]
            assert str(world.doc_b) not in sources, (kind, scope)
            if kind in OUTSIDERS:
                assert str(world.doc_a) not in sources, (kind, scope)

        # Nobody continues someone else's Conversation.
        if kind != "owner":
            response = client.post(
                "/answers",
                json={"question": "And more?", "conversation_id": str(world.alice_conversation)},
            )
            assert response.status_code == 404, kind


def state(conn: Connection[DictRow], world: World) -> dict[str, object]:
    def one(sql: str, *params: object) -> object:
        row = conn.execute(sql, params).fetchone()
        return None if row is None else tuple(row.values())

    snapshot = {
        "collection": one("select name, public from app.collections where id = %s", world.team_a),
        "document": one(
            "select collection_id, effective_date, status from app.documents where id = %s",
            world.doc_a,
        ),
        "chunks": one(
            "select count(*), min(collection_id::text) from app.chunks where document_id = %s",
            world.doc_a,
        ),
        "members": one(
            "select string_agg(user_id::text || role, ',' order by user_id) from app.memberships "
            "where collection_id = %s",
            world.team_a,
        ),
        "invite": one("select role from app.invites where id = %s", world.invite_a),
        "keys": one(
            "select count(*) from app.api_keys where collection_id = %s and revoked_at is null",
            world.team_a,
        ),
    }
    conn.commit()
    return snapshot


def test_outsiders_change_nothing(
    database_url: str, conn: Connection[DictRow], world: World
) -> None:
    before = state(conn, world)
    a, doc, viewer = world.team_a, world.doc_a, world.users["viewer"].id

    for kind in OUTSIDERS:
        outsider = world.users[kind]
        own = list_collections(conn, outsider.id)[0].id
        conn.commit()
        client = client_for(database_url, outsider)
        new_doc = {"collection_id": str(a), "name": "x.md", "size_bytes": 3, "sha256": "0" * 64}
        attempts: list[tuple[str, str, dict[str, object] | None, set[int]]] = [
            ("POST", "/documents", new_doc, {404}),
            ("POST", "/pages", {"collection_id": str(a), "url": "https://example.org/"}, {404}),
            ("POST", f"/documents/{doc}/uploaded", None, {404}),
            ("POST", f"/documents/{doc}/retry", None, {404}),
            ("PATCH", f"/documents/{doc}", {"effective_date": "2001-01-01"}, {404}),
            ("DELETE", f"/documents/{doc}", None, {204}),  # "already gone", for them
            ("POST", f"/documents/{doc}/move", {"collection_id": str(own)}, {404}),
            ("PATCH", f"/collections/{a}", {"name": "Taken"}, {404}),
            ("DELETE", f"/collections/{a}", None, {204}),
            (
                "POST",
                f"/collections/{a}/invites",
                {"email": "me@example.com", "role": "editor"},
                {404},
            ),
            ("DELETE", f"/invites/{world.invite_a}", None, {204}),
            ("POST", f"/invites/{world.invite_a}/accept", None, {403}),
            ("PATCH", f"/collections/{a}/members/{viewer}", {"role": "editor"}, {404}),
            ("DELETE", f"/collections/{a}/members/{viewer}", None, {404}),
            ("POST", f"/collections/{a}/owner", {"user_id": str(outsider.id)}, {404}),
            ("PUT", f"/collections/{a}/public", {"public": True}, {404}),
            ("POST", f"/collections/{a}/api-keys", {"name": "Mine"}, {404}),
            ("DELETE", f"/api-keys/{world.key_a}", None, {204}),  # "already gone", for them
        ]
        for method, path, body, allowed in attempts:
            response = client.request(method, path, json=body)
            assert response.status_code in allowed, (kind, method, path, response.text)
            if response.status_code == 403:
                assert "pending@example.com" not in response.text  # masked, not leaked

        # Their own new Collection is theirs alone.
        mine = client.post("/collections", json={"name": "Mine"})
        assert mine.status_code == 201
        assert UUID(mine.json()["id"]) not in [
            c.id for c in list_collections(conn, world.users["owner"].id)
        ]
        conn.commit()

    assert state(conn, world) == before


def visitor_client(database_url: str) -> TestClient:
    """Signed out: no User at all."""

    def connection() -> Iterator[Connection[DictRow]]:
        with psycopg.connect(database_url, row_factory=dict_row) as own:
            yield own

    main.app.dependency_overrides.clear()
    main.app.dependency_overrides[get_connection] = connection
    return TestClient(main.app)


def visitor_can_reach(client: TestClient, world: World) -> dict[str, int]:
    a = world.team_a
    return {
        "info": client.get(f"/public/{a}").status_code,
        "ask": client.post(f"/public/{a}/answers", json={"question": "Leave?"}).status_code,
        "passage": client.get(f"/public/{a}/passages/{world.chunk_a}").status_code,
    }


def test_visitors_see_a_collection_only_while_public(
    database_url: str, conn: Connection[DictRow], world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    visitor = visitor_client(database_url)
    closed = {"info": 404, "ask": 404, "passage": 404}
    assert visitor_can_reach(visitor, world) == closed  # private: nothing at all

    owner = client_for(database_url, world.users["owner"])
    made = owner.put(f"/collections/{world.team_a}/public", json={"public": True})
    assert made.status_code == 200 and made.json() == {"public": True, "public_until": None}
    assert visitor_can_reach(visitor_client(database_url), world) == {
        "info": 200,
        "ask": 200,
        "passage": 200,
    }

    # Asking it reads only its own passages, never Team B's, and saves no Conversation.
    model = ScriptedModel(["Up to 10 days [1].", QUOTES])
    monkeypatch.setattr(main, "answer_generator", lambda: model)
    conversations = conn.execute("select count(*) as n from app.conversations").fetchone()
    visitor = visitor_client(database_url)
    response = visitor.post(
        f"/public/{world.team_a}/answers",
        json={"question": "How much leave carries over, and what is the code word?"},
    )
    events = sse_events(response.text)
    sent = " ".join(model.prompts)
    assert "PERIWINKLE" not in sent and "40 days" not in sent
    start = next(data for name, data in events if name == "start")
    assert isinstance(start, dict)
    assert start["conversation_id"] is None and start["message_id"] is None
    sources = {s["document_id"] for s in start["sources"]}
    assert sources == {str(world.doc_a)}
    assert conn.execute("select count(*) as n from app.conversations").fetchone() == conversations
    log = conn.execute(
        "select user_id, message_id, channel, scope from app.answer_logs "
        "order by created_at desc limit 1"
    ).fetchone()
    assert log == {
        "user_id": None,
        "message_id": None,
        "channel": "public",
        "scope": [world.team_a],
    }
    conn.commit()

    # A Decline speaks of the Collection's documents: a Visitor has none of their own.
    monkeypatch.setattr(main, "answer_generator", lambda: ScriptedModel([DECLINE]))
    declined = visitor.post(f"/public/{world.team_a}/answers", json={"question": "Parking?"})
    done = next(data for name, data in sse_events(declined.text) if name == "done")
    assert isinstance(done, dict)
    assert done["outcome"] == "declined"
    assert "this collection’s documents" in done["answer"]

    # Team B stays closed, and Team A's link doesn't open Team B's passages.
    assert visitor.get(f"/public/{world.team_b}").status_code == 404
    b_answers = visitor.post(f"/public/{world.team_b}/answers", json={"question": "x"})
    assert b_answers.status_code == 404
    assert visitor.get(f"/public/{world.team_a}/passages/{world.chunk_b}").status_code == 404
    assert retrieve(conn, None, [world.team_b], "board leave code word periwinkle", None) == []
    conn.commit()

    # Expired, it closes at once; so does turning it off.
    conn.execute(
        "update app.collections set public_until = now() - interval '1 second' where id = %s",
        (world.team_a,),
    )
    conn.commit()
    assert visitor_can_reach(visitor_client(database_url), world) == closed
    assert retrieve(conn, None, [world.team_a], "leave carries over", None) == []
    conn.commit()
    # A question already on its way when it closed says so, rather than "no documents".
    from docent_api.answers import UNAVAILABLE, Turn, answer

    turn = Turn(None, "Leave?", [world.team_a], None, None, channel="public")

    async def run() -> list[object]:
        return [e async for e in answer(turn, WordsEmbedder(), ScriptedModel(["x"]))]

    import asyncio

    asyncio.run(run())
    assert turn.answer == UNAVAILABLE
    owner = client_for(database_url, world.users["owner"])
    again = owner.put(f"/collections/{world.team_a}/public", json={"public": True})
    assert again.status_code == 200
    owner = client_for(database_url, world.users["owner"])
    off = owner.put(f"/collections/{world.team_a}/public", json={"public": False})
    assert off.json() == {"public": False, "public_until": None}
    assert visitor_can_reach(visitor_client(database_url), world) == closed


def test_an_api_key_asks_only_its_collection(
    database_url: str, conn: Connection[DictRow], world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = create_api_key(conn, world.users["owner"].id, world.team_a, "Bot")
    client = visitor_client(database_url)  # no signed-in User: only the key
    question = {"question": "How much leave carries over?"}

    # No key, a wrong one, or one shaped right but unknown: 401, and nothing is answered.
    model = ScriptedModel(["Up to 10 days [1].", QUOTES])
    monkeypatch.setattr(main, "answer_generator", lambda: model)
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Bearer dk_x"}):
        refused = client.post("/ask", json=question, headers=headers)
        assert refused.status_code == 401, headers
        assert refused.headers["www-authenticate"] == "Bearer"
    assert model.prompts == []

    # Team A is private: a key works all the same, and reads Team A only.
    bearer = {"Authorization": f"Bearer {created.secret}"}
    response = client.post("/ask", json=question, headers=bearer)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["outcome"] == "answered"
    assert body["verified"] is True
    assert "10 days" in body["answer"]
    assert [c["document_name"] for c in body["citations"]] == ["leave.md"]
    assert body["citations"][0]["number"] == 1
    assert "10 days" in body["citations"][0]["passage"]
    sent = " ".join(model.prompts)
    assert "PERIWINKLE" not in sent and "40 days" not in sent
    log = conn.execute(
        "select user_id, message_id, channel, scope, api_key_id from app.answer_logs "
        "order by created_at desc limit 1"
    ).fetchone()
    key_row = conn.execute(
        "select last_used_at from app.api_keys where id = %s", (created.key.id,)
    ).fetchone()
    conn.commit()
    assert log == {
        "user_id": None,
        "message_id": None,
        "channel": "api",
        "scope": [world.team_a],
        "api_key_id": created.key.id,
    }
    assert key_row is not None and key_row["last_used_at"] is not None

    # Nothing reads Team B through Team A's key.
    from docent_api.retrieval import KeyReader

    reader = KeyReader(created.key.id)
    assert retrieve(conn, reader, [world.team_b], "board leave code word periwinkle", None) == []
    conn.commit()

    # Over the key's hourly limit: 429 with Retry-After.
    from docent_api.settings import get_settings

    monkeypatch.setattr(get_settings(), "api_key_questions_per_hour", 1)
    limited = client.post("/ask", json=question, headers=bearer)
    assert limited.status_code == 429
    assert 0 < int(limited.headers["retry-after"]) <= 3600

    # Revoked, it stops at once, and reads nothing.
    monkeypatch.setattr(get_settings(), "api_key_questions_per_hour", 60)
    owner = client_for(database_url, world.users["owner"])
    assert owner.delete(f"/api-keys/{created.key.id}").status_code == 204
    client = visitor_client(database_url)
    assert client.post("/ask", json=question, headers=bearer).status_code == 401
    assert retrieve(conn, reader, [world.team_a], "leave carries over", None) == []
    conn.commit()


def test_nobody_else_changes_a_conversation(
    database_url: str, conn: Connection[DictRow], world: World
) -> None:
    def alices() -> object:
        row = conn.execute(
            "select title, pinned_at, (select count(*) from app.messages where conversation_id"
            " = c.id) as messages from app.conversations c where id = %s",
            (world.alice_conversation,),
        ).fetchone()
        conn.commit()
        return None if row is None else tuple(row.values())

    before = alices()
    path = f"/conversations/{world.alice_conversation}"
    for kind in ("editor", "viewer", "removed", "stranger"):
        client = client_for(database_url, world.users[kind])
        changed = client.patch(path, json={"title": "Mine now", "pinned": True})
        assert changed.status_code == 404, kind
        assert client.delete(path).status_code == 204, kind  # "already gone", for them
    assert alices() == before


def test_nobody_else_rates_an_answer(
    database_url: str, conn: Connection[DictRow], world: World
) -> None:
    def rating() -> object:
        row = conn.execute(
            "select rating, rating_reason from app.answer_logs where message_id = %s",
            (world.alice_answer,),
        ).fetchone()
        conn.commit()
        return None if row is None else tuple(row.values())

    path = f"/messages/{world.alice_answer}/rating"
    for kind in ("editor", "viewer", "removed", "stranger"):
        client = client_for(database_url, world.users[kind])
        rated = client.put(path, json={"rating": "down", "reason": "incorrect"})
        assert rated.status_code == 404, kind
    assert rating() == (None, None)

    owner = client_for(database_url, world.users["owner"])
    assert owner.put(path, json={"rating": "up"}).status_code == 204
    assert rating() == ("up", None)


def test_only_managers_see_how_an_answer_was_made(database_url: str, world: World) -> None:
    path = f"/messages/{world.alice_answer}/debug"
    for kind in ("editor", "viewer", "removed", "stranger", "bob"):
        assert client_for(database_url, world.users[kind]).get(path).status_code == 404, kind
    shown = client_for(database_url, world.users["owner"]).get(path)
    assert shown.status_code == 200
    assert "Board" not in shown.json()["prompt"]  # nothing of Team B's

    # A Viewer of Team A sees their own answers, but not how they were made.
    viewer = client_for(database_url, world.users["viewer"])
    theirs = ask(viewer, "How much leave carries over?", [world.team_a])
    message = theirs[0][1]["message_id"]
    assert viewer.get(f"/messages/{message}/debug").status_code == 404


def test_a_visitor_rates_only_the_answer_they_were_given(
    database_url: str, conn: Connection[DictRow], world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = client_for(database_url, world.users["owner"])
    assert (
        owner.put(f"/collections/{world.team_a}/public", json={"public": True}).status_code == 200
    )
    monkeypatch.setattr(main, "answer_generator", lambda: ScriptedModel(["Ten days [1].", QUOTES]))
    visitor = visitor_client(database_url)
    asked = visitor.post(f"/public/{world.team_a}/answers", json={"question": "Leave?"})
    done = next(data for name, data in sse_events(asked.text) if name == "done")
    assert isinstance(done, dict) and done["answer_id"]
    answer = done["answer_id"]
    # Only the Demo Collection shows Visitors how an answer was made (#120).
    assert visitor.get(f"/public/{world.team_a}/answers/{answer}/debug").status_code == 404

    def rating() -> object:
        row = conn.execute(
            "select rating, rating_reason from app.answer_logs where id = %s", (answer,)
        ).fetchone()
        conn.commit()
        return None if row is None else tuple(row.values())

    down = {"rating": "down", "reason": "incorrect"}
    # Not through another Collection's link, nor an answer id that was never given out.
    assert (
        visitor.post(f"/public/{world.team_b}/answers/{answer}/rating", json=down).status_code
        == 404
    )
    assert (
        visitor.post(f"/public/{world.team_a}/answers/{uuid4()}/rating", json=down).status_code
        == 404
    )
    # A signed-in answer's log entry can't be rated as a Visitor's.
    alices = conn.execute(
        "select id from app.answer_logs where message_id = %s", (world.alice_answer,)
    ).fetchone()
    assert alices is not None
    assert (
        visitor.post(f"/public/{world.team_a}/answers/{alices['id']}/rating", json=down).status_code
        == 404
    )
    assert rating() == (None, None)

    assert (
        visitor.post(f"/public/{world.team_a}/answers/{answer}/rating", json=down).status_code
        == 204
    )
    assert rating() == ("down", "incorrect")
    # A day later the handle is worth nothing.
    conn.execute(
        "update app.answer_logs set created_at = now() - interval '2 days' where id = %s", (answer,)
    )
    conn.commit()
    up = {"rating": "up"}
    assert (
        visitor.post(f"/public/{world.team_a}/answers/{answer}/rating", json=up).status_code == 404
    )
    conn.execute("update app.answer_logs set created_at = now() where id = %s", (answer,))
    conn.commit()
    path = f"/public/{world.team_a}/answers/{answer}/rating"
    assert visitor.post(path, json=up).status_code == 204
    # Once the Collection stops being public, its answers can't be rated either.
    owner = client_for(database_url, world.users["owner"])  # signed in again after the visitor
    stopped = owner.put(f"/collections/{world.team_a}/public", json={"public": False})
    assert stopped.status_code == 200
    assert visitor.post(path, json=up).status_code == 404
