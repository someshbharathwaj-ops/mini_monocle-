package tests

import (
	"context"
	"encoding/json"
	"mini-datadog/collector"
	"mini-datadog/detector"
	"mini-datadog/output"
	"mini-datadog/resolver"
	"mini-datadog/scheduler"
	"mini-datadog/technology"
	"mini-datadog/workload"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestDockerEndpointResolution(t *testing.T) {
	t.Setenv("DOCKER_HOST", "tcp://127.0.0.1:2376")
	t.Setenv("DOCKER_TLS_VERIFY", "1")
	t.Setenv("DOCKER_CERT_PATH", "/tmp/certs")
	cands := detector.ResolveDockerEndpoints()
	if len(cands) == 0 {
		t.Fatal("expected at least one Docker endpoint candidate")
	}
	if cands[0].Endpoint != "tcp://127.0.0.1:2376" || cands[0].Source != "env:DOCKER_HOST" || !cands[0].TLSVerify {
		t.Fatalf("unexpected first candidate: %+v", cands[0])
	}
}

func TestNormalizationLogicalServicesAndReplicas(t *testing.T) {
	raw := []detector.ContainerInfo{
		{
			ID:     "c-prod-1",
			Names:  []string{"/proj-product-service-1"},
			Image:  "proj-product-service:latest",
			State:  "running",
			HostID: "host-a",
			Labels: map[string]string{
				"com.docker.compose.project":          "proj",
				"com.docker.compose.service":          "product-service",
				"com.docker.compose.container-number": "1",
			},
			Networks: map[string]string{"app_net": "172.20.0.10", "data_net": "172.21.0.10"},
			Ports:    []detector.PortInfo{{PrivatePort: 8005, Protocol: "tcp"}},
		},
		{
			ID:     "c-prod-2",
			Names:  []string{"/proj-product-service-2"},
			Image:  "proj-product-service:latest",
			State:  "running",
			HostID: "host-a",
			Labels: map[string]string{
				"com.docker.compose.project":          "proj",
				"com.docker.compose.service":          "product-service",
				"com.docker.compose.container-number": "2",
			},
			Networks: map[string]string{"app_net": "172.20.0.11"},
			Ports:    []detector.PortInfo{{PrivatePort: 8005, Protocol: "tcp"}},
		},
	}

	workloads := workload.NormalizeContainers(raw)
	workloads = technology.ClassifyWorkloads(workloads)
	svcs := workload.GroupLogicalServices(workloads)

	if len(svcs) != 1 {
		t.Fatalf("expected 1 logical service, got %d (%+v)", len(svcs), svcs)
	}
	if svcs[0].Name != "product-service" || svcs[0].Replicas != 2 {
		t.Fatalf("unexpected logical service grouping: %+v", svcs[0])
	}
}

func TestStatefulWorkloadRegistryAndConcurrency(t *testing.T) {
	reg := workload.NewRegistry()
	w1 := workload.WorkLoad{ID: "id-1", Name: "pg-1", Technology: "postgresql", LogicalService: "postgres", State: "running"}
	w2 := workload.WorkLoad{ID: "id-2", Name: "rd-1", Technology: "redis", LogicalService: "redis", State: "running"}

	cs1 := reg.Reconcile([]workload.WorkLoad{w1, w2})
	if len(cs1.Added) != 2 || len(cs1.Removed) != 0 {
		t.Fatalf("unexpected initial reconcile: %+v", cs1)
	}

	// Reconciling identical state must produce zero duplicates and mark unchanged
	cs2 := reg.Reconcile([]workload.WorkLoad{w1, w2, w1})
	if len(cs2.Unchanged) != 2 || len(cs2.Added) != 0 || len(reg.Snapshot()) != 2 {
		t.Fatalf("expected 2 unchanged and no duplicates, got %+v", cs2)
	}

	// Modify w1 and remove w2
	w1Mod := w1
	w1Mod.State = "restarting"
	cs3 := reg.Reconcile([]workload.WorkLoad{w1Mod})
	if len(cs3.Modified) != 1 || len(cs3.Removed) != 1 {
		t.Fatalf("expected 1 modified and 1 removed, got %+v", cs3)
	}

	if got := reg.ByTechnology("postgresql"); len(got) != 1 || got[0].ID != "id-1" {
		t.Fatalf("ByTechnology lookup failed: %+v", got)
	}
	if got := reg.ByLogicalService("postgres"); len(got) != 1 {
		t.Fatalf("ByLogicalService lookup failed: %+v", got)
	}

	// Concurrency safety under -race
	var wg sync.WaitGroup
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			_ = reg.Snapshot()
			_ = reg.ByTechnology("postgresql")
			reg.Register(w1Mod)
		}()
	}
	wg.Wait()
}

func TestEvidenceBasedTechnologyClassification(t *testing.T) {
	pg := workload.WorkLoad{
		ID:          "pg-1",
		Image:       "postgres:16-alpine",
		Command:     "postgres",
		ConfigHints: map[string]string{"POSTGRES_DB": "appdb", "POSTGRES_USER": "app"},
		Endpoints:   []workload.EndPoint{{Port: 5432, Protocol: "tcp"}},
	}
	resPG := technology.Classify(pg)
	if resPG.Technology != "postgresql" || resPG.Status != "classified" || resPG.Confidence < 0.8 {
		t.Fatalf("unexpected postgres classification: %+v", resPG)
	}

	unk := workload.WorkLoad{ID: "unk-1", Image: "busybox:latest", Command: "sleep 3600"}
	resUnk := technology.Classify(unk)
	if resUnk.Technology != "unknown" || resUnk.Status != "unknown" {
		t.Fatalf("expected unknown classification, got %+v", resUnk)
	}

	// Ambiguous tie test (both candidates >= 0.30 and within 0.10)
	amb := workload.WorkLoad{
		ID:        "amb-1",
		Image:     "custom-postgres-redis-bridge:latest",
		Endpoints: []workload.EndPoint{{Port: 6379, Protocol: "tcp"}, {Port: 5432, Protocol: "tcp"}},
	}
	resAmb := technology.Classify(amb)
	if resAmb.Status != "ambiguous" {
		t.Fatalf("expected ambiguous classification, got %+v", resAmb)
	}
}

func TestReceiverBuildersResolutionRedactionAndNetworks(t *testing.T) {
	reg := resolver.NewDefaultBuilderRegistry()
	for _, rx := range []string{"redis", "postgresql", "mongodb", "rabbitmq", "kafkametrics"} {
		if _, ok := reg.Get(rx); !ok {
			t.Fatalf("expected receiver builder %q to be registered", rx)
		}
	}

	pg := workload.WorkLoad{
		ID:             "pg-id",
		Name:           "stack-postgres-1",
		LogicalService: "postgres",
		Technology:     "postgresql",
		ConfigHints:    map[string]string{"POSTGRES_USER": "dbuser", "POSTGRES_DB": "appdb"},
		Endpoints: []workload.EndPoint{
			{IP: "172.20.0.2", Port: 5432, Protocol: "tcp", Network: "app_net", Aliases: []string{"postgres"}},
			{IP: "172.21.0.2", Port: 5432, Protocol: "tcp", Network: "data_net", Aliases: []string{"postgres"}, Internal: true},
		},
	}
	pg.SetAuthorizedSecret("POSTGRES_PASSWORD", "super-secret-value")

	// Missing password on a second postgres must produce a blocked diagnostic, not crash or guess
	pgNoAuth := workload.WorkLoad{
		ID:             "pg-noauth",
		Name:           "stack-postgres-noauth-1",
		LogicalService: "postgres-noauth",
		Technology:     "postgresql",
		ConfigHints:    map[string]string{"POSTGRES_USER": "dbuser"},
		Endpoints:      []workload.EndPoint{{IP: "172.21.0.3", Port: 5432, Protocol: "tcp", Network: "data_net"}},
	}

	// RabbitMQ without management port 15672 must be blocked cleanly
	rmqNoMgmt := workload.WorkLoad{
		ID:             "rmq-nomgmt",
		Name:           "stack-rmq-1",
		LogicalService: "rabbitmq",
		Technology:     "rabbitmq",
		Endpoints:      []workload.EndPoint{{IP: "172.21.0.4", Port: 5672, Protocol: "tcp", Network: "data_net"}},
	}

	// Kafka with localhost advertised listener on bridge network must be flagged unreachable
	kafkaBad := workload.WorkLoad{
		ID:             "kafka-bad",
		Name:           "stack-kafka-1",
		LogicalService: "kafka",
		Technology:     "kafka",
		ConfigHints:    map[string]string{"KAFKA_ADVERTISED_LISTENERS": "PLAINTEXT://localhost:9092"},
		Endpoints:      []workload.EndPoint{{IP: "172.21.0.5", Port: 9092, Protocol: "tcp", Network: "data_net"}},
	}

	plan := resolver.ResolvePlan(
		[]workload.WorkLoad{pg, pgNoAuth, rmqNoMgmt, kafkaBad},
		reg,
		resolver.IntegrationSettingsFile{CollectionInterval: "15s"},
	)

	if len(plan.Configured) != 1 {
		t.Fatalf("expected 1 configured (no duplicates across 2 networks), got %d: %+v", len(plan.Configured), plan.Configured)
	}
	if plan.Configured[0].Network != "data_net" || plan.Configured[0].Endpoint != "postgres:5432" {
		t.Fatalf("expected preferred internal DNS endpoint postgres:5432 on data_net, got %+v", plan.Configured[0])
	}
	if len(plan.Blocked) != 2 {
		t.Fatalf("expected 2 blocked diagnostics (missing pg password + missing rmq mgmt), got %+v", plan.Blocked)
	}
	if len(plan.Unreachable) != 1 || !strings.Contains(plan.Unreachable[0].Reason, "KAFKA_ADVERTISED_LISTENERS") {
		t.Fatalf("expected kafka advertised listener mismatch diagnostic, got %+v", plan.Unreachable)
	}

	tmpDir := t.TempDir()
	cfgPath := filepath.Join(tmpDir, "otel-config.yaml")
	bundle, err := output.GenerateOTelConfigWithRegistry(plan.Configured, reg, cfgPath)
	if err != nil {
		t.Fatalf("GenerateOTelConfigWithRegistry failed: %v", err)
	}
	yamlText := string(bundle.ConfigYAML)
	if strings.Contains(yamlText, "super-secret-value") {
		t.Fatal("plaintext secret leaked into generated otel-config.yaml")
	}
	if !strings.Contains(yamlText, "${env:SOFY_SECRET_POSTGRESQL_POSTGRES}") {
		t.Fatalf("expected ${env:...} secret reference in YAML:\n%s", yamlText)
	}
	if !strings.Contains(yamlText, "resource/instance_0") {
		t.Fatalf("expected per-pipeline resource processor enrichment in YAML:\n%s", yamlText)
	}

	// Ensure WorkLoad JSON serialization never leaks secretEnv
	rawJSON, _ := json.Marshal(pg)
	if strings.Contains(string(rawJSON), "super-secret-value") {
		t.Fatal("plaintext secret leaked into WorkLoad JSON")
	}
}

func TestTelemetryParserAndLifecycleModes(t *testing.T) {
	if scheduler.ParseDiscoveryMode("periodic") != scheduler.ModePeriodic {
		t.Fatal("expected periodic mode")
	}
	if scheduler.ParseDiscoveryMode("continuous") != scheduler.ModeContinuous {
		t.Fatal("expected continuous mode")
	}
	if scheduler.ParseDiscoveryMode("") != scheduler.ModeSnapshot {
		t.Fatal("expected snapshot default mode")
	}

	tmpDir := t.TempDir()
	teleFile := filepath.Join(tmpDir, "telemetry.json")
	sampleLine := `{"resourceMetrics":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"postgres"}}]},"scopeMetrics":[{"scope":{"name":"github.com/open-telemetry/opentelemetry-collector-contrib/receiver/postgresqlreceiver"},"metrics":[{"name":"postgresql.commits"}]}]}]}` + "\n"
	if err := os.WriteFile(teleFile, []byte(sampleLine), 0644); err != nil {
		t.Fatal(err)
	}
	summary := output.ParseTelemetrySummary(teleFile)
	if summary.TotalBatches != 1 {
		t.Fatalf("expected 1 batch, got %d", summary.TotalBatches)
	}
	if len(summary.ByScope) != 1 {
		t.Fatalf("expected 1 scope summary, got %+v", summary.ByScope)
	}

	mgr := collector.NewManager(collector.ManagerOptions{ContainerName: "test-otel-unused"})
	st := mgr.Status(context.Background())
	if st.Running || st.ContainerName != "test-otel-unused" {
		t.Fatalf("unexpected non-running collector status: %+v", st)
	}
	if time.Since(st.LastUpdated) < 0 {
		t.Fatal("invalid timestamp")
	}
}
