# For tables that the Go gateway writes. This application only reads them, and a
# mistake such as run.update(...) must fail loudly instead of altering a record.
module RecordedByGateway
  extend ActiveSupport::Concern

  # Active Record checks this before every save and destroy.
  def readonly?
    true
  end
end
