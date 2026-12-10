#!/usr/bin/env python3

import argparse
import html
import json
import re
from pathlib import Path


def project_name(wheel_name):
    if not wheel_name.endswith(".whl"):
        raise ValueError(f"Not a wheel filename: {wheel_name}")
    distribution = wheel_name.split("-", 1)[0]
    return re.sub(r"[-_.]+", "-", distribution).lower()


def read_wheels(assets_path):
    with open(assets_path, encoding="utf-8") as assets_file:
        assets = json.load(assets_file)["assets"]

    wheels = {}
    for asset in assets:
        name = asset["name"]
        if not name.endswith(".whl"):
            continue

        digest = asset.get("digest", "")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError(f"Missing or invalid SHA-256 digest for {name}")

        url = asset.get("url") or asset.get("browser_download_url")
        if not url:
            raise ValueError(f"Missing download URL for {name}")
        wheels.setdefault(project_name(name), []).append(
            (name, url, digest.removeprefix("sha256:"))
        )

    if not wheels:
        raise ValueError("No wheel assets found in release metadata")

    return wheels


def write_index(output_dir, wheels):
    output_dir.mkdir(parents=True, exist_ok=True)
    projects = sorted(wheels)

    for project in projects:
        project_dir = output_dir / project
        project_dir.mkdir(parents=True, exist_ok=True)
        links = []
        for name, url, digest in sorted(wheels[project]):
            href = html.escape(f"{url}#sha256={digest}", quote=True)
            label = html.escape(name)
            links.append(f'    <a href="{href}">{label}</a><br/>')

        page = (
            "<!DOCTYPE html>\n"
            f"<html><head><title>Links for {html.escape(project)}</title></head>\n"
            "<body>\n"
            f"  <h1>Links for {html.escape(project)}</h1>\n"
            + "\n".join(links)
            + "\n</body></html>\n"
        )
        (project_dir / "index.html").write_text(page, encoding="utf-8")

    project_links = "\n".join(
        f'    <a href="{html.escape(project)}/">{html.escape(project)}</a><br/>'
        for project in projects
    )
    index = (
        "<!DOCTYPE html>\n"
        "<html><head><title>Vithon Simple Index</title></head>\n"
        "<body>\n"
        "  <h1>Vithon Android ARM64 Wheels</h1>\n"
        f"{project_links}\n"
        "</body></html>\n"
    )
    (output_dir / "index.html").write_text(index, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Generate a PEP 503 simple index from GitHub release assets."
    )
    parser.add_argument("--release-assets", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    write_index(args.output_dir, read_wheels(args.release_assets))


if __name__ == "__main__":
    main()
