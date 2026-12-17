package technology

import (
	"mini-datadog/workload"
	"strings"
)

func scoreApplications(w workload.WorkLoad) []CandidateScore {
	img := strings.ToLower(w.Image)
	cmd := strings.ToLower(w.Command + " " + strings.Join(w.Entrypoint, " "))

	var scores []CandidateScore

	// Nginx
	var nxScore float64
	var nxEv []string
	if strings.Contains(img, "nginx") || strings.Contains(img, "api-gateway") {
		nxScore += 0.50
		nxEv = append(nxEv, "image:nginx/gateway")
	}
	if strings.Contains(cmd, "nginx") {
		nxScore += 0.35
		nxEv = append(nxEv, "command:nginx")
	}
	if HasPort(w, 80) || HasPort(w, 8080) {
		nxScore += 0.15
		nxEv = append(nxEv, "port:80/8080")
	}
	if nxScore > 0 {
		scores = append(scores, CandidateScore{Technology: "nginx", Score: clampScore(nxScore), Evidence: nxEv})
	}

	// Python / FastAPI / Worker
	var pyScore float64
	var pyEv []string
	if strings.Contains(cmd, "uvicorn") || strings.Contains(cmd, "python") || strings.Contains(cmd, "gunicorn") {
		pyScore += 0.50
		pyEv = append(pyEv, "command:python/uvicorn")
	}
	if strings.Contains(img, "python") {
		pyScore += 0.30
		pyEv = append(pyEv, "image:python")
	}
	if pyScore > 0 {
		scores = append(scores, CandidateScore{Technology: "python", Score: clampScore(pyScore), Evidence: pyEv})
	}

	// Node.js
	var ndScore float64
	var ndEv []string
	if strings.Contains(cmd, "node ") || strings.Contains(cmd, "node\t") || strings.HasPrefix(strings.TrimSpace(cmd), "node") {
		ndScore += 0.50
		ndEv = append(ndEv, "command:node")
	}
	if strings.Contains(img, "node") {
		ndScore += 0.30
		ndEv = append(ndEv, "image:node")
	}
	if ndScore > 0 {
		scores = append(scores, CandidateScore{Technology: "nodejs", Score: clampScore(ndScore), Evidence: ndEv})
	}

	// Go / gRPC
	var goScore float64
	var goEv []string
	if strings.Contains(cmd, "inventory-service") || strings.Contains(img, "golang") || HasPort(w, 50051) {
		if HasPort(w, 50051) {
			goScore += 0.45
			goEv = append(goEv, "port:50051_grpc")
		}
		if strings.Contains(cmd, "inventory-service") || strings.Contains(img, "golang") {
			goScore += 0.35
			goEv = append(goEv, "binary/image:go")
		}
	}
	if goScore > 0 {
		scores = append(scores, CandidateScore{Technology: "go", Score: clampScore(goScore), Evidence: goEv})
	}

	return scores
}
