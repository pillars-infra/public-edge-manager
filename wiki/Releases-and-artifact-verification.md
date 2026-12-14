# Releases and artifact verification

## Published artifacts

The repository-level [`artifacts.json`](https://github.com/pillars-infra/public-edge-manager/blob/main/artifacts.json)
is the machine-readable declaration of what the project may publish:

| Artifact | Location | Platform |
| --- | --- | --- |
| Controller image | `ghcr.io/pillars-infra/public-edge-manager` | `linux/amd64` |
| RouterOS authority | `ghcr.io/pillars-infra/routeros-authority` | `linux/arm/v7` |
| Helm chart | `oci://ghcr.io/pillars-infra/charts/public-edge-manager` | Kubernetes |
| Signed manifest and chart archive | [GitHub Releases](https://github.com/pillars-infra/public-edge-manager/releases) | JSON / tgz |

CI rejects version disagreement, missing build sources, missing signing methods,
or a release workflow that no longer publishes a registered artifact.

## Verify a release

```sh
VERSION=0.8.4
gh release download "v${VERSION}" --repo pillars-infra/public-edge-manager

sha256sum -c release-manifest.json.sha256
sha256sum -c "public-edge-manager-${VERSION}.tgz.sha256"

cosign verify-blob \
  --bundle release-manifest.json.bundle.json \
  --certificate-identity-regexp '^https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  release-manifest.json

cosign verify-blob \
  --bundle "public-edge-manager-${VERSION}.tgz.bundle.json" \
  --certificate-identity-regexp '^https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  "public-edge-manager-${VERSION}.tgz"

gh attestation verify release-manifest.json \
  --repo pillars-infra/public-edge-manager
gh attestation verify "public-edge-manager-${VERSION}.tgz" \
  --repo pillars-infra/public-edge-manager
```

Read the immutable identities produced by the release:

```sh
jq -r '.artifacts[] | [.id, .reference] | @tsv' release-manifest.json
```

Verify the controller image by digest:

```sh
IMAGE=$(jq -r '.artifacts[] | select(.id == "controller-image") | .reference' release-manifest.json)
ROUTEROS_IMAGE=$(jq -r '.artifacts[] | select(.id == "routeros-authority-image") | .reference' release-manifest.json)

cosign verify \
  --certificate-identity-regexp '^https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  "${IMAGE}"

cosign verify \
  --certificate-identity-regexp '^https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  "${ROUTEROS_IMAGE}"

gh attestation verify "oci://${IMAGE}" \
  --repo pillars-infra/public-edge-manager
gh attestation verify "oci://${ROUTEROS_IMAGE}" \
  --repo pillars-infra/public-edge-manager
```

Validate the release SBOMs and their OCI attestations:

```sh
jq -e '.spdxVersion and .packages' ./*.spdx.json >/dev/null
jq -e '.bomFormat == "CycloneDX" and .components' ./*.cyclonedx.json >/dev/null

for IMAGE_REF in "${IMAGE}" "${ROUTEROS_IMAGE}"; do
  cosign verify-attestation \
    --type spdxjson \
    --certificate-identity-regexp '^https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v' \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com \
    "${IMAGE_REF}" >/dev/null
  cosign verify-attestation \
    --type cyclonedx \
    --certificate-identity-regexp '^https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v' \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com \
    "${IMAGE_REF}" >/dev/null
done
```

Deploy immutable digests in production and preserve the release manifest with
the deployment evidence.
