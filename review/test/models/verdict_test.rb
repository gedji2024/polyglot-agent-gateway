require "test_helper"

class VerdictTest < ActiveSupport::TestCase
  def build(**attributes)
    Verdict.new(call: calls(:good), reviewer: "Ben", rating: "correct", **attributes)
  end

  test "a correct answer needs no comment" do
    assert_predicate build, :valid?
  end

  test "other ratings need a comment" do
    %w[ partly_correct incorrect ].each do |rating|
      assert_not build(rating:, comment: " ").valid?
      assert_predicate build(rating:, comment: "Wrong unit"), :valid?
    end
  end

  test "an unknown or missing rating is an error on the form, not an exception" do
    [ "excellent", nil ].each do |rating|
      verdict = build(rating:)
      assert_not verdict.valid?
      assert verdict.errors.of_kind?(:rating, :inclusion)
    end
  end

  test "the reviewer is needed and has a maximum length" do
    assert_not build(reviewer: "  ").valid?
    assert_not build(reviewer: "x" * 61).valid?
  end

  test "spaces in the name do not make another reviewer" do
    duplicate = build(reviewer: "  Ana   Diaz ")
    assert_equal "Ana Diaz", duplicate.reviewer
    assert_not duplicate.valid?
    assert duplicate.errors.of_kind?(:reviewer, :taken)
  end

  test "the database refuses what a race lets past the validation" do
    assert_raises(ActiveRecord::RecordNotUnique) { build(reviewer: "Ana Diaz").save!(validate: false) }
  end

  test "the database refuses an unknown rating" do
    assert_raises(ActiveRecord::StatementInvalid) do
      Verdict.connection.execute("UPDATE verdicts SET rating = 'excellent'")
    end
  end
end
