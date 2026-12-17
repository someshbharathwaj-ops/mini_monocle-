package resolver

import (
	"fmt"
	"mini-datadog/workload"
	"sort"
	"strconv"
	"strings"
	"time"
)

type CollectorConfig struct {
	WorkloadID          string            `json:"workload_id"`
	Name                string            `json:"name"`
	LogicalService      string            `json:"logical_service,omitempty"`
	DeploymentProject   string            `json:"deployment_project,omitempty"`
	HostID              string            `json:"host_id,omitempty"`
	Technology          string            `json:"technology"`
	Receiver            string            `json:"receiver"`
	Endpoint            string            `json:"endpoint"`
	Network             string            `json:"network,omitempty"`
	InternalNetwork     bool              `json:"internal_network,omitempty"`
	Signal              string            `json:"signal"`
	CollectionInterval  string            `json:"collection_interval,omitempty"`
	Username            string            `json:"username,omitempty"`
	PasswordEnvVar      string            `json:"password_env_var,omitempty"`
	SecretRef           string            `json:"secret_ref,omitempty"`
	TrustAuth           bool              `json:"trust_auth,omitempty"`
	AuthDatabase        string            `json:"auth_database,omitempty"`
	Databases           []string          `json:"databases,omitempty"`
	ProtocolVersion     string            `json:"protocol_version,omitempty"`
	Scrapers            []string          `json:"scrapers,omitempty"`
	AdvertisedListeners string            `json:"advertised_listeners,omitempty"`
	TLS                 TLSConfig         `json:"tls,omitempty"`
	PublicPort          uint16            `json:"public_port,omitempty"`
	ResourceAttributes  map[string]string `json:"resource_attributes,omitempty"`

	// Runtime environment secrets passed directly to collector process (never serialized).
	runtimeEnv map[string]string
}

func (c *CollectorConfig) setRuntimeSecret(key, value string) {
	if c.runtimeEnv == nil {
		c.runtimeEnv = make(map[string]string)
	}
	c.runtimeEnv[key] = value
}

func (c CollectorConfig) RuntimeEnv() map[string]string {
	if len(c.runtimeEnv) == 0 {
		return nil
	}
	out := make(map[string]string, len(c.runtimeEnv))
	for k, v := range c.runtimeEnv {
		out[k] = v
	}
	return out
}

type IntegrationDiagnostic struct {
	WorkloadID     string `json:"workload_id"`
	Name           string `json:"name"`
	LogicalService string `json:"logical_service,omitempty"`
	Technology     string `json:"technology"`
	Receiver       string `json:"receiver,omitempty"`
	Network        string `json:"network,omitempty"`
	Endpoint       string `json:"endpoint,omitempty"`
	Status         string `json:"status"` // configured | blocked | unreachable | unsupported | failed
	Reason         string `json:"reason"`
}

type ResolutionPlan struct {
	Configured       []CollectorConfig       `json:"configured"`
	Blocked          []IntegrationDiagnostic `json:"blocked,omitempty"`
	Unreachable      []IntegrationDiagnostic `json:"unreachable,omitempty"`
	Unsupported      []IntegrationDiagnostic `json:"unsupported,omitempty"`
	RequiredNetworks []string                `json:"required_networks,omitempty"`
}

// ResolvePlan inspects workloads, validates receiver requirements and network reachability, and deduplicates collector plans.
func ResolvePlan(workloads []workload.WorkLoad, registry *BuilderRegistry, settings IntegrationSettingsFile) ResolutionPlan {
	if registry == nil {
		registry = NewDefaultBuilderRegistry()
	}

	var plan ResolutionPlan
	dedup := make(map[string]struct{})
	networkSet := make(map[string]struct{})

	for _, w := range workloads {
		tmpl, supported := DefaultTemplates[w.Technology]
		if !supported {
			plan.Unsupported = append(plan.Unsupported, IntegrationDiagnostic{
				WorkloadID:     w.ID,
				Name:           w.Name,
				LogicalService: w.LogicalService,
				Technology:     w.Technology,
				Status:         "unsupported",
				Reason:         "no telemetry receiver template registered for technology",
			})
			continue
		}

		dedupKey := w.ID + "|" + tmpl.ReceiverName + "|" + tmpl.Signal
		if _, exists := dedup[dedupKey]; exists {
			continue
		}
		dedup[dedupKey] = struct{}{}

		override := settings.Integrations[w.Technology]
		interval := firstNonEmpty(override.CollectionInterval, settings.CollectionInterval, tmpl.CollectionInterval)

		cand, hasPort := SelectBestEndpoint(w, tmpl.DefaultPort, tmpl.Scheme)
		if !hasPort {
			reason := fmt.Sprintf("expected port %d/%s not exposed on discovered workload", tmpl.DefaultPort, "tcp")
			if w.Technology == "rabbitmq" {
				reason = "RabbitMQ management API port 15672 not available (management plugin disabled or port not exposed)"
			}
			plan.Blocked = append(plan.Blocked, IntegrationDiagnostic{
				WorkloadID:     w.ID,
				Name:           w.Name,
				LogicalService: w.LogicalService,
				Technology:     w.Technology,
				Receiver:       tmpl.ReceiverName,
				Status:         "blocked",
				Reason:         reason,
			})
			continue
		}

		cfg := CollectorConfig{
			WorkloadID:         w.ID,
			Name:               w.Name,
			LogicalService:     w.LogicalService,
			DeploymentProject:  w.DeploymentProject,
			HostID:             w.HostID,
			Technology:         w.Technology,
			Receiver:           tmpl.ReceiverName,
			Endpoint:           cand.Address,
			Network:            cand.Network,
			InternalNetwork:    cand.Internal,
			Signal:             tmpl.Signal,
			CollectionInterval: interval,
			PublicPort:         cand.PublicPort,
			ResourceAttributes: buildResourceAttributes(w, tmpl, cand),
		}

		if blockedReason := resolveAuthRequirements(w, tmpl, override, &cfg); blockedReason != "" {
			plan.Blocked = append(plan.Blocked, IntegrationDiagnostic{
				WorkloadID:     w.ID,
				Name:           w.Name,
				LogicalService: w.LogicalService,
				Technology:     w.Technology,
				Receiver:       tmpl.ReceiverName,
				Network:        cand.Network,
				Endpoint:       cand.Address,
				Status:         "blocked",
				Reason:         blockedReason,
			})
			continue
		}

		if w.Technology == "kafka" {
			if mismatch := InspectKafkaAdvertisedMismatch(cfg.AdvertisedListeners, cand.Network); mismatch != "" {
				plan.Unreachable = append(plan.Unreachable, IntegrationDiagnostic{
					WorkloadID:     w.ID,
					Name:           w.Name,
					LogicalService: w.LogicalService,
					Technology:     w.Technology,
					Receiver:       tmpl.ReceiverName,
					Network:        cand.Network,
					Endpoint:       cand.Address,
					Status:         "unreachable",
					Reason:         mismatch,
				})
				continue
			}
		}

		// If the port is published on the host, perform a direct TCP dial check immediately.
		if cand.PublicPort > 0 {
			if err := ValidateHostReachability(cand.PublicPort, 800*time.Millisecond); err != nil {
				plan.Unreachable = append(plan.Unreachable, IntegrationDiagnostic{
					WorkloadID:     w.ID,
					Name:           w.Name,
					LogicalService: w.LogicalService,
					Technology:     w.Technology,
					Receiver:       tmpl.ReceiverName,
					Network:        cand.Network,
					Endpoint:       cand.Address,
					Status:         "unreachable",
					Reason:         fmt.Sprintf("published host port %d unreachable: %v", cand.PublicPort, err),
				})
				continue
			}
		}

		builder, ok := registry.Get(tmpl.ReceiverName)
		if !ok {
			plan.Blocked = append(plan.Blocked, IntegrationDiagnostic{
				WorkloadID:     w.ID,
				Name:           w.Name,
				LogicalService: w.LogicalService,
				Technology:     w.Technology,
				Receiver:       tmpl.ReceiverName,
				Status:         "blocked",
				Reason:         "receiver builder not registered",
			})
			continue
		}
		if _, err := builder.Build(cfg); err != nil {
			plan.Blocked = append(plan.Blocked, IntegrationDiagnostic{
				WorkloadID:     w.ID,
				Name:           w.Name,
				LogicalService: w.LogicalService,
				Technology:     w.Technology,
				Receiver:       tmpl.ReceiverName,
				Network:        cand.Network,
				Endpoint:       cand.Address,
				Status:         "blocked",
				Reason:         fmt.Sprintf("invalid receiver configuration: %v", err),
			})
			continue
		}

		if cand.Network != "" && cand.Network != "host" {
			networkSet[cand.Network] = struct{}{}
		}
		plan.Configured = append(plan.Configured, cfg)
	}

	for nw := range networkSet {
		plan.RequiredNetworks = append(plan.RequiredNetworks, nw)
	}
	sort.Strings(plan.RequiredNetworks)

	return plan
}

func buildResourceAttributes(w workload.WorkLoad, tmpl IntegrationTemplate, cand EndpointCandidate) map[string]string {
	attrs := map[string]string{
		"service.name":              firstNonEmpty(w.LogicalService, strings.TrimPrefix(w.Name, "/")),
		"service.instance.id":       w.ID,
		"container.id":              w.ID,
		"container.name":            strings.TrimPrefix(w.Name, "/"),
		"container.image.name":      w.Image,
		"sofyengine.workload.id":    w.ID,
		"sofyengine.technology":     w.Technology,
		"sofyengine.collection.src": "opentelemetry-collector",
		"sofyengine.collector.rx":   tmpl.ReceiverName,
		"server.address":            cand.Host,
		"server.port":               strconv.Itoa(int(cand.Port)),
	}
	if w.HostID != "" {
		attrs["host.id"] = w.HostID
	}
	if w.DeploymentProject != "" {
		attrs["service.namespace"] = w.DeploymentProject
		attrs["deployment.project"] = w.DeploymentProject
	}
	if cand.Network != "" {
		attrs["network.name"] = cand.Network
	}
	if tmpl.DBSystemSemantic != "" {
		attrs["db.system"] = tmpl.DBSystemSemantic
	}
	return attrs
}

// ResolveCollectors preserves backwards compatibility with the original planner signature.
func ResolveCollectors(workloads []workload.WorkLoad) []CollectorConfig {
	plan := ResolvePlan(workloads, NewDefaultBuilderRegistry(), LoadIntegrationSettings(""))
	return plan.Configured
}
