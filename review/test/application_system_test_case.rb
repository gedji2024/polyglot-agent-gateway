require "test_helper"
require "capybara/cuprite"

# CHROME_PATH names the browser when it is not where Cuprite looks for it.
class ApplicationSystemTestCase < ActionDispatch::SystemTestCase
  driven_by :cuprite, screen_size: [ 1200, 900 ], options: {
    browser_path: ENV["CHROME_PATH"], process_timeout: 30, js_errors: true,
    browser_options: { "no-sandbox" => nil }
  }.compact
end
