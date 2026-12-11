"""Isolated TLS-terminating proxy exercise; this is not a Tailscale integration test."""
import base64
from datetime import datetime, timedelta, timezone
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
except ImportError:
    x509 = None

from server import load_configs, make_server
from store import Store


@unittest.skipIf(x509 is None, "cryptography package required for isolated TLS test")
class IsolatedHttpsProxy(unittest.TestCase):
    def test_tls_proxy_preserves_auth_origin_and_spoofed_host_protection(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
            now = datetime.now(timezone.utc)
            cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
                    .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
                    .sign(key, hashes.SHA256()))
            key_path, cert_path = folder / "key.pem", folder / "cert.pem"
            key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                   serialization.NoEncryption()))
            cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            remote = "desktop-test.tailnet-x.ts.net:8444"
            secret = "isolated-test-secret-32-characters-long"
            store = Store(folder / "test.sqlite3", load_configs("createxp-hub"), assignments_on_dispatch=True)
            upstream = make_server(0, store, "createxp-hub", [remote], secret)
            Thread(target=upstream.serve_forever, daemon=True).start()

            class Proxy(BaseHTTPRequestHandler):
                def forward(self):
                    payload = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    conn = http.client.HTTPConnection(upstream.host, timeout=5)
                    conn.request(self.command, self.path, payload, dict(self.headers))
                    response = conn.getresponse()
                    data = response.read()
                    self.send_response(response.status)
                    for name, value in response.getheaders():
                        if name.lower() not in ("server", "date", "connection"):
                            self.send_header(name, value)
                    self.end_headers()
                    self.wfile.write(data)
                    conn.close()
                do_GET = forward
                do_POST = forward

            proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert_path, key_path)
            proxy.socket = tls.wrap_socket(proxy.socket, server_side=True)
            Thread(target=proxy.serve_forever, daemon=True).start()
            context = ssl.create_default_context(cafile=str(cert_path))
            def call(method, path, host, auth=None, origin=None, token=None, body=None):
                conn = http.client.HTTPSConnection("127.0.0.1", proxy.server_port, context=context, timeout=5)
                headers = {"Host": host}
                if auth: headers["Authorization"] = auth
                if origin: headers["Origin"] = origin
                if token: headers["X-MycoHub-Session"] = token
                if body is not None: headers["Content-Type"] = "application/json"
                conn.request(method, path, json.dumps(body) if body is not None else None, headers)
                response = conn.getresponse()
                data = response.read()
                status = response.status
                conn.close()
                return status, json.loads(data) if data else None
            try:
                auth = "Basic " + base64.b64encode(("director:" + secret).encode()).decode()
                self.assertEqual(call("GET", "/api/session", remote)[0], 401)
                self.assertEqual(call("GET", "/api/session", upstream.host)[0], 401)
                status, session = call("GET", "/api/session", remote, auth)
                self.assertEqual(status, 200)
                route = "/api/workspaces/mycohub/correspondence"
                body = {"kind": "directive", "agent": "codex", "title": "TLS fixture", "scope": "s", "body": "b"}
                self.assertEqual(call("POST", route, remote, auth, "https://evil.example", session["token"], body)[0], 403)
                self.assertEqual(call("POST", route, remote, auth, "https://" + remote, session["token"], body)[0], 201)
            finally:
                proxy.shutdown()
                proxy.server_close()
                upstream.shutdown()
                upstream.server_close()
