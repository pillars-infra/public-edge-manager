"""Share one cluster's DNS records with another cluster's authorities.

The owner signs its effective records. A replica verifies them with a public
key and serves only the zones it was granted, with the name servers their owner
delegates to; candidates, region policy and health probes stay local to the replica.
"""

import hashlib
import json
import os
import re
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .route_snapshot import (atomic_write_json, canonical_json, load_private_key, load_public_key,
                             sign_snapshot, verify_snapshot)

KIND = "AuthorityRecords"
MAX_BYTES = 2_000_000
VALID_SECONDS = 900
CLOCK_SKEW_SECONDS = 300
NAMESERVER = re.compile(r"(?=.{1,254}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+")


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def absolute(name):
    return f"{str(name).rstrip('.').lower()}."


def owning_zone(name, zones):
    return max((zone for zone in zones if name == zone or name.endswith(f".{zone}")), key=len, default=None)


def build_document(cluster_ref, definitions, zones, external, now, nameservers=()):
    document = {
        "schemaVersion": "v1", "kind": KIND, "clusterRef": cluster_ref,
        "policyVersion": int(now), "generatedAt": iso(now), "expiresAt": iso(now + VALID_SECONDS),
        "records": {"services": definitions, "zones": zones, "externalRecords": external},
    }
    if nameservers:
        document["nameservers"] = nameservers
    return document


def parse_nameservers(value):
    if not isinstance(value, list) or len(value) > 8 or any(
            not isinstance(name, str) or not NAMESERVER.fullmatch(name) for name in value):
        raise ValueError("records document has invalid nameservers")
    return list(dict.fromkeys(value))


def overlay(definitions, zones, external, peers):
    """Replace the granted zones with their owner's records; leave the rest alone."""
    definitions, zones, external = dict(definitions), set(zones), dict(external)
    for cluster_ref, granted, (peer_definitions, peer_zones, peer_external) in peers:
        granted = set(granted) & set(peer_zones)
        zones |= granted

        def shared(name):
            return owning_zone(name, zones) in granted

        definitions = {name: value for name, value in definitions.items() if not shared(name)}
        external = {name: value for name, value in external.items() if not shared(name)}
        local_ids = {value["service"] for value in definitions.values()}
        for name, value in peer_definitions.items():
            if shared(name):
                # Health is stored per service id, so two clusters must not share one.
                service = value["service"]
                definitions[name] = ({**value, "service": f"{cluster_ref}/{service}"}
                                     if service in local_ids else value)
        external.update({name: value for name, value in peer_external.items() if shared(name)})
    return definitions, sorted(zones, key=len, reverse=True), external


class Replica:
    """Last accepted records of one owner cluster."""

    def __init__(self, config, key_directory, state_directory, parse):
        self.cluster_ref = config["clusterRef"]
        self.url = config["url"]
        self.zones = [absolute(zone) for zone in config["zones"]]
        self.key_path = os.path.join(key_directory, f"{self.cluster_ref}.pem")
        self.state_path = os.path.join(state_directory, f"{self.cluster_ref}.json")
        self.parse = parse
        self.document = {}
        self.current = None  # (records, digest), replaced as one so readers never mix versions
        self.nameservers = []
        self.last_sync = None
        self.error = "not synchronized"
        if not self.url.startswith("https://"):
            raise ValueError(f"records replica {self.cluster_ref} requires an HTTPS URL")

    def accept(self, document, now, max_stale_seconds=0):
        verified = verify_snapshot(document, load_public_key(self.key_path), now=now,
                                   current=self.document, max_stale_seconds=max_stale_seconds)
        if verified.get("kind") != KIND or verified.get("clusterRef") != self.cluster_ref:
            raise ValueError("records document belongs to another publisher")
        if verified["policyVersion"] > now + CLOCK_SKEW_SECONDS:
            raise ValueError("records document is dated in the future")
        records = self.parse(verified["records"])
        if any(not isinstance(value, dict) or not isinstance(value.get("service"), str) or not value["service"]
               for value in records[0].values()):
            raise ValueError("records document has a service without an id")
        missing = set(self.zones) - set(records[1])
        if missing:
            raise ValueError(f"records document lacks granted zones: {', '.join(sorted(missing))}")
        nameservers = parse_nameservers(verified.get("nameservers", []))
        digest = hashlib.sha256(canonical_json([verified["records"], nameservers])).hexdigest()
        changed = self.current is None or digest != self.current[1]
        self.document, self.current, self.nameservers = verified, (records, digest), nameservers
        return changed

    def restore(self):
        try:
            with open(self.state_path, encoding="utf-8") as stream:
                # An outage of the owner must not take the replica down, whatever its length.
                self.accept(json.load(stream), time.time(), max_stale_seconds=float("inf"))
        except FileNotFoundError:
            pass
        except Exception as exc:
            print(f"records replica {self.cluster_ref} cache ignored: {exc}", flush=True)

    def refresh(self, user_agent):
        try:
            request = urllib.request.Request(self.url, headers={"User-Agent": user_agent})
            with urllib.request.urlopen(request, timeout=10) as response:
                raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("records document exceeds size limit")
            changed = self.accept(json.loads(raw), time.time())
            self.last_sync, error = time.time(), ""
            if changed:
                print(f"records replica {self.cluster_ref} updated digest={self.current[1][:12]}", flush=True)
                atomic_write_json(self.state_path, self.document)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        if error != self.error:
            print(f"records replica {self.cluster_ref} {error or 'synchronized'}", flush=True)
        self.error = error

    def status(self):
        generated = self.document.get("policyVersion")
        return {
            "zones": self.zones, "nameservers": self.nameservers, "digest": self.current[1] if self.current else "", "generatedAt": self.document.get("generatedAt"),
            "lastSuccessfulSync": self.last_sync,
            "stalenessSeconds": None if generated is None else max(0, int(time.time() - generated)),
            "error": self.error,
        }


class Publisher:
    """Build and sign at most one document per interval, however many readers ask."""

    def __init__(self, load, cluster_ref, key_path, cache_seconds=10, load_nameservers=lambda: []):
        self.load_nameservers = load_nameservers
        self.load, self.cluster_ref, self.key_path = load, cluster_ref, key_path
        self.cache_seconds, self.lock = cache_seconds, threading.Lock()
        self.body, self.built = b"", 0

    def payload(self):
        with self.lock:
            now = time.time()
            if not self.body or now - self.built >= self.cache_seconds:
                document = build_document(self.cluster_ref, *self.load(), now, self.load_nameservers())
                self.body = json.dumps(sign_snapshot(document, load_private_key(self.key_path)),
                                       separators=(",", ":")).encode()
                self.built = now
            return self.body


def handler(publisher):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/healthz":
                body, content_type = b"ok\n", "text/plain"
            elif self.path == "/v1/authority-records":
                try:
                    body, content_type = publisher.payload(), "application/json"
                except Exception as exc:
                    print(f"records publication failed: {type(exc).__name__}: {exc}", flush=True)
                    self.send_error(503)
                    return
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass
    return Handler


def main():
    from .authority import parse_records
    from .bundle_publisher import NAMESERVER_CONFIGMAP, RECORDS_CONFIGMAP, RUNTIME_CONFIGMAP, configmap_json

    def load():
        return parse_records(configmap_json(RECORDS_CONFIGMAP, "records.json"),
                             configmap_json(RUNTIME_CONFIGMAP, "runtime.json"))

    def load_nameservers():
        try:
            return parse_nameservers(configmap_json(NAMESERVER_CONFIGMAP, "nameservers.json")["nameservers"])
        except Exception as exc:
            # Records matter more than the list: replicas fall back to their own name servers.
            print(f"nameservers not published: {type(exc).__name__}: {exc}", flush=True)
            return []

    publisher = Publisher(load, os.environ["CLUSTER_REF"],
                          os.getenv("RECORDS_SIGNING_KEY_FILE", "/etc/public-edge-records-signing/private-key.pem"),
                          load_nameservers=load_nameservers)
    ThreadingHTTPServer(("0.0.0.0", int(os.getenv("HTTP_PORT", "8080"))), handler(publisher)).serve_forever()


if __name__ == "__main__":
    main()
