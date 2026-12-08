"""Disposable, single-client OIDC code server. Only fixed synthetic identity, exact redirect and PKCE."""
import base64, hashlib, hmac, json, secrets, ssl, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from joserfc import jwt
from joserfc.jwk import RSAKey
ISSUER = "https://task32-idp.test:18444"
CALLBACK = "https://localhost:18443/api/v1/auth/oidc/callback"
SECRET = Path("/fixture/client_secret").read_text()
KEY = RSAKey.generate_key(2048, parameters={"kid": "release-key"})
codes = {}
def one(query):
    return {k: v[0] for k, v in parse_qs(query).items() if len(v) == 1}
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def reply(self, obj, mime="application/json"):
        data = (json.dumps(obj) if mime == "application/json" else obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/.well-known/openid-configuration":
            self.reply(dict(issuer=ISSUER, authorization_endpoint=ISSUER+"/authorize",
                token_endpoint=ISSUER+"/token", jwks_uri=ISSUER+"/keys", id_token_signing_alg_values_supported=["RS256"]))
        elif url.path == "/keys":
            self.reply({"keys": [KEY.as_dict(private=False)]})
        elif url.path in ("/authorize", "/approve"):
            q = one(url.query)
            if q.get("client_id") != "fixture" or q.get("redirect_uri") != CALLBACK or q.get("code_challenge_method") != "S256":
                return self.send_error(400)
            if url.path == "/authorize":
                self.reply('<a href="/approve?'+urlencode(q).replace("&","&amp;")+'">Continue as release operator</a>', "text/html")
                return
            code = secrets.token_urlsafe(32)
            codes[code] = (q["nonce"], q["code_challenge"])
            self.send_response(303)
            self.send_header("Location", CALLBACK+"?"+urlencode(dict(state=q["state"],code=code)))
            self.end_headers()
        else:
            self.send_error(404)
    def do_POST(self):
        if self.path != "/token":
            return self.send_error(404)
        expected = "Basic "+base64.b64encode(("fixture:"+SECRET).encode()).decode()
        if not hmac.compare_digest(self.headers.get("Authorization",""),expected):
            return self.send_error(401)
        q = one(self.rfile.read(int(self.headers["Content-Length"])).decode())
        pair = codes.pop(q.get("code"), None)
        proof = base64.urlsafe_b64encode(hashlib.sha256(q.get("code_verifier","").encode()).digest()).decode().rstrip("=")
        if not pair or proof != pair[1] or q.get("redirect_uri") != CALLBACK:
            return self.send_error(400)
        now = int(time.time())
        token = jwt.encode({"alg":"RS256","kid":"release-key"},dict(iss=ISSUER,aud="fixture",sub="release-user",
            email="operator@release.test",email_verified=True,groups=["release-operators"],iat=now,exp=now+120,nonce=pair[0]),KEY)
        self.reply(dict(id_token=token,access_token=secrets.token_urlsafe(32),token_type="Bearer"))
server = ThreadingHTTPServer(("0.0.0.0",18444), Handler)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/fixture/tls/fullchain.pem","/fixture/tls/privkey.pem")
server.socket = ctx.wrap_socket(server.socket,server_side=True)
server.serve_forever()
