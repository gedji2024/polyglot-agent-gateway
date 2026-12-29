class ApplicationController < ActionController::Base
  allow_browser versions: :modern
  stale_when_importmap_changes

  helper_method :current_reviewer

  private
    # A name typed in the form, not an account: see "Limits" in the README.
    def current_reviewer
      cookies.signed[:reviewer]
    end
end
