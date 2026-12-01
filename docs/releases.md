# Releases

Every distribution release carries its `install.sh`, which installs the
`orchard` command (OrchardLinux/tools) and runs `orchard install` for that
release.

This repository's releases (a `v*` tag, see [GitHub builds](ci.md)) publish the
component bundles, the loaders `m1n1.bin` and `pongo.bin`, source archives,
`SHA256SUMS`, the attestation bundle and the device catalog as of that release
(`catalog.json` and the `catalog-<hash>.tar.gz` it names, the same format as
`catalog-v1`). The website shows the latest release's catalog; `catalog-v1` is
main's, read by the `orchard` command ([Device catalog](platforms-and-builds.md#device-catalog)). They publish no program: the `orchard`
command is OrchardLinux/tools' and builds from these recipes and data.

A version releases itself: a pull request sets `pyproject.toml`'s version and
renames CHANGELOG.md's `## Unreleased` to `## [X.Y.Z] - date` (it can be the
change itself). When it is merged, the build of `main` sees that `vX.Y.Z` has
no tag, builds every component, tags the commit and publishes the release as
the latest, with that CHANGELOG section as its notes. Then it hands the
release on: an orchard release starts Omarchy A's build, which releases Omarchy
A on it, and moves the kernel packages of the package repository to it, which
installed tablets take with their next update. (An Omarchy A release moves the
`omarchy-a` package the same way, and a tools release stamps the installer.)
Nobody tags, publishes or moves a package by hand; a hand-pushed `v*` tag still
releases the same way. Details, timing and the token it needs (`ORCHARD_DISPATCH_TOKEN`):
[GitHub builds](ci.md#release-behavior). `publish.yml` still publishes an
older draft after checking its checksums and attestation.
