"""Loopback-only local web front end for OpenLab Toolkit."""
from __future__ import annotations

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"
STATIC = ROOT / "workbench_static"
MAX_REQUEST = 1024 * 1024
MAX_FIELD = 128 * 1024
MAX_STREAM = 192 * 1024
MAX_ARTIFACT = 256 * 1024
RUN_TIMEOUT = 12
RUN_SLOTS = threading.BoundedSemaphore(3)
STATIC_ROUTES = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.css": ("app.css", "text/css; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8")}


def field(key, label, kind="text", default="", **extra):
    return dict(key=key, label=label, kind=kind, default=default, **extra)


def fixture(tool, path):
    return (TOOLS / tool / "examples" / path).read_text(encoding="utf-8-sig")


def catalog():
    """Only these bundled fixture names and input controls are exposed."""
    def sample(tool, file):
        return fixture(tool, file)
    return [
        dict(id="csv", title="CSV Sentry", group="Data", icon="▦",
             description="Profile tabular data or validate against a schema.",
             fields=[field("source","CSV data",default=sample("csv-sentry","orders.csv")),
                     field("schema","Optional JSON schema (empty = profile)",default="")]),
        dict(id="jsonl", title="JSONL Lint", group="Data", icon="{}", 
             description="Detect invalid JSON Lines and optionally enforce a property schema.",
             fields=[field("source","JSON Lines",default=sample("jsonl-lint","events.jsonl")),
                     field("schema","Optional JSON schema",default="")]),
        dict(id="config", title="Config Compare", group="Development", icon="⇄",
             description="Compare two JSON/TOML configs; report changed paths without values.",
             fields=[field("before","Before",default=sample("config-compare","before.json")),
                     field("before_type","Before format","select","json",choices=["json","toml"]),
                     field("after","After",default=sample("config-compare","after.toml")),
                     field("after_type","After format","select","toml",choices=["json","toml"])]),
        dict(id="patch", title="Patchscope", group="Development", icon="±",
             description="Review a unified Git patch by file, hunk and line counts.",
             fields=[field("source","Unified Git diff",default=sample("patchscope","sample.diff")),
                     field("max_lines","Warn above changed lines","short","400")]),
        dict(id="markdown", title="Markdown Link Doctor", group="Development", icon="↗",
             description="Check local links and heading anchors in a little two-file documentation tree.",
             fields=[field("source","README.md",default=sample("markdown-link-doctor","README.md")),
                     field("guide","Optional docs/guide.md",default=sample("markdown-link-doctor","docs/guide.md"))]),
        dict(id="rtl", title="RTL Guard", group="Language", icon="ي",
             description="Spot invisible direction controls and selected mixed-script confusables.",
             fields=[field("source","Text or code",default="ordinary text\nexam" + chr(0x202e) + "\np" + chr(0x0430) + "ssword\n")]),
        dict(id="persian", title="FarsiPDF Text", group="Language", icon="ف",
             description="Normalize Persian Unicode text and digit forms. Text only; no PDF upload.",
             fields=[field("source","Persian text",default=sample("farsi-pdf-toolkit","mixed.txt")),
                     field("digits","Digit style","select","persian",choices=["keep","ascii","persian","arabic"])]),
        dict(id="logs", title="Log Scrub", group="Privacy", icon="◈",
             description="Create a separately redacted log and count heuristic replacements.",
             fields=[field("source","UTF-8 log",default=sample("log-scrub","sample.log"))]),
        dict(id="timetable", title="ICS Timetable", group="Productivity", icon="▤",
             description="Create a downloadable calendar from a schedule CSV and report overlaps.",
             fields=[field("source","Schedule CSV",default=sample("ics-timetable","timetable.csv")),
                     field("strict","Overlap handling","select","warn",choices=["warn","reject"])]),
        dict(id="chess", title="ChessStudy", group="Learning", icon="♞",
             description="Summarize PGN games or build next-recorded-move practice cards.",
             fields=[field("source","PGN games",default=sample("chess-study","study.pgn")),
                     field("mode","Report","select","summary",choices=["summary","cards"]),
                     field("plies","Opening/context plies","short","6")]),
        dict(id="cards", title="Offline StudyCards", group="Learning", icon="▱",
             description="Turn CSV front/back rows into a fresh, downloadable study deck.",
             fields=[field("source","Flashcards CSV",default=sample("offline-studycards","cards.csv"))]),
    ]


def write_input(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8", newline="")
    return str(path)


def command(tool, script, args):
    # Isolated Python: no inherited user site, PythonPath, or current-directory imports.
    base = [sys.executable, "-I", "-B", "-X", "utf8"]
    return base + [str(TOOLS / tool / script), *args]


def module(tool, name, args, folder=""):
    runner = "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); name=sys.argv.pop(1); runpy.run_module(name,run_name='__main__',alter_sys=True)"
    return [sys.executable, "-I", "-B", "-X", "utf8", "-c", runner, str(TOOLS/tool/folder), name, *args]


def bounded_integer(value, minimum, maximum):
    if not value.isascii() or not value.isdecimal() or len(value) > 8:
        raise ValueError(f"Expected whole number between {minimum} and {maximum}.")
    n = int(value)
    if not minimum <= n <= maximum:
        raise ValueError(f"Expected whole number between {minimum} and {maximum}.")
    return str(n)


def build(tool, values, scratch):
    """Fixed command choices; user text resides only in files with fixed names."""
    save = lambda name, key: write_input(scratch, name, values[key])
    artifact = None
    if tool == "csv":
        data = save("data.csv","source")
        if values["schema"].strip():
            cmds = [module("csv-sentry","csv_sentry",["validate",data,"--schema",save("schema.json","schema"),"--max-issues","20"])]
        else:
            cmds = [module("csv-sentry","csv_sentry",["profile",data,"--max-issues","20"])]
    elif tool == "jsonl":
        args = ["check",save("data.jsonl","source"),"--max-issues","20"]
        if values["schema"].strip():
            args += ["--schema",save("schema.json","schema")]
        cmds = [module("jsonl-lint","jsonl_lint",args)]
    elif tool == "config":
        paths = [save(which+"."+values[which+"_type"],which) for which in ("before","after")]
        cmds = [command("config-compare","config_compare.py",paths+["--format","json"])]
    elif tool == "patch":
        cmds = [command("patchscope","patchscope.py",[save("changes.diff","source"),"--format","markdown","--max-lines",bounded_integer(values["max_lines"],0,10000000),"--fail-on-warning"])]
    elif tool == "markdown":
        save("README.md","source")
        if values["guide"]:
            save("docs/guide.md","guide")
        cmds = [command("markdown-link-doctor","link_doctor.py",[str(scratch),"--format","json"])]
    elif tool == "rtl":
        cmds = [module("rtl-guard","rtl_guard",["--format","json",save("text.txt","source")])]
    elif tool == "persian":
        cmds = [module("farsi-pdf-toolkit","farsipdf",["normalize",save("text.txt","source"),"--digits",values["digits"],"--report"],folder="src")]
    elif tool == "logs":
        artifact = scratch/"redacted.log"
        cmds = [command("log-scrub","log_scrub.py",[save("input.log","source"),"--output",str(artifact),"--redact","all"])]
    elif tool == "timetable":
        artifact = scratch/"timetable.ics"
        args = [save("timetable.csv","source"),str(artifact)]
        if values["strict"] == "reject":
            args.append("--strict-conflicts")
        cmds = [command("ics-timetable","ics_timetable.py",args)]
    elif tool == "chess":
        cmds = [module("chess-study","chessstudy",[values["mode"],save("games.pgn","source"),"--plies",bounded_integer(values["plies"],1,512)])]
    elif tool == "cards":
        artifact = scratch/"deck.json"
        base = ["--deck",str(artifact)]
        cmds = [command("offline-studycards","studycards.py",base+["init"]),
                command("offline-studycards","studycards.py",base+["import",save("cards.csv","source")]),
                command("offline-studycards","studycards.py",base+["stats"])]
    else:
        raise ValueError("Unknown tool.")
    return cmds, artifact


def validated(payload):
    if not isinstance(payload,dict) or set(payload) != {"tool","values"}:
        raise ValueError("Expected tool and values.")
    spec = next((t for t in catalog() if t["id"] == payload["tool"]),None)
    values = payload["values"]
    if spec is None or not isinstance(values,dict) or set(values) != {f["key"] for f in spec["fields"]}:
        raise ValueError("Unknown tool or incorrect inputs.")
    for f in spec["fields"]:
        v = values[f["key"]]
        if not isinstance(v,str) or len(v.encode("utf-8")) > MAX_FIELD or "\x00" in v:
            raise ValueError("Invalid input or input exceeds 128 KiB. NUL is unsupported.")
        if f["kind"] == "select" and v not in f["choices"]:
            raise ValueError("Invalid option.")
        if f["kind"] == "short" and len(v) > 16:
            raise ValueError("Numeric option too long.")
    return spec["id"],values


def run_bounded(args, scratch, deadline):
    env = {k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATH","TZ","TZDIR","LANG","LC_ALL"}}
    # Restrict temporary storage to the request directory. No secrets from parent env.
    env.update({"TMPDIR":str(scratch),"TEMP":str(scratch),"TMP":str(scratch)})
    buffers = [bytearray(),bytearray()]
    overflow = threading.Event()
    with subprocess.Popen(args,cwd=scratch,env=env,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,shell=False) as proc:
        def drain(pipe, buf):
            try:
                while True:
                    data = pipe.read(8192)
                    if not data:
                        break
                    remain = MAX_STREAM-len(buf)
                    buf.extend(data[:remain])
                    if len(data) > remain:
                        overflow.set()
                        try:
                            proc.kill()
                        except OSError:
                            pass
                        break
            finally:
                pipe.close()
        readers = [threading.Thread(target=drain,args=(pipe,buf),daemon=True)
                   for pipe,buf in zip((proc.stdout,proc.stderr),buffers)]
        for t in readers:
            t.start()
        timed_out = False
        try:
            proc.wait(timeout=max(0.01,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            proc.wait()
        for t in readers:
            t.join(timeout=2)
        if timed_out:
            raise ValueError("Processing exceeded its 12-second time limit.")
        if overflow.is_set() or any(t.is_alive() for t in readers):
            raise ValueError("Report exceeds the workspace output limit.")
        # Redact temporary absolute paths from output.
        out,err = (b.decode("utf-8","replace").replace(str(scratch),"[workspace]") for b in buffers)
        return proc.returncode,out,err


def execute(payload):
    tool, values = validated(payload)
    if not RUN_SLOTS.acquire(blocking=False):
        raise ValueError("Workbench busy. Try again shortly.")
    try:
        with tempfile.TemporaryDirectory(prefix="openlab-workbench-") as directory:
            scratch = Path(directory)
            commands,artifact = build(tool,values,scratch)
            output,error = [],[]
            deadline = time.monotonic()+RUN_TIMEOUT
            status = 0
            for args in commands:
                status,out,err = run_bounded(args,scratch,deadline)
                output.append(out)
                error.append(err)
                if status:
                    break
            result = {"exit_code":status,"stdout":"".join(output),"stderr":"".join(error),"artifact":None}
            if status == 0 and artifact and artifact.is_file():
                if artifact.stat().st_size > MAX_ARTIFACT:
                    raise ValueError("Download exceeds 256 KiB output limit.")
                # Read as bytes to preserve iCalendar CRLF line endings.
                result["artifact"] = {"name":artifact.name,"text":artifact.read_bytes().decode("utf-8")}
            return result
    finally:
        RUN_SLOTS.release()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self,address=("127.0.0.1",8765)):
        if address[0] != "127.0.0.1":
            raise ValueError("Workbench listens only on 127.0.0.1.")
        super().__init__(address,Handler)
        self.token = secrets.token_urlsafe(32)
        self.origin = f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    server_version = "OpenLabWorkbench"
    sys_version = ""
    def setup(self):
        super().setup()
        self.connection.settimeout(8)
    def log_message(self, fmt, *args):
        # No request paths, input, or access log.
        pass
    def send_bytes(self,status,data,mime):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)
    def send_json(self,status,payload):
        encoded = json.dumps(payload,ensure_ascii=True).encode()
        # JSON may expand invisible Unicode; still enforce a finite response cap.
        if len(encoded) > 2*1024*1024:
            status,encoded = 413,b'{"error":"Encoded response exceeds 2 MiB limit."}'
        self.send_bytes(status,encoded,"application/json; charset=utf-8")
    def allowed(self,post=False):
        if self.headers.get_all("Host") != [self.server.origin.removeprefix("http://")]:
            return False
        origins = self.headers.get_all("Origin",[])
        if (post and origins != [self.server.origin]) or (not post and origins and origins != [self.server.origin]):
            return False
        if self.headers.get("Sec-Fetch-Site") not in (None,"same-origin","none"):
            return False
        if post:
            tokens=self.headers.get_all("X-Workbench-CSRF",[])
            return len(tokens)==1 and tokens[0].isascii() and hmac.compare_digest(tokens[0],self.server.token)
        return True
    def do_GET(self):
        if not self.allowed():
            self.send_json(403,{"error":"Origin or host rejected."})
        elif self.path == "/api/catalog":
            self.send_json(200,{"token":self.server.token,"tools":catalog(),"limit":MAX_FIELD})
        elif self.path in STATIC_ROUTES:
            name,mime=STATIC_ROUTES[self.path]
            self.send_bytes(200,(STATIC/name).read_bytes(),mime)
        else:
            self.send_json(404,{"error":"Not found."})
    def do_POST(self):
        if not self.allowed(post=True):
            self.send_json(403,{"error":"Origin, host, or CSRF token rejected."})
            return
        if self.path != "/api/run":
            self.send_json(404,{"error":"Not found."})
            return
        lengths=self.headers.get_all("Content-Length",[])
        if self.headers.get_all("Transfer-Encoding") or len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdecimal() or len(lengths[0])>10:
            self.send_json(400,{"error":"A single valid Content-Length is required."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415,{"error":"Only application/json is accepted."})
            return
        length=int(lengths[0])
        if length>MAX_REQUEST:
            self.send_json(413,{"error":"Request exceeds 1 MiB."})
            return
        try:
            body=self.rfile.read(length)
            if len(body)!=length:
                raise ValueError("Incomplete request.")
            payload=json.loads(body.decode("utf-8"))
            result=execute(payload)
        except (ValueError,UnicodeError,RecursionError) as exc:
            self.send_json(400,{"error":str(exc)[:300]})
        except (OSError,subprocess.SubprocessError):
            self.send_json(500,{"error":"Local execution failed."})
        else:
            self.send_json(200,result)


def main(argv=None):
    if sys.version_info < (3,11):
        print("Workbench requires Python 3.11+.",file=sys.stderr)
        return 2
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",default=8765,type=int)
    args=parser.parse_args(argv)
    if not 0<=args.port<=65535:
        parser.error("port must be 0–65535")
    with Server(("127.0.0.1",args.port)) as server:
        print(f"OpenLab Workbench: {server.origin}\nPress Ctrl+C to stop.",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__=="__main__":
    raise SystemExit(main())
