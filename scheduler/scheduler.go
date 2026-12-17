package scheduler

import (
	"context"
	"fmt"
	"mini-datadog/collector"
	"mini-datadog/detector"
	"mini-datadog/listener"
	"mini-datadog/output"
	"mini-datadog/resolver"
	"mini-datadog/technology"
	"mini-datadog/workload"
	"os"
	"path/filepath"
	"time"
)

type RunConfig struct {
	Mode               DiscoveryMode
	DiscoveryInterval  time.Duration
	CollectionInterval string
	CollectionWait     time.Duration
	DryRun             bool
	KeepCollector      bool
	ConfigOutputPath   string
	ReportOutputPath   string
	TelemetryPath      string
}

type Runner struct {
	cfg      RunConfig
	registry *workload.Registry
	builders *resolver.BuilderRegistry
	settings resolver.IntegrationSettingsFile
}

func NewRunner(cfg RunConfig) *Runner {
	settings := resolver.LoadIntegrationSettings("")
	if cfg.Mode == "" {
		cfg.Mode = ParseDiscoveryMode(settings.DiscoveryMode)
	}
	if cfg.DiscoveryInterval <= 0 {
		if parsed, err := time.ParseDuration(settings.DiscoveryInterval); err == nil && parsed > 0 {
			cfg.DiscoveryInterval = parsed
		} else {
			cfg.DiscoveryInterval = 15 * time.Second
		}
	}
	if cfg.CollectionInterval != "" {
		settings.CollectionInterval = cfg.CollectionInterval
	}
	if cfg.ConfigOutputPath == "" {
		cfg.ConfigOutputPath = filepath.Join("configs", "otel-config.yaml")
	}
	if cfg.ReportOutputPath == "" {
		cfg.ReportOutputPath = filepath.Join("output", "discovery-report.json")
	}
	if cfg.TelemetryPath == "" {
		cfg.TelemetryPath = filepath.Join("output", "telemetry.json")
	}
	return &Runner{
		cfg:      cfg,
		registry: workload.NewRegistry(),
		builders: resolver.NewDefaultBuilderRegistry(),
		settings: settings,
	}
}

func (r *Runner) Run(ctx context.Context) (output.DiscoveryReport, error) {
	cli, dockerInfo, err := detector.NewDockerClient(ctx)
	env := detector.EnvironmentReport{
		OS:           detector.DetectOS(),
		Docker:       dockerInfo,
		Capabilities: detector.DetectCapabilities(dockerInfo.Accessible),
		Permissions:  detector.DetectPermissions(dockerInfo),
		Kubernetes:   detector.DetectKubernetes(),
	}
	if err != nil {
		report := output.DiscoveryReport{
			GeneratedAt:   time.Now().UTC(),
			DiscoveryMode: string(r.cfg.Mode),
			Environment:   env,
		}
		output.PrintConsoleSummary(report)
		_ = output.WriteDiscoveryReport(r.cfg.ReportOutputPath, report)
		return report, err
	}
	defer cli.Close()

	mgr := collector.NewManager(collector.ManagerOptions{
		DockerHost: dockerInfo.Endpoint,
		OutputDir:  filepath.Dir(r.cfg.TelemetryPath),
	})

	runCycle := func() (output.DiscoveryReport, error) {
		containers := detector.DetectContainersWithClient(ctx, cli, dockerInfo.HostID)
		workloads := workload.NormalizeContainers(containers)
		workloads = technology.ClassifyWorkloads(workloads)
		changes := r.registry.Reconcile(workloads)
		snapshot := r.registry.Snapshot()
		logicalSvcs := r.registry.LogicalServices()

		plan := resolver.ResolvePlan(snapshot, r.builders, r.settings)

		var colErr error
		if !r.cfg.DryRun && len(plan.Configured) > 0 {
			// Reset telemetry file in snapshot mode so summary reflects fresh collection
			if r.cfg.Mode == ModeSnapshot {
				_ = os.Remove(r.cfg.TelemetryPath)
			}
			bundle, genErr := output.GenerateOTelConfigWithRegistry(plan.Configured, r.builders, r.cfg.ConfigOutputPath)
			if genErr != nil {
				colErr = genErr
			} else {
				if _, recErr := mgr.Reconcile(ctx, bundle, plan.RequiredNetworks); recErr != nil {
					colErr = recErr
				} else if r.cfg.Mode == ModeSnapshot && r.cfg.CollectionWait > 0 {
					select {
					case <-time.After(r.cfg.CollectionWait):
					case <-ctx.Done():
					}
				}
			}
		} else if len(plan.Configured) > 0 {
			_, colErr = output.GenerateOTelConfigWithRegistry(plan.Configured, r.builders, r.cfg.ConfigOutputPath)
			if colErr == nil && r.cfg.DryRun {
				// Still validate config schema if requested via dry-run when Docker is present
			}
		}

		telemetrySummary := output.ParseTelemetrySummary(r.cfg.TelemetryPath)
		report := output.DiscoveryReport{
			GeneratedAt:      time.Now().UTC(),
			DiscoveryMode:    string(r.cfg.Mode),
			Environment:      env,
			LogicalServices:  logicalSvcs,
			Workloads:        snapshot,
			Changes:          changes,
			Resolution:       plan,
			Collector:        mgr.ToReport(colErr),
			TelemetrySummary: telemetrySummary,
		}
		_ = output.WriteDiscoveryReport(r.cfg.ReportOutputPath, report)
		output.PrintConsoleSummary(report)
		return report, colErr
	}

	if r.cfg.Mode == ModeSnapshot {
		report, cycleErr := runCycle()
		if !r.cfg.DryRun && !r.cfg.KeepCollector {
			_ = mgr.Stop(context.Background())
		}
		return report, cycleErr
	}

	defer func() {
		if !r.cfg.DryRun && !r.cfg.KeepCollector {
			_ = mgr.Stop(context.Background())
		}
	}()

	lastReport, lastErr := runCycle()

	if r.cfg.Mode == ModePeriodic {
		ticker := time.NewTicker(r.cfg.DiscoveryInterval)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return lastReport, lastErr
			case <-ticker.C:
				lastReport, lastErr = runCycle()
			}
		}
	}

	// Continuous event-driven mode with periodic safety reconciliation
	dockerListener := listener.DockerListener{Client: cli}
	eventsCh, errCh := dockerListener.Watch(ctx)
	resync := time.NewTicker(r.cfg.DiscoveryInterval)
	defer resync.Stop()

	for {
		select {
		case <-ctx.Done():
			return lastReport, lastErr
		case evErr, ok := <-errCh:
			if ok && evErr != nil {
				fmt.Println("Event watcher error (falling back to periodic resync):", evErr)
			}
			errCh = nil
		case ev, ok := <-eventsCh:
			if !ok {
				eventsCh = nil
				continue
			}
			fmt.Printf("[event] source=%s action=%s id=%s\n", ev.Source, ev.Action, ev.SubjectID)
			// Brief debounce to allow Docker Compose container startup/networking to settle
			select {
			case <-time.After(1 * time.Second):
			case <-ctx.Done():
				return lastReport, lastErr
			}
			lastReport, lastErr = runCycle()
		case <-resync.C:
			lastReport, lastErr = runCycle()
		}
	}
}
