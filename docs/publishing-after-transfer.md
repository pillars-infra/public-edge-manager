# Publication after repository transfer

New image, RouterOS authority, chart and metadata publications already derive
their owner from the workflow's GitHub repository. The artifact inventory now
records the transferred repository and its future `pillars-infra` package paths.
Release verification uses the exact current repository/workflow/tag certificate
identity rather than the old owner's tag-prefix regular expression. All image,
attestation and blob checks retain the GitHub Actions OIDC issuer restriction.

Existing immutable artifacts and chart runtime image defaults remain at their
original paths. Keep the old GHCR namespace readable; a GitHub repository
transfer does not copy packages. No release is published or old digest replaced
by this change. Before publishing the next reviewed release, check new-owner
package permissions/visibility and update external Artifact Hub listings after
the new location exists. Previous release verification must continue using the
identity recorded for that historical release.
