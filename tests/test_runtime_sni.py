import asyncio
import json
import os
import ssl
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("NODE_NAME", "test-node")
from public_edge_manager import redirector


class LiveEntry(unittest.IsolatedAsyncioTestCase):
    async def test_tls_switch_and_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp) / "runtime.json"
            runtime.write_text('{"routes":{}}')
            cert, key = Path(temp) / "server.pem", Path(temp) / "key"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                            "-nodes", "-days", "1", "-keyout", str(key),
                            "-out", str(cert), "-subj", "/CN=api.test",
                            "-addext", "subjectAltName=DNS:api.test,DNS:recovery.test"],
                           check=True, capture_output=True)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            client = ssl.create_default_context(cafile=str(cert))

            async def start(handler, context=None):
                server = await asyncio.start_server(handler, "127.0.0.1", 0, ssl=context)
                self.addAsyncCleanup(server.wait_closed)
                self.addCleanup(server.close)
                return {"host": "127.0.0.1", "port": server.sockets[0].getsockname()[1]}

            async def backend(name):
                async def respond(reader, writer):
                    cmd = await reader.readline()
                    if cmd == b"switch\n":
                        runtime.write_text('{"routes":{"sni:api.test":[{"via":"green"}]}}')
                    if cmd == b"restore\n":
                        runtime.write_text('{"routes":{}}')
                    writer.write(name)
                    await writer.drain()
                    writer.close()
                return await start(respond, tls)

            old, new = await backend(b"blue"), await backend(b"green")
            front = await start(lambda r, w: redirector.handle(r, w, 443))

            async def request(cmd, host="api.test"):
                r, w = await asyncio.open_connection(**front, ssl=client, server_hostname=host)
                w.write(cmd + b"\n")
                await w.drain()
                response = await asyncio.wait_for(r.read(), 3)
                w.close()
                return response

            with patch.object(redirector, "BEHIND_PROXY", True), \
                 patch.object(redirector, "SNI_ROUTES", {"api.test": old, "recovery.test": old}), \
                 patch.object(redirector, "RUNTIME_SNI", {"api.test": {"green": new}}):
                refresh = asyncio.create_task(redirector.refresh_routes(runtime, .01))
                async def wait_for_route(route):
                    async def ready():
                        while redirector.SNI_ROUTES["api.test"] != route:
                            await asyncio.sleep(.01)
                    await asyncio.wait_for(ready(), 3)
                try:
                    with self.assertRaises((ssl.SSLError, ConnectionError)):
                        await request(b"probe", "unknown.test")
                    self.assertEqual(await request(b"switch"), b"blue")
                    await wait_for_route(new)
                    self.assertEqual(await request(b"probe"), b"green")
                    self.assertEqual(await request(b"probe", "recovery.test"), b"blue")
                    runtime.write_text('{"routes":{"sni:api.test":[{"via":"unknown"}]}}')
                    with self.assertRaises(ValueError):
                        redirector.projected_routes(runtime, {}, redirector.RUNTIME_SNI)
                    self.assertEqual(await request(b"restore"), b"green")
                    await wait_for_route(old)
                    self.assertEqual(await request(b"probe"), b"blue")
                finally:
                    refresh.cancel()
                    await asyncio.gather(refresh, return_exceptions=True)
