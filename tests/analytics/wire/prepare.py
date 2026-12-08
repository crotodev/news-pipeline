import json, secrets, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID

root=Path(sys.argv[1]).resolve()
root.mkdir(parents=True, exist_ok=False)
for dirname in ["auth", "integrations", "public", "private"]:
    (root/dirname).mkdir(exist_ok=True)
def name(s): return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,s)])
def key(): return rsa.generate_private_key(public_exponent=65537,key_size=2048)
def base(subject,issuer,pk):
    now=datetime.now(timezone.utc)
    return x509.CertificateBuilder().subject_name(name(subject)).issuer_name(name(issuer)).public_key(pk.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=3)).not_valid_after(now+timedelta(days=2))
for dirname,host in [("public","localhost"),("private","analytics-web")]:
    ca_key=key()
    ca_name="Task32 fixture " + dirname
    ca=base(ca_name,ca_name,ca_key).add_extension(x509.BasicConstraints(ca=True,path_length=0),True).sign(ca_key,hashes.SHA256())
    (root/(dirname+"-ca.pem")).write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    server=key()
    cert=base(host,ca_name,server).add_extension(x509.SubjectAlternativeName([x509.DNSName(host)] + ([x509.DNSName("task32-idp.test")] if dirname == "public" else [])),False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False).sign(ca_key,hashes.SHA256())
    (root/dirname/"privkey.pem").write_bytes(server.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    (root/dirname/"fullchain.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
token=secrets.token_urlsafe(32)
(root/"crawl-token").write_text(token)
(root/"auth"/"client_secret").write_text(secrets.token_urlsafe(32))
(root/"integrations"/"workers.json").write_text(json.dumps({"fixture":{"spiders":["cnn"],"token":token}}))
(root/"auth.env").write_text("ANALYTICS_AUTH_MODE=oidc\nANALYTICS_OIDC_ISSUER_URL=https://task32-idp.test:18444\nANALYTICS_OIDC_CLIENT_ID=fixture\nANALYTICS_OIDC_REDIRECT_URI=https://localhost:18443/api/v1/auth/oidc/callback\nANALYTICS_OIDC_CLIENT_SECRET_FILE=/run/analytics-auth/client_secret\n")
(root/"integrations.env").write_text("ANALYTICS_CRAWL_WORKERS_FILE=/run/analytics-integrations/workers.json\n")
paths={"AUTH_FILE":"auth.env","AUTH_DIR":"auth","INTEGRATIONS_FILE":"integrations.env","INTEGRATION_DIR":"integrations","CRAWL_TOKEN_FILE":"crawl-token","TLS_DIR":"public","CRAWL_TLS_DIR":"private","CRAWL_CA_FILE":"private-ca.pem"}
with (root/"auth.env").open("a") as auth:
    auth.write('ANALYTICS_OIDC_GROUP_ROLES={"release-operators":"operator"}\n')
for filename in ("db_password", "session_secret"):
    (root/filename).write_text(secrets.token_hex(32))
paths.update(DB_PASSWORD_FILE="db_password",SESSION_SECRET_FILE="session_secret")
settings="ANALYTICS_PUBLIC_ORIGIN=https://localhost:18443\nANALYTICS_TLS_PORT=18443\nANALYTICS_CRAWL_WORKER_ID=fixture\n"
settings+="".join(f"ANALYTICS_{k}={(root/v).as_posix()}\n" for k,v in paths.items())
settings+=f"TASK32_FIXTURE={root.as_posix()}\nTASK32_PUBLIC_CA={(root/'public-ca.pem').as_posix()}\n"
(root/"tls.env").write_text(settings)
