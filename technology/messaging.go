package technology

import (
	"mini-datadog/workload"
	"strings"
)

func scoreMessaging(w workload.WorkLoad) []CandidateScore {
	img := strings.ToLower(w.Image)
	cmd := strings.ToLower(w.Command + " " + strings.Join(w.Entrypoint, " "))
	svc := strings.ToLower(w.LogicalService)

	var scores []CandidateScore

	// RabbitMQ
	var rmqScore float64
	var rmqEv []string
	if strings.Contains(img, "rabbitmq") {
		rmqScore += 0.55
		rmqEv = append(rmqEv, "image:rabbitmq")
	}
	if strings.Contains(cmd, "rabbitmq") {
		rmqScore += 0.25
		rmqEv = append(rmqEv, "command:rabbitmq")
	}
	if HasPort(w, 5672) {
		rmqScore += 0.15
		rmqEv = append(rmqEv, "port:5672")
	}
	if HasPort(w, 15672) {
		rmqScore += 0.20
		rmqEv = append(rmqEv, "port:15672_management")
	}
	if w.ConfigHints["RABBITMQ_DEFAULT_USER"] != "" {
		rmqScore += 0.15
		rmqEv = append(rmqEv, "env:RABBITMQ_DEFAULT_USER")
	}
	if rmqScore > 0 {
		scores = append(scores, CandidateScore{Technology: "rabbitmq", Score: clampScore(rmqScore), Evidence: rmqEv})
	}

	// Kafka (KRaft or ZooKeeper-backed)
	var kScore float64
	var kEv []string
	if strings.Contains(img, "kafka") {
		kScore += 0.50
		kEv = append(kEv, "image:kafka")
	}
	if strings.Contains(cmd, "kafka") {
		kScore += 0.20
		kEv = append(kEv, "command:kafka")
	}
	if w.ConfigHints["KAFKA_PROCESS_ROLES"] != "" || w.ConfigHints["KAFKA_ADVERTISED_LISTENERS"] != "" {
		kScore += 0.35
		kEv = append(kEv, "env:KAFKA_KRAFT_CONFIG")
	}
	if HasPort(w, 9092) {
		kScore += 0.20
		kEv = append(kEv, "port:9092")
	}
	if strings.Contains(svc, "kafka") {
		kScore += 0.10
		kEv = append(kEv, "service_label:kafka")
	}
	if kScore > 0 {
		scores = append(scores, CandidateScore{Technology: "kafka", Score: clampScore(kScore), Evidence: kEv})
	}

	return scores
}
