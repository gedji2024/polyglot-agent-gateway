# Answers are text written by a model from web documents. They are always escaped;
# this policy is a second barrier: nothing outside this application can run or load.
Rails.application.configure do
  config.content_security_policy do |policy|
    policy.default_src :self
    # Named here as well, because Rails adds the nonce only to directives that are set.
    policy.script_src  :self
    policy.style_src   :self
    policy.object_src  :none
    policy.base_uri    :none
    policy.form_action :self
    policy.frame_ancestors :none
  end
  config.content_security_policy_nonce_generator = ->(_request) { SecureRandom.base64(16) }
  config.content_security_policy_nonce_directives = %w[ script-src style-src ]
end
