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
