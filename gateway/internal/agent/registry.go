package agent

import (
	"cmp"
	"context"
	"log/slog"
	"slices"
	"sync"
	"time"
)

// Registry is the fixed set of configured agents.
type Registry struct {
	agents []*Agent
	auto   map[string]bool
}

// NewRegistry returns a Registry. auto lists the agents that Candidates may
// return; when it is empty, all of them.
func NewRegistry(agents []*Agent, auto []string) *Registry {
	r := &Registry{agents: agents, auto: make(map[string]bool)}
	for _, id := range auto {
		r.auto[id] = true
	}
	if len(auto) == 0 {
		for _, a := range agents {
			r.auto[a.ID] = true
		}
	}
	return r
}

// All returns every configured agent, in configuration order.
func (r *Registry) All() []*Agent { return r.agents }

// Get finds an agent by ID.
func (r *Registry) Get(id string) (*Agent, bool) {
	i := slices.IndexFunc(r.agents, func(a *Agent) bool { return a.ID == id })
	if i < 0 {
		return nil, false
	}
	return r.agents[i], true
}

// Available returns the agents that answered their last probe.
func (r *Registry) Available() []*Agent {
	var out []*Agent
	for _, a := range r.agents {
		if _, ok := a.Info(); ok {
			out = append(out, a)
		}
	}
	return out
}

// Candidates returns the agents to try, in order, for a request that names
// none: available ones, least loaded first. Ties keep configuration order.
func (r *Registry) Candidates() []*Agent {
	type loaded struct {
		agent *Agent
		load  int
	}
	var list []loaded
	for _, a := range r.Available() {
		if r.auto[a.ID] {
			// Load changes while we sort, so read it once.
			list = append(list, loaded{a, a.Limiter.Load()})
		}
	}
	slices.SortStableFunc(list, func(x, y loaded) int { return cmp.Compare(x.load, y.load) })

	out := make([]*Agent, len(list))
	for i, l := range list {
		out[i] = l.agent
	}
	return out
}

// Watch probes every agent now and then at each interval, until ctx ends.
func (r *Registry) Watch(ctx context.Context, interval time.Duration) {
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for {
		r.probeAll(ctx, interval)
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}

func (r *Registry) probeAll(ctx context.Context, timeout time.Duration) {
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	var wg sync.WaitGroup
	for _, a := range r.agents {
		wg.Go(func() {
			_, before := a.Info()
			err := a.Probe(ctx)
			if after := err == nil; before != after { // log changes, not every probe
				slog.Info("agent availability changed", "agent", a.ID, "available", after, "error", err)
			}
		})
	}
	wg.Wait()
}
