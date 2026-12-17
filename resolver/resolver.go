package resolver

import (
	"mini-datadog/workload"
	"net"
	"strconv"
)

type CollectorConfig struct {
	WorkloadID string
	Name       string
	Technology string
	Receiver   string
	Endpoint   string
	Signal     string
}

var receiverMap = map[string]string{
	"redis":      "redis",
	"postgresql": "postgresql",
	"mongodb":    "mongodb",
	"mysql":      "mysql",
	"kafka":      "kafkametrics",
	"rabbitmq":   "rabbitmq",
	"nginx":      "nginx",
}

var portMap = map[string]uint16{
	"redis":      6379,
	"postgresql": 5432,
	"mongodb":    27017,
	"mysql":      3306,
	"kafka":      9092,
	"rabbitmq":   15672,
	"nginx":      80,
}

func ResolveCollectors(workloads []workload.WorkLoad) []CollectorConfig {

	var configs []CollectorConfig

	for _, w := range workloads {

		receiver, exists := receiverMap[w.Technology]

		if !exists {
			continue
		}

		for _, ep := range w.Endpoints {

			if ep.Port != portMap[w.Technology] ||
				ep.Protocol != "tcp" ||
				ep.IP == "" {
				continue
			}

			address := net.JoinHostPort(
				ep.IP,
				strconv.Itoa(int(ep.Port)),
			)

			var config CollectorConfig

			config.WorkloadID = w.ID
			config.Name = w.Name
			config.Technology = w.Technology
			config.Receiver = receiver
			config.Endpoint = address
			config.Signal = "metrics"

			configs = append(configs, config)
		}
	}

	return configs
}
