package main

import (
	"fmt"

	"mini-datadog/detector"
	"mini-datadog/output"
	"mini-datadog/resolver"
	"mini-datadog/technology"
	"mini-datadog/workload"
)

func main() {

	fmt.Println("===== MINI-DATADOG =====")

	osInfo := detector.DetectOS()

	fmt.Println("Agent OS:", osInfo.OS)

	dockerInfo := detector.DetectDocker()

	if !dockerInfo.Accessible {
		fmt.Println("Docker is not accessible")
		return
	}

	containers := detector.DetectContainer()

	workloads := workload.NormalizeContainers(containers)

	workloads = technology.ClassifyWorkloads(workloads)

	configs := resolver.ResolveCollectors(workloads)

	fmt.Println("Discovered workloads:", len(workloads))
	fmt.Println("Proposed receivers:", len(configs))

	err := output.GenerateOTelConfig(configs)

	if err != nil {
		fmt.Println("Configuration error:", err)
		return
	}

	fmt.Println("\n===== OPENTELEMETRY OUTPUT =====")

	err = output.StartOTel("mini-monocle-full_data_net")

	if err != nil {
		fmt.Println("OpenTelemetry error:", err)
		return
	}
}
