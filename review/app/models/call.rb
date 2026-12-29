# The answer, or the failure, of one agent within a run.
class Call < ApplicationRecord
  include RecordedByGateway

  belongs_to :run
  has_many :passages, -> { order(:rank) }
  has_many :verdicts, -> { order(:reviewer) }

  scope :succeeded, -> { where(status: "OK") }

  def succeeded?
    status == "OK"
  end

  # The reviewer's own verdict, or a blank one to fill in.
  def verdict_by(reviewer)
    verdicts.find { |verdict| verdict.reviewer == reviewer } || Verdict.new(call: self, reviewer: reviewer)
  end
end
