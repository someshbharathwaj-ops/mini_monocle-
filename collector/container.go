package collector

import (
	"context"
	"fmt"
	"mini-datadog/output"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

const ManagedLabel = "sofyengine.managed=true"

// ValidateOTelConfig executes `otelcol-contrib validate` against the generated YAML configuration.
func ValidateOTelConfig(ctx context.Context, dockerHost, image string, bundle output.OTelBundle) error {
	if image == "" {
		image = output.DefaultOTelCollectorImage
	}
	absCfg, err := filepath.Abs(bundle.ConfigPath)
	if err != nil {
		return err
	}
	args := []string{"run", "--rm"}
	for k := range bundle.RuntimeEnv {
		args = append(args, "-e", k)
	}
	args = append(args,
		"--mount", fmt.Sprintf("type=bind,source=%s,target=/etc/otelcol-contrib/config.yaml,readonly", absCfg),
		image,
		"validate",
		"--config=/etc/otelcol-contrib/config.yaml",
	)
	cmd := exec.CommandContext(ctx, "docker", args...)
	cmd.Env = buildDockerEnv(dockerHost, bundle.RuntimeEnv)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("otelcol validate failed: %w (%s)", err, strings.TrimSpace(string(out)))
	}
	return nil
}

func startManagedContainer(
	ctx context.Context,
	dockerHost string,
	containerName string,
	image string,
	bundle output.OTelBundle,
	networks []string,
	outputDir string,
) (string, error) {
	absCfg, err := filepath.Abs(bundle.ConfigPath)
	if err != nil {
		return "", err
	}
	if outputDir == "" {
		outputDir = "output"
	}
	absOut, err := filepath.Abs(outputDir)
	if err != nil {
		return "", err
	}
	if err := os.MkdirAll(absOut, 0755); err != nil {
		return "", err
	}

	args := []string{
		"run", "-d",
		"--name", containerName,
		"--label", ManagedLabel,
		"--label", "sofyengine.config_hash=" + bundle.ConfigHash,
	}
	if len(networks) > 0 && networks[0] != "" {
		args = append(args, "--network", networks[0])
	}
	for k := range bundle.RuntimeEnv {
		args = append(args, "-e", k)
	}
	args = append(args,
		"--mount", fmt.Sprintf("type=bind,source=%s,target=/etc/otelcol-contrib/config.yaml,readonly", absCfg),
		"--mount", fmt.Sprintf("type=bind,source=%s,target=/data", absOut),
		image,
		"--config=/etc/otelcol-contrib/config.yaml",
	)

	cmd := exec.CommandContext(ctx, "docker", args...)
	cmd.Env = buildDockerEnv(dockerHost, bundle.RuntimeEnv)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("start collector container: %w (%s)", err, strings.TrimSpace(string(out)))
	}
	return strings.TrimSpace(string(out)), nil
}

func removeManagedContainer(ctx context.Context, dockerHost, containerName string) {
	// Guard: only remove if it carries our managed label or does not exist
	inspectCmd := exec.CommandContext(ctx, "docker", "inspect", "-f", "{{index .Config.Labels \"sofyengine.managed\"}}", containerName)
	inspectCmd.Env = buildDockerEnv(dockerHost, nil)
	labelOut, err := inspectCmd.CombinedOutput()
	if err != nil {
		return
	}
	if strings.TrimSpace(string(labelOut)) != "true" {
		// Still clean up leftover `mini-datadog-otel` created by legacy launcher if named identically
		if containerName != "mini-datadog-otel" {
			return
		}
	}
	stopCmd := exec.CommandContext(ctx, "docker", "stop", "-t", "5", containerName)
	stopCmd.Env = buildDockerEnv(dockerHost, nil)
	_ = stopCmd.Run()

	rmCmd := exec.CommandContext(ctx, "docker", "rm", "-f", containerName)
	rmCmd.Env = buildDockerEnv(dockerHost, nil)
	_ = rmCmd.Run()
}

func inspectManagedContainer(ctx context.Context, dockerHost, containerName string) (running bool, id string, hash string) {
	cmd := exec.CommandContext(ctx, "docker", "inspect", "-f", "{{.State.Running}}|{{.Id}}|{{index .Config.Labels \"sofyengine.config_hash\"}}", containerName)
	cmd.Env = buildDockerEnv(dockerHost, nil)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return false, "", ""
	}
	parts := strings.Split(strings.TrimSpace(string(out)), "|")
	if len(parts) < 3 {
		return false, "", ""
	}
	return parts[0] == "true", parts[1], parts[2]
}
