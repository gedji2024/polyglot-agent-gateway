require "test_helper"

class VerdictsControllerTest < ActionDispatch::IntegrationTest
  def give(call: calls(:good), **attributes)
    post call_verdicts_url(call), params: { verdict: { reviewer: "Ben", rating: "correct", comment: "", **attributes } }
  end

  test "records a verdict and remembers the name" do
    assert_difference("Verdict.count", 1) { give }
    assert_redirected_to run_url(runs(:compared), anchor: "call_#{calls(:good).id}")
    follow_redirect!
    assert_select "input[name='verdict[reviewer]'][value='Ben']"
  end

  test "the same reviewer amends the verdict" do
    assert_no_difference("Verdict.count") { give(reviewer: " Ana  Diaz", rating: "incorrect", comment: "Too vague") }
    assert_equal [ "incorrect", "Too vague" ], verdicts(:ana).reload.values_at(:rating, :comment)
  end

  test "an invalid verdict is explained and not saved" do
    assert_no_difference("Verdict.count") { give(rating: "incorrect") }
    assert_response :unprocessable_entity
    assert_select "[role=alert]", /Comment is needed/
    assert_select "turbo-frame[id='call_#{calls(:good).id}'] textarea"
  end

  test "a rating that does not exist is refused" do
    assert_no_difference("Verdict.count") { give(rating: "excellent") }
    assert_response :unprocessable_entity
  end

  test "missing parameters are a bad request" do
    post call_verdicts_url(calls(:good))
    assert_response :bad_request
  end

  test "an unknown call is not found" do
    post call_verdicts_url("99999999-9999-4999-8999-999999999999"), params: { verdict: { reviewer: "Ben" } }
    assert_response :not_found
  end
end
