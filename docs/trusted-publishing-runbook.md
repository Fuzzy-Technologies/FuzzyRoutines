<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# PyPI Trusted Publishing runbook

## Security boundary

`.github/workflows/release-pypi.yml` is the only repository workflow authorized
to publish `fuzzyroutines`. It obtains a short-lived PyPI credential through
GitHub OIDC. Do not create a `PYPI_TOKEN`, copy historical Travis credentials,
or add a username or password to the workflow.

Branch pushes, manual dispatches and pull requests run build and verification
jobs only. The provenance and publish jobs require a tag push. A 2.2 release
tag must be annotated as `v2.2.N` and point to the exact commit of a successful
numbered `master` run that built and verified `2.2.N`.

## One-time GitHub configuration

An organization owner or repository administrator must configure these
controls in the GitHub web interface:

1. Create an environment named `pypi`.
2. Add the authorized release maintainers as required reviewers and prevent
   self-review when the available GitHub plan supports it.
3. Limit environment deployments to protected tags matching `v*`.
4. Create a tag ruleset targeting `v*`. Restrict tag creation to release
   maintainers and prevent tag update and deletion. Do not permit routine
   bypass of this ruleset.
5. Keep the repository or organization default workflow token permissions at
   read-only. The publish job requests only `id-token: write`; the separate
   provenance job additionally requests `attestations: write`.
6. Complete the PyPI configuration below, then create the repository variable
   `PYPI_TRUSTED_PUBLISHING_ENABLED` with the exact value `true`. Leave the
   variable absent until every other protection is verified.

The workflow also rejects lightweight tags, prerelease spellings, mismatched
package versions, and invalid tag names.
Before validation, it restores the local tag reference from `origin` because
`actions/checkout` can replace an annotated local tag with its peeled event
commit. This fetch changes no remote reference. The restored tag must be
annotated and resolve to both the event commit and checked-out `HEAD`.
Repository settings remain the authorization boundary; the workflow checks are
defence in depth.

The repository activation variable is an additional fail-closed switch, not a
substitute for required reviewers, tag protection, or PyPI's OIDC identity
binding. Removing it or setting any value other than `true` disables publishing.

## One-time PyPI configuration

An owner of the existing `fuzzyroutines` PyPI project must open **Manage →
Publishing** and register this GitHub Actions Trusted Publisher:

| PyPI field        | Required value        |
|-------------------|-----------------------|
| Owner             | `Fuzzy-Technologies`  |
| Repository        | `FuzzyRoutines`       |
| Workflow filename | `release-pypi.yml`    |
| Environment       | `pypi`                |

After a successful production release, remove any obsolete project-scoped API
tokens only after confirming they are not used by another approved workflow.
Never copy an old token into GitHub as a fallback.

## Branch builds and pull-request verification

Pushes to `develop` or `master` build numbered artifacts. To start a build
manually, select one of those branches under **Trusted PyPI release → Run
workflow**. On either branch, `N` is the run’s `github.run_number` from
`.github/workflows/release-pypi.yml`. `develop` builds `2.2.devN` and `master`
builds `2.2.N`, without an offset. Local and pull-request builds keep
`2.2.dev0`. Pull requests exercise the verification jobs for their configured
scope. Re-running the same build keeps its number. A new dispatch gets
a new number, even for the same commit.

Download `trusted-pypi-distributions` from the successful run. Match
`source-revision.txt` to the checkout and verify `SHA256SUMS`. For numbered
builds, `reproducibility.json` records the build ref, number and version.
The separate PR installation matrix uses the checkout version.

Numbered branch runs and full pull-request runs verify all of the following:

- one wheel and one source distribution built from the same source revision;
- strict package metadata checks;
- recorded and verified SHA-256 hashes;
- the full deterministic suite on CPython 3.13 and 3.14;
- clean-install import smoke for both distributions.

## Production release

1. Merge the reviewed release changes through the normal protected branch
   process. Confirm all required workflows are green for the release commit.
2. Select a successful `master` run for that commit and record its run link,
   `N`, commit and distribution hashes in the release issue.
   `master` run artifacts are retained for 90 days. If the artifact expired,
   start a fresh `master` build and use its new number.
3. After maintainer approval, check out the verified commit and push its
   annotated tag. For example, use the following commands for a successful
   `master` run numbered 123:

   ```bash
   git tag -a v2.2.123 -m "Release FuzzyRoutines 2.2.123" HEAD
   git push origin v2.2.123
   ```

4. The tag run checks that the same successful `master` attempt is still
   current after the download. It stops if a retry intervened.
   It rebuilds `2.2.N` with the original `master` run number and
   compares the wheel and source distribution bytes with that run’s
   `trusted-pypi-distributions` artifact. Review the environment deployment.
   Approve it only when the tag, package version, commit, changelog, test
   evidence, artifact names, and hashes agree.
5. After publication, record the immutable tag, workflow run, attestation,
   artifact hashes, and PyPI release URL in the release issue.

The workflow's post-publication matrix verifies the published release on both
supported interpreters. `tools/verify_pypi_release.py` uses PyPI's
[release JSON API](https://docs.pypi.org/api/json/#get-a-release) to require the
exact approved filenames, sizes and SHA-256 hashes, then downloads both files
and hashes their actual bytes. Initial release/file-list visibility is retried
for a bounded interval; a contradictory version, hash, size or yanked artifact
fails immediately. Metadata alone is not treated as byte verification.

Each matrix job then creates a fresh environment and installs the version from
`https://pypi.org/simple` with pip hash checking against the approved wheel.
The existing installed-executable verifier checks package origin, compatibility
examples, the canonical quick start, all guide snippets, nine scenarios and
benchmark entry points. Evidence is retained in
`published-pypi-verification-3.13` and `published-pypi-verification-3.14`.
These jobs require successful publication from the protected tag.
Publication is not accepted until the post-publication jobs also pass; a
failure does not automatically retry uploads, replace files or publish another
version.

Never rerun publication for an existing PyPI version. Investigate the failure
and obtain maintainer approval for a new numbered `master` build and protected
annotated tag when required.

## Incident response

If an unauthorized or incorrect tag is created, do not approve the `pypi`
environment deployment. Preserve the workflow evidence, revoke the deployment
approval if still pending, and follow the repository incident process. PyPI
releases are immutable: use yanking for a published defective release and
publish a corrected new version; never replace uploaded files.
