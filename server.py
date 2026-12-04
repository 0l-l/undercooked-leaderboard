"""
Undercooked festival leaderboard server.

Plain Python 3 (standard library only, nothing to install).

    python server.py            # http://localhost:8000  (this computer only)
    python server.py --lan      # also reachable from a tablet/phone on the same Wi-Fi
    python server.py --port 9000

How a score gets on the board
    1. The Unity game finishes a round and POSTs the dish count to /api/rounds.
    2. The sign-up page (/add.html) shows that round. Players pick 1-4 players,
       type a name and save it -> POST /api/scores.
    3. The TV page (/) refreshes every few seconds.

Endpoints
    GET    /api/scores            all saved scores
    POST   /api/scores            {"name", "players": 1-4, "dishes"}  or  {"name", "players", "roundId", "dishes"?}
    DELETE /api/scores/<id>       remove one score (only from this computer)
    GET    /api/rounds            rounds the game reported that nobody has claimed yet
    POST   /api/rounds            {"dishes", "level"?, "team"?}   (sent by Unity)
    DELETE /api/rounds/<id>       dismiss a round nobody wants to save
    GET    /api/export.csv        download all scores as a spreadsheet
    GET    /api/info              sign-up address for the QR code on the TV
Everything else is served from the public/ folder.
Data is saved to data/scores.json and data/rounds.json after every change.
"""

import argparse
import csv
import io
import json
import os
import socket
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
DATA = ROOT / "data"
SCORES_FILE = DATA / "scores.json"
ROUNDS_FILE = DATA / "rounds.json"

MAX_NAME = 20
MAX_DISHES = 999
ROUND_MAX_AGE_MS = 3 * 60 * 60 * 1000   # unclaimed rounds older than 3 hours are hidden
ROUNDS_SHOWN = 8

lock = threading.Lock()


def now_ms():
    return int(time.time() * 1000)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except json.JSONDecodeError:
        # Keep the broken file so nothing is lost, start fresh.
        path.rename(path.with_suffix(f".broken-{int(time.time())}.json"))
        return []


def save(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)  # atomic: a crash never leaves a half-written file


def rank_of(scores, entry):
    # ties share a rank: 14, 14, 12 -> #1, #1, #3
    return 1 + sum(1 for s in scores if s["players"] == entry["players"] and s["dishes"] > entry["dishes"])


def as_int(value, label, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.")
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return number


def clean_text(value, limit):
    return " ".join(str(value or "").split())[:limit]


SIGNUP_URL = None   # set in main(); the address phones open when they scan the TV's QR code


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def log_message(self, fmt, *args):  # quieter console: only API calls
        if self.path.startswith("/api"):
            super().log_message(fmt, *args)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        if self.path.startswith("/api") or self.path.split("?")[0].endswith((".html", ".js", ".css", "/")):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(min(length, 10_000)) if length else b"{}"
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object.")
        return data

    def is_local(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def route(self):
        return self.path.split("?")[0].rstrip("/")

    # ---------------------------------------------------------------- GET
    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        path = self.route()
        if path == "/api/scores":
            with lock:
                return self.send_json(200, {"scores": load(SCORES_FILE), "now": now_ms()})
        if path == "/api/rounds":
            with lock:
                rounds = load(ROUNDS_FILE)
            cutoff = now_ms() - ROUND_MAX_AGE_MS
            open_rounds = [r for r in rounds if r.get("status") == "open" and r["time"] >= cutoff]
            open_rounds.sort(key=lambda r: -r["time"])
            return self.send_json(200, {"rounds": open_rounds[:ROUNDS_SHOWN], "now": now_ms()})
        if path == "/api/export.csv":
            return self.send_csv()
        if path == "/api/info":
            return self.send_json(200, {"signupUrl": SIGNUP_URL})
        return super().do_GET()

    def send_csv(self):
        with lock:
            scores = load(SCORES_FILE)
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["players", "rank", "name", "dishes", "level", "time"])
        for players in (1, 2, 3, 4):
            board = sorted((s for s in scores if s["players"] == players), key=lambda s: (-s["dishes"], s["time"]))
            for s in board:
                w.writerow([players, rank_of(scores, s), s["name"], s["dishes"], s.get("level", ""),
                            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s["time"] / 1000))])
        body = ("﻿" + out.getvalue()).encode("utf-8")  # BOM so Excel shows Chinese names correctly
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="undercooked-scores.csv"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        path = self.route()
        try:
            body = self.read_json()
            if path == "/api/rounds":
                return self.add_round(body)
            if path == "/api/scores":
                return self.add_score(body)
        except json.JSONDecodeError:
            return self.send_json(400, {"error": "Bad JSON"})
        except ValueError as e:
            return self.send_json(400, {"error": str(e)})
        return self.send_json(404, {"error": "Not found"})

    def add_round(self, body):
        entry = {
            "id": uuid.uuid4().hex[:10],
            "dishes": as_int(body.get("dishes"), "Dishes", 0, MAX_DISHES),
            "level": clean_text(body.get("level"), 40),
            "team": clean_text(body.get("team"), 30),
            "time": now_ms(),
            "status": "open",
        }
        with lock:
            rounds = load(ROUNDS_FILE)
            rounds.append(entry)
            save(ROUNDS_FILE, rounds[-500:])
        return self.send_json(201, {"round": entry})

    def add_score(self, body):
        name = clean_text(body.get("name"), MAX_NAME)
        if not name:
            raise ValueError("Please type a name.")
        players = as_int(body.get("players"), "Players", 1, 4)
        with lock:
            level = ""
            round_id = body.get("roundId")
            rounds = None
            if round_id:
                rounds = load(ROUNDS_FILE)
                match = next((r for r in rounds if r["id"] == round_id), None)
                if match is None:
                    return self.send_json(404, {"error": "That round was not found. Refresh the page."})
                if match["status"] != "open":
                    return self.send_json(409, {"error": "That round was already saved by someone else."})
                level = match.get("level", "")
                # staff may correct the number by hand; otherwise use the game's count
                dishes = match["dishes"] if body.get("dishes") is None else as_int(body.get("dishes"), "Dishes", 0, MAX_DISHES)
            else:
                dishes = as_int(body.get("dishes"), "Dishes", 0, MAX_DISHES)
            entry = {"id": uuid.uuid4().hex[:10], "name": name, "players": players,
                     "dishes": dishes, "level": level, "time": now_ms()}
            scores = load(SCORES_FILE)
            scores.append(entry)
            save(SCORES_FILE, scores)
            if rounds is not None:
                match["status"] = "claimed"
                match["scoreId"] = entry["id"]
                save(ROUNDS_FILE, rounds)
            rank = rank_of(scores, entry)
        return self.send_json(201, {"entry": entry, "rank": rank})

    # ---------------------------------------------------------------- DELETE
    def do_DELETE(self):
        path = self.route()
        sid = path.rsplit("/", 1)[-1]
        if path.startswith("/api/rounds/"):
            with lock:
                rounds = load(ROUNDS_FILE)
                match = next((r for r in rounds if r["id"] == sid), None)
                if match is None:
                    return self.send_json(404, {"error": "Round not found"})
                match["status"] = "dismissed"
                save(ROUNDS_FILE, rounds)
            return self.send_json(200, {"ok": True})
        if path.startswith("/api/scores/"):
            if not self.is_local():
                return self.send_json(403, {"error": "Scores can only be deleted on the leaderboard computer."})
            with lock:
                scores = load(SCORES_FILE)
                kept = [s for s in scores if s["id"] != sid]
                if len(kept) == len(scores):
                    return self.send_json(404, {"error": "Score not found"})
                save(SCORES_FILE, kept)
            return self.send_json(200, {"ok": True})
        return self.send_json(404, {"error": "Not found"})


def lan_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    parser = argparse.ArgumentParser(description="Undercooked leaderboard server")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--lan", action="store_true", help="let phones on the same Wi-Fi scan the QR code and sign up")
    parser.add_argument("--signup-url", help="address for the QR code, if the detected one is wrong (e.g. http://192.168.1.20:8000/add.html)")
    args = parser.parse_args()
    global SIGNUP_URL
    host = "0.0.0.0" if args.lan or args.signup_url else "127.0.0.1"
    ip = lan_address() if args.lan else None
    SIGNUP_URL = args.signup_url or (f"http://{ip}:{args.port}/add.html" if ip else None)
    server = ThreadingHTTPServer((host, args.port), Handler)
    print("Undercooked leaderboard is running.")
    print(f"  TV board:       http://localhost:{args.port}/")
    print(f"  Sign-up page:   http://localhost:{args.port}/add.html")
    if SIGNUP_URL:
        print(f"  Phones (QR):    {SIGNUP_URL}")
    else:
        print("  QR code is off: start with --lan so phones can sign up.")
    print(f"  Data folder:    {DATA}")
    print("Keep this window open. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
