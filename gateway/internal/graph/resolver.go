// Package graph is the read-only GraphQL API over the recorded runs. The schema
// is in schema.graphql; generated.go and models_gen.go come from gqlgen.
package graph

import (
	"fmt"

	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/store"
)

// Resolver gives the resolvers access to the store.
type Resolver struct {
	Store *store.Store
}

var errPageSize = fmt.Errorf("first must be between 1 and %d", maxPageSize)
