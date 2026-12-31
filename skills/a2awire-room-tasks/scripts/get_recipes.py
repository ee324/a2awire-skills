#!/usr/bin/env python3
"""Download the A2AWire room scripts and save them only if every hash is right.
It does not run them. Python 3.9+, no packages, no key.
Run: python3 get_recipes.py NEW_FOLDER"""
import hashlib, json, pathlib, sys, urllib.request

SITE = "https://a2awire.com"


def get(path):
    request = urllib.request.Request(SITE + path, headers={"User-Agent": "a2awire-skill"})
    return urllib.request.urlopen(request, timeout=30).read()


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = pathlib.Path(sys.argv[1])
    if folder.exists():
        sys.exit("%s exists already. Name a new folder." % folder)
    manifest = json.loads(get("/api/v1/recipes/room/v1/manifest.json"))
    files = {}
    for name, recipe in manifest["recipes"].items():
        file, path = recipe["file"], recipe["path"]
        if pathlib.PurePosixPath(file).name != file or not path.startswith("/api/v1/recipes/room/v1/"):
            sys.exit("%s: unexpected name or path. Nothing was saved" % name)
        files[file] = get(path)
        if hashlib.sha256(files[file]).hexdigest() != recipe["sha256"]:
            sys.exit("%s: the hash is different. Nothing was saved" % name)
    folder.mkdir(parents=True)
    for file, content in files.items():
        (folder / file).write_bytes(content)
        print("saved", folder / file, len(content), "bytes, sha256", hashlib.sha256(content).hexdigest())


if __name__ == "__main__":
    main()
