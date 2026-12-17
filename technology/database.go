package technology

import (
	"mini-datadog/workload"
	"strings"
)

func scoreDatabases(w workload.WorkLoad) []CandidateScore {
	img := strings.ToLower(w.Image)
	cmd := strings.ToLower(w.Command + " " + strings.Join(w.Entrypoint, " "))
	svc := strings.ToLower(w.LogicalService)
	ociTitle := strings.ToLower(w.Labels["org.opencontainers.image.title"])

	var scores []CandidateScore

	// Redis
	var rScore float64
	var rEv []string
	if strings.Contains(img, "redis") || strings.Contains(ociTitle, "redis") {
		rScore += 0.55
		rEv = append(rEv, "image/label:redis")
	}
	if strings.Contains(cmd, "redis-server") {
		rScore += 0.30
		rEv = append(rEv, "command:redis-server")
	}
	if HasPort(w, 6379) {
		rScore += 0.20
		rEv = append(rEv, "port:6379")
	}
	if strings.Contains(svc, "redis") {
		rScore += 0.10
		rEv = append(rEv, "service_label:redis")
	}
	if rScore > 0 {
		scores = append(scores, CandidateScore{Technology: "redis", Score: clampScore(rScore), Evidence: rEv})
	}

	// PostgreSQL
	var pScore float64
	var pEv []string
	if strings.Contains(img, "postgres") || strings.Contains(ociTitle, "postgres") {
		pScore += 0.55
		pEv = append(pEv, "image/label:postgres")
	}
	if strings.Contains(cmd, "postgres") || strings.Contains(cmd, "docker-entrypoint.sh") && w.ConfigHints["POSTGRES_DB"] != "" {
		pScore += 0.20
		pEv = append(pEv, "command:postgres")
	}
	if w.ConfigHints["POSTGRES_DB"] != "" || w.ConfigHints["POSTGRES_USER"] != "" {
		pScore += 0.25
		pEv = append(pEv, "env:POSTGRES_DB/USER")
	}
	if HasPort(w, 5432) {
		pScore += 0.20
		pEv = append(pEv, "port:5432")
	}
	if pScore > 0 {
		scores = append(scores, CandidateScore{Technology: "postgresql", Score: clampScore(pScore), Evidence: pEv})
	}

	// MongoDB
	var mScore float64
	var mEv []string
	if strings.Contains(img, "mongo") || strings.Contains(ociTitle, "mongo") {
		mScore += 0.55
		mEv = append(mEv, "image/label:mongo")
	}
	if strings.Contains(cmd, "mongod") {
		mScore += 0.30
		mEv = append(mEv, "command:mongod")
	}
	if HasPort(w, 27017) {
		mScore += 0.20
		mEv = append(mEv, "port:27017")
	}
	if w.ConfigHints["MONGO_INITDB_ROOT_USERNAME"] != "" || w.ConfigHints["MONGO_INITDB_DATABASE"] != "" {
		mScore += 0.20
		mEv = append(mEv, "env:MONGO_INITDB")
	}
	if mScore > 0 {
		scores = append(scores, CandidateScore{Technology: "mongodb", Score: clampScore(mScore), Evidence: mEv})
	}

	// MySQL
	var myScore float64
	var myEv []string
	if strings.Contains(img, "mysql") || strings.Contains(img, "mariadb") {
		myScore += 0.55
		myEv = append(myEv, "image:mysql/mariadb")
	}
	if strings.Contains(cmd, "mysqld") {
		myScore += 0.30
		myEv = append(myEv, "command:mysqld")
	}
	if HasPort(w, 3306) {
		myScore += 0.20
		myEv = append(myEv, "port:3306")
	}
	if myScore > 0 {
		scores = append(scores, CandidateScore{Technology: "mysql", Score: clampScore(myScore), Evidence: myEv})
	}

	return scores
}
