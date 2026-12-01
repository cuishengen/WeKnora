#!/usr/bin/env bash
set -euo pipefail

# Run as root in a disposable app runtime container, without Docker sockets or
# production data mounts. All writes below stay inside this test's mktemp dir.
if [ "$(uname -s)" != "Linux" ] || [ "$(id -u)" -ne 0 ]; then
    echo "ownership tests require a Linux app runtime container running as root" >&2
    exit 1
fi
if [ -e /var/run/docker.sock ] || [ -L /var/run/docker.sock ] ||
    [ -n "${DOCKER_HOST:-}" ]; then
    echo "ownership tests must run without a Docker socket or DOCKER_HOST" >&2
    exit 1
fi
for tool in gosu python3 find chown; do
    command -v "$tool" >/dev/null
done
id appuser >/dev/null

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=docker-entrypoint.sh
source "$SCRIPT_DIR/docker-entrypoint.sh"

TEST_DIR="$(mktemp -d)"
trap 'rm -rf -- "$TEST_DIR"' EXIT

python3 - "$TEST_DIR" <<'PY'
import json
import os
import pathlib
import pwd
import stat
import sys

# Refuse an accidental run with a writable production-data mount attached.
for line in pathlib.Path("/proc/self/mountinfo").read_text().splitlines():
    fields = line.split()
    mountpoint = fields[4]
    if (mountpoint == "/data" or mountpoint.startswith("/data/")) and "rw" in fields[5].split(","):
        raise SystemExit("ownership tests must run without writable /data mounts")

root = pathlib.Path(sys.argv[1])
fixture = root / "fixture"
appuser = pwd.getpwnam("appuser")
uid, gid = appuser.pw_uid, appuser.pw_gid
wrong_gid = 0 if gid != 0 else 1
fixture.mkdir(mode=0o750)
directories = {
    "root owned dir": (0, wrong_gid, 0o751),
    "wrong group dir": (uid, wrong_gid, 0o710),
    "already owned dir": (uid, gid, 0o750),
}
for name, (owner, group, mode) in directories.items():
    path = fixture / name
    path.mkdir()
    path.chmod(mode)
    os.chown(path, owner, group)
files = {
    "root owned dir/file with spaces.txt": (0, wrong_gid, 0o640),
    "wrong group dir/group only.txt": (uid, wrong_gid, 0o600),
    "already owned dir/unchanged.txt": (uid, gid, 0o644),
}
for name, (owner, group, mode) in files.items():
    path = fixture / name
    path.write_bytes(("preserve content: " + name + "\n").encode())
    path.chmod(mode)
    os.chown(path, owner, group)
outside = root / "outside target.txt"
outside.write_bytes(b"outside target must remain untouched\n")
os.chown(outside, 0, 0)
outside.chmod(0o600)
(fixture / "outside link with spaces").symlink_to(outside)

expected = {}
for path in [fixture, *sorted(fixture.rglob("*")), outside]:
    info = path.lstat()
    entry = {"mode": stat.S_IMODE(info.st_mode), "mtime_ns": info.st_mtime_ns}
    if stat.S_ISREG(info.st_mode):
        entry["content"] = path.read_bytes().hex()
    elif stat.S_ISLNK(info.st_mode):
        entry["target"] = os.readlink(path)
    if path == outside:
        entry.update(uid=info.st_uid, gid=info.st_gid, ctime_ns=info.st_ctime_ns)
    expected[str(path.relative_to(root))] = entry
(root / "expected.json").write_text(json.dumps(expected))
PY

(
    MOUNT_DIRS=("$TEST_DIR/fixture")
    main /bin/true
)

python3 - "$TEST_DIR" <<'PY'
import json
import os
import pathlib
import pwd
import stat
import sys
import time

root = pathlib.Path(sys.argv[1])
appuser = pwd.getpwnam("appuser")
expected = json.loads((root / "expected.json").read_text())
ctimes = {}
for name, entry in expected.items():
    path = root / name
    info = path.lstat()
    want_owner = (entry["uid"], entry["gid"]) if "uid" in entry else (appuser.pw_uid, appuser.pw_gid)
    assert (info.st_uid, info.st_gid) == want_owner, f"incorrect ownership: {name}"
    assert stat.S_IMODE(info.st_mode) == entry["mode"], f"mode changed: {name}"
    assert info.st_mtime_ns == entry["mtime_ns"], f"mtime changed: {name}"
    if "content" in entry:
        assert path.read_bytes().hex() == entry["content"], f"content changed: {name}"
    if "target" in entry:
        assert os.readlink(path) == entry["target"], f"symlink changed: {name}"
    if "ctime_ns" in entry:
        assert info.st_ctime_ns == entry["ctime_ns"], f"outside target metadata changed: {name}"
    ctimes[name] = info.st_ctime_ns
(root / "ctimes.json").write_text(json.dumps(ctimes))
# Ensure a redundant chown on the second run cannot hide in the same clock tick.
time.sleep(0.02)
PY

(
    MOUNT_DIRS=("$TEST_DIR/fixture")
    main /bin/true
)

python3 - "$TEST_DIR" <<'PY'
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
ctimes = json.loads((root / "ctimes.json").read_text())
for name, ctime_ns in ctimes.items():
    assert (root / name).lstat().st_ctime_ns == ctime_ns, f"second start rewrote ownership metadata: {name}"
PY

echo "docker-entrypoint ownership tests: PASS"
