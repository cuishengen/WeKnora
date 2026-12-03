"""Synthetic source fixtures exercise template rendering and exact hash gates."""

import difflib
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import render_patch


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name).resolve()
        self.baseline, self.package = root / "private", root / "package"
        self.baseline.mkdir()
        (self.package / "patches").mkdir(parents=True)
        self.alias = "SyntheticOwner"
        old = ('class MemberProjection:\n'
               '    def wechat_members(self):\n'
               '        owner = {}\n'
               '        if owner["name"] != "SyntheticOwner" or owner["wecom"] != "SyntheticOwner":\n'
               '            raise PermissionError()\n'
               '        return []\n').encode()
        new = old.replace(b'        if owner["name"]', b'        if True:\n            if owner["name"]').replace(
            b'            raise PermissionError()', b'                raise PermissionError()')
        self.before = {"server.py": b"VALUE = 0\n", "status_service.py": old,
                       "anythingllm_client.py": b"ENABLED = False\n"}
        self.after = {"server.py": b"VALUE = 1\n", "status_service.py": new,
                      "anythingllm_client.py": b"ENABLED = True\n"}
        pieces = []
        for name in sorted(self.before):
            (self.baseline / name).write_bytes(self.before[name])
            pieces.append("diff --git a/" + name + " b/" + name + "\n")
            pieces.extend(difflib.unified_diff(self.before[name].decode().splitlines(keepends=True),
                self.after[name].decode().splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name, n=0))
        self.rendered = "".join(pieces).encode()
        self.template = self.rendered.replace(json.dumps(self.alias).encode(), render_patch.TOKEN.encode())
        self.assertEqual(self.template.count(render_patch.TOKEN.encode()), 4)
        (self.package / "patches/identity-administration.patch.in").write_bytes(self.template)
        self.manifest = {"patched_files": [{"path": name, "before_sha256": digest(self.before[name]),
                         "after_sha256": digest(self.after[name])} for name in sorted(self.before)],
                         "patch": {"path": "patches/identity-administration.patch.in", "context_lines": 0,
                                   "placeholder_count": 4, "sha256": digest(self.template),
                                   "rendered_sha256": digest(self.rendered)}}
        self.save_manifest()

    def save_manifest(self):
        (self.package / "source-manifest.json").write_bytes(json.dumps(self.manifest).encode())

    def test_valid_template_restores_exact_after_bytes_without_executing_private_source(self):
        raw, proof = render_patch.render(self.baseline, self.package)
        self.assertEqual(raw, self.rendered)
        self.assertEqual(proof["verified_after_sha256"], {name: digest(value) for name, value in self.after.items()})
        self.assertFalse(proof["private_baseline_executed"])
        self.assertNotIn(self.alias, json.dumps(proof))
        self.assertEqual((self.baseline / "status_service.py").read_bytes(), self.before["status_service.py"])

    def test_wrong_baseline_is_rejected_before_ast_or_git(self):
        (self.baseline / "status_service.py").write_bytes(self.before["status_service.py"] + b"\n")
        with patch.object(render_patch, "legacy_literal") as extract, patch.object(render_patch.subprocess, "run") as git:
            with self.assertRaisesRegex(ValueError, "baseline-preimage-rejected"):
                render_patch.render(self.baseline, self.package)
            extract.assert_not_called()
            git.assert_not_called()

    def test_placeholder_count_is_fixed_even_if_template_digest_was_updated(self):
        modified = self.template + render_patch.TOKEN.encode()
        (self.package / "patches/identity-administration.patch.in").write_bytes(modified)
        self.manifest["patch"]["sha256"] = digest(modified)
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "template-placeholder-count-rejected"):
            render_patch.render(self.baseline, self.package)

    def test_matching_baseline_hash_does_not_bypass_ast_identity_shape(self):
        altered = self.before["status_service.py"].replace(b'owner["wecom"]', b'owner["other"]')
        (self.baseline / "status_service.py").write_bytes(altered)
        next(row for row in self.manifest["patched_files"] if row["path"] == "status_service.py")["before_sha256"] = digest(altered)
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "legacy-identity-shape-rejected"):
            render_patch.render(self.baseline, self.package)

    def test_complete_rendered_patch_digest_is_checked_before_git(self):
        self.manifest["patch"]["rendered_sha256"] = "0" * 64
        self.save_manifest()
        with patch.object(render_patch.subprocess, "run") as git:
            with self.assertRaisesRegex(ValueError, "rendered-patch-hash-rejected"):
                render_patch.render(self.baseline, self.package)
            git.assert_not_called()

    def test_every_after_digest_is_checked(self):
        self.manifest["patched_files"][0]["after_sha256"] = "0" * 64
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "patched-source-hash-rejected"):
            render_patch.render(self.baseline, self.package)


if __name__ == "__main__":
    unittest.main()
