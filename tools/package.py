# SPDX-License-Identifier: EUPL-1.2
"""Build a reproducible installation archive from an explicit list of runtime files."""

import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = "custom_components/oepv_planer"
FILES = (
    f"{COMPONENT}/LICENSE",
    f"{COMPONENT}/www/oepv-planer-card.js",
    *(
        f"{COMPONENT}/{name}"
        for name in (
            "__init__.py",
            "config_flow.py",
            "model.py",
            "service.py",
            "manifest.json",
            "translations/de.json",
            "translations/en.json",
        )
    ),
)


def build():
    """Never include local settings, developer environments or test output."""
    data = {}
    for name in FILES:
        path = ROOT / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing file or unexpected link: {name}")
        data[name] = path.read_bytes()
        if name.endswith(".json"):
            json.loads(data[name])
    version = json.loads(data[f"{COMPONENT}/manifest.json"])["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid version")
    if f'VERSION = "{version}"'.encode() not in data[f"{COMPONENT}/service.py"]:
        raise ValueError("User-Agent and manifest versions differ")
    licence = data[f"{COMPONENT}/LICENSE"]
    if licence != (ROOT / "LICENSE").read_bytes():
        raise ValueError("Component and repository licences differ")
    if b"EUROPEAN UNION PUBLIC LICENCE v. 1.2" not in licence:
        raise ValueError("Missing EUPL licence")
    output = ROOT / "dist" / f"OEPV-Planer-{version}.zip"
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w") as archive:
        for name, content in data.items():
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED)
    with ZipFile(output) as archive:
        if archive.namelist() != list(FILES) or any(
            archive.read(name) != content for name, content in data.items()
        ):
            raise ValueError("Archive verification failed")
    return output


if __name__ == "__main__":
    print(build().relative_to(ROOT))
