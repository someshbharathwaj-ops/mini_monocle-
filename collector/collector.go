package collector

import (
	"context"
	"fmt"
	"mini-datadog/output"
	"sync"
	"time"
)

type CollectorState struct {
	ContainerName string    `json:"container_name"`
	ContainerID   string    `json:"container_id,omitempty"`
	Image         string    `json:"image"`
	Running       bool      `json:"running"`
	DesiredHash   string    `json:"desired_hash,omitempty"`
	ActualHash    string    `json:"actual_hash,omitempty"`
	Networks      []string  `json:"networks,omitempty"`
	LastUpdated   time.Time `json:"last_updated"`
}

type ManagerOptions struct {
	ContainerName   string
	Image           string
	DockerHost      string
	OutputDir       string
	StartupTimeout  time.Duration
	ShutdownTimeout time.Duration
	SkipValidation  bool
}

type Manager struct {
	mu   sync.Mutex
	opts ManagerOptions
	st   CollectorState
}

func NewManager(opts ManagerOptions) *Manager {
	if opts.ContainerName == "" {
		opts.ContainerName = "mini-datadog-otel"
	}
	if opts.Image == "" {
		opts.Image = output.DefaultOTelCollectorImage
	}
	if opts.OutputDir == "" {
		opts.OutputDir = "output"
	}
	if opts.StartupTimeout <= 0 {
		opts.StartupTimeout = 20 * time.Second
	}
	if opts.ShutdownTimeout <= 0 {
		opts.ShutdownTimeout = 10 * time.Second
	}
	return &Manager{
		opts: opts,
		st: CollectorState{
			ContainerName: opts.ContainerName,
			Image:         opts.Image,
		},
	}
}

// Reconcile ensures one managed OTel Collector container matches the desired bundle and networks.
func (m *Manager) Reconcile(ctx context.Context, bundle output.OTelBundle, networks []string) (CollectorState, error) {
	m.mu.Lock()
	defer m.mu.Unlock()

	m.st.DesiredHash = bundle.ConfigHash

	running, existingID, existingHash := inspectManagedContainer(ctx, m.opts.DockerHost, m.opts.ContainerName)
	if running && existingHash == bundle.ConfigHash {
		m.st.Running = true
		m.st.ContainerID = existingID
		m.st.ActualHash = existingHash
		m.st.Networks = append([]string(nil), networks...)
		m.st.LastUpdated = time.Now().UTC()
		return m.st, nil
	}

	if !m.opts.SkipValidation {
		valCtx, cancel := context.WithTimeout(ctx, m.opts.StartupTimeout)
		err := ValidateOTelConfig(valCtx, m.opts.DockerHost, m.opts.Image, bundle)
		cancel()
		if err != nil {
			return m.st, err
		}
	}

	// Prevent duplicates or stale containers before starting new instance
	cleanCtx, cleanCancel := context.WithTimeout(ctx, m.opts.ShutdownTimeout)
	removeManagedContainer(cleanCtx, m.opts.DockerHost, m.opts.ContainerName)
	cleanCancel()

	startCtx, startCancel := context.WithTimeout(ctx, m.opts.StartupTimeout)
	defer startCancel()

	cid, err := startManagedContainer(
		startCtx,
		m.opts.DockerHost,
		m.opts.ContainerName,
		m.opts.Image,
		bundle,
		networks,
		m.opts.OutputDir,
	)
	if err != nil {
		return m.st, err
	}

	attached, netErr := AttachNetworks(startCtx, m.opts.DockerHost, m.opts.ContainerName, networks)
	if netErr != nil {
		removeManagedContainer(context.Background(), m.opts.DockerHost, m.opts.ContainerName)
		return m.st, netErr
	}

	// Confirm container stays running past initial startup
	time.Sleep(1200 * time.Millisecond)
	isUp, inspectedID, inspectedHash := inspectManagedContainer(startCtx, m.opts.DockerHost, m.opts.ContainerName)
	if !isUp {
		removeManagedContainer(context.Background(), m.opts.DockerHost, m.opts.ContainerName)
		return m.st, fmt.Errorf("collector container %s exited immediately after startup", m.opts.ContainerName)
	}

	if inspectedID != "" {
		cid = inspectedID
	}
	m.st = CollectorState{
		ContainerName: m.opts.ContainerName,
		ContainerID:   cid,
		Image:         m.opts.Image,
		Running:       true,
		DesiredHash:   bundle.ConfigHash,
		ActualHash:    inspectedHash,
		Networks:      attached,
		LastUpdated:   time.Now().UTC(),
	}
	return m.st, nil
}

func (m *Manager) Status(ctx context.Context) CollectorState {
	m.mu.Lock()
	defer m.mu.Unlock()
	running, id, hash := inspectManagedContainer(ctx, m.opts.DockerHost, m.opts.ContainerName)
	m.st.Running = running
	if id != "" {
		m.st.ContainerID = id
	}
	if hash != "" {
		m.st.ActualHash = hash
	}
	return m.st
}

// Stop gracefully shuts down and cleans up only Mini-Datadog's managed collector container.
func (m *Manager) Stop(ctx context.Context) error {
	m.mu.Lock()
	defer m.mu.Unlock()

	stopCtx, cancel := context.WithTimeout(ctx, m.opts.ShutdownTimeout)
	defer cancel()
	removeManagedContainer(stopCtx, m.opts.DockerHost, m.opts.ContainerName)
	m.st.Running = false
	m.st.LastUpdated = time.Now().UTC()
	return nil
}

func (m *Manager) ToReport(err error) output.CollectorStatusReport {
	m.mu.Lock()
	defer m.mu.Unlock()
	rep := output.CollectorStatusReport{
		ContainerName: m.st.ContainerName,
		ContainerID:   m.st.ContainerID,
		Image:         m.st.Image,
		Running:       m.st.Running,
		ConfigHash:    m.st.ActualHash,
		Networks:      append([]string(nil), m.st.Networks...),
	}
	if err != nil {
		rep.Error = err.Error()
	}
	return rep
}
