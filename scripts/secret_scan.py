#!/usr/bin/env python3
"""Secret-Hygiene für Captures — Cookie-/Token-Werte, die gitleaks nicht kennt.

gitleaks (strukturierte Credentials: AWS/GCP-Keys, private Keys) ist die erste
Instanz. Dieser Scanner deckt die zweite Klasse ab, die beim Sniffen in Captures
landet: Session-Cookies, Authorization-Header, JWTs, CSRF-/App-Tokens — die Regel
„Sanitize secrets — never commit real tokens or cookies" (AGENTS.md).

Usage:
  scripts/secret_scan.py                  # alle getrackten Dateien
  scripts/secret_scan.py --staged         # nur den Index (pre-commit)
  scripts/secret_scan.py --uncommitted    # modified + untracked
  scripts/secret_scan.py <pfad> …         # explizit (Datei oder Verzeichnis)
Exit: 0 = sauber · 1 = Treffer · 2 = Fehler
Ausgabe: Datei:Zeile  MUSTER  maskierter Wert (4 Zeichen + Länge) — nie der Wert.
"""
import os
import re
import subprocess
import sys

MAX_BYTES = 20 * 1024 * 1024   # größere Dateien (PDFs, Bilder, Videos) überspringen
SNIFF = 8192                    # Binär-Erkennung anhand der ersten Bytes

# (Name, Regex) — Tabelle = Config. Der Wert steht in der Gruppe `value`; Treffer
# kürzer als die Mindestlänge im Regex und Platzhalter (REDACTED, <…>) zählen nicht.
PATTERNS = [
    ("jwt", rb"(?P<value>eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
    ("cookie-header", rb"(?i)\bcookie:\s*[^\s;=\"']{1,80}=(?P<value>[^\s;\"']{16,})"),
    ("set-cookie", rb"(?i)\bset-cookie:\s*[^\s=;,\"']{1,80}=(?P<value>[^\s;,\"']{16,})"),
    ("authorization",
     rb"(?i)\bauthorization:\s*[\"']?(?:bearer|basic|token)\s+(?P<value>[A-Za-z0-9._~+/=-]{16,})"),
    ("auth-cookie",
     rb"(?i)\b(token_v2|loid|csrf[_-]?token|session_tracker|edgebucket|ct0|_abck|"
     rb"ak_bmsc|bm_sz|__cf_bm|cf_clearance|JSESSIONID|PHPSESSID|session_?id|sessid|"
     rb"auth_token|access_token|refresh_token|id_token|client_secret|"
     rb"x-wh-application-token|x-bbx-csrf-token|x-kpsdk-[a-z-]+)"
     rb"[\"']?\s*[:=]\s*[\"']?(?P<value>[A-Za-z0-9._~+/=-]{16,})"),
    ("long-token", rb"(?i)[\"']?token[\"']?\s*[:=]\s*[\"'](?P<value>[A-Za-z0-9._~+/=-]{40,})"),
    ("key-in-url", rb"(?i)[?&](?:api_?key|apikey|access_token)=(?P<value>[A-Za-z0-9._~%-]{16,})"),
]
COMPILED = [(name, re.compile(rx)) for name, rx in PATTERNS]
PLACEHOLDER = re.compile(r"(?i)redact|placeholder|example|\.\.\.|xxx|your[-_ ]|<[^>]*>|\*{3}")


def mask(value: bytes) -> str:
    """4 Zeichen + Länge — der Wert selbst verlässt die Datei nie."""
    head = value[:4].decode("utf-8", "replace")
    return f"{head}…({len(value)})"


def scan_bytes(data: bytes):
    """[(zeile, muster, wert)] für einen Dateiinhalt."""
    hits = []
    for name, rx in COMPILED:
        for m in rx.finditer(data):
            value = m.group("value")
            if len(value) < 16 or PLACEHOLDER.search(value.decode("utf-8", "replace")):
                continue
            hits.append((data.count(b"\n", 0, m.start()) + 1, name, value))
    return hits


def iter_files(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
        elif os.path.isdir(p):
            for root, _dirs, files in os.walk(p):
                if "/.git" in root or "/__pycache__" in root:
                    continue
                for f in sorted(files):
                    yield os.path.join(root, f)


def git_files(flag):
    if flag == "--staged":
        out = subprocess.run(["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"],
                             capture_output=True, check=True).stdout
    elif flag == "--uncommitted":
        a = subprocess.run(["git", "diff", "--name-only", "-z", "HEAD"], capture_output=True, check=True).stdout
        b = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "-z"],
                           capture_output=True, check=True).stdout
        out = a + b
    else:
        out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p.decode() for p in out.split(b"\0") if p]


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("-")]
    flags = [a for a in argv[1:] if a.startswith("-")]
    if args:
        files = list(iter_files(args))
    elif flags == ["--staged"] or flags == ["--uncommitted"] or not flags:
        try:
            files = git_files(flags[0] if flags else "--tracked")
        except subprocess.CalledProcessError as e:
            print(f"FEHLER kein git-repo (git {e.cmd[1]}: exit {e.returncode}) — Pfade explizit angeben",
                  file=sys.stderr)
            return 2
    else:
        print(__doc__, file=sys.stderr)
        return 2
    findings, errors = [], 0
    for path in files:
        try:
            if not os.path.isfile(path) or os.path.getsize(path) > MAX_BYTES:
                continue
            with open(path, "rb") as fh:
                head = fh.read(SNIFF)
                if b"\0" in head:
                    continue
                data = head + fh.read()
        except OSError as e:
            errors += 1
            print(f"FEHLER {path}: {e}", file=sys.stderr)
            continue
        for line, name, value in scan_bytes(data):
            findings.append((path, line, name, value))
    for path, line, name, value in sorted(set(findings))[:200]:
        print(f"{path}:{line}  {name}  {mask(value)}")
    if len(findings) > 200:
        print(f"… und {len(findings) - 200} weitere")
    print(f"secret-scan: {len(files)} Dateien, {len(findings)} Treffer"
          + (f", {errors} Fehler" if errors else ""))
    return 1 if findings or errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
