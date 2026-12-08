"""Local synthetic site for a production scraper in an egress-disabled network."""
import ssl,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
class Site(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        print("local fixture request",self.path.split("?")[0],flush=True)
        if self.path == "/robots.txt":
            data=b"User-agent: *\nDisallow:\n"
        else:
            time.sleep(2)
            data=b'<html><body><a href="/fixture/next">Next</a></body></html>'
        self.send_response(200)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
server=ThreadingHTTPServer(("0.0.0.0",443),Site)
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/fixture/tls/fullchain.pem","/fixture/tls/privkey.pem")
server.socket=ctx.wrap_socket(server.socket,server_side=True)
server.serve_forever()
