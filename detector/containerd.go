package detector

import (
	"context"
	"fmt"
	"strings"
	"time"

	"github.com/moby/moby/client"
)

type PortInfo struct {
	PrivatePort uint16
	PublicPort  uint16
	Protocol    string
	IP          string
}

type NetworkAttachment struct {
	NetworkID string
	IP        string
	Aliases   []string
	DNSNames  []string
	Driver    string
	Internal  bool
}

type ContainerInfo struct {
	ID             string
	Names          []string
	Image          string
	State          string
	Status         string
	Command        string
	Entrypoint     []string
	Args           []string
	Labels         map[string]string
	Networks       map[string]string
	NetworkDetails map[string]NetworkAttachment
	Ports          []PortInfo
	ExposedPorts   []string
	EnvMap         map[string]string
	HealthStatus   string
	HostID         string
}

func DetectContainer() []ContainerInfo {
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	cli, dockerInfo, err := NewDockerClient(ctx)
	if err != nil {
		return nil
	}
	defer cli.Close()

	return DetectContainersWithClient(ctx, cli, dockerInfo.HostID)
}

func DetectContainersWithClient(ctx context.Context, cli *client.Client, hostID string) []ContainerInfo {
	var containers []ContainerInfo

	networkMeta := make(map[string]struct {
		Driver   string
		Internal bool
	})
	if netRes, err := cli.NetworkList(ctx, client.NetworkListOptions{}); err == nil {
		for _, nw := range netRes.Items {
			networkMeta[nw.Name] = struct {
				Driver   string
				Internal bool
			}{
				Driver:   nw.Driver,
				Internal: nw.Internal,
			}
		}
	}

	result, err := cli.ContainerList(ctx, client.ContainerListOptions{All: false})
	if err != nil {
		fmt.Println("ContainerList error:", err)
		return containers
	}

	for _, ctr := range result.Items {
		info := ContainerInfo{
			ID:             ctr.ID,
			Names:          ctr.Names,
			Image:          ctr.Image,
			State:          string(ctr.State),
			Status:         ctr.Status,
			Command:        ctr.Command,
			Labels:         ctr.Labels,
			Networks:       make(map[string]string),
			NetworkDetails: make(map[string]NetworkAttachment),
			EnvMap:         make(map[string]string),
			HostID:         hostID,
		}

		if ctr.NetworkSettings != nil {
			for name, nw := range ctr.NetworkSettings.Networks {
				if nw == nil {
					continue
				}
				ip := ""
				if nw.IPAddress.IsValid() {
					ip = nw.IPAddress.String()
				}
				info.Networks[name] = ip
				meta := networkMeta[name]
				info.NetworkDetails[name] = NetworkAttachment{
					NetworkID: nw.NetworkID,
					IP:        ip,
					Aliases:   append([]string(nil), nw.Aliases...),
					DNSNames:  append([]string(nil), nw.DNSNames...),
					Driver:    meta.Driver,
					Internal:  meta.Internal,
				}
			}
		}

		for _, port := range ctr.Ports {
			ip := ""
			if port.IP.IsValid() {
				ip = port.IP.String()
			}
			info.Ports = append(info.Ports, PortInfo{
				PrivatePort: port.PrivatePort,
				PublicPort:  port.PublicPort,
				Protocol:    string(port.Type),
				IP:          ip,
			})
		}

		// Enrich with ContainerInspect metadata (entrypoints, exposed ports, network aliases, env evidence)
		if insp, err := cli.ContainerInspect(ctx, ctr.ID, client.ContainerInspectOptions{}); err == nil {
			c := insp.Container
			if c.State != nil && c.State.Health != nil {
				info.HealthStatus = string(c.State.Health.Status)
			}
			if c.Config != nil {
				info.Entrypoint = append([]string(nil), c.Config.Entrypoint...)
				info.Args = append([]string(nil), c.Config.Cmd...)
				for p := range c.Config.ExposedPorts {
					info.ExposedPorts = append(info.ExposedPorts, p.String())
				}
				for _, kv := range c.Config.Env {
					if k, v, ok := strings.Cut(kv, "="); ok {
						info.EnvMap[k] = v
					}
				}
			}
			if c.NetworkSettings != nil {
				for name, nw := range c.NetworkSettings.Networks {
					if nw == nil {
						continue
					}
					ip := ""
					if nw.IPAddress.IsValid() {
						ip = nw.IPAddress.String()
					}
					meta := networkMeta[name]
					info.NetworkDetails[name] = NetworkAttachment{
						NetworkID: nw.NetworkID,
						IP:        ip,
						Aliases:   append([]string(nil), nw.Aliases...),
						DNSNames:  append([]string(nil), nw.DNSNames...),
						Driver:    meta.Driver,
						Internal:  meta.Internal,
					}
					if _, ok := info.Networks[name]; !ok || info.Networks[name] == "" {
						info.Networks[name] = ip
					}
				}
			}
		}

		containers = append(containers, info)
	}

	return containers
}
