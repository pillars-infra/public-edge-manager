"""Run only in the disposable kind pod. Exercise real TLS and projected runtime."""

import asyncio
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import tempfile
import time

import redirector

SA = "/var/run/secrets/kubernetes.io/serviceaccount"
ENTRY = "entry.test"
RECOVERY = "recovery.test"
TOKEN = secrets.token_hex(32)
RUNTIME = Path("/etc/public-edge-runtime/runtime.json")
PORTS = {"blue": 18443, "green": 18444}
CERTS = {
    ssl.PEM_cert_to_DER_cert(Path(f"/identity/{name}.crt").read_text()): name
    for name in PORTS
}
TLS = ssl.create_default_context()
TLS.minimum_version = ssl.TLSVersion.TLSv1_3
for name in PORTS:
    TLS.load_verify_locations(f"/identity/{name}.crt")


def call(host, path, body=None, headers=None):
    with socket.create_connection(("127.0.0.1", 19443), timeout=8) as sock:
        with TLS.wrap_socket(sock, server_hostname=host) as stream:
            backend = CERTS[stream.getpeercert(binary_form=True)]
            client = http.client.HTTPConnection(host)
            client.sock = stream
            client.request(
                "GET" if body is None else "POST",
                "/v1/" + path,
                None if body is None else json.dumps(body),
                {
                    "Authorization": "Bearer " + TOKEN,
                    "Content-Type": "application/json",
                    **(headers or {}),
                },
            )
            response = client.getresponse()
            if response.status not in (200, 202):
                raise RuntimeError(f"{path}: HTTP {response.status}")
            return backend, json.loads(response.read())


def status(host, expected):
    backend, value = call(host, "status")
    assert backend == expected and value["target"]["uid"] == os.environ["TARGET_UID"]
    return value


def change(host, expected, action, params):
    current = status(host, expected)
    backend, plan = call(
        host,
        "plans",
        {"target": current["target"], "action": action, "parameters": params},
    )
    assert backend == expected
    backend, operation = call(
        host,
        "operations",
        {"planID": plan["planID"], "planDigest": plan["planDigest"]},
        {"If-Match": plan["etag"], "Idempotency-Key": secrets.token_hex(16)},
    )
    assert backend == expected and operation["delivery"]["state"] == "persisted"
    deadline = time.monotonic() + 145
    while json.loads(RUNTIME.read_text()) != plan["desired"]:
        if time.monotonic() >= deadline:
            raise TimeoutError("ConfigMap projection did not converge")
        time.sleep(0.5)
    time.sleep(2)
    return operation["operationID"]


def exercise():
    initial = status(ENTRY, "blue")
    _, backup = call(RECOVERY, "runtime/export")
    assert initial["runtime"] == backup["runtime"]

    def switch(alias):
        return {"service": "sni:entry.test", "paths": [{"via": alias}]}

    operations = []
    try:
        operations.append(change(ENTRY, "blue", "route.set", switch("green")))
        status(ENTRY, "green")
        status(RECOVERY, "blue")
        operations.append(change(ENTRY, "green", "route.set", switch("unknown")))
        status(ENTRY, "green")
    finally:
        operations.append(
            change(RECOVERY, "blue", "runtime.restore", {"backup": backup})
        )
    assert status(ENTRY, "blue")["runtime"] == initial["runtime"]
    print(
        json.dumps(
            {
                "liveEntry": {
                    "tlsBackends": ["blue", "green", "green", "blue"],
                    "invalidAliasRetained": True,
                    "recovery": "blue",
                    "restored": True,
                    "operations": operations,
                }
            }
        )
    )


async def main():
    assert (
        os.environ["NODE_NAME"] == "isolated"
        and Path(SA + "/namespace").read_text() == "publicedge-api-validation"
    )

    def target(name):
        return {"host": "127.0.0.1", "port": PORTS[name]}

    redirector.SNI_ROUTES = {ENTRY: target("blue"), RECOVERY: target("blue")}
    redirector.RUNTIME_SNI = {ENTRY: {"green": target("green")}}
    with tempfile.NamedTemporaryFile(mode="w") as auth:
        json.dump(
            {
                "tokens": [
                    {
                        "subject": "isolated",
                        "role": "operator",
                        "sha256": hashlib.sha256(TOKEN.encode()).hexdigest(),
                    }
                ]
            },
            auth,
        )
        auth.flush()
        children = []
        try:
            for name, port in PORTS.items():
                children.append(
                    subprocess.Popen(
                        [
                            "./api",
                            "--listen",
                            f"127.0.0.1:{port}",
                            "--auth-file",
                            auth.name,
                            "--namespace",
                            "publicedge-api-validation",
                            "--kubernetes-url",
                            "https://kubernetes.default.svc",
                            "--kubernetes-ca",
                            SA + "/ca.crt",
                            "--serviceaccount-token-file",
                            SA + "/token",
                            "--runtime-configmap",
                            "public-edge-runtime",
                            "--tls-cert",
                            f"/identity/{name}.crt",
                            "--tls-key",
                            f"/identity/{name}.key",
                        ]
                    )
                )
            ready = asyncio.Event()
            refresh = asyncio.create_task(redirector.refresh_routes(ready=ready))
            await asyncio.wait_for(ready.wait(), 5)
            async with await asyncio.start_server(
                lambda r, w: redirector.handle(r, w, 443), "127.0.0.1", 19443
            ):
                await asyncio.sleep(1)
                await asyncio.to_thread(exercise)
            refresh.cancel()
        finally:
            for child in children:
                child.terminate()
                child.wait(timeout=5)


if __name__ == "__main__":
    asyncio.run(main())
