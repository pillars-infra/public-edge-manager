import json
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from public_edge_manager import authority, records_replica
from public_edge_manager.records_replica import Publisher, Replica, build_document, overlay
from public_edge_manager.route_snapshot import sign_snapshot

ZONE = "service.example.test."


def service(name):
    return {"service": name, "class": "web", "probePath": "/"}


def records(**services):
    return {"services": {f"{name}.{ZONE}": service(name) for name in services or {"one": 1}},
            "zones": [ZONE], "externalRecords": {}}


@pytest.fixture
def owner(tmp_path):
    key = Ed25519PrivateKey.generate()
    (tmp_path / "owner.pem").write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

    def document(content=None, now=None, cluster="owner", signer=key, nameservers=()):
        content = content or records()
        return sign_snapshot(build_document(cluster, content["services"], content["zones"],
                                            content["externalRecords"], now or time.time(), nameservers), signer)
    return document


@pytest.fixture
def replica(tmp_path):
    return Replica({"clusterRef": "owner", "url": "https://owner.example.test/v1/authority-records",
                    "zones": [ZONE]}, str(tmp_path), str(tmp_path / "state"), authority.parse_records)


def serve(monkeypatch, value):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, _size): return json.dumps(value).encode()

    def urlopen(*_args, **_kwargs):
        if isinstance(value, Exception):
            raise value
        return Response()
    monkeypatch.setattr(records_replica.urllib.request, "urlopen", urlopen)


def test_accepts_changes_and_ignores_unchanged_content(owner, replica):
    now = time.time()
    assert replica.accept(owner(now=now), now)
    assert not replica.accept(owner(now=now + 30), now + 30)
    assert replica.accept(owner(records(one=1, two=1), now=now + 60), now + 60)
    assert f"two.{ZONE}" in replica.current[0][0]


@pytest.mark.parametrize("make, message", [
    (lambda owner, now: owner(signer=Ed25519PrivateKey.generate()), None),
    (lambda owner, now: owner(cluster="other"), "another publisher"),
    (lambda owner, now: owner(now=now - 3600), "expired"),
    (lambda owner, now: owner(now=now + 3600), "future"),
    (lambda owner, now: owner({**records(), "zones": ["other.example.test."]}), "granted zones"),
    (lambda owner, now: owner({**records(), "services": {}}), "invalid record"),
    (lambda owner, now: owner({**records(), "services": {f"one.{ZONE}": {}}}), "without an id"),
])
def test_rejected_documents_keep_the_last_copy(owner, replica, make, message):
    now = time.time()
    replica.accept(owner(now=now - 60), now)
    kept = replica.current
    with pytest.raises(Exception, match=message):
        replica.accept(make(owner, now), now)
    assert replica.current is kept


def test_older_document_is_rejected(owner, replica):
    now = time.time()
    replica.accept(owner(now=now), now)
    with pytest.raises(ValueError, match="rollback"):
        replica.accept(owner(records(old=1), now=now - 60), now)


def test_failed_fetch_keeps_serving_and_reports_the_error(monkeypatch, owner, replica):
    serve(monkeypatch, owner())
    replica.refresh("test")
    assert replica.status()["error"] == ""
    serve(monkeypatch, OSError("owner is down"))
    replica.refresh("test")
    assert replica.current and "owner is down" in replica.status()["error"]


def test_restart_during_a_long_owner_outage_uses_the_cached_copy(monkeypatch, tmp_path, owner, replica):
    serve(monkeypatch, owner())
    replica.refresh("test")
    restarted = Replica({"clusterRef": "owner", "url": replica.url, "zones": [ZONE]},
                        str(tmp_path), str(tmp_path / "state"), authority.parse_records)
    real = time.time()
    monkeypatch.setattr(records_replica.time, "time", lambda: real + 30 * 86400)
    restarted.restore()
    assert restarted.current == replica.current
    assert restarted.status()["stalenessSeconds"] > 86400


def test_overlay_replaces_only_granted_zones():
    local = {f"stale.{ZONE}": service("stale"), "api.local.test.": service("api")}
    peer = {f"api.{ZONE}": service("api"), f"one.{ZONE}": service("one"),
            "intruder.local.test.": service("intruder")}
    definitions, zones, external = overlay(
        local, [ZONE, "local.test."], {f"txt.{ZONE}": [1], "txt.local.test.": [2]},
        [("owner", [ZONE], (peer, [ZONE, "local.test."], {f"new.{ZONE}": [3], "bad.local.test.": [4]}))])
    assert set(definitions) == {"api.local.test.", f"api.{ZONE}", f"one.{ZONE}"}
    assert definitions["api.local.test."]["service"] == "api"
    assert definitions[f"api.{ZONE}"]["service"] == "owner/api"
    assert external == {"txt.local.test.": [2], f"new.{ZONE}": [3]}
    assert set(zones) == {ZONE, "local.test."}


def test_overlay_keeps_a_local_zone_below_a_granted_zone():
    nested = f"own.{ZONE}"
    definitions, zones, _ = overlay(
        {f"a.{nested}": service("a")}, [nested], {},
        [("owner", [ZONE], ({f"a.{nested}": service("theirs"), f"b.{ZONE}": service("b")}, [ZONE], {}))])
    assert definitions[f"a.{nested}"]["service"] == "a"
    assert f"b.{ZONE}" in definitions


def test_authority_moves_from_starting_copy_to_owner_records(monkeypatch, tmp_path, owner, replica):
    path = tmp_path / "records.json"
    path.write_text(json.dumps(records(manual=1)))
    for name, value in {"RECORDS_FILE": str(path), "RUNTIME_FILE": "", "RECORDS_DIGEST": "",
                        "RECORDS_REPLICAS": [replica], "SERVICE_DEFINITIONS": {}, "SERVICES": {},
                        "AUTHORITY_ZONES": [], "EXTERNAL_RECORDS": {}, "HEALTH": {},
                        "RUNTIME_MODEL": {}, "MANAGED_EMPTY": False,
                        "EXPLICIT_SERVICE_WITHDRAWAL": False}.items():
        monkeypatch.setattr(authority, name, value)
    assert authority.reload_records()
    assert set(authority.SERVICES) == {f"manual.{ZONE}"}
    now = time.time()
    replica.accept(owner(now=now), now)
    assert authority.reload_records()
    assert set(authority.SERVICES) == {f"one.{ZONE}"}
    assert not authority.reload_records()


def test_publisher_document_is_accepted_by_a_replica(tmp_path):
    key = Ed25519PrivateKey.generate()
    (tmp_path / "private-key.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (tmp_path / "owner.pem").write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    calls = []

    def load():
        calls.append(1)
        return authority.parse_records(records(), {"services": {f"added.{ZONE}": service("added")}})
    publisher = Publisher(load, "owner", str(tmp_path / "private-key.pem"))
    body = publisher.payload()
    assert publisher.payload() == body and len(calls) == 1
    replica = Replica({"clusterRef": "owner", "url": "https://owner.example.test/", "zones": [ZONE]},
                      str(tmp_path), str(tmp_path / "state"), authority.parse_records)
    assert replica.accept(json.loads(body), time.time())
    assert f"added.{ZONE}" in replica.current[0][0]


def test_replica_requires_https(tmp_path):
    with pytest.raises(ValueError, match="HTTPS"):
        Replica({"clusterRef": "owner", "url": "http://owner.example.test/", "zones": [ZONE]},
                str(tmp_path), str(tmp_path), authority.parse_records)


def test_names_sharing_a_service_are_probed_separately(monkeypatch):
    shared = {
        f"a.{ZONE}": {**service("tools"), "acceptedStatuses": [200]},
        f"b.{ZONE}": {**service("tools"), "acceptedStatuses": [401], "requireFederatedContract": True},
        f"c.{ZONE}": {**service("tools"), "probeHost": f"a.{ZONE}", "acceptedStatuses": [200]},
    }
    parsed = authority.parse_records({**records(), "services": shared})
    ids = {name.split(".")[0]: value["service"] for name, value in parsed[0].items()}
    assert ids == {"a": "tools", "b": f"tools@b.{ZONE}".rstrip("."), "c": "tools"}
    assert parsed[0][f"b.{ZONE}"]["requireFederatedContract"]
    monkeypatch.setattr(authority, "SERVICE_DEFINITIONS", parsed[0])
    assert authority.accepted_probe_status(ids["a"], 200) and not authority.accepted_probe_status(ids["a"], 401)
    assert authority.accepted_probe_status(ids["b"], 401) and not authority.accepted_probe_status(ids["b"], 200)
    assert authority.parse_records({**records(), "services": parsed[0]}) == parsed


def test_replicated_zone_answers_the_owner_nameservers(monkeypatch, owner, replica):
    names = ["ns1.example.test.", "ns2.example.test."]
    now = time.time()
    monkeypatch.setattr(authority, "NAMESERVERS", ["local.example.test."])
    monkeypatch.setattr(authority, "RECORDS_REPLICAS", [replica])
    assert replica.accept(owner(now=now), now)
    assert authority.zone_nameservers(ZONE) == ["local.example.test."]
    assert replica.accept(owner(now=now + 30, nameservers=names), now + 30)
    assert authority.zone_nameservers(ZONE) == names
    assert authority.zone_nameservers("local.test.") == ["local.example.test."]


@pytest.mark.parametrize("names", ["ns.example.test.", ["relative"], ["."], ["bad_name.test."], ["n.test."] * 9])
def test_invalid_owner_nameservers_keep_the_last_copy(owner, replica, names):
    now = time.time()
    replica.accept(owner(now=now, nameservers=["ns1.example.test."]), now)
    with pytest.raises(ValueError, match="invalid nameservers"):
        replica.accept(owner(now=now + 30, nameservers=names), now + 30)
    assert replica.nameservers == ["ns1.example.test."]
