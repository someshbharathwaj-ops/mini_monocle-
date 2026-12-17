package detector

import (
	"context"
	"fmt"
	"time"

	"github.com/moby/moby/client"
)

type ContainerInfo struct {
	ID       string
	Names    []string
	Image    string
	State    string
	Status   string
	Command  string
	Labels   map[string]string
	Networks map[string]string
	Ports    []PortInfo
}

type PortInfo struct {
	PrivatePort uint16
	PublicPort  uint16
	Protocol    string
	IP          string
}

func DetectContainer() []ContainerInfo {
	var containers []ContainerInfo
	ctx, cancel := context.WithTimeout(
		context.Background(),
		5*time.Second,
	)
	defer cancel()
	cli, err := client.New(client.FromEnv)

	if err != nil {
		fmt.Println("FAILED TO CREATE THE CLIENT :", err)
		return containers
	}

	defer cli.Close()

	_, err = cli.Ping(ctx, client.PingOptions{})

	if err != nil {
		fmt.Println("ERROR :", err)
		return containers
	}

	result, err := cli.ContainerList(
		ctx,
		client.ContainerListOptions{
			All: false,
		},
	)

	if err != nil {
		fmt.Println("ERROR : ", err)
		return containers
	}

	for _, ctr := range result.Items {

		var info ContainerInfo
		info.Names = ctr.Names
		info.ID = ctr.ID
		info.Image = ctr.Image
		info.Status = ctr.Status
		info.State = string(ctr.State)
		info.Command = ctr.Command
		info.Labels = ctr.Labels
		info.Networks = make(map[string]string)
		if ctr.NetworkSettings != nil {
			for name, network := range ctr.NetworkSettings.Networks {
				if network != nil {
					info.Networks[name] = network.IPAddress.String()
				}
			}

		}
		for _, port := range ctr.Ports {
			var p PortInfo
			p.PrivatePort = port.PrivatePort
			p.PublicPort = port.PublicPort
			p.Protocol = string(port.Type)
			p.IP = port.IP.String()

			info.Ports = append(info.Ports, p)
		}

		containers = append(containers, info)
	}

	return containers
}
