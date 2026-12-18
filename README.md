# caddy-cerberus

A standalone Nix flake for Caddy with the [SJTUG Cerberus](https://github.com/SJTUG/cerberus)
proof-of-work protection plugin. It consumes **`pkgs.caddy.withPlugins`** from
nixpkgs: no nixpkgs fork, custom Caddy derivation, or runtime `caddy add-package`.

<!-- BEGIN GENERATED PINS -->
| Component | Pin |
| --- | --- |
| Package release | `v1.2.0` |
| Supported system | `x86_64-linux` |
| Caddy | `2.11.9` |
| Cerberus | `v0.6.0` |
| nixpkgs | `4fe25e12eb9f4c744966dd3de5a05246cf098601` |

[cerberus-example]: https://github.com/SJTUG/cerberus/blob/v0.6.0/Caddyfile
<!-- END GENERATED PINS -->

The Go module uses the canonical lowercase path
`github.com/sjtug/cerberus` at the version pinned above, even though the
organization is styled SJTUG.
This release includes its generated web assets; no frontend build is needed.
Both `packages.x86_64-linux.caddy-cerberus` and the default package provide the
custom `caddy` executable.

The Nix store output is named `/nix/store/<hash>-caddy-cerberus-<packageVersion>`.
`packageVersion` in `flake.nix` is the package release version without the `v`
prefix; the updater maintains it alongside the generated release information
above. The hash prefix is required by Nix. The derivation's `version` and
`caddy version` still identify **upstream Caddy**, not this package release:
nixpkgs uses that version to select Caddy's source and inject its runtime version.
The package release version is available separately with
`nix eval --raw .#caddy-cerberus.packageVersion`.
It is stored in the flake rather than inferred from Git tags at evaluation time,
so a checkout, a commit-pinned flake, and a release tag produce the same package
for the same source. Existing release tags and cached store paths are unchanged;
use a revision containing this naming change to get the new name.

## Local build and verification

Install Nix and enable flakes in `~/.config/nix/nix.conf` (or `/etc/nix/nix.conf`):

```ini
experimental-features = nix-command flakes
```

To download prebuilt packages when available, first [configure the binary cache](#binary-cache).
Then, from this repository:

```bash
nix flake check
nix build
./result/bin/caddy version
./result/bin/caddy list-modules | grep -i cerberus
```

The named package can also be built with `nix build .#caddy-cerberus`.
The version must match the Caddy pin in the table above. nixpkgs supplies a
custom version prefix, so the version may appear twice, with an optional `v`.
Module output must include:

```text
cerberus
http.handlers.cerberus
http.handlers.cerberus_endpoint
```

`nix flake check` runs the binary and checks both HTTP handlers and the exact
Caddy/Cerberus module versions in `caddy build-info`, not just the displayed
version prefix. nixpkgs' own plugin installation checks remain enabled.
A missing module or unexpected version fails the check and CI.

The additional `checks.x86_64-linux.runtime` check validates and starts
[`examples/Caddyfile`](examples/Caddyfile) on loopback, then checks:

- `/healthz` stays public and returns exactly `ok`.
- An unauthenticated protected request gets the Cerberus HTML challenge and
  `X-Cerberus-Status: CHALLENGE`, never the origin response.
- The challenge page's embedded CSS is available through the Cerberus endpoint.
- An empty verification POST is rejected with HTTP 400 and `FAIL`, without an
  approval cookie; using GET on the verification endpoint returns HTTP 404.

The pinned Cerberus returns **HTTP 200** for a challenge, so checking only the status
code is insufficient. This smoke test does not solve proof-of-work or exercise
browser JavaScript; the successful approval flow is part of the deployment
rehearsal below. It uses temporary state, bounded requests, and process cleanup;
no TLS, external upstream, or runtime network downloads are needed.

Run just this check with `nix build .#checks.x86_64-linux.runtime`.

## Production installation

On an `x86_64-linux` server with Nix and flakes enabled, first
[configure the binary cache](#binary-cache), then install:

```bash
nix profile install github:tywzoj/caddy-cerberus
caddy version
caddy list-modules | grep -i cerberus
```

On newer Nix versions, `nix profile add` is the preferred spelling of
`nix profile install`.
Ensure the installing user's Nix profile `bin` directory is on `PATH`; use
`command -v caddy` to confirm that an older system installation is not selected.
Remove any conflicting plain Caddy package from that profile first.

For reproducible deployments, select a reviewed release tag or full commit
rather than implicitly following the default branch:

<!-- BEGIN GENERATED INSTALL -->
```bash
nix profile install github:tywzoj/caddy-cerberus/v1.2.0
```
<!-- END GENERATED INSTALL -->

The command tracks the package release in the table above. Before deploying,
confirm that its Release workflow has completed; an update commit can appear
on `main` before publication finishes.
Profile installation does not create or restart a system service. Point your
existing service at the chosen profile's `bin/caddy`, preserve its state/data
directories, and restart it deliberately after validating your Caddyfile.
Cerberus is compiled in but not enabled automatically; configure its endpoint
and middleware following the [pinned upstream example][cerberus-example].

The server does not need Go, Node.js, or xcaddy installed, and must not use
`caddy add-package` or `caddy upgrade` to modify the immutable Nix binary.
Without a configured cache containing this package, Nix may build it locally
and fetch build tools into the Nix store automatically. Use a populated binary
cache if the server must only download prebuilt binaries.

### systemd deployment example

[`examples/caddy-cerberus.service`](examples/caddy-cerberus.service) is for a
non-NixOS `x86_64-linux` systemd host with multi-user Nix. It uses a dedicated,
root-managed **build profile**, separate from users' `nix profile` installations.
Do not manage this dedicated profile with `nix profile install/remove`.

First configure the public cache as described below. Choose an actual reviewed
release tag or full commit, and install without allowing local or remote builds:

```bash
REV='<reviewed-tag-or-full-commit>'
sudo nix build "github:tywzoj/caddy-cerberus/$REV" \
  --profile /nix/var/nix/profiles/caddy-cerberus --no-link \
  --option max-jobs 0 --option builders "" --option fallback false
```

A cache miss fails rather than compiling on the server. Evaluation may still
download the locked nixpkgs source. If intentionally building locally instead,
omit the three `--option` arguments.

From a checkout of that same revision, provision the service and configuration
(reuse an existing `caddy` user only after checking it has a `caddy` group):

```bash
getent passwd caddy || sudo useradd --system --user-group \
  --home-dir /var/lib/caddy-cerberus --shell /usr/sbin/nologin caddy
sudo install -d -o root -g caddy -m 0750 /etc/caddy-cerberus
sudo install -d -o caddy -g caddy -m 0700 /var/lib/caddy-cerberus
sudo install -o root -g caddy -m 0640 examples/Caddyfile /etc/caddy-cerberus/Caddyfile
sudo install -o root -g root -m 0644 examples/caddy-cerberus.service \
  /etc/systemd/system/caddy-cerberus.service
sudo systemd-analyze verify /etc/systemd/system/caddy-cerberus.service
sudo systemctl daemon-reload
sudo systemctl enable --now caddy-cerberus
curl --noproxy '*' -fsS http://127.0.0.1:18080/healthz
```

The example is deliberately loopback-only and returns a placeholder protected
response. Before exposing it, replace `http://127.0.0.1:18080` with your real
hostname, remove `bind 127.0.0.1`, and replace `respond "Protected origin" 200`
with your upstream handler, keeping it **after** `cerberus` inside `route`.
Configure DNS and allow ports 80/443 for Caddy's automatic HTTPS. Keep the
`/.cerberus/*` endpoint outside protection; `/healthz` is intentionally public.
Do not add a browser-only User-Agent matcher, which would let other clients
bypass protection. Behind a proxy, configure Caddy's trusted proxies only for
the actual proxy addresses and prevent direct access around that proxy.

The unit runs as `caddy`, grants only the low-port binding capability, and keeps
configuration and the package profile read-only to the service. Its persistent
HOME/XDG directories are under `/var/lib/caddy-cerberus`; retain and back them
up, especially Caddy's TLS storage. Cerberus state and its default generated
signing key are in memory: restarting can require clients to solve a new
challenge. The `16MiB` Cerberus cache budget is suitable for the example, not a
hard process memory limit; size it for production traffic. If configuring a
signing-key file, provision it separately with restricted service-readable
permissions, never in Git or the Nix store.

Before every deliberate restart, validate as the service user using the same
state paths (the unit also validates on startup):

```bash
sudo -u caddy env HOME=/var/lib/caddy-cerberus \
  XDG_DATA_HOME=/var/lib/caddy-cerberus/data \
  XDG_CONFIG_HOME=/var/lib/caddy-cerberus/config \
  /nix/var/nix/profiles/caddy-cerberus/bin/caddy validate \
  --config /etc/caddy-cerberus/Caddyfile --adapter caddyfile
sudo systemctl restart caddy-cerberus
sudo journalctl -u caddy-cerberus -n 50 --no-pager
```

The admin API is disabled, so use restart, not `caddy reload`. Stop or reconfigure
any existing web service before binding its ports.

For upgrades, back up the Caddyfile, repeat the pinned `nix build --profile`
command with the approved new revision, validate, and restart. Each successful
build updates the profile atomically and retains a previous generation. If
validation fails, do not restart: restore the profile and any changed config.
To roll back this **build profile**:

```bash
sudo nix-env --profile /nix/var/nix/profiles/caddy-cerberus --list-generations
sudo nix-env --profile /nix/var/nix/profiles/caddy-cerberus --rollback
```

Restore the matching Caddyfile backup, validate again, and restart. Do not delete
old generations or garbage-collect them until the deployment is accepted.
Package rollback does not roll back configuration or mutable state.

## Binary cache

The default NixOS binary cache supplies available nixpkgs dependencies.
No additional cache or credentials are required to build.

This project's **public Cachix cache** is:

| Setting | Value |
| --- | --- |
| Cache name | `tywzoj` |
| Substituter URL | `https://tywzoj.cachix.org` |
| Public signing key | `tywzoj.cachix.org-1:W+1zbbfBudY0Xi8jbmtHoA1mRn6oVsNYtxbmt2IfWns=` |

Downloading from this cache needs **no Cachix account or token**. The public key
verifies downloaded packages; it is not a secret. Configuring the cache does not
guarantee that every revision has been published.

### Configure Nix to use the cache

For **multi-user Nix on non-NixOS systems**, an administrator should add these
settings to `/etc/nix/nix.conf`:

```ini
extra-substituters = https://tywzoj.cachix.org
extra-trusted-public-keys = tywzoj.cachix.org-1:W+1zbbfBudY0Xi8jbmtHoA1mRn6oVsNYtxbmt2IfWns=
```

Merge with any existing `extra-*` entries. These settings retain the default
`https://cache.nixos.org` substituter and its trusted key; do not replace them.
Keep signature checking enabled. On a systemd host, apply the change with:

```bash
sudo systemctl restart nix-daemon.service
```

On other multi-user hosts, restart the Nix daemon using the host's service manager.
A normal user's `~/.config/nix/nix.conf` alone is not sufficient to authorize a
new cache/key for a shared daemon: configure it as an administrator rather than
adding users to `trusted-users`.

For **single-user Nix**, put the same settings in `~/.config/nix/nix.conf`
(or `$XDG_CONFIG_HOME/nix/nix.conf` if set); no daemon restart is needed.
If Cachix is already installed, `cachix use tywzoj` is an alternative; on
multi-user installations, ensure its changes apply to the daemon configuration.

For **NixOS**, add the cache declaratively to your system configuration instead
of editing the generated `/etc/nix/nix.conf`:

```nix
nix.settings = {
  extra-substituters = [ "https://tywzoj.cachix.org" ];
  extra-trusted-public-keys = [
    "tywzoj.cachix.org-1:W+1zbbfBudY0Xi8jbmtHoA1mRn6oVsNYtxbmt2IfWns="
  ];
};
```

Apply it with your usual `sudo nixos-rebuild switch` command.
Never install a cache signing private key or write token on a consumer/production
server. Private caches additionally need read-only authentication and are not
covered by this public-cache setup.

### Verify cache use and avoid unexpected builds

1. Use `x86_64-linux` and an actual reviewed release tag or full commit whose
   Release workflow completed **both `publish-cache` and `verify-cache`**.
   Ordinary branch CI does not publish packages, and a GitHub Release whose
   cache jobs were skipped is not proof of cache availability.
2. Keep that revision's `flake.lock`, nixpkgs pin, plugin versions and build
   settings unchanged. Different derivations can have different store paths
   and miss the cache; do not override inputs or update the lock for installation.
3. Check the effective client settings with `nix config show` (`nix show-config`
   on older Nix): `substituters` must include the URL above,
   `trusted-public-keys` must include the exact key above, and `substitute`
   must be `true`. For multi-user Nix, also check the daemon's system
   configuration and restart it after changes; client output alone does not
   establish what the daemon trusts. If installing with `sudo`, check settings
   under `sudo` too, since root does not use your user's configuration.
4. Preview and then install the same revision with all builders disabled:

   ```bash
   REV='<reviewed-tag-or-full-commit>'
   nix build "github:tywzoj/caddy-cerberus/$REV" --no-update-lock-file --dry-run
   nix build "github:tywzoj/caddy-cerberus/$REV" --no-update-lock-file \
     --option max-jobs 0 --option builders "" --option fallback false
   ```

On a clean store, the preview should list paths to fetch rather than a local
Caddy build, and the actual download log should show the custom package being
copied from `https://tywzoj.cachix.org`. Dependencies may come from
`cache.nixos.org`. The second command fails on a cache miss instead of compiling
locally or remotely. Already-present store paths are reused: success with no
download is **not** evidence of a cache hit; use a fresh test host/store to verify
downloads without deleting an existing deployment.

If Nix plans to build or reports a cache miss, check the exact revision and
successful cache publication first, then the URL, public key, daemon restart,
and network access. Warnings about an untrusted substituter or missing trusted
signature indicate configuration/trust problems; do not disable signature
verification to bypass them. Nix may temporarily cache a previous miss; after
publication, retry with `--option narinfo-cache-negative-ttl 0` if needed.
Evaluation may still download flake sources even for a download-only install.

### Maintainer setup and publication

Consumers only need the configuration above, not GitHub Actions secrets.
To enable publication to this project's cache:

1. Ensure the Cachix cache `tywzoj` exists and is public (forks can use their own cache).
2. Set the GitHub repository Actions variable `CACHIX_CACHE` to `tywzoj`.
3. Set the Actions secret `CACHIX_AUTH_TOKEN` to a cache-scoped write token.

For a fork's own cache, replace the name, URL and public key throughout the
configuration with that cache's values.

CI only builds and validates: it can pull from the configured public cache
without a token, but never receives cache write credentials or publishes,
including on pushes to `main` and when called by Release. Only the tag-scoped
**Release** workflow publishes, and only **after validation succeeds**. Its
dedicated `publish-cache` job realises the same package from the tagged commit
and checks its output path against CI's validated output before pushing. The
write token is provided only to that publishing step, not to build commands.
Missing credentials skip publication rather than failing the release; an
attempted push failure blocks release creation. Hosted Cachix signing is used;
do not commit signing keys or tokens. If you later use a self-managed signing
key, keep it in Actions secrets too.

After a successful cache push, Release's separate `verify-cache` job starts on
a fresh runner without checkout, a write token, or a preinstalled copy of the custom package.
It fetches the exact output path from the build job, with local and remote
builders disabled, verifies the installed store path, and runs the downloaded
binary's version/module checks. A missing closure or download failure blocks
release creation. If publication is skipped, this job is also skipped and the
GitHub Release can still be created: that is **not** proof that the package is
available from a cache.

```text
PR / main push -> CI -> build + checks (read-only cache access)
main packageVersion -> Tag package version -> Release tag
  -> CI validation -> publish-cache -> verify-cache -> GitHub Release
                                    |
                                  Cachix -> server installation
```

The workflows do not upload raw `/nix/store` contents or Nix closures as
GitHub Actions artifacts or release assets.

## GitHub Actions and releases

- **CI** (`.github/workflows/ci.yml`) runs on pushes to `main` and pull requests
  targeting `main` (including subsequent commits), on `ubuntu-latest`.
  Feature-branch pushes do not trigger a separate CI run. `workflow_call`
  remains available for the tag release workflow.
  It installs Nix, enables `nix-command flakes`, optionally
  configures read-only Cachix access, runs `nix flake check` and `nix build`, and
  verifies the resulting binary. It never publishes or accepts cache write
  credentials. `--no-update-lock-file` prevents CI from silently changing
  the dependency lock. Nix build logs and a failure annotation identify errors.
- **Release** (`.github/workflows/release.yml`) runs for tags matching
  `v*.*.*`, such as `v1.0.0`, or via `workflow_dispatch` on a release tag
  (branch dispatches cannot publish). It calls CI for validation without passing
  secrets. CI rejects a tag that does not equal `v${packageVersion}` from
  `flake.nix`. Release then runs its own optional cache publication and download
  verification jobs.
  Finally it creates a GitHub Release containing the
  package release version, Caddy version, supported system, and installation
  command. A failed build/check/cache push/download verification prevents release creation.
  Manual releases can still be started by pushing a tag.
- **Tag package version** (`.github/workflows/tag-version.yml`) checks
  `packageVersion` on `main` when `flake.nix` is pushed, after a successful
  **Update upstreams** run, or when manually dispatched on `main`. It creates
  the matching `vX.Y.Z` tag if missing and dispatches Release at that tag.
  The `workflow_run` trigger covers the updater's `GITHUB_TOKEN` pushes, which
  do not trigger push workflows. It checks the latest `main`, not the updater
  run's pre-update commit. Only successful same-repository `main` updater runs
  can take this path; pull requests do not have a tagging path.
- **Update upstreams** (`.github/workflows/update-upstreams.yml`) checks stable
  Caddy and Cerberus tags daily at **03:23 UTC (11:23 China Standard Time)**,
  and supports manual runs on `main`. It only commits validated source-version,
  dependency lock/hash, and generated README updates. It never creates tags or
  dispatches releases. See the automatic update policy below.
- Actions are pinned to commit SHAs. Build jobs have read-only repository
  permissions. The updater has `contents: write` only. The tagging job has
  `contents: write` and `actions: write`; the release publishing job has
  `contents: write`.

### Automatic upstream updates

The updater checks all upstream tags, compares versions numerically, and ignores
prereleases and non-SemVer tags. This also supports Cerberus releases that have
only Git tags, without a GitHub Release. Unchanged or older upstream versions do
not cause a source commit or version bump.

The package version advances **once by the largest change level** across both
dependencies, relative to their current source pins: major > minor > patch.
The base is `packageVersion` in `flake.nix`, not the latest Git tag or published
release, so a manual version bump is preserved by the next automated update.
Less significant components are reset to zero, including for upstream `0.x`
versions. For example:

| Caddy update | Cerberus update | Package update |
| --- | --- | --- |
| `2.9.0 -> 2.10.0` | `0.1.0 -> 0.1.1` | `v1.0.1 -> v1.1.0` |
| unchanged | `0.1.0 -> 0.1.1` | `v1.0.1 -> v1.0.2` |
| `2.9.0 -> 3.0.0` | `0.1.0 -> 0.2.0` | `v1.0.1 -> v2.0.0` |

For Caddy updates, the updater pins the current nixpkgs `master` commit only
when its Caddy package matches the upstream stable version, then regenerates
`flake.lock`. If nixpkgs has not packaged that version yet, the run fails with
an explicit message and retries on the next schedule; it does not bypass the
version assertion or introduce a custom Caddy derivation. Cerberus-only updates
keep the nixpkgs pin. Both paths set `packageVersion` in `flake.nix` to the new
release version, regenerate the vendored plugin source hash, update this README's
pins, and run `nix flake check` and `nix build`, preserving
the exact build-info, handler and runtime checks.

The `GENERATED PINS` and `GENERATED INSTALL` comment markers delimit the
README sections maintained by `scripts/update_upstreams.py`: package and
dependency versions, the pinned upstream example link, and the release install
command. Keep these markers intact. The updater replaces only these sections,
leaving historical versions and version-rule examples elsewhere unchanged.
For manual releases, set `packageVersion` in `flake.nix` to the new version
without `v` and update both blocks together. Once this reaches `main`, the
independent tagging workflow creates `v${packageVersion}` and requests Release.
Do not change the Caddy or Cerberus pins merely to rename the package.

Only after validation does the updater push its source commit to `main`.
A concurrent change to `main` rejects that push rather than overwriting work.
The updater has no cache write token or Actions write permission and does not
read package tags or releases. Its successful completion wakes the independent
tagging workflow, even though its bot push does not wake push workflows.
Human pushes and merged manual version changes use the same tagging logic.
The tagging workflow explicitly dispatches Release **at the tag**, because its
`GITHUB_TOKEN` tag push also cannot trigger another push workflow.
Release retains CI validation and remains the only cache publisher.

Setup: merge these workflows into `main`, enable Actions, and allow the
repository's `GITHUB_TOKEN` to write contents and dispatch workflows. Branch
rules must permit the bot's direct update to `main`; if they require pull
requests, the source-update workflow fails rather than bypassing them. Tag rules
must also permit the tagging job to create release tags. No personal access
token or initial release tag is required; the source version is the baseline.
Cache secrets remain optional as described above.

Updater and tagging runs are serialized independently. An already-published
version is a no-op. An existing unpublished tag is retried at its original
commit, even if `main` has gained other commits with the same version; tags are
never moved or force-pushed. Tags outside the checked-out main history or with
a mismatched source version fail explicitly. A failed tag push cannot dispatch
Release. If dispatch/publication fails, rerun **Tag package version** on `main`
while that version is current, or rerun **Release** directly at the existing
tag after `main` has advanced to another version. Daily successful updater runs
also retry the current version without bumping it merely to retry publication.
Release jobs remain serialized per tag. Failed builds, API requests, hash
generation or publication are visible as failed Actions runs.
The schedule does not deploy or restart production servers.

Run the version-update and tagging tests locally with:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

### Release and deployment rehearsal

Use a test server before production; the workflow cannot verify a server it
cannot access. Do not treat these steps as already completed:

1. Review the intended change, including an unused `packageVersion` and matching
   generated README blocks. Confirm its CI checks, including the HTTP runtime
   check, pass. Ordinary CI does not populate the cache.
2. Merge into `main`; tagging and Release run automatically. Release repeats
   validation before publication. Merely passing branch CI does not publish a
   release or cache. For download-only deployment, require
   a successful `verify-cache` job in this release run, not a skipped job.
3. On a clean test server configured with the public cache, install that exact
   tag using the download-only systemd instructions above. Record the commit,
   resolved store path, service status, and configuration revision.
4. Verify `/healthz`, then visit a protected route with a fresh browser session.
   Confirm the challenge loads its JS/WASM assets, completes, and reaches the
   intended origin; verify an invalid submission never reaches the origin.
   The automated HTTP smoke test intentionally does not claim this browser
   coverage.
5. After a second reviewed version is available, rehearse a pinned upgrade and
   rollback to the previous profile/configuration. Recheck health and browser
   approval after each restart, and review the service logs before production.

## Reviewed upgrades

Do not update dependencies automatically on production. The workflow above
automatically publishes validated upstream updates; deployment remains an
explicit operator decision. For manual dependency changes, propose a pull
request, review the pins and generated hashes, and merge only after CI passes.

### Caddy / nixpkgs and `flake.lock`

1. Choose and inspect a nixpkgs revision with the desired Caddy version and
   `caddy.withPlugins` support.
2. Change the nixpkgs revision in `flake.nix`. If intentionally changing Caddy,
   update `expectedCaddyVersion`, the flake description, and this README.
   The version assertion prevents accidental Caddy upgrades.
3. Regenerate the lock with `nix flake update` (or `nix flake update nixpkgs`).
   The input URL itself is revision-pinned, so **`nix flake update` alone does
   not advance nixpkgs**.
4. Recompute the plugin source hash as described below, run all verification
   commands, and commit both `flake.nix` and the Nix-generated `flake.lock`.

### Cerberus and the plugin source hash

1. Choose a released tag compatible with the intended Caddy version. Check its
   `go.mod` and ensure generated templates/web assets are included.
2. Update `cerberusVersion` in `flake.nix` and the README's `GENERATED PINS`
   block, including its pinned upstream example link.
3. Temporarily set the `withPlugins` `hash` to `pkgs.lib.fakeHash`, then run
   `nix build --print-build-logs`.
4. Nix should report a fixed-output hash mismatch for
   `caddy-src-with-plugins-…`. Replace the placeholder with the reported
   `got: sha256-…` value and rebuild. An unrelated network/compiler failure is
   not a hash result; resolve it first. Never merge the placeholder hash.
5. Run `nix flake check`, `nix build`, and the binary verification commands.
   Commit the real hash with the version change.

This hash covers the entire generated vendored Caddy/plugin source tree, not
just the Cerberus archive. Recalculate it when either dependency or its build
toolchain changes. Cerberus is not a flake input, so a Cerberus-only update need
not change `flake.lock`; all nixpkgs changes require a regenerated lock.

### Deploying an approved update

Select and review an automatically published release, or publish a reviewed tag
for a manual update. Wait for Release's cache publication and download verification
before a download-only server update. Ordinary CI does not populate the cache.
Use `nix profile list` to find the installed entry.
For an entry following the repository's default branch, explicitly run
`nix profile upgrade <ENTRY>` when ready. A tag/commit-pinned entry does not
track newer releases: deliberately replace it with the next reviewed tag or
commit using `nix profile remove <ENTRY>` and the installation command above.
Verify the binary and configuration, then restart the service. Keep the
previous profile generation available for `nix profile rollback`.

## License

This repository is MIT licensed; see [LICENSE](LICENSE). Caddy, Cerberus, and
their dependencies retain their respective upstream licenses.
