require "test_helper"

class AgentReportTest < ActiveSupport::TestCase
  test "counts calls and verdicts per agent, and leaves failures out of the median" do
    haystack, llamaindex = AgentReport.new.rows
    assert_equal [ "haystack-rag", 1, 0, nil, 0 ], [ haystack.agent_id, haystack.calls, haystack.succeeded, haystack.median_latency_ms, haystack.reviewed ]
    assert_equal [ "llamaindex-rag", 2, 2, 1000.0 ], [ llamaindex.agent_id, llamaindex.calls, llamaindex.succeeded, llamaindex.median_latency_ms ]
    assert_equal 1, llamaindex.count(:correct)
    assert_equal 0, llamaindex.count(:incorrect)
  end

  test "can be limited to a label" do
    assert_equal [ [ "llamaindex-rag", 1 ] ], AgentReport.new(label: "smoke").rows.map { |row| [ row.agent_id, row.calls ] }
  end
end
