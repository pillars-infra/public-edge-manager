#!/usr/bin/env bash
set -euo pipefail
[[ ${NETWORK_QA_ISOLATED:-} == 1 && ${CI:-} == true ]]
[[ $(kubectl config current-context) == kind-network-api-qa ]]
k=(kubectl --context kind-network-api-qa -n publicedge-api-validation)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/image"
cp src/public_edge_manager/redirector.py qa/live_entry.py "$work/image/"
strip -o "$work/image/api" api/publicedge-management/target/debug/publicedge-api
cat > "$work/image/Dockerfile" <<'DOCKER'
FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /qa
COPY api redirector.py live_entry.py ./
USER 65532:65532
CMD ["python", "-B", "live_entry.py"]
DOCKER
docker build -q -t entry-qa:isolated "$work/image"
/tmp/kind load docker-image entry-qa:isolated --name network-api-qa
mkdir "$work/identity"
for id in blue green; do
  openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=$id" \
    -addext 'subjectAltName=DNS:entry.test,DNS:recovery.test' \
    -keyout "$work/identity/$id.key" -out "$work/identity/$id.crt" 2>/dev/null
done
cat "$work/identity/blue.crt" "$work/identity/green.crt" > "$work/identity/roots.pem"
"${k[@]}" create secret generic entry-identity --from-file="$work/identity"
uid=$("${k[@]}" get cm public-edge-runtime -o jsonpath='{.metadata.uid}')
cat <<POD | "${k[@]}" create -f -
apiVersion: v1
kind: Pod
metadata: {name: entry-qa}
spec:
  hostAliases:
    - ip: "127.0.0.1"
      hostnames: ["entry.test", "recovery.test"]
  restartPolicy: Never
  activeDeadlineSeconds: 480
  serviceAccountName: api-fixture
  securityContext: {fsGroup: 65532, runAsNonRoot: true}
  containers:
    - name: qa
      image: entry-qa:isolated
      imagePullPolicy: Never
      env:
        - {name: NODE_NAME, value: isolated}
        - {name: SSL_CERT_FILE, value: /identity/roots.pem}
        - {name: TARGET_UID, value: "$uid"}
      volumeMounts:
        - {name: runtime, mountPath: /etc/public-edge-runtime, readOnly: true}
        - {name: identity, mountPath: /identity, readOnly: true}
  volumes:
    - name: runtime
      configMap: {name: public-edge-runtime}
    - name: identity
      secret: {secretName: entry-identity, defaultMode: 0440}
POD
"${k[@]}" logs --pod-running-timeout=90s -f entry-qa | tee "$work/result"
"${k[@]}" wait --for=jsonpath='{.status.phase}'=Succeeded pod/entry-qa --timeout=15s
mkdir -p qa-report
grep '^{"liveEntry":' "$work/result" >qa-report/live-entry.json
