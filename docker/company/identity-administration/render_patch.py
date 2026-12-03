"""Render and verify an overlay using only an exact private source baseline.

Private Python is parsed with AST and never imported or executed. The output
contains a private legacy account literal and must remain outside this package.
"""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


TOKEN = "__PRIVATE_LEGACY_OWNER_LITERAL__"
TOKEN_COUNT = 4
NAMES = {"server.py", "status_service.py", "anythingllm_client.py"}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def legacy_literal(status_source):
    tree = ast.parse(status_source)
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MemberProjection"]
    require(len(classes) == 1, "legacy-class-rejected")
    methods = [node for node in classes[0].body if isinstance(node, ast.FunctionDef) and node.name == "wechat_members"]
    require(len(methods) == 1, "legacy-method-rejected")
    found = {"name": [], "wecom": []}
    for node in ast.walk(methods[0]):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], ast.NotEq):
            continue
        left = node.left
        if not isinstance(left, ast.Subscript) or not isinstance(left.value, ast.Name) or left.value.id != "owner":
            continue
        if not isinstance(left.slice, ast.Constant) or left.slice.value not in found:
            continue
        value = node.comparators[0]
        require(isinstance(value, ast.Constant) and isinstance(value.value, str), "legacy-literal-rejected")
        found[left.slice.value].append(value.value)
    require(all(len(values) == 1 for values in found.values()) and found["name"] == found["wecom"],
            "legacy-identity-shape-rejected")
    value = found["name"][0]
    require(1 <= len(value) <= 256 and TOKEN not in value
            and not any(char.isspace() or ord(char) < 32 for char in value), "legacy-account-rejected")
    return json.dumps(value, ensure_ascii=True)


def render(baseline_dir, package_dir):
    manifest = json.loads((package_dir / "source-manifest.json").read_bytes())
    rows = manifest["patched_files"]
    require(len(rows) == 3 and {row["path"] for row in rows} == NAMES, "source-allowlist-rejected")
    baseline = {}
    for row in rows:
        path = baseline_dir / row["path"]
        require(path.is_file() and not path.is_symlink() and path.resolve() == path, "source-path-rejected")
        raw = path.read_bytes()
        require(sha256(raw) == row["before_sha256"], "baseline-preimage-rejected")
        baseline[row["path"]] = raw
    patch = manifest["patch"]
    require(patch["path"] == "patches/identity-administration.patch.in"
            and patch["context_lines"] == 0 and patch["placeholder_count"] == TOKEN_COUNT, "template-shape-rejected")
    template = (package_dir / patch["path"]).read_bytes()
    require(sha256(template) == patch["sha256"], "template-hash-rejected")
    text = template.decode("utf-8")
    require(text.count(TOKEN) == TOKEN_COUNT, "template-placeholder-count-rejected")
    rendered = text.replace(TOKEN, legacy_literal(baseline["status_service.py"])).encode("utf-8")
    require(TOKEN.encode() not in rendered and sha256(rendered) == patch["rendered_sha256"], "rendered-patch-hash-rejected")
    require(not any(line.startswith(b" ") for line in rendered.splitlines()), "patch-context-rejected")
    results = {}
    with tempfile.TemporaryDirectory(prefix="identity-overlay-verify-") as directory:
        temporary = Path(directory)
        for name, raw in baseline.items():
            (temporary / name).write_bytes(raw)
        candidate = temporary / "rendered.patch"
        candidate.write_bytes(rendered)
        for flags in (("--check", "--unidiff-zero"), ("--unidiff-zero",)):
            subprocess.run(["git", "-c", "core.autocrlf=false", "apply", *flags, str(candidate)],
                           cwd=temporary, check=True, capture_output=True)
        for row in rows:
            raw = (temporary / row["path"]).read_bytes()
            require(sha256(raw) == row["after_sha256"], "patched-source-hash-rejected")
            ast.parse(raw)
            results[row["path"]] = row["after_sha256"]
    return rendered, {"success": True, "rendered_patch_sha256": sha256(rendered),
                      "verified_after_sha256": results, "private_baseline_executed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        package = Path(__file__).resolve().parent
        baseline, output = args.baseline_dir.resolve(), args.output.absolute()
        require(output.resolve() == output and not output.is_relative_to(package)
                and output.parent.is_dir(), "private-output-path-rejected")
        raw, proof = render(baseline, package)
        descriptor = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            if hasattr(os, "fchmod"):
                os.fchmod(stream.fileno(), 0o600)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        print(json.dumps(proof, sort_keys=True))
        return 0
    except Exception:
        print(json.dumps({"success": False, "error_code": "overlay-render-or-verification-rejected"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
