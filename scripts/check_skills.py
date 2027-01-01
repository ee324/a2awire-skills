#!/usr/bin/env python3
"""Check every skill in this repository. Python 3.9+, standard library only.

  python3 scripts/check_skills.py           files only, no network
  python3 scripts/check_skills.py --live    also compare every API path with the live OpenAPI document
"""
import ast, json, pathlib, re, sys, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://a2awire.com"
problems = []


def bad(where, text):
    problems.append(f"{where}: {text}")


def frontmatter(path):
    text = path.read_text()
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        bad(path.parent.name, "no frontmatter")
        return {}, text
    fields = {}
    for line in m.group(1).splitlines():
        k = re.match(r"([a-z][a-z-]*): ?(.*)$", line)
        if k:
            raw = k.group(2).strip()
            if raw and not raw.startswith(('"', "'")) and (": " in raw or " #" in raw or raw.endswith(":") or raw[:1] in "[]{}>|*&!%@`"):
                bad(path.parent.name, f"YAML cannot read the field {k.group(1)}: take out the ': ' or ' #', or use quotes")
            fields[k.group(1)] = raw.strip('"')
    return fields, m.group(2)


def live_paths():
    req = urllib.request.Request(BASE + "/openapi.json", headers={"User-Agent": "a2awire-skills-check"})
    with urllib.request.urlopen(req, timeout=60) as r:
        doc = json.load(r)
    return [(re.compile("^" + re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(p)) + "/?$"), {m.upper() for m in ms}) for p, ms in doc["paths"].items()]


def main():
    live = live_paths() if "--live" in sys.argv else None
    skills = sorted((ROOT / "skills").glob("*/SKILL.md"))
    names = {p.parent.name for p in skills}
    readme = (ROOT / "README.md").read_text()
    for path in skills:
        name = path.parent.name
        meta, body = frontmatter(path)
        if meta.get("name") != name:
            bad(name, "the name in the frontmatter is not the folder name")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            bad(name, "the name breaks the Agent Skills rules")
        d = meta.get("description", "")
        if not 40 <= len(d) <= 1024:
            bad(name, f"the description has {len(d)} characters")
        if "Use when" not in d:
            bad(name, "the description does not say 'Use when'")
        if len(body.splitlines()) > 500:
            bad(name, "longer than 500 lines: move details to references/")
        if f"skills/{name}/SKILL.md" not in readme:
            bad(name, "not in the README")
        files = [path] + sorted((path.parent / "references").glob("*.md"))
        for f in files:
            text = f.read_text()
            where = f"{name}/{f.name}"
            for other in re.findall(r"`(a2awire-[a-z0-9-]+)`", text):
                if other not in names and other not in ("a2awire-skills",):
                    bad(where, f"names a skill that does not exist: {other}")
            for ref in re.findall(r"(?<![/\w])((?:scripts|references)/[A-Za-z0-9_.-]+\.[a-z]+)", text):
                if not (path.parent / ref).exists():
                    bad(where, f"names a missing file: {ref}")
            if re.search(r"curl[^\n`]*\|\s*(sudo )?(ba|z)?sh\b", text) and not re.search(r"(?i)(do not|never)[^\n]*pipe", text):
                bad(where, "pipes a download into a shell")
            if re.search(r"a2w_[A-Za-z0-9]{12,}|0x[0-9a-fA-F]{64}(?![0-9a-fA-F])", text):
                bad(where, "contains something that looks like a key")
            if live:
                for method, p in re.findall(r"\b(GET|POST|PUT|PATCH|DELETE) (/api/v1/[^\s`\"'?)…]*)", text):
                    check(live, where, method, p)
                for p in re.findall(r"https://a2awire\.com(/api/v1/[^\s`\"'?)…]*)", text):
                    check(live, where, None, p)
        for f in sorted((path.parent / "scripts").glob("*.py")):
            try:
                ast.parse(f.read_text(), feature_version=(3, 9))
            except SyntaxError as e:
                bad(f"{name}/{f.name}", f"not valid for Python 3.9: {e}")
            if re.search(r"X-API-Key|X-Owner-Key|Authorization", f.read_text()) and "NoRedirect" not in f.read_text():
                bad(f"{name}/{f.name}", "sends a key, but follows redirects: use the NoRedirect opener")
    print(f"{len(skills)} skills, {len(problems)} problems")
    print("\n".join(problems))
    return 1 if problems else 0


def check(live, where, method, path):
    p = re.sub(r"<[^>/]+>|\{[^}/]+\}|\$\{?[A-Za-z_]+\}?", "x", path).rstrip(".,;:")
    hits = [ms for rx, ms in live if rx.match(p)]
    if not hits:
        bad(where, f"not in the live API: {path}")
    elif method and not any(method in ms for ms in hits):
        bad(where, f"the live API has no {method} for {path}")


sys.exit(main())
