import json
from http.cookiejar import CookieJar
import socket
import tempfile
import threading
import unittest
import urllib.request

from tests.test_arena import KP, LECT
from whisperchain.server import build_server


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = None
    finally:
        s.close()
    return ip if ip and not ip.startswith("127.") else None


def call(base, method, path, body=None, client=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        http = client.open if client else urllib.request.urlopen
        with http(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


class SeveralClients(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.srv = build_server("0.0.0.0", 0, self.tmp.name)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def run_room(self, base):
        names = ["Ana", "Ben", "Cy", "Di"]
        clients = {name: urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
                   for name in ["Host", *names]}
        _, r = call(base, "POST", "/api/rooms", {"host": "Host", "key_points": KP, "students": 4, "visibility": "public"},
                    client=clients["Host"])
        code = r["code"]
        seats = {}
        errors = []

        def join(n):
            c, j = call(base, "POST", "/api/rooms/%s/join" % code, {"name": n}, client=clients[n])
            if c != 200:
                errors.append((n, c, j))
            else:
                seats[n] = j["seat"]

        threads = [threading.Thread(target=join, args=(n,)) for n in names]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        self.assertEqual(sorted(seats.values()), [1, 2, 3, 4])
        self.assertEqual(call(base, "POST", "/api/rooms/%s/seats/0" % code, {"name": "Host", "transcript": LECT}, client=clients["Host"])[0], 200)
        prev = LECT
        for n in sorted(names, key=lambda x: seats[x]):
            _, t = call(base, "GET", "/api/rooms/%s/turn?name=%s" % (code, n), client=clients[n])
            self.assertEqual(t["previous"], prev)
            prev = "%s heard it and said: a heat pump moves heat using electricity." % n
            c, v = call(base, "POST", "/api/rooms/%s/seats/%d" % (code, seats[n]), {"name": n, "transcript": prev}, client=clients[n])
            self.assertEqual(c, 200)
        self.assertTrue(v["done"])
        _, view = call(base, "GET", "/api/rooms/%s" % code)
        self.assertTrue(view["session"])
        for n in names + ["Host"]:
            _, p = call(base, "GET", "/api/arena/profile/%s" % n.lower())
            self.assertEqual(p["xp"], 30)

    def test_concurrent_players_over_loopback(self):
        self.run_room("http://127.0.0.1:%d" % self.port)

    def test_players_over_the_network_address(self):
        ip = lan_ip()
        if not ip:
            self.skipTest("no network address on this host")
        self.run_room("http://%s:%d" % (ip, self.port))

    def test_room_seats_are_not_double_booked_under_load(self):
        base = "http://127.0.0.1:%d" % self.port
        _, r = call(base, "POST", "/api/rooms", {"host": "Host", "key_points": KP, "students": 5})
        got = []

        def join(i):
            c, j = call(base, "POST", "/api/rooms/%s/join" % r["code"], {"name": "P%d" % i})
            got.append((c, j.get("seat")))

        ts = [threading.Thread(target=join, args=(i,)) for i in range(9)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(s for c, s in got if c == 200), [1, 2, 3, 4, 5])
        self.assertEqual(sum(1 for c, s in got if c == 400), 4)


if __name__ == "__main__":
    unittest.main()
