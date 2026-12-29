require "test_helper"

class RunsControllerTest < ActionDispatch::IntegrationTest
  test "lists the runs" do
    get runs_url
    assert_response :success
    assert_select "tbody tr", 2
    assert_select "tbody tr:first-child", /1 failed.*1 of 2/m
  end

  test "filters by label and by missing verdict" do
    get runs_url(label: "dev")
    assert_select "tbody tr", 1
    get runs_url(unreviewed: "1")
    assert_select "tbody tr", 1
    assert_select "tbody a", "What is <b>gRPC</b>?"
    get runs_url(label: "nothing")
    assert_select ".empty"
  end

  test "goes to older runs" do
    get runs_url(before: runs(:compared).id)
    assert_select "tbody tr", 1
  end

  test "the list loads the calls and verdicts of all runs at once" do
    assert_queries_match(/FROM "(calls|verdicts)"/, count: 2) { get runs_url }
  end

  test "shows a run with its calls, passages and verdicts" do
    get run_url(runs(:compared))
    assert_response :success
    assert_select "article", 2
    assert_select ".reference", /forever/
    assert_select "article h2", "llamaindex-rag"
    assert_select ".verdict", /Correct by Ana Diaz/
    assert_select ".bad", /DeadlineExceeded/
    assert_select "ol a[href='https://grpc.io/docs/guides/deadlines/']", "Deadlines"
  end

  test "a blind review hides the agents and the other verdicts" do
    get run_url(runs(:compared), blind: "1")
    assert_select "article h2", "Answer 1"
    assert_select ".verdict", 0
    assert_no_match(/llamaindex|haystack/i, response.body)
  end

  test "text from a model is escaped" do
    get run_url(runs(:asked))
    assert_select ".answer script", 0
    assert_select ".answer", /<script>/
    assert_match "default-src 'self'", response.headers["Content-Security-Policy"]
  end

  test "an unknown run is not found" do
    get run_url("99999999-9999-4999-8999-999999999999")
    assert_response :not_found
  end
end
