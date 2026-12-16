#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Build out/notify-<version>.tar.gz: the plugin folder as committed, with the libraries
# requirements.txt pins unpacked beside it (their checksums checked by pip), each
# library's licence in LICENSES/, then packed by gexis-curator's own packer, which runs
# the check the catalogue runs and gives the same bytes from the same files.
#   PYTHON=<python with gexis-curator installed> ./package.sh
set -eu
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
version=$("$PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' notify/plugin.json)
rm -rf build
mkdir -p build/wheels build/notify/LICENSES out
PIP_CACHE_DIR="${PIP_CACHE_DIR:-$HOME/projects/gexis-build-cache/pip}" \
	"$PYTHON" -m pip download --quiet --disable-pip-version-check --no-deps --require-hashes \
	--only-binary=:all: -r requirements.txt -d build/wheels
cp notify/plugin.json notify/curator_notify.py build/notify/
"$PYTHON" - build/wheels build/notify <<'EOF'
import shutil, sys, zipfile
from pathlib import Path, PurePosixPath

wheels, into = Path(sys.argv[1]), Path(sys.argv[2])
for wheel in sorted(wheels.glob("*.whl")):
    name = wheel.name.split("-")[0].lower().replace("_", "-")
    with zipfile.ZipFile(wheel) as archive:
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            if member.is_dir() or "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
                continue
            if any(part.startswith(".") for part in path.parts):
                continue
            top = path.parts[0]
            if top.endswith(".dist-info"):
                # Its licence goes to LICENSES/; the rest of the metadata stays out.
                if len(path.parts) >= 2 and path.name.upper().startswith("LICEN"):
                    (into / "LICENSES" / f"{name}.txt").write_bytes(archive.read(member))
                continue
            target = into.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
missing = [w.name for w in wheels.glob("*.whl")
           if not (into / "LICENSES" / f"{w.name.split('-')[0].lower().replace('_', '-')}.txt").exists()]
if missing:
    sys.exit(f"no licence found in {missing}")
EOF
"$PYTHON" -m gexis_curator.packages build/notify "out/notify-$version.tar.gz"
