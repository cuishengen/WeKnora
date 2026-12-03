# Identity administration overlay

This optional overlay adds explicit employee administration grants to an existing company identity bridge. It keeps personal account ownership separate from delegated administration and preserves each employee's existing platform account.

The package contains only reusable source changes, a generic policy module, synthetic configuration examples and policy tests. It does not contain a complete bridge installation or deployment tooling. The unchanged private baseline contains installation-specific identity data and must remain in an internally controlled source archive.

## Source and application

`source-manifest.json` pins the exact before/after SHA-256 for `server.py`, `status_service.py` and `anythingllm_client.py`. The published patch is a **zero-context template**. Four fixed placeholders stand in for a legacy account literal carried by the indentation changes; unchanged private identity constants and the actual legacy account are excluded.

`render_patch.py` verifies all three baseline hashes, parses the approved status source with AST, extracts the two matching legacy account comparisons without importing or executing that source, and replaces exactly four placeholders. It checks the complete rendered-patch hash, applies it only to temporary copies using `git apply --unidiff-zero`, and verifies all three after hashes before writing an output file.

With Python 3.9+ and Git available, render into a **private location outside this package**, then apply to the private source checkout:

```text
python /path/to/render_patch.py --baseline-dir /private/bridge-source --output /private/identity-administration.patch
git apply --check --unidiff-zero /private/identity-administration.patch
git apply --unidiff-zero /private/identity-administration.patch
```

The rendered output contains the private legacy account literal: do not add it to Git or copy it back into this package. The renderer rejects existing output files and output paths inside the package. After applying, verify the three actual result hashes against the manifest. Copy `administrator_policy.py` alongside the patched runtime modules and verify its hash too. Do not apply the overlay to an arbitrary newer baseline or use a patch-fuzz override. For an upgrade, review and regenerate the changes against the newly approved private baseline and repeat the relevant permission checks.

The bridge and status service must use the same policy version. The status service needs read-only access to `/app/administrator_policy.py` and the private `/config/administrators.json` file in addition to its existing runtime dependencies. Source application alone does not change a running service.

## Configuration and behavior

`examples/bridge-administrators.fragment.json` illustrates the bridge's optional top-level `administrators` array. `examples/status-administrators.example.json` illustrates the same array as the status service's standalone file. Every example identity is synthetic. Replace the example issuer and identifiers only in private configuration, using verified employee identities from the existing identity authority; do not publish the real list.

Each entry is an exact `(issuer, sub, wecom_id)` triple. The subject must be a canonical UUID and the issuer must match the runtime issuer. Account matching is case-sensitive. Duplicate identities/accounts, unknown fields and malformed entries are rejected. An absent optional list grants no additional delegates; an invalid present list fails closed. Restart or reload the affected services through the installation's existing controlled process after a private configuration change.

Delegation enables the portal's administration entry, signed administration groups for the two existing Wiki adapters, and the authorized association-status view. Existing personal `owner()` behavior and the original owner's platform identity remain separate. Live employee status, request authentication and revocation checks still apply.

For a delegated employee without an existing AnythingLLM binding, the bridge may create that employee's own initial admin account. Existing bindings and manually edited platform roles are preserved on subsequent logins. The client also supports a separate explicit role-only update with identity/preimage checks and readback; the overlay does not automatically grant or revoke native platform roles for existing users. Do not distribute a shared platform API key or the owner's login to employees.

Remove a delegate from both private policy locations to revoke the bridge-specific grant. Native platform roles previously granted through their own administration interfaces require separate revocation. No database migration, password reset, account merge or source-document change is part of this overlay.

## Local checks

From this package directory:

```text
python -B -m unittest discover -s tests -v
```

The policy and renderer tests use synthetic identities and temporary source fixtures with no network or credentials. Renderer tests require Git and cover valid reconstruction, incorrect baselines, placeholder limits and hash mismatches. Runtime API behavior, current employee status, mounts and individual administrator logins require the installation's separate controlled validation; they are not exercised by these standalone tests.
