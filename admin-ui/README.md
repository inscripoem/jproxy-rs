# Rebuilding the admin UI

[Quick start](../README.md) · [Development](../docs/development.md) · [Branding patch](patches/0001-branding.patch)

The binary serves the compiled Vue application in `admin_dist/`. The Docker
image already includes it. Rebuild the UI when changing the branding patch
or updating the upstream source.

## Rebuild

From the repository root, run the build with `devenv` available.

```sh
scripts/build-admin-ui.sh
```

> [!WARNING]
> The script uses `.work/admin-ui-src` as a disposable checkout. It resets
> tracked files, removes untracked files and can replace the directory.
> If you set `ADMIN_UI_SRC`, use a dedicated scratch directory. Keep changes
> you want to retain in `admin-ui/patches/`.

The [build script](../scripts/build-admin-ui.sh) enters the UI development
shell, checks out the pinned revision, checks and applies the patches,
installs dependencies and runs the upstream build. It checks the page
title, navigation links and upstream attribution before replacing
`admin_dist/index.html` and `admin_dist/assets/`. It regenerates compressed
JavaScript and CSS files of at least 1 KiB with fixed gzip headers.

After a rebuild, verify that the entry page references the generated assets
and that both login languages and navigation links work. Keep the
[upstream license](../admin_dist/LICENSE.txt) and [notice](../admin_dist/NOTICE)
in place. Do not edit generated files by hand.

## Pinned source

| Item | Value |
| --- | --- |
| Vue source | [LuckyPuppy514/jproxy-admin](https://github.com/LuckyPuppy514/jproxy-admin) |
| Revision | [`47ed76e943152d831c134144881d99d6b8a9b2bf`](https://github.com/LuckyPuppy514/jproxy-admin/commit/47ed76e943152d831c134144881d99d6b8a9b2bf) from 2025-06-24 |
| Java release used for comparison | JProxy 3.4.7 |
| Revision used by the script | `UPSTREAM_COMMIT` in [build-admin-ui.sh](../scripts/build-admin-ui.sh) |

When changing the pin, update the script, this table and the source revision
in the notice together. Recheck the patch against the new checkout and
record the results separately from the comparison below.

## Toolchain

[devenv.nix](../devenv.nix) selects Node 18 and pnpm 8 from the
`nixpkgs-ui` input in [devenv.yaml](../devenv.yaml). These are build tools.
The running server only needs the compiled assets.

The upstream lockfile uses format 5.4. During the original rebuild, pnpm 8
preserved the resolved versions while newer pnpm versions changed the
dependency tree, including Vue 3.2 to 3.5. The script uses
`pnpm install --shamefully-hoist` so `vue-tsc` can find the transitive
`@types/node` dependency.

Node 18 is end-of-life. Treat a toolchain upgrade as a separate change and
compare the resulting application with the existing UI before replacing
the pin.

## Branding changes

[The patch](patches/0001-branding.patch) changes the browser and login titles,
the navbar name and the project, issue and release links. The footer links to
JProxy-RS and preserves the original JProxy copyright link. The login page
includes a non-affiliation notice. The upstream logo, page layout, API calls
and downloader settings remain unchanged.

## Pin verification

The [v0.1.1 build notes](https://github.com/inscripoem/jproxy-rs/releases/tag/v0.1.1)
record the comparison of an upstream rebuild with the UI bundled in Java
3.4.7. After normalizing Vite content hashes and Vue scoped-style IDs,
**54 of 61 assets matched exactly**, including the main JavaScript, layout,
CSS, Vue and Arco bundles.

The seven differences were the crypto chunk, four minified route chunks
and two compressed logo images. The original comparison also checked the
branding strings and the route chunks' string literals. Generated asset
filenames can change when their contents change. Compare the entry page
with its own asset directory when reviewing a new build.
