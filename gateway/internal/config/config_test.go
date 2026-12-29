package config

import (
	"reflect"
	"strings"
	"testing"
	"time"
)

func TestLoad(t *testing.T) {
	valid := map[string]string{
		"AGW_DATABASE_URL": "postgres://localhost/agw",
		"AGW_AGENTS":       "a=127.0.0.1:1, b=127.0.0.1:2",
	}
	tests := []struct {
		name    string
		set     map[string]string
		wantErr []string // every fragment must appear in the error
	}{
		{name: "defaults"},
		{name: "no database", set: map[string]string{"AGW_DATABASE_URL": ""}, wantErr: []string{"AGW_DATABASE_URL"}},
		{name: "no agent", set: map[string]string{"AGW_AGENTS": " , "}, wantErr: []string{"no agent listed"}},
		{name: "agent without address", set: map[string]string{"AGW_AGENTS": "a"}, wantErr: []string{"id=host:port"}},
		{name: "agent without port", set: map[string]string{"AGW_AGENTS": "a=localhost"}, wantErr: []string{"missing port"}},
		{name: "duplicate agent", set: map[string]string{"AGW_AGENTS": "a=h:1,a=h:2"}, wantErr: []string{"twice"}},
		{
			name:    "all problems are reported together",
			set:     map[string]string{"AGW_AGENT_SLOTS": "0", "AGW_AGENT_QUEUE": "x", "AGW_MAX_CALL_TIME": "-1s"},
			wantErr: []string{"AGW_AGENT_SLOTS", "AGW_AGENT_QUEUE", "AGW_MAX_CALL_TIME"},
		},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			_, err := Load(func(key string) string {
				if v, ok := tt.set[key]; ok {
					return v
				}
				return valid[key]
			})
			if len(tt.wantErr) == 0 && err != nil {
				t.Fatalf("Load() error = %v", err)
			}
			for _, want := range tt.wantErr {
				if err == nil || !strings.Contains(err.Error(), want) {
					t.Errorf("Load() error = %v, want it to mention %q", err, want)
				}
			}
		})
	}
}

func TestLoadValues(t *testing.T) {
	env := map[string]string{
		"AGW_DATABASE_URL": "postgres://db", "AGW_AGENTS": "a=h:1,b=h:2",
		"AGW_AUTO_AGENTS": "b", "AGW_AGENT_SLOTS": "3", "AGW_AGENT_QUEUE": "0", "AGW_MAX_CALL_TIME": "5s",
	}
	got, err := Load(func(k string) string { return env[k] })
	if err != nil {
		t.Fatal(err)
	}
	want := Config{
		GRPCAddr: "127.0.0.1:7000", HTTPAddr: "127.0.0.1:7080", DatabaseURL: "postgres://db",
		Agents:     []Agent{{ID: "a", Addr: "h:1"}, {ID: "b", Addr: "h:2"}},
		AutoAgents: []string{"b"}, AgentSlots: 3, AgentQueue: 0, MaxCallTime: 5 * time.Second,
	}
	if !reflect.DeepEqual(got, want) {
		t.Errorf("Load() = %+v\nwant %+v", got, want)
	}
}
