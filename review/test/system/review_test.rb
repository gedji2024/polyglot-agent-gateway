require "application_system_test_case"

class ReviewTest < ApplicationSystemTestCase
  test "a reviewer finds a run and corrects a mistake in the form" do
    visit root_url
    check "Without a verdict only"
    click_on "Filter"
    click_on "What is <b>gRPC</b>?"

    choose "Incorrect"
    fill_in "Your name", with: "Ben"
    click_on "Save verdict"
    assert_text "Comment is needed to explain this rating"
    assert_selector "h1", text: "What is" # still on the page of the run

    fill_in "Comment (needed unless correct)", with: "Does not say what it is for"
    click_on "Save verdict"
    assert_text "Verdict saved."
    assert_text "Incorrect by Ben: Does not say what it is for"
    assert_button "Update verdict"
  end

  test "text from a model never runs" do
    visit run_url(runs(:asked))
    assert_text %(<script>document.title = "hacked"</script>)
    assert_no_title "hacked"
  end

  test "a blind review stays blind after saving" do
    visit run_url(runs(:compared))
    click_on "Hide agent names"
    within first("article") do
      choose "Correct", exact: true
      fill_in "Your name", with: "Ben"
      click_on "Save verdict"
    end
    assert_text "Verdict saved."
    assert_selector "h2", text: "Answer 1"
    assert_no_text "llamaindex-rag"
  end
  test "saving one verdict keeps what was typed about another answer" do
    visit run_url(runs(:compared))
    haystack, llamaindex = all("article", count: 2).to_a
    llamaindex.fill_in "Comment (needed unless correct)", with: "Not finished yet"
    within haystack do
      choose "Incorrect"
      fill_in "Comment (needed unless correct)", with: "Timed out"
      fill_in "Your name", with: "Ben"
      click_on "Save verdict"
    end
    assert_text "Incorrect by Ben: Timed out"
    assert_field "Comment (needed unless correct)", with: "Not finished yet"
  end
end
