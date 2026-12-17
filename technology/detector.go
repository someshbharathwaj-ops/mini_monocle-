package technology

import (
	"mini-datadog/workload"
	"strings"
)

func DetectTechnology(w workload.WorkLoad) string {
	evidence := strings.ToLower(w.Image + " " + w.Command)
	if strings.Contains(evidence, "redis") {
		return "redis"
	}
	if strings.Contains(evidence, "postgres") {
		return "postgresql"
	}
	if strings.Contains(evidence, "mongo") {
		return "mongodb"
	}
	if strings.Contains(evidence, "mysql") {
		return "mysql"
	}
	if strings.Contains(evidence, "kafka") {
		return "kafka"
	}
	if strings.Contains(evidence, "rabbitmq") {
		return "rabbitmq"
	}
	if strings.Contains(evidence, "nginx") {
		return "nginx"
	}
	if strings.Contains(evidence, "python") || strings.Contains(evidence, "uvicorn") {
		return "python"
	}
	if strings.Contains(evidence, "node") {
		return "nodejs"
	}
	if strings.Contains(evidence, "java") {
		return "java"
	}
	return "unknown"
}

func ClassifyWorkloads(workloads []workload.WorkLoad) []workload.WorkLoad {
	for i := range workloads {
		workloads[i].Technology = DetectTechnology(workloads[i])
	}
	return workloads

}
