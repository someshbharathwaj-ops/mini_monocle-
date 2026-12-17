package main

import (
	"context"
	"flag"
	"fmt"
	"mini-datadog/scheduler"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	defaultMode := os.Getenv("SOFY_DISCOVERY_MODE")
	if defaultMode == "" {
		defaultMode = "snapshot"
	}

	modeFlag := flag.String("mode", defaultMode, "Discovery mode: snapshot | periodic | continuous")
	discoveryInterval := flag.Duration("discovery-interval", 15*time.Second, "Rediscovery interval for periodic/continuous modes")
	collectionInterval := flag.String("collection-interval", "10s", "OTel receiver collection_interval")
	collectWait := flag.Duration("collect-wait", 16*time.Second, "Wait duration in snapshot mode to collect initial metrics")
	dryRun := flag.Bool("dry-run", false, "Discover and generate OTel config without starting collector container")
	keepCollector := flag.Bool("keep-collector", false, "Keep managed OTel collector running after snapshot mode finishes")
	flag.Parse()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	runner := scheduler.NewRunner(scheduler.RunConfig{
		Mode:               scheduler.DiscoveryMode(*modeFlag),
		DiscoveryInterval:  *discoveryInterval,
		CollectionInterval: *collectionInterval,
		CollectionWait:     *collectWait,
		DryRun:             *dryRun,
		KeepCollector:      *keepCollector,
	})

	if _, err := runner.Run(ctx); err != nil {
		fmt.Fprintln(os.Stderr, "Mini-Datadog error:", err)
		os.Exit(1)
	}
}
