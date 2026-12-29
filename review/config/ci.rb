# Run with bin/ci

CI.run do
  step "Style: Ruby", "bin/rubocop"
  step "Security: gems", "bin/bundler-audit check --update"
  step "Security: code", "bin/brakeman --quiet --no-pager --exit-on-warn --exit-on-error"
  step "Database", "env RAILS_ENV=test bin/rails db:test:prepare"
  step "Tests: models and controllers", "bin/rails test"
  step "Tests: browser", "bin/rails test:system"
end
