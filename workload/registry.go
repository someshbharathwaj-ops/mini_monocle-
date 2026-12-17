package workload

import (
	"mini-datadog/detector"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type ChangeSet struct {
	Added     []WorkLoad `json:"added,omitempty"`
	Modified  []WorkLoad `json:"modified,omitempty"`
	Unchanged []WorkLoad `json:"unchanged,omitempty"`
	Removed   []WorkLoad `json:"removed,omitempty"`
}

// NormalizeContainers converts discovered Docker container info into normalized WorkLoad entities.
func NormalizeContainers(containers []detector.ContainerInfo) []WorkLoad {
	now := time.Now().UTC()
	workloads := make([]WorkLoad, 0, len(containers))

	for _, ctr := range containers {
		rawName := ""
		if len(ctr.Names) > 0 {
			rawName = strings.TrimPrefix(ctr.Names[0], "/")
		}
		project, service, replica := ExtractServiceIdentity(rawName, ctr.Labels)

		w := WorkLoad{
			ID:                ctr.ID,
			Name:              rawName,
			Runtime:           "DOCKER",
			HostID:            ctr.HostID,
			Image:             ctr.Image,
			State:             ctr.State,
			HealthStatus:      ctr.HealthStatus,
			Command:           ctr.Command,
			Entrypoint:        append([]string(nil), ctr.Entrypoint...),
			Technology:        "unknown",
			LogicalService:    service,
			DeploymentProject: project,
			ReplicaNumber:     replica,
			Labels:            copyMap(ctr.Labels),
			ExposedPorts:      append([]string(nil), ctr.ExposedPorts...),
			ConfigHints:       make(map[string]string),
			FirstSeen:         now,
			LastSeen:          now,
		}

		for k, v := range ctr.EnvMap {
			if IsSensitiveEnvKey(k) {
				w.SetAuthorizedSecret(k, v)
			} else if nonSensitiveHintKeys[strings.ToUpper(k)] {
				w.ConfigHints[k] = v
			}
		}

		w.Endpoints = buildNormalizedEndpoints(ctr)
		for netName := range ctr.Networks {
			if netName != "" {
				w.Networks = append(w.Networks, netName)
			}
		}
		sort.Strings(w.Networks)
		workloads = append(workloads, w)
	}

	return workloads
}

func buildNormalizedEndpoints(ctr detector.ContainerInfo) []EndPoint {
	type epKey struct {
		net  string
		port uint16
		prot string
	}
	seen := make(map[epKey]struct{})
	var endpoints []EndPoint

	type portPair struct {
		priv uint16
		pub  uint16
		prot string
	}
	var ports []portPair
	for _, p := range ctr.Ports {
		if p.PrivatePort == 0 {
			continue
		}
		prot := strings.ToLower(p.Protocol)
		if prot == "" {
			prot = "tcp"
		}
		ports = append(ports, portPair{priv: p.PrivatePort, pub: p.PublicPort, prot: prot})
	}
	// Fall back to image-declared ExposedPorts if Port summary had none
	if len(ports) == 0 {
		for _, spec := range ctr.ExposedPorts {
			portStr, prot, _ := strings.Cut(spec, "/")
			if prot == "" {
				prot = "tcp"
			}
			if parsed, err := strconv.ParseUint(portStr, 10, 16); err == nil && parsed > 0 {
				ports = append(ports, portPair{priv: uint16(parsed), prot: strings.ToLower(prot)})
			}
		}
	}

	netNames := make([]string, 0, len(ctr.Networks))
	for n := range ctr.Networks {
		netNames = append(netNames, n)
	}
	sort.Strings(netNames)

	for _, netName := range netNames {
		ip := ctr.Networks[netName]
		detail := ctr.NetworkDetails[netName]
		if ip == "" {
			ip = detail.IP
		}
		for _, pp := range ports {
			k := epKey{net: netName, port: pp.priv, prot: pp.prot}
			if _, ok := seen[k]; ok {
				continue
			}
			seen[k] = struct{}{}
			endpoints = append(endpoints, EndPoint{
				IP:         ip,
				Port:       pp.priv,
				PublicPort: pp.pub,
				Protocol:   pp.prot,
				Network:    netName,
				NetworkID:  detail.NetworkID,
				Aliases:    append([]string(nil), detail.Aliases...),
				Internal:   detail.Internal,
			})
		}
	}
	return endpoints
}

func copyMap(src map[string]string) map[string]string {
	if len(src) == 0 {
		return nil
	}
	dst := make(map[string]string, len(src))
	for k, v := range src {
		dst[k] = v
	}
	return dst
}

// Registry maintains thread-safe workload state across discovery cycles.
type Registry struct {
	mu           sync.RWMutex
	workloads    map[string]WorkLoad
	fingerprints map[string]string
}

func NewRegistry() *Registry {
	return &Registry{
		workloads:    make(map[string]WorkLoad),
		fingerprints: make(map[string]string),
	}
}

func (r *Registry) Register(w WorkLoad) string {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.upsertLocked(w, time.Now().UTC())
}

func (r *Registry) upsertLocked(w WorkLoad, now time.Time) string {
	if w.LastSeen.IsZero() {
		w.LastSeen = now
	}
	newFP := w.Fingerprint()
	existing, exists := r.workloads[w.ID]
	if !exists {
		if w.FirstSeen.IsZero() {
			w.FirstSeen = now
		}
		r.workloads[w.ID] = w
		r.fingerprints[w.ID] = newFP
		return "added"
	}
	w.FirstSeen = existing.FirstSeen
	if r.fingerprints[w.ID] == newFP {
		existing.LastSeen = w.LastSeen
		r.workloads[w.ID] = existing
		return "unchanged"
	}
	r.workloads[w.ID] = w
	r.fingerprints[w.ID] = newFP
	return "modified"
}

func (r *Registry) Reconcile(discovered []WorkLoad) ChangeSet {
	r.mu.Lock()
	defer r.mu.Unlock()

	now := time.Now().UTC()
	var cs ChangeSet
	seenIDs := make(map[string]struct{}, len(discovered))

	for _, w := range discovered {
		if _, dup := seenIDs[w.ID]; dup {
			continue
		}
		seenIDs[w.ID] = struct{}{}
		status := r.upsertLocked(w, now)
		updated := r.workloads[w.ID]
		switch status {
		case "added":
			cs.Added = append(cs.Added, updated)
		case "modified":
			cs.Modified = append(cs.Modified, updated)
		default:
			cs.Unchanged = append(cs.Unchanged, updated)
		}
	}

	for id, existing := range r.workloads {
		if _, alive := seenIDs[id]; !alive {
			cs.Removed = append(cs.Removed, existing)
			delete(r.workloads, id)
			delete(r.fingerprints, id)
		}
	}

	return cs
}

func (r *Registry) Remove(id string) bool {
	r.mu.Lock()
	defer r.mu.Unlock()
	if _, ok := r.workloads[id]; !ok {
		return false
	}
	delete(r.workloads, id)
	delete(r.fingerprints, id)
	return true
}

func (r *Registry) Get(id string) (WorkLoad, bool) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	w, ok := r.workloads[id]
	return w, ok
}

func (r *Registry) ByTechnology(tech string) []WorkLoad {
	r.mu.RLock()
	defer r.mu.RUnlock()
	var out []WorkLoad
	for _, w := range r.workloads {
		if strings.EqualFold(w.Technology, tech) {
			out = append(out, w)
		}
	}
	return out
}

func (r *Registry) ByLogicalService(serviceName string) []WorkLoad {
	r.mu.RLock()
	defer r.mu.RUnlock()
	var out []WorkLoad
	for _, w := range r.workloads {
		if strings.EqualFold(w.LogicalService, serviceName) {
			out = append(out, w)
		}
	}
	return out
}

func (r *Registry) Snapshot() []WorkLoad {
	r.mu.RLock()
	defer r.mu.RUnlock()
	out := make([]WorkLoad, 0, len(r.workloads))
	for _, w := range r.workloads {
		out = append(out, w)
	}
	sort.Slice(out, func(i, j int) bool {
		return out[i].Name < out[j].Name
	})
	return out
}

func (r *Registry) LogicalServices() []LogicalService {
	return GroupLogicalServices(r.Snapshot())
}
