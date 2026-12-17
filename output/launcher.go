package output

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

const DefaultOTelCollectorImage = "otel/opentelemetry-collector-contrib:0.167.0"

// StartOTel preserves the original blocking launcher helper for direct compatibility.
func StartOTel(network string) error {
	configPath, err := filepath.Abs(filepath.Join("configs", "otel-config.yaml"))
	if err != nil {
		return err
	}
	outputPath, err := filepath.Abs("output")
	if err != nil {
		return err
	}

	args := []string{
		"run",
		"--rm",
		"--name", "mini-datadog-otel",
	}
	if network != "" {
		args = append(args, "--network", network)
	}
	args = append(args,
		"--mount", "type=bind,source="+configPath+",target=/etc/otelcol-contrib/config.yaml,readonly",
		"--mount", "type=bind,source="+outputPath+",target=/data",
		DefaultOTelCollectorImage,
		"--config=/etc/otelcol-contrib/config.yaml",
	)

	cmd := exec.Command("docker", args...)
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	cmd.Stdin = os.Stdin

	fmt.Println("Starting OpenTelemetry Collector...")
	return cmd.Run()
}
