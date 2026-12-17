package output

import (
	"fmt"
	"sort"
)

func PrintConsoleSummary(report DiscoveryReport) {
	fmt.Println("===== MINI-DATADOG (SOFYENGINE PHASE 01) =====")
	fmt.Printf("Mode: %s | Host OS: %s (%s) | Hostname: %s\n",
		report.DiscoveryMode,
		report.Environment.OS.OS,
		report.Environment.OS.ARCH,
		report.Environment.OS.Hostname,
	)

	if report.Environment.Docker.Accessible {
		fmt.Printf("Docker: %s (API %s) via %s [%s]\n",
			report.Environment.Docker.Version,
			report.Environment.Docker.APIVersion,
			report.Environment.Docker.Endpoint,
			report.Environment.Docker.EndpointSource,
		)
	} else {
		fmt.Println("Docker: NOT ACCESSIBLE")
		for _, diag := range report.Environment.Docker.Diagnostics {
			fmt.Printf("  - tried %s (%s): %s\n", diag.Endpoint, diag.Source, diag.Error)
		}
		return
	}

	fmt.Printf("\n[WORKLOADS & LOGICAL SERVICES]\n")
	fmt.Printf("Discovered containers: %d | Logical services: %d | Added: %d | Modified: %d | Unchanged: %d | Removed: %d\n",
		len(report.Workloads),
		len(report.LogicalServices),
		len(report.Changes.Added),
		len(report.Changes.Modified),
		len(report.Changes.Unchanged),
		len(report.Changes.Removed),
	)
	for _, svc := range report.LogicalServices {
		fmt.Printf("  - service=%s project=%s tech=%s replicas=%d networks=%v\n",
			svc.Name, svc.Project, svc.Technology, svc.Replicas, svc.Networks)
	}

	fmt.Printf("\n[INTEGRATION RESOLUTION]\n")
	fmt.Printf("Configured: %d | Blocked: %d | Unreachable: %d | Unsupported: %d\n",
		len(report.Resolution.Configured),
		len(report.Resolution.Blocked),
		len(report.Resolution.Unreachable),
		len(report.Resolution.Unsupported),
	)
	for _, c := range report.Resolution.Configured {
		fmt.Printf("  [CONFIGURED]  %s -> receiver=%s endpoint=%s network=%s\n",
			c.Name, c.Receiver, c.Endpoint, c.Network)
	}
	for _, b := range report.Resolution.Blocked {
		fmt.Printf("  [BLOCKED]     %s (%s): %s\n", b.Name, b.Technology, b.Reason)
	}
	for _, u := range report.Resolution.Unreachable {
		fmt.Printf("  [UNREACHABLE] %s (%s): %s\n", u.Name, u.Technology, u.Reason)
	}

	fmt.Printf("\n[COLLECTOR & TELEMETRY]\n")
	fmt.Printf("Collector %s running=%v networks=%v\n",
		report.Collector.ContainerName, report.Collector.Running, report.Collector.Networks)
	if report.Collector.Error != "" {
		fmt.Printf("Collector error: %s\n", report.Collector.Error)
	}
	if report.TelemetrySummary.TotalBatches > 0 {
		fmt.Printf("Telemetry batches exported: %d (%s)\n",
			report.TelemetrySummary.TotalBatches, report.TelemetrySummary.TelemetryFile)
		scopes := make([]string, 0, len(report.TelemetrySummary.ByScope))
		for s := range report.TelemetrySummary.ByScope {
			scopes = append(scopes, s)
		}
		sort.Strings(scopes)
		for _, scope := range scopes {
			st := report.TelemetrySummary.ByScope[scope]
			fmt.Printf("  - scope=%s unique_metrics=%d datapoints=%d sample=%v\n",
				st.ScopeName, st.MetricCount, st.DataPointCount, st.SampleMetrics)
		}
	}
}
