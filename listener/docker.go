package listener

import (
	"context"

	"github.com/moby/moby/api/types/events"
	"github.com/moby/moby/client"
)

type DockerListener struct {
	Client *client.Client
}

func (d DockerListener) Name() string {
	return "docker"
}

func (d DockerListener) Watch(ctx context.Context) (<-chan Event, <-chan error) {
	out := make(chan Event, 16)
	errCh := make(chan error, 1)

	go func() {
		defer close(out)
		defer close(errCh)
		if d.Client == nil {
			return
		}

		res := d.Client.Events(ctx, client.EventsListOptions{})
		for {
			select {
			case <-ctx.Done():
				return
			case err, ok := <-res.Err:
				if ok && err != nil {
					errCh <- err
				}
				return
			case msg, ok := <-res.Messages:
				if !ok {
					return
				}
				if msg.Type != events.ContainerEventType && msg.Type != events.NetworkEventType {
					continue
				}
				switch msg.Action {
				case "start", "stop", "die", "destroy", "pause", "unpause", "connect", "disconnect":
					select {
					case out <- Event{
						Source:    string(msg.Type),
						Action:    string(msg.Action),
						SubjectID: msg.Actor.ID,
					}:
					case <-ctx.Done():
						return
					}
				}
			}
		}
	}()

	return out, errCh
}
