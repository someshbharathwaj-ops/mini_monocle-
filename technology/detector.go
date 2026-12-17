package technology

import (
	"mini-datadog/workload"
	"sort"
	"strings"
)

type CandidateScore struct {
	Technology string   `json:"technology"`
	Score      float64  `json:"score"`
	Evidence   []string `json:"evidence"`
}

type ClassificationResult struct {
	Technology string           `json:"technology"`
	Confidence float64          `json:"confidence"`
	Status     string           `json:"status"` // classified | ambiguous | unknown
	Evidence   []string         `json:"evidence"`
	Candidates []CandidateScore `json:"candidates,omitempty"`
}

type Classifier interface {
	Name() string
	Score(w workload.WorkLoad) []CandidateScore
}

type funcClassifier struct {
	name string
	fn   func(workload.WorkLoad) []CandidateScore
}

func (f funcClassifier) Name() string                               { return f.name }
func (f funcClassifier) Score(w workload.WorkLoad) []CandidateScore { return f.fn(w) }

var defaultClassifiers = []Classifier{
	funcClassifier{name: "database", fn: scoreDatabases},
	funcClassifier{name: "messaging", fn: scoreMessaging},
	funcClassifier{name: "application", fn: scoreApplications},
}

func clampScore(v float64) float64 {
	if v > 1.0 {
		return 1.0
	}
	if v < 0 {
		return 0
	}
	return v
}

// Classify evaluates multi-signal evidence to identify a workload's technology.
func Classify(w workload.WorkLoad) ClassificationResult {
	return ClassifyWith(w, defaultClassifiers)
}

func ClassifyWith(w workload.WorkLoad, classifiers []Classifier) ClassificationResult {
	merged := make(map[string]*CandidateScore)
	for _, c := range classifiers {
		for _, cand := range c.Score(w) {
			if existing, ok := merged[cand.Technology]; ok {
				existing.Score = clampScore(existing.Score + cand.Score*0.5)
				existing.Evidence = append(existing.Evidence, cand.Evidence...)
			} else {
				cp := cand
				cp.Evidence = append([]string(nil), cand.Evidence...)
				merged[cand.Technology] = &cp
			}
		}
	}

	if len(merged) == 0 {
		// Fall back to explicit non-Mini-Monocle label hint if provided
		if hint := strings.TrimSpace(w.Labels["sofyengine.technology"]); hint != "" {
			return ClassificationResult{
				Technology: strings.ToLower(hint),
				Confidence: 0.60,
				Status:     "classified",
				Evidence:   []string{"label:sofyengine.technology"},
			}
		}
		return ClassificationResult{
			Technology: "unknown",
			Confidence: 0,
			Status:     "unknown",
			Evidence:   []string{"no_matching_signals"},
		}
	}

	candidates := make([]CandidateScore, 0, len(merged))
	for _, v := range merged {
		candidates = append(candidates, *v)
	}
	sort.Slice(candidates, func(i, j int) bool {
		if candidates[i].Score != candidates[j].Score {
			return candidates[i].Score > candidates[j].Score
		}
		return candidates[i].Technology < candidates[j].Technology
	})

	top := candidates[0]
	if top.Score < 0.30 {
		return ClassificationResult{
			Technology: "unknown",
			Confidence: top.Score,
			Status:     "unknown",
			Evidence:   top.Evidence,
			Candidates: candidates,
		}
	}

	status := "classified"
	if len(candidates) > 1 && (top.Score-candidates[1].Score) < 0.10 {
		status = "ambiguous"
	}

	return ClassificationResult{
		Technology: top.Technology,
		Confidence: top.Score,
		Status:     status,
		Evidence:   top.Evidence,
		Candidates: candidates,
	}
}

func DetectTechnology(w workload.WorkLoad) string {
	return Classify(w).Technology
}

func ClassifyWorkloads(workloads []workload.WorkLoad) []workload.WorkLoad {
	for i := range workloads {
		res := Classify(workloads[i])
		workloads[i].Technology = res.Technology
		workloads[i].Confidence = res.Confidence
		workloads[i].ClassificationStatus = res.Status
		workloads[i].Evidence = res.Evidence
	}
	return workloads
}
