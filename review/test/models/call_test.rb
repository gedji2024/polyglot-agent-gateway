require "test_helper"

class CallTest < ActiveSupport::TestCase
  test "passages come in rank order and know their document" do
    first, second = calls(:good).passages.to_a
    assert_equal [ 1, 2 ], [ first.rank, second.rank ]
    assert_equal "Deadlines", first.document.title
    assert_nil second.document
  end

  test "verdict_by returns the reviewer's verdict or a new one" do
    assert_equal verdicts(:ana), calls(:good).verdict_by("Ana Diaz")
    assert_predicate calls(:good).verdict_by("Ben"), :new_record?
    assert_predicate calls(:good).verdict_by(nil), :new_record?
  end
end
