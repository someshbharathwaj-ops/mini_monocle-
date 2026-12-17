package workload

import (
	"sort"
	"strings"
)

var sensitiveEnvTokens = []string{
	"PASSWORD",
	"PASS",
	"SECRET",
	"TOKEN",
	"PRIVATE_KEY",
	"API_KEY",
	"CREDENTIAL",
}

var nonSensitiveHintKeys = map[string]bool{
	"POSTGRES_USER":              true,
	"POSTGRES_DB":                true,
	"POSTGRES_HOST_AUTH_METHOD":  true,
	"PGUSER":                     true,
	"PGDATABASE":                 true,
	"MONGO_INITDB_ROOT_USERNAME": true,
	"MONGO_INITDB_DATABASE":      true,
	"MONGO_DB":                   true,
	"RABBITMQ_DEFAULT_USER":      true,
	"RABBITMQ_DEFAULT_VHOST":     true,
	"KAFKA_PROCESS_ROLES":        true,
	"KAFKA_LISTENERS":            true,
	"KAFKA_ADVERTISED_LISTENERS": true,
	"KAFKA_NODE_ID":              true,
	"OBSERVABILITY_PROFILE":      true,
}

func IsSensitiveEnvKey(key string) bool {
	upper := strings.ToUpper(strings.TrimSpace(key))
	if nonSensitiveHintKeys[upper] {
		return false
	}
	for _, tok := range sensitiveEnvTokens {
		if strings.Contains(upper, tok) {
			return true
		}
	}
	return false
}

func ExtractServiceIdentity(name string, labels map[string]string) (project, service, replica string) {
	if labels != nil {
		project = strings.TrimSpace(labels["com.docker.compose.project"])
		service = strings.TrimSpace(labels["com.docker.compose.service"])
		replica = strings.TrimSpace(labels["com.docker.compose.container-number"])
		if service == "" {
			service = strings.TrimSpace(labels["app.kubernetes.io/name"])
		}
		if service == "" {
			service = strings.TrimSpace(labels["app"])
		}
	}
	if service == "" {
		clean := strings.TrimPrefix(strings.TrimSpace(name), "/")
		if project != "" && strings.HasPrefix(clean, project+"-") {
			rest := strings.TrimPrefix(clean, project+"-")
			if idx := strings.LastIndex(rest, "-"); idx > 0 {
				service = rest[:idx]
				if replica == "" {
					replica = rest[idx+1:]
				}
			} else {
				service = rest
			}
		} else {
			service = clean
		}
	}
	if replica == "" {
		replica = "1"
	}
	return project, service, replica
}

// GroupLogicalServices aggregates individual container workloads into logical services and replica counts.
func GroupLogicalServices(workloads []WorkLoad) []LogicalService {
	grouped := make(map[string]*LogicalService)
	netSets := make(map[string]map[string]struct{})

	for _, w := range workloads {
		serviceName := w.LogicalService
		if serviceName == "" {
			serviceName = strings.TrimPrefix(w.Name, "/")
		}
		key := w.HostID + "|" + w.DeploymentProject + "|" + serviceName
		svc, ok := grouped[key]
		if !ok {
			svc = &LogicalService{
				Key:        key,
				Name:       serviceName,
				Project:    w.DeploymentProject,
				HostID:     w.HostID,
				Technology: w.Technology,
			}
			grouped[key] = svc
			netSets[key] = make(map[string]struct{})
		}
		if svc.Technology == "" || svc.Technology == "unknown" {
			svc.Technology = w.Technology
		}
		svc.Replicas++
		svc.Instances = append(svc.Instances, w.ID)
		for _, n := range w.Networks {
			if n != "" {
				netSets[key][n] = struct{}{}
			}
		}
		for _, ep := range w.Endpoints {
			if ep.Network != "" {
				netSets[key][ep.Network] = struct{}{}
			}
		}
	}

	out := make([]LogicalService, 0, len(grouped))
	for key, svc := range grouped {
		sort.Strings(svc.Instances)
		for n := range netSets[key] {
			svc.Networks = append(svc.Networks, n)
		}
		sort.Strings(svc.Networks)
		out = append(out, *svc)
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].Project != out[j].Project {
			return out[i].Project < out[j].Project
		}
		return out[i].Name < out[j].Name
	})
	return out
}
