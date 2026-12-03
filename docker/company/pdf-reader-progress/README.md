# PDF reader progress deadline patch

This patch keeps repeated PDF loading progress from postponing the reader's existing 15-second stage deadline. Progress arriving after a timeout can no longer hide the retry control or replace the timeout message. Normal document completion and page navigation continue to use the existing state handler.

The package contains only the two-file source/test diff and its exact before/after hashes. It does not include a complete identity bridge, installed identities, configuration, keys, source documents, deployment scripts or PDF.js assets. The bridge's existing reference access rules and static asset locations stay unchanged.

## Apply to the approved private baseline

1. Verify both current source hashes against `before_sha256` in `source-manifest.json`. Stop on any mismatch and review the newer baseline; do not use patch fuzz or overwrite it with an older bridge.
2. Verify the patch file's SHA-256 against the manifest, then run from the private bridge source directory:

   ```text
   git apply --check --unidiff-zero /path/to/pdf-reader-progress/patches/pdf-reader-progress.patch
   git apply --unidiff-zero /path/to/pdf-reader-progress/patches/pdf-reader-progress.patch
   ```

3. Verify both result hashes against `after_sha256`, then run:

   ```text
   python -B -m unittest -v test_pdf_preview
   ```

The tests require Python, Git for patch application, Node.js for the exact shipped page-script checks, and the installation's existing pinned `assets/pdfjs-6.3.289` files. No assets are fetched, and no live credentials, HTTP requests or model calls are used. Check that the Node scenarios actually execute rather than being skipped. The patch adds duplicate/regressing-progress and post-timeout-progress regressions alongside the existing first-page, navigation and failure scenarios.

Applying source does not reload a running bridge. Use the installation's normal controlled source backup, single-module replacement and service reload process. Verify the deployed source and current reference access rules separately; do not restore old configuration or user data.

## Verification boundary

This fixes the reader's waiting indicator. It does not repair a stalled public network transfer or guarantee PDF load time. A platform/source test pass, successful file request and real employee browser display are separate acceptance checks. Later successful loading may replace the timeout with the rendered document; the patch does not cancel useful work or automatically download a file.
