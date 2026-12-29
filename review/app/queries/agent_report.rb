# Calls and human verdicts counted per agent, for one label or for all runs.
class AgentReport
  Row = Data.define(:agent_id, :calls, :succeeded, :median_latency_ms, :ratings) do
    def reviewed
      ratings.values.sum
    end

    def count(rating)
      ratings.fetch(rating.to_s, 0)
    end
  end

  def initialize(label: nil)
    @calls = Call.joins(:run).merge(Run.labelled(label))
  end

  # Four grouped queries, whatever the number of agents.
  def rows
    totals = @calls.group(:agent_id).count
    succeeded = @calls.succeeded.group(:agent_id)
    successes = succeeded.count
    medians = succeeded.pluck(:agent_id, Arel.sql("percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms)")).to_h

    totals.sort.map do |agent_id, total|
      Row.new(agent_id:, calls: total, succeeded: successes.fetch(agent_id, 0),
              median_latency_ms: medians[agent_id], ratings: ratings.fetch(agent_id, {}))
    end
  end

  private
    # { "haystack-rag" => { "correct" => 3, "incorrect" => 1 } }
    def ratings
      @ratings ||= @calls.joins(:verdicts).group(:agent_id, "verdicts.rating").count
        .each_with_object({}) { |((agent_id, rating), n), all| (all[agent_id] ||= {})[rating] = n }
    end
end
