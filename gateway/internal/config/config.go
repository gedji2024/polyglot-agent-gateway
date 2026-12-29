// Package config reads the gateway settings from environment variables.
package config

import (
	"errors"
	"fmt"
	"net"
	"strconv"
	"strings"
	"time"
)

// Agent is one worker address.
type Agent struct {
	ID   string
	Addr string
}

// Config holds every setting of the gateway.
type Config struct {
	GRPCAddr    string
	HTTPAddr    string
	DatabaseURL string
	Agents      []Agent
	// AutoAgents lists the agents that may be chosen when a request names none.
	// Empty means all of them.
	AutoAgents []string
	// AgentSlots and AgentQueue bound the calls running and waiting per agent.
	AgentSlots int
	AgentQueue int
	// MaxCallTime caps every request, whatever deadline the client sent.
	MaxCallTime time.Duration
}

// Load builds a Config from getenv, which is os.Getenv outside tests. It
// reports every problem at once instead of stopping at the first.
func Load(getenv func(string) string) (Config, error) {
	var errs []error
	get := func(key, fallback string) string {
		if v := getenv(key); v != "" {
			return v
		}
		return fallback
	}
	number := func(key string, fallback, minimum int) int {
		n, err := strconv.Atoi(get(key, strconv.Itoa(fallback)))
		if err != nil || n < minimum {
			errs = append(errs, fmt.Errorf("%s: want an integer of at least %d, got %q", key, minimum, getenv(key)))
		}
		return n
	}

	cfg := Config{
		GRPCAddr:    get("AGW_GRPC_ADDR", "127.0.0.1:7000"),
		HTTPAddr:    get("AGW_HTTP_ADDR", "127.0.0.1:7080"),
		DatabaseURL: getenv("AGW_DATABASE_URL"),
		AutoAgents:  splitList(getenv("AGW_AUTO_AGENTS")),
		AgentSlots:  number("AGW_AGENT_SLOTS", 2, 1),
		AgentQueue:  number("AGW_AGENT_QUEUE", 8, 0),
	}
	if cfg.DatabaseURL == "" {
		errs = append(errs, errors.New("AGW_DATABASE_URL: must be set"))
	}

	var err error
	if cfg.MaxCallTime, err = time.ParseDuration(get("AGW_MAX_CALL_TIME", "120s")); err != nil || cfg.MaxCallTime <= 0 {
		errs = append(errs, fmt.Errorf("AGW_MAX_CALL_TIME: want a positive duration, got %q", getenv("AGW_MAX_CALL_TIME")))
	}
	if cfg.Agents, err = parseAgents(getenv("AGW_AGENTS")); err != nil {
		errs = append(errs, fmt.Errorf("AGW_AGENTS: %w", err))
	}
	return cfg, errors.Join(errs...)
}

// parseAgents reads "id=host:port,id=host:port".
func parseAgents(s string) ([]Agent, error) {
	seen := make(map[string]bool)
	var agents []Agent
	for _, item := range splitList(s) {
		id, addr, ok := strings.Cut(item, "=")
		if !ok || id == "" {
			return nil, fmt.Errorf("want id=host:port, got %q", item)
		}
		if _, _, err := net.SplitHostPort(addr); err != nil {
			return nil, fmt.Errorf("agent %q: %w", id, err)
		}
		if seen[id] {
			return nil, fmt.Errorf("agent %q is listed twice", id)
		}
		seen[id] = true
		agents = append(agents, Agent{ID: id, Addr: addr})
	}
	if len(agents) == 0 {
		return nil, errors.New("no agent listed")
	}
	return agents, nil
}

func splitList(s string) []string {
	var out []string
	for item := range strings.SplitSeq(s, ",") {
		if item = strings.TrimSpace(item); item != "" {
			out = append(out, item)
		}
	}
	return out
}
