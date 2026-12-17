package output

import (
	"fmt"
	"mini-datadog/resolver"
	"os"

	"go.yaml.in/yaml/v3"
)

func GenerateOTelConfig(
	configs []resolver.CollectorConfig,
) error {

	receivers := make(map[string]interface{})
	var receiverNames []string

	for i, config := range configs {

		// Initially enable only Redis
		if config.Receiver != "redis" {
			continue
		}

		receiverID := fmt.Sprintf(
			"%s/instance_%d",
			config.Receiver,
			i,
		)

		receivers[receiverID] = map[string]interface{}{
			"endpoint":            config.Endpoint,
			"collection_interval": "10s",
		}

		receiverNames = append(
			receiverNames,
			receiverID,
		)
	}

	if len(receiverNames) == 0 {
		return fmt.Errorf("no supported receivers discovered")
	}

	config := map[string]interface{}{
		"receivers": receivers,

		"exporters": map[string]interface{}{
			"debug": map[string]interface{}{
				"verbosity": "detailed",
			},
			"file": map[string]interface{}{
				"path":   "/data/telemetry.json",
				"format": "json",
			},
		},

		"service": map[string]interface{}{
			"pipelines": map[string]interface{}{
				"metrics": map[string]interface{}{
					"receivers": receiverNames,
					"exporters": []string{
						"debug",
						"file",
					},
				},
			},
		},
	}

	data, err := yaml.Marshal(config)

	if err != nil {
		return err
	}

	err = os.MkdirAll("configs", 0755)

	if err != nil {
		return err
	}

	return os.WriteFile(
		"configs/otel-config.yaml",
		data,
		0644,
	)
}
