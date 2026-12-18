# Contributing

Use the [development setup](docs/contribute.md). A bug report should include
the SDK and Python versions, OS, expected result and a small reproducer with
synthetic data. Send security reports privately; see [SECURITY](SECURITY.md).

For UI changes, demonstrate the behavior in a real browser. Include a test
that fails on the previous behavior, explain the impact on isolation and state
lifetime, and document public API changes. Do not include credentials or
generated environments. Contributions are under Apache-2.0.

## Compatibility and release policy

Previews can change API between builds. Record removals and migration steps
in the changelog. Pin SDK versions when reproducing a benchmark. Runtime and
browser assets use the same pinned NiceGUI release. The v1 envelope is a design,
not a compatibility promise. A future stable major release must deprecate
before removing public names.

The candidate workflow only builds artifacts. A public release additionally
requires evidence against the gates, package and brand ownership, dependency
and bundled-asset review, source and wheel checksums, and explicit maintainer
approval. The manual Pages workflow publishes only the static documentation
from `main`. No workflow publishes to PyPI.
