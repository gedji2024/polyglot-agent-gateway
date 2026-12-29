require "test_helper"

class ReportsControllerTest < ActionDispatch::IntegrationTest
  test "shows one row per agent" do
    get report_url
    assert_select "tbody tr", 2
    assert_equal [ "llamaindex-rag", "2", "2", "1.0 s", "1", "0", "0" ], css_select("tbody tr:last-child > *").map(&:text)
  end

  test "says when a label has no calls" do
    get report_url(label: "nothing")
    assert_select ".empty"
  end
end
