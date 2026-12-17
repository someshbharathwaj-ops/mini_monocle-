package technology

import "mini-datadog/workload"

var PortProtocolHints = map[uint16]string{
	5432:  "postgresql",
	27017: "mongodb",
	6379:  "redis",
	3306:  "mysql",
	5672:  "amqp",
	15672: "rabbitmq-http",
	9092:  "kafka",
	9093:  "kafka-controller",
	50051: "grpc",
	80:    "http",
	8080:  "http",
}

func HasPort(w workload.WorkLoad, target uint16) bool {
	for _, ep := range w.Endpoints {
		if ep.Port == target {
			return true
		}
	}
	return false
}
