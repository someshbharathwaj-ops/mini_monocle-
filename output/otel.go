package output

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"mini-datadog/resolver"
	"os"
	"path/filepath"
	"sort"

	"go.yaml.in/yaml/v3"
)

type OTelBundle struct {
	ConfigYAML    []byte
	ConfigHash    string
	ConfigPath    string
	ReceiverNames []string
	RuntimeEnv    map[string]string
}

func GenerateOTelConfig(configs []resolver.CollectorConfig) error {
	_, err := GenerateOTelConfigWithRegistry(
		configs,
		resolver.NewDefaultBuilderRegistry(),
		filepath.Join("configs", "otel-config.yaml"),
	)
	return err
}

// GenerateOTelConfigWithRegistry builds a multi-receiver OpenTelemetry Collector configuration
// using per-pipeline resource attribute enrichment and ${env:...} secret references.
func GenerateOTelConfigWithRegistry(
	configs []resolver.CollectorConfig,
	registry *resolver.BuilderRegistry,
	outputPath string,
) (OTelBundle, error) {
	if registry == nil {
		registry = resolver.NewDefaultBuilderRegistry()
	}
	if outputPath == "" {
		outputPath = filepath.Join("configs", "otel-config.yaml")
	}

	receivers := make(map[string]interface{})
	processors := map[string]interface{}{
		"batch": map[string]interface{}{},
	}
	pipelines := make(map[string]interface{})
	runtimeEnv := make(map[string]string)
	var receiverNames []string

	for i, cfg := range configs {
		builder, ok := registry.Get(cfg.Receiver)
		if !ok {
			continue
		}
		rxBlock, err := builder.Build(cfg)
		if err != nil {
			return OTelBundle{}, fmt.Errorf("build receiver %s for %s: %w", cfg.Receiver, cfg.Name, err)
		}

		instanceID := fmt.Sprintf("%s/instance_%d", cfg.Receiver, i)
		receivers[instanceID] = rxBlock
		receiverNames = append(receiverNames, instanceID)

		for k, v := range cfg.RuntimeEnv() {
			runtimeEnv[k] = v
		}

		procID := fmt.Sprintf("resource/instance_%d", i)
		pipelineProcessors := []string{}
		if len(cfg.ResourceAttributes) > 0 {
			processors[procID] = map[string]interface{}{
				"attributes": buildResourceAttributeActions(cfg.ResourceAttributes),
			}
			pipelineProcessors = append(pipelineProcessors, procID)
		}
		pipelineProcessors = append(pipelineProcessors, "batch")

		pipelineName := fmt.Sprintf("metrics/instance_%d", i)
		pipelines[pipelineName] = map[string]interface{}{
			"receivers":  []string{instanceID},
			"processors": pipelineProcessors,
			"exporters":  []string{"debug", "file"},
		}
	}

	if len(receiverNames) == 0 {
		return OTelBundle{}, fmt.Errorf("no supported receivers discovered")
	}

	doc := map[string]interface{}{
		"receivers":  receivers,
		"processors": processors,
		"exporters": map[string]interface{}{
			"debug": map[string]interface{}{
				"verbosity": "basic",
			},
			"file": map[string]interface{}{
				"path":   "/data/telemetry.json",
				"format": "json",
			},
		},
		"service": map[string]interface{}{
			"pipelines": pipelines,
		},
	}

	data, err := yaml.Marshal(doc)
	if err != nil {
		return OTelBundle{}, err
	}

	if err := os.MkdirAll(filepath.Dir(outputPath), 0755); err != nil {
		return OTelBundle{}, err
	}
	if err := os.WriteFile(outputPath, data, 0644); err != nil {
		return OTelBundle{}, err
	}

	sum := sha256.Sum256(data)
	return OTelBundle{
		ConfigYAML:    data,
		ConfigHash:    hex.EncodeToString(sum[:]),
		ConfigPath:    outputPath,
		ReceiverNames: receiverNames,
		RuntimeEnv:    runtimeEnv,
	}, nil
}

func buildResourceAttributeActions(attrs map[string]string) []map[string]interface{} {
	keys := make([]string, 0, len(attrs))
	for k := range attrs {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	actions := make([]map[string]interface{}, 0, len(keys))
	for _, k := range keys {
		actions = append(actions, map[string]interface{}{
			"key":    k,
			"value":  attrs[k],
			"action": "upsert",
		})
	}
	return actions
}
