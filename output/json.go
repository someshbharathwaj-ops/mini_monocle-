package output

import (
	"bufio"
	"encoding/json"
	"mini-datadog/detector"
	"mini-datadog/resolver"
	"mini-datadog/workload"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

type CollectorStatusReport struct {
	ContainerName string   `json:"container_name"`
	ContainerID   string   `json:"container_id,omitempty"`
	Image         string   `json:"image"`
	Running       bool     `json:"running"`
	ConfigHash    string   `json:"config_hash,omitempty"`
	Networks      []string `json:"networks,omitempty"`
	Error         string   `json:"error,omitempty"`
}

type ReceiverTelemetryStats struct {
	ScopeName       string            `json:"scope_name"`
	MetricCount     int               `json:"metric_count"`
	DataPointCount  int               `json:"data_point_count"`
	SampleMetrics   []string          `json:"sample_metrics,omitempty"`
	ResourceSummary map[string]string `json:"resource_summary,omitempty"`
}

type TelemetrySummary struct {
	TelemetryFile string                            `json:"telemetry_file"`
	TotalBatches  int                               `json:"total_batches"`
	ByScope       map[string]ReceiverTelemetryStats `json:"by_scope,omitempty"`
}

type DiscoveryReport struct {
	GeneratedAt      time.Time                  `json:"generated_at"`
	DiscoveryMode    string                     `json:"discovery_mode"`
	Environment      detector.EnvironmentReport `json:"environment"`
	LogicalServices  []workload.LogicalService  `json:"logical_services"`
	Workloads        []workload.WorkLoad        `json:"workloads"`
	Changes          workload.ChangeSet         `json:"changes"`
	Resolution       resolver.ResolutionPlan    `json:"resolution"`
	Collector        CollectorStatusReport      `json:"collector"`
	TelemetrySummary TelemetrySummary           `json:"telemetry_summary"`
}

func WriteDiscoveryReport(path string, report DiscoveryReport) error {
	if path == "" {
		path = filepath.Join("output", "discovery-report.json")
	}
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0644)
}

type otlpFilePayload struct {
	ResourceMetrics []struct {
		Resource struct {
			Attributes []struct {
				Key   string `json:"key"`
				Value struct {
					StringValue string `json:"stringValue"`
				} `json:"value"`
			} `json:"attributes"`
		} `json:"resource"`
		ScopeMetrics []struct {
			Scope struct {
				Name string `json:"name"`
			} `json:"scope"`
			Metrics []struct {
				Name      string          `json:"name"`
				Sum       json.RawMessage `json:"sum"`
				Gauge     json.RawMessage `json:"gauge"`
				Histogram json.RawMessage `json:"histogram"`
			} `json:"metrics"`
		} `json:"scopeMetrics"`
	} `json:"resourceMetrics"`
}

// ParseTelemetrySummary reads OTLP NDJSON output emitted by the OTel file exporter.
func ParseTelemetrySummary(path string) TelemetrySummary {
	summary := TelemetrySummary{
		TelemetryFile: path,
		ByScope:       make(map[string]ReceiverTelemetryStats),
	}
	f, err := os.Open(path)
	if err != nil {
		return summary
	}
	defer f.Close()

	metricSets := make(map[string]map[string]struct{})
	scanner := bufio.NewScanner(f)
	// Allow large OTLP JSON lines (up to 10 MiB)
	scanner.Buffer(make([]byte, 64*1024), 10*1024*1024)

	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		var payload otlpFilePayload
		if err := json.Unmarshal([]byte(line), &payload); err != nil {
			continue
		}
		summary.TotalBatches++

		for _, rm := range payload.ResourceMetrics {
			resAttrs := make(map[string]string)
			for _, a := range rm.Resource.Attributes {
				if a.Value.StringValue != "" {
					resAttrs[a.Key] = a.Value.StringValue
				}
			}

			for _, sm := range rm.ScopeMetrics {
				scope := sm.Scope.Name
				if scope == "" {
					scope = "unknown"
				}
				stats := summary.ByScope[scope]
				stats.ScopeName = scope
				if len(resAttrs) > 0 {
					stats.ResourceSummary = resAttrs
				}
				if metricSets[scope] == nil {
					metricSets[scope] = make(map[string]struct{})
				}
				for _, m := range sm.Metrics {
					stats.DataPointCount++
					metricSets[scope][m.Name] = struct{}{}
				}
				summary.ByScope[scope] = stats
			}
		}
	}

	for scope, mset := range metricSets {
		stats := summary.ByScope[scope]
		stats.MetricCount = len(mset)
		names := make([]string, 0, len(mset))
		for n := range mset {
			names = append(names, n)
		}
		sort.Strings(names)
		if len(names) > 6 {
			names = names[:6]
		}
		stats.SampleMetrics = names
		summary.ByScope[scope] = stats
	}

	return summary
}
