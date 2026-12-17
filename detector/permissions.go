package detector

import (
	"os"
	"os/user"
	"runtime"
)

type Permissions struct {
	Username         string
	IsElevated       bool
	DockerAccessible bool
	Notes            []string
}

func DetectPermissions(dockerInfo DockerInfo) Permissions {
	perms := Permissions{
		DockerAccessible: dockerInfo.Accessible,
	}
	if u, err := user.Current(); err == nil {
		perms.Username = u.Username
	}
	if runtime.GOOS != "windows" && os.Geteuid() == 0 {
		perms.IsElevated = true
	}
	if !dockerInfo.Accessible {
		perms.Notes = append(perms.Notes, "Docker API is not accessible from current user/endpoint configuration")
	}
	return perms
}
