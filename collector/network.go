package collector

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"strings"
)

func buildDockerEnv(dockerHost string, extra map[string]string) []string {
	env := os.Environ()
	if dockerHost != "" {
		env = append(env, "DOCKER_HOST="+dockerHost)
	}
	for k, v := range extra {
		env = append(env, k+"="+v)
	}
	return env
}

// AttachNetworks connects an already-created collector container to additional Docker networks.
func AttachNetworks(ctx context.Context, dockerHost, containerName string, networks []string) ([]string, error) {
	var attached []string
	for i, nw := range networks {
		nw = strings.TrimSpace(nw)
		if nw == "" {
			continue
		}
		if i == 0 {
			attached = append(attached, nw)
			continue
		}
		cmd := exec.CommandContext(ctx, "docker", "network", "connect", nw, containerName)
		cmd.Env = buildDockerEnv(dockerHost, nil)
		out, err := cmd.CombinedOutput()
		if err != nil {
			msg := strings.TrimSpace(string(out))
			if strings.Contains(strings.ToLower(msg), "already exists") {
				attached = append(attached, nw)
				continue
			}
			return attached, fmt.Errorf("connect container %s to network %s: %w (%s)", containerName, nw, err, msg)
		}
		attached = append(attached, nw)
	}
	return attached, nil
}
