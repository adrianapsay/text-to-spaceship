"""The V6 page with the design engine behind it.

    cd backend
    python -m t2s_v6.serve            # then open http://127.0.0.1:8932

A sentence typed into the page's search bar that is not a saved design is run here with t2s_v6.design, one at a time.
The page asks for progress every second or two and opens the design when it is ready.
Only for a computer you trust: there is no login, and anyone who can reach the port can start a run.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.abspath(os.path.join(HERE, "..", ".."))
REPO = os.path.abspath(os.path.join(V6, ".."))
BACKEND = os.path.join(REPO, "backend")
SITE = os.path.join(V6, "site")
DESIGNS_FOLDER = os.path.join(V6, "data", "designs")
PAGE_DESIGNS = os.path.join(SITE, "designs")
MAX_SENTENCE = 600

JOBS = {}
JOBS_LOCK = threading.Lock()


def plain(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def saved_name_for(sentence):
    """The saved design whose sentence is the same words, or None."""
    wanted = plain(sentence)
    if not os.path.isdir(DESIGNS_FOLDER):
        return None
    for name in sorted(os.listdir(DESIGNS_FOLDER)):
        path = os.path.join(DESIGNS_FOLDER, name, "design.json")
        page_file = os.path.join(PAGE_DESIGNS, name + ".json")
        if not os.path.exists(path) or not os.path.exists(page_file):
            continue
        try:
            statement = json.load(open(path, encoding="utf-8")).get("statement")
        except ValueError:
            continue
        if plain(statement) == wanted:
            return name
    return None


def name_for(sentence):
    slug = re.sub(r"[^a-z0-9]+", "-", sentence.lower()).strip("-")[:32].strip("-") or "design"
    return "u-" + slug + "-" + hashlib.sha1(plain(sentence).encode("utf-8")).hexdigest()[:6]


def engine_environment():
    environment = dict(os.environ)
    paths = [os.path.join(V6, "server"), os.path.join(REPO, "v4", "server"), REPO, os.path.join(BACKEND, "src")]
    if environment.get("PYTHONPATH"):
        paths.append(environment["PYTHONPATH"])
    environment["PYTHONPATH"] = os.pathsep.join(paths)
    environment.setdefault("T2S_V4_DATA", os.path.join(V6, "data", "v4"))
    environment.setdefault("T2S_V4_WORKERS", "0")
    os.makedirs(environment["T2S_V4_DATA"], exist_ok=True)
    return environment


def running_job():
    for job in JOBS.values():
        if job["state"] == "running":
            return job
    return None


def run_job(job):
    environment = engine_environment()
    command = [sys.executable, "-u", "-m", "t2s_v6.design", job["sentence"], "--name", job["name"]]
    tail = []
    try:
        process = subprocess.Popen(command, cwd=BACKEND, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for line in process.stdout:
            line = line.rstrip()
            if line.startswith("[step] "):
                job["steps"].append({"text": line[7:], "at": round(time.time() - job["started"], 1)})
            elif line:
                tail.append(line)
                tail = tail[-12:]
        code = process.wait()
        if code != 0:
            job["error"] = "The engine stopped with an error. " + " | ".join(tail[-3:])[:500]
            job["state"] = "failed"
            return
        job["steps"].append({"text": "Preparing the 3D view", "at": round(time.time() - job["started"], 1)})
        build = subprocess.run([sys.executable, os.path.join(V6, "tools", "build_page_data.py"), environment["T2S_V4_DATA"], PAGE_DESIGNS, job["name"]],
                               cwd=BACKEND, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        if build.returncode != 0 or not os.path.exists(os.path.join(PAGE_DESIGNS, job["name"] + ".json")):
            job["error"] = "The design was saved but its page data could not be built. " + build.stdout[-300:]
            job["state"] = "failed"
            return
        job["state"] = "done"
        job["seconds"] = round(time.time() - job["started"], 1)
        shapes_after(job, environment)
    except Exception as error:
        job["error"] = "The engine could not start: " + str(error)[:300]
        job["state"] = "failed"
    finally:
        if job["seconds"] is None:
            job["seconds"] = round(time.time() - job["started"], 1)


def shapes_after(job, environment):
    """The design is open by now. Solve its vibration shapes for the 3D view (3 to 8 minutes) and add them to the page data."""
    design_file = os.path.join(DESIGNS_FOLDER, job["name"], "design.json")
    try:
        has_structure = (json.load(open(design_file, encoding="utf-8")).get("structure") or {}).get("status") == "done"
    except (OSError, ValueError):
        has_structure = False
    if not has_structure:
        return
    job["shapes"] = "running"
    shapes = subprocess.run([sys.executable, os.path.join(V6, "tools", "structure_fields.py"), environment["T2S_V4_DATA"], job["name"]],
                            cwd=BACKEND, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shapes.returncode == 0:
        subprocess.run([sys.executable, os.path.join(V6, "tools", "build_page_data.py"), environment["T2S_V4_DATA"], PAGE_DESIGNS, job["name"]],
                       cwd=BACKEND, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    job["shapes"] = "done" if shapes.returncode == 0 else "failed"


def start(sentence):
    sentence = " ".join(str(sentence or "").split())
    if not sentence:
        return 400, {"error": "Type a sentence first."}
    if len(sentence) > MAX_SENTENCE:
        return 400, {"error": "That is longer than %d characters. Shorten it to one or two sentences." % MAX_SENTENCE}
    saved = saved_name_for(sentence)
    if saved:
        return 200, {"state": "done", "name": saved, "saved": True}
    with JOBS_LOCK:
        busy = running_job()
        if busy:
            if plain(busy["sentence"]) == plain(sentence):
                return 200, public(busy)
            return 409, {"error": "The engine is busy with another sentence. It runs one at a time.", "busy_with": busy["sentence"], "job": busy["id"]}
        job = {"id": hashlib.sha1((sentence + str(time.time())).encode("utf-8")).hexdigest()[:10], "sentence": sentence, "name": name_for(sentence),
               "state": "running", "steps": [], "started": time.time(), "error": None, "seconds": None}
        JOBS[job["id"]] = job
    threading.Thread(target=run_job, args=(job,), daemon=True).start()
    return 200, public(job)


def public(job):
    return {"job": job["id"], "state": job["state"], "name": job["name"], "sentence": job["sentence"], "steps": job["steps"],
            "seconds": job["seconds"] if job["seconds"] is not None else round(time.time() - job["started"], 1), "error": job["error"]}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *arguments, **keywords):
        super().__init__(*arguments, directory=SITE, **keywords)

    def log_message(self, format, *arguments):
        if "/api/job" not in (arguments[0] if arguments else ""):
            super().log_message(format, *arguments)

    def send_json(self, code, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        if self.path.startswith("/designs/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path == "/api/health":
            busy = running_job()
            return self.send_json(200, {"ok": True, "busy_with": busy["sentence"] if busy else None, "job": busy["id"] if busy else None})
        if self.path.startswith("/api/job/"):
            job = JOBS.get(self.path.split("/")[-1])
            if not job:
                return self.send_json(404, {"error": "No such run. The server may have restarted."})
            return self.send_json(200, public(job))
        if self.path.startswith("/api/"):
            return self.send_json(404, {"error": "unknown"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/design":
            return self.send_json(404, {"error": "unknown"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 10000:
                return self.send_json(400, {"error": "Too long."})
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except ValueError:
            return self.send_json(400, {"error": "Could not read the request."})
        code, answer = start(body.get("sentence"))
        return self.send_json(code, answer)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8932)
    parser.add_argument("--host", default="127.0.0.1", help="127.0.0.1 keeps it to this computer")
    arguments = parser.parse_args()
    server = ThreadingHTTPServer((arguments.host, arguments.port), Handler)
    print("Text to Spaceship V6: open http://%s:%d" % (arguments.host, arguments.port), flush=True)
    print("New sentences are saved in " + DESIGNS_FOLDER, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
