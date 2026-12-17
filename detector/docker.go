package detector

import (
	"context"
	"fmt"
	"time"

	"github.com/moby/moby/client"
)

type DockerInfo struct {
	Accessible bool
	Version    string
	APIVersion string
	OS         string
	ARCH       string
}

func DetectDocker() DockerInfo {
	var info DockerInfo

	ctx, cancel := context.WithTimeout(
		context.Background(),
		5*time.Second,
	)

	defer cancel()

	cli, err := client.New(client.FromEnv)

	if err != nil {
		fmt.Println("CLIENT INITIALIZATION FAILED:", err)
		return info
	}

	defer cli.Close()

	_, err = cli.Ping(ctx, client.PingOptions{})

	if err != nil {
		fmt.Println("ERROR:", err)
		return info
	}
	info.Accessible = true

	ver, err := cli.ServerVersion(
		ctx,
		client.ServerVersionOptions{},
	)

	if err != nil {
		fmt.Println("VERSION COULDNT BE RETRIVED :", err)
		return info
	} else {
		info.Version = ver.Version
		info.APIVersion = ver.APIVersion
		info.OS = ver.Os
		info.ARCH = ver.Arch
	}

	return info
}
