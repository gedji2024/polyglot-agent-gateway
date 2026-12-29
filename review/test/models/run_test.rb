require "test_helper"

class RunTest < ActiveSupport::TestCase
  test "records of the gateway cannot be changed or deleted here" do
    [ runs(:compared), calls(:good), passages(:first) ].each do |record|
      assert_raises(ActiveRecord::ReadOnlyRecord) { record.update!(id: record.id, created_at: Time.current) } if record.has_attribute?(:created_at)
      assert_raises(ActiveRecord::ReadOnlyRecord) { record.destroy }
    end
  end

  test "newest first, filtered by label" do
    assert_equal [ runs(:compared), runs(:asked) ], Run.newest_first.to_a
    assert_equal [ runs(:asked) ], Run.labelled("smoke").to_a
    assert_equal 2, Run.labelled("").count
    assert_equal %w[ dev smoke ], Run.labels
  end

  test "older_than separates runs created at the same instant" do
    Run.update_all(created_at: Time.utc(2026, 1, 1))
    first, second = Run.newest_first.to_a
    assert_equal [ second ], Run.newest_first.older_than(first).to_a
    assert_empty Run.older_than(second)
  end

  test "unreviewed leaves out a run as soon as one call has a verdict" do
    assert_equal [ runs(:asked) ], Run.unreviewed.to_a
  end

  test "reference comes from the evaluation files" do
    assert_match(/forever/, runs(:compared).reference.reference)
    assert_nil runs(:asked).reference
  end
end
