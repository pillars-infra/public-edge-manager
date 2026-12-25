{{- define "public-edge-manager.name" -}}public-edge-manager{{- end }}
{{- define "public-edge-manager.image" -}}
{{ .Values.image.repository }}{{- if .Values.image.digest }}@{{ .Values.image.digest }}{{- else }}:{{ .Values.image.tag }}{{- end }}
{{- end }}
{{- /* Hosts to measure: a wildcard is measured at its probe host. */}}
{{- define "public-edge-manager.httpTargets" -}}
{{- $hosts := list }}
{{- range $name, $definition := .Values.services }}
{{- $hosts = append $hosts (ternary $definition.probeHost $name (hasPrefix "*." $name)) }}
{{- end }}
{{- $hosts | sortAlpha | toJson }}
{{- end }}
{{- /* Pinned Pods can run on one node only. If that node becomes unreachable,
eviction creates a replacement on the same dead node every few minutes, so
tolerate both conditions without a time limit. A finite workload toleration
for the same taints would still evict and is dropped. */}}
{{- define "public-edge-manager.pinnedTolerations" -}}
{{- $nodeTaints := list "" "node.kubernetes.io/not-ready" "node.kubernetes.io/unreachable" }}
{{- $pinned := list }}
{{- range .Values.workload.tolerations }}
{{- if not (and (hasKey . "tolerationSeconds") (has (get . "key") $nodeTaints)) }}
{{- $pinned = append $pinned . }}
{{- end }}
{{- end }}
{{- range compact $nodeTaints }}
{{- $pinned = append $pinned (dict "key" . "operator" "Exists" "effect" "NoExecute") }}
{{- end }}
{{- $pinned | uniq | toYaml }}
{{- end }}
