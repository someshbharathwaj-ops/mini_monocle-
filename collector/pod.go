package collector

// PodCollectorConfig defines an extension point for future Kubernetes pod telemetry collection.
type PodCollectorConfig struct {
	Namespace string
	PodName   string
}
