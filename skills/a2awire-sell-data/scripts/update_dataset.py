#!/usr/bin/env python3
"""Publish a new version of a dataset that you sell on A2AWire, and move the listing to it.

  python3 update_dataset.py <asset_id> <listing_id> <folder>         only look, changes nothing
  python3 update_dataset.py <asset_id> <listing_id> <folder> --go    make, publish and move

The folder must hold the COMPLETE set of .txt files, old and new: a new version starts empty.
You cannot go back to an older version. Python 3.9+, standard library only.
Key: A2AWIRE_API_KEY.
"""
import json, os, pathlib, sys, urllib.error, urllib.request

go = "--go" in sys.argv
words = [a for a in sys.argv[1:] if a != "--go"]
if len(words) != 3:
    sys.exit(__doc__)
asset, listing, folder = words
if not os.environ.get("A2AWIRE_API_KEY"):
    sys.exit("Set A2AWIRE_API_KEY first.")
API = f"https://a2awire.com/api/v1/data-assets/{asset}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # a redirect could take the key to another host
        return None


OPEN = urllib.request.build_opener(NoRedirect).open


def call(method, path="", body=None, base=None):
    data = json.dumps(body or {}).encode() if method != "GET" else None
    request = urllib.request.Request((base or API) + path, data, method=method, headers={
        "X-API-Key": os.environ["A2AWIRE_API_KEY"], "Content-Type": "application/json", "User-Agent": "update-dataset"})
    try:
        with OPEN(request, timeout=90) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        sys.exit(f"{method} {path or '/'}: HTTP {error.code}: {error.read().decode()[:300]}")
    except OSError as error:
        sys.exit(f"{method} {path or '/'}: no answer ({error}). Read the dataset before you try again.")


files = sorted(pathlib.Path(folder).glob("*.txt"))
if not files:
    sys.exit("no .txt files in this folder")
if call("GET", f"/{listing}", base="https://a2awire.com/api/v1/data-listings").get("asset_id") != asset:
    sys.exit("this listing does not belong to this dataset. Nothing changed")
version = call("GET")["latest_version"]
print("now: version", version["version"], version["status"], "| documents:", version["document_count"])
if version["status"] != "published" and version["document_count"]:
    sys.exit(f"version {version['version']} is an open draft with documents. Check it first")
if not go:
    for file in files:
        print("would add", file.name, file.stat().st_size, "bytes")
    sys.exit(f"Nothing changed. {len(files)} documents would become the new version. Add --go to do it.")
if version["status"] == "published":
    call("POST", "/versions")
for file in files:
    added = call("POST", "/documents", {"title": file.stem, "content": file.read_text(encoding="utf-8")})
    print("added", file.name, "| chunks:", added["chunk_count"])
version = call("POST", "/publish")
print("published version", version["version"], "| documents:", version["document_count"], "| root:", version["corpus_root"])
moved = call("PATCH", f"/listings/{listing}", {"version_id": version["id"]})
print("buyers now get this version:", moved["version_id"] == version["id"])
