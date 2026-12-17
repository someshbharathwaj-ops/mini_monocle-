package workload

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"time"
)

type EndPoint struct {
	IP         string   `json:"ip"`
	Port       uint16   `json:"port"`
	PublicPort uint16   `json:"public_port,omitempty"`
	Protocol   string   `json:"protocol"`
	Network    string   `json:"network"`
	NetworkID  string   `json:"network_id,omitempty"`
	Aliases    []string `json:"aliases,omitempty"`
	Internal   bool     `json:"internal"`
}

type LogicalService struct {
	Key        string   `json:"key"`
	Name       string   `json:"name"`
	Project    string   `json:"project,omitempty"`
	HostID     string   `json:"host_id,omitempty"`
	Technology string   `json:"technology"`
	Replicas   int      `json:"replicas"`
	Instances  []string `json:"instances"`
	Networks   []string `json:"networks,omitempty"`
}

type WorkLoad struct {
	ID                   string            `json:"id"`
	Name                 string            `json:"name"`
	Runtime              string            `json:"runtime"`
	HostID               string            `json:"host_id,omitempty"`
	Image                string            `json:"image"`
	State                string            `json:"state"`
	HealthStatus         string            `json:"health_status,omitempty"`
	Command              string            `json:"command"`
	Entrypoint           []string          `json:"entrypoint,omitempty"`
	Technology           string            `json:"technology"`
	Confidence           float64           `json:"confidence,omitempty"`
	ClassificationStatus string            `json:"classification_status,omitempty"`
	Evidence             []string          `json:"evidence,omitempty"`
	LogicalService       string            `json:"logical_service,omitempty"`
	DeploymentProject    string            `json:"deployment_project,omitempty"`
	ReplicaNumber        string            `json:"replica_number,omitempty"`
	Labels               map[string]string `json:"labels,omitempty"`
	Networks             []string          `json:"networks,omitempty"`
	Endpoints            []EndPoint        `json:"endpoints,omitempty"`
	ExposedPorts         []string          `json:"exposed_ports,omitempty"`
	ConfigHints          map[string]string `json:"config_hints,omitempty"`
	FirstSeen            time.Time         `json:"first_seen,omitempty"`
	LastSeen             time.Time         `json:"last_seen,omitempty"`

	// Authorized credential values held in-memory only and never serialized to JSON.
	secretEnv map[string]string
}

func (w *WorkLoad) SetAuthorizedSecret(key, value string) {
	if w.secretEnv == nil {
		w.secretEnv = make(map[string]string)
	}
	w.secretEnv[key] = value
}

func (w WorkLoad) GetAuthorizedSecret(key string) (string, bool) {
	if w.secretEnv == nil {
		return "", false
	}
	v, ok := w.secretEnv[key]
	return v, ok
}

func (w WorkLoad) HasAuthorizedSecret(key string) bool {
	v, ok := w.GetAuthorizedSecret(key)
	return ok && v != ""
}

// Fingerprint computes a deterministic hash of mutable workload metadata for change detection.
func (w WorkLoad) Fingerprint() string {
	type fpView struct {
		Name              string            `json:"name"`
		Image             string            `json:"image"`
		State             string            `json:"state"`
		HealthStatus      string            `json:"health_status"`
		Command           string            `json:"command"`
		Technology        string            `json:"technology"`
		LogicalService    string            `json:"logical_service"`
		DeploymentProject string            `json:"deployment_project"`
		Labels            map[string]string `json:"labels"`
		Endpoints         []EndPoint        `json:"endpoints"`
		ConfigHints       map[string]string `json:"config_hints"`
	}
	raw, _ := json.Marshal(fpView{
		Name:              w.Name,
		Image:             w.Image,
		State:             w.State,
		HealthStatus:      w.HealthStatus,
		Command:           w.Command,
		Technology:        w.Technology,
		LogicalService:    w.LogicalService,
		DeploymentProject: w.DeploymentProject,
		Labels:            w.Labels,
		Endpoints:         w.Endpoints,
		ConfigHints:       w.ConfigHints,
	})
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:])
}
