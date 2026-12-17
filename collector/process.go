package collector

// ProcessCollectorConfig defines an extension point for future native process telemetry collection.
type ProcessCollectorConfig struct {
	PID     int
	Command string
}
