package workload

import (
	"mini-datadog/detector"
)

func NormalizeContainers(containers []detector.ContainerInfo) []WorkLoad {
	var workloads []WorkLoad

	for _, ctr := range containers {
		var w WorkLoad

		w.ID = ctr.ID
		w.Runtime = "DOCKER"
		w.Image = ctr.Image
		w.State = ctr.State
		w.Command = ctr.Command
		w.Labels = ctr.Labels
		w.Technology = "unknown"
		if len(ctr.Names) > 0 {
			w.Name = ctr.Names[0]
		}

		for network, ip := range ctr.Networks {
			for _, port := range ctr.Ports {

				endpoint := EndPoint{
					IP:       ip,
					Port:     port.PrivatePort,
					Protocol: port.Protocol,
					Network:  network,
				}

				w.Endpoints = append(w.Endpoints, endpoint)
			}
		}
		workloads = append(workloads, w)
	}

	return workloads
}
