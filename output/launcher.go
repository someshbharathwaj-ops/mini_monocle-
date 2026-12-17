package output

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

func StartOTel(network string) error {

	configPath, err := filepath.Abs(
		"configs/otel-config.yaml",
	)

	if err != nil {
		return err
	}

	outputPath, err := filepath.Abs("output")

	if err != nil {
		return err
	}

	cmd := exec.Command(
		"docker",
		"run",
		"--rm",
		"--name", "mini-datadog-otel",
		"--network", network,

		"--mount",
		"type=bind,source="+configPath+
			",target=/etc/otelcol-contrib/config.yaml,readonly",

		"--mount",
		"type=bind,source="+outputPath+
			",target=/data",

		"otel/opentelemetry-collector-contrib:0.167.0",
		"--config=/etc/otelcol-contrib/config.yaml",
	)

	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	cmd.Stdin = os.Stdin

	fmt.Println("Starting OpenTelemetry Collector...")

	return cmd.Run()
}
