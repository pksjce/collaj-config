#!/usr/bin/env python3
"""
Publish a Jodu template bundle (.jodutemplate.zip) into this collaj-config repo.

Usage:
    scripts/publish-template.py <path-to-zip> [--id <template-id>] [--name <display-name>]

What it does:
    1. Unzips the bundle into templates/<id>/ (creating that directory).
    2. Confirms the bundle contains recipe.json (+ optional thumbnail.png and images/).
    3. Reads the recipe to derive name/page-count if --name isn't given.
    4. Creates templates/manifest.json if missing, then appends or updates the
       entry for this template.

After running this you still need to `git add templates/ && git commit && git push`.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"
MANIFEST_PATH = TEMPLATES_DIR / "manifest.json"
DEFAULT_BASE_URL = "https://raw.githubusercontent.com/pksjce/collaj-config/main"
MANIFEST_VERSION = 1


def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "template"


def derive_template_id(zip_path: Path, override: str | None) -> str:
    if override:
        return slugify(override)
    stem = zip_path.name
    for suffix in (".jodutemplate.zip", ".zip"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return slugify(stem)


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        with MANIFEST_PATH.open() as f:
            data = json.load(f)
        data.setdefault("version", MANIFEST_VERSION)
        data.setdefault("baseURL", DEFAULT_BASE_URL)
        data.setdefault("templates", [])
        return data
    return {"version": MANIFEST_VERSION, "baseURL": DEFAULT_BASE_URL, "templates": []}


def save_manifest(manifest: dict) -> None:
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    with MANIFEST_PATH.open("w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")


def upsert_entry(manifest: dict, entry: dict) -> str:
    templates = manifest.setdefault("templates", [])
    for i, existing in enumerate(templates):
        if existing.get("id") == entry["id"]:
            templates[i] = entry
            return "updated"
    templates.append(entry)
    return "added"


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish a Jodu template bundle.")
    parser.add_argument("zip", type=Path, help="Path to the .jodutemplate.zip bundle")
    parser.add_argument("--id", dest="template_id", help="Override the template id")
    parser.add_argument("--name", help="Override the display name")
    args = parser.parse_args()

    if not args.zip.is_file():
        print(f"error: zip not found: {args.zip}", file=sys.stderr)
        return 1

    template_id = derive_template_id(args.zip, args.template_id)
    dest_dir = TEMPLATES_DIR / template_id
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True)

    with zipfile.ZipFile(args.zip) as zf:
        # The bundle's top-level directory is a single folder named after the
        # template's slug; flatten that one level when extracting so files land
        # directly under templates/<id>/.
        members = zf.namelist()
        top_levels = {m.split("/", 1)[0] for m in members if m and not m.startswith("__MACOSX")}
        flatten_prefix: str | None = None
        if len(top_levels) == 1:
            only = next(iter(top_levels))
            if any(m.startswith(f"{only}/") for m in members):
                flatten_prefix = f"{only}/"
        for member in members:
            if member.startswith("__MACOSX") or member.endswith("/"):
                continue
            rel = member[len(flatten_prefix):] if flatten_prefix and member.startswith(flatten_prefix) else member
            if not rel:
                continue
            out_path = dest_dir / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, out_path.open("wb") as dst:
                shutil.copyfileobj(src, dst)

    recipe_path = dest_dir / "recipe.json"
    if not recipe_path.is_file():
        print(f"error: bundle missing recipe.json at {recipe_path}", file=sys.stderr)
        return 1

    with recipe_path.open() as f:
        recipe = json.load(f)
    name = args.name or recipe.get("name") or template_id
    page_count = recipe.get("pageCount") or 1

    has_thumbnail = (dest_dir / "thumbnail.png").is_file()
    if not has_thumbnail:
        print("warning: bundle has no thumbnail.png — template list will fall back to a placeholder", file=sys.stderr)

    entry = {
        "id": template_id,
        "name": name,
        "recipeFile": f"templates/{template_id}/recipe.json",
        "thumbnailFile": f"templates/{template_id}/thumbnail.png",
        "pageCount": page_count,
    }

    manifest = load_manifest()
    action = upsert_entry(manifest, entry)
    save_manifest(manifest)

    print(f"{action} template '{template_id}' (name='{name}', pageCount={page_count})")
    print(f"  files: {dest_dir.relative_to(REPO_ROOT)}/")
    print(f"  manifest: {MANIFEST_PATH.relative_to(REPO_ROOT)}")
    print("next: git add templates/ && git commit && git push")
    return 0


if __name__ == "__main__":
    sys.exit(main())
