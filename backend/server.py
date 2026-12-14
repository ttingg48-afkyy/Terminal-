import http.server, socketserver, json, sqlite3, secrets, time, uuid, urllib.parse
from pathlib import Path

ROOT = Path(__file__).parent
DB = ROOT / "bara.db"

def database():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS pairings(
        code TEXT PRIMARY KEY, token TEXT UNIQUE, device TEXT,
        created REAL, approved INTEGER DEFAULT 0, session_id TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS sessions(
        session_id TEXT PRIMARY KEY, token TEXT UNIQUE,
        device TEXT, created REAL, last_seen REAL,
        status TEXT DEFAULT 'connected'
    )""")
    c.commit()
    return c

class Handler(http.server.BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "same-origin")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)

        if u.path == "/":
            page = (ROOT / "index.html").read_text()
            page = page.replace("__PORT__", str(self.server.server_address[1]))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode())
            return

        if u.path == "/api/agent/status":
            token = urllib.parse.parse_qs(u.query).get("token", [""])[0]
            c = database()
            row = c.execute(
                "SELECT approved,session_id FROM pairings WHERE token=?",
                (token,)
            ).fetchone()
            if row and row[0]:
                c.execute("UPDATE sessions SET last_seen=? WHERE session_id=?",
                          (time.time(), row[1]))
                c.commit()
                self.send_json({"approved": True, "session_id": row[1]})
            else:
                self.send_json({"approved": False})
            c.close()
            return

        self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        if self.path == "/api/register":
            data = self.read_json()
            code, token = data["code"], data["token"]
            c = database()
            try:
                c.execute(
                    "INSERT INTO pairings(code,token,device,created) VALUES(?,?,?,?)",
                    (code, token, data.get("device","Android Termux"), time.time())
                )
                c.commit()
                self.send_json({"registered": True})
            except sqlite3.IntegrityError:
                self.send_json({"error": "Code collision"}, 409)
            c.close()
            return

        if self.path == "/api/pair":
            code = str(self.read_json().get("code", "")).strip()
            c = database()
            row = c.execute(
                "SELECT token,device FROM pairings WHERE code=? AND created>?",
                (code, time.time()-300)
            ).fetchone()

            if not row:
                self.send_json({"error": "Kode salah atau kedaluwarsa"}, 400)
                c.close()
                return

            token, device = row
            session_id = str(uuid.uuid4())
            now = time.time()
            c.execute(
                "UPDATE pairings SET approved=1,session_id=? WHERE code=?",
                (session_id, code)
            )
            c.execute(
                """INSERT INTO sessions
                (session_id,token,device,created,last_seen,status)
                VALUES(?,?,?,?,?,'connected')""",
                (session_id, token, device, now, now)
            )
            c.commit()
            c.close()
            self.send_json({"connected": True, "device": device,
                            "session_id": session_id})
            return

        self.send_json({"error": "Not found"}, 404)

    def log_message(self, *args):
        pass

database().close()

class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

with Server(("127.0.0.1", 0), Handler) as server:
    port = server.server_address[1]
    print("\n================================")
    print(" BARA TERMINAL V5")
    print(" DATABASE: bara.db")
    print(" WEB: http://localhost:" + str(port))
    print("================================")
    print("COMMAND TERMUX:")
    print("python ~/BARA_TERMINAL_V5/termux_agent.py http://127.0.0.1:" + str(port))
    print("================================\n")
    server.serve_forever()
