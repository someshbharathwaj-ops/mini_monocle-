package scheduler

import "strings"

type DiscoveryMode string

const (
	ModeSnapshot   DiscoveryMode = "snapshot"
	ModePeriodic   DiscoveryMode = "periodic"
	ModeContinuous DiscoveryMode = "continuous"
)

func ParseDiscoveryMode(raw string) DiscoveryMode {
	switch strings.ToLower(strings.TrimSpace(raw)) {
	case string(ModePeriodic):
		return ModePeriodic
	case string(ModeContinuous):
		return ModeContinuous
	default:
		return ModeSnapshot
	}
}
