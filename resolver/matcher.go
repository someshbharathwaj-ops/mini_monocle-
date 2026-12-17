package resolver

import (
	"mini-datadog/workload"
	"net"
	"sort"
	"strconv"
	"strings"
	"time"
)

type EndpointCandidate struct {
	Host            string
	Port            uint16
	Network         string
	Internal        bool
	PublicPort      uint16
	Address         string
	DNSName         string
	PreferContainer bool
}

// SelectBestEndpoint chooses one stable, reachable endpoint for a workload across potentially multiple Docker networks.
func SelectBestEndpoint(w workload.WorkLoad, targetPort uint16, scheme string) (EndpointCandidate, bool) {
	var matching []workload.EndPoint
	for _, ep := range w.Endpoints {
		if ep.Port == targetPort && strings.EqualFold(ep.Protocol, "tcp") {
			matching = append(matching, ep)
		}
	}
	if len(matching) == 0 {
		return EndpointCandidate{}, false
	}

	// Sort deterministically: prefer non-default bridge network with DNS aliases, then internal data networks, then alphabetical network.
	sort.Slice(matching, func(i, j int) bool {
		scoreI := endpointScore(matching[i])
		scoreJ := endpointScore(matching[j])
		if scoreI != scoreJ {
			return scoreI > scoreJ
		}
		return matching[i].Network < matching[j].Network
	})

	chosen := matching[0]
	dnsHost := ""
	if len(chosen.Aliases) > 0 {
		for _, a := range chosen.Aliases {
			if a != "" && !strings.HasPrefix(w.ID, a) {
				dnsHost = a
				break
			}
		}
	}
	if dnsHost == "" && w.LogicalService != "" && chosen.Network != "bridge" && chosen.Network != "host" {
		dnsHost = w.LogicalService
	}

	host := dnsHost
	if host == "" {
		host = chosen.IP
	}
	if host == "" {
		host = strings.TrimPrefix(w.Name, "/")
	}

	hostPort := net.JoinHostPort(host, strconv.Itoa(int(chosen.Port)))
	addr := hostPort
	if scheme != "" {
		addr = scheme + "://" + hostPort
	}

	return EndpointCandidate{
		Host:            host,
		Port:            chosen.Port,
		Network:         chosen.Network,
		Internal:        chosen.Internal,
		PublicPort:      chosen.PublicPort,
		Address:         addr,
		DNSName:         dnsHost,
		PreferContainer: chosen.Network != "" && chosen.Network != "host",
	}, true
}

func endpointScore(ep workload.EndPoint) int {
	score := 0
	if ep.IP != "" {
		score += 10
	}
	if len(ep.Aliases) > 0 {
		score += 20
	}
	if ep.Internal {
		score += 15
	}
	if ep.Network != "" && ep.Network != "bridge" {
		score += 5
	}
	return score
}

// ValidateHostReachability performs a short TCP dial check when an endpoint is published on localhost.
func ValidateHostReachability(port uint16, timeout time.Duration) error {
	if port == 0 {
		return nil
	}
	conn, err := net.DialTimeout("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(int(port))), timeout)
	if err != nil {
		return err
	}
	_ = conn.Close()
	return nil
}

// InspectKafkaAdvertisedMismatch checks whether Kafka advertised listeners are incompatible with containerized collection.
func InspectKafkaAdvertisedMismatch(advertised string, targetNetwork string) string {
	if advertised == "" {
		return ""
	}
	lower := strings.ToLower(advertised)
	if targetNetwork != "" && targetNetwork != "host" && (strings.Contains(lower, "localhost:") || strings.Contains(lower, "127.0.0.1:")) {
		return "KAFKA_ADVERTISED_LISTENERS references localhost/127.0.0.1 which is unreachable from a containerized collector on bridge network " + targetNetwork
	}
	return ""
}
