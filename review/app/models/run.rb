# One question sent through the gateway, to one agent or to several.
class Run < ApplicationRecord
  include RecordedByGateway

  PAGE_SIZE = 25

  has_many :calls
  has_many :verdicts, through: :calls

  scope :newest_first, -> { order(created_at: :desc, id: :desc) }
  scope :labelled, ->(label) { where(label: label) if label.present? }
  # Not where.missing(:verdicts): it would keep a run as soon as one of its calls
  # has no verdict, and list it once per such call.
  scope :unreviewed, -> { where.not(id: Call.joins(:verdicts).select(:run_id)) }
  # Row comparison, so that runs created at the same instant are not skipped.
  scope :older_than, ->(run) { where("(runs.created_at, runs.id) < (?, ?)", run.created_at, run.id) if run }

  def self.labels
    where.not(label: "").distinct.order(:label).pluck(:label)
  end

  def reference
    ReferenceQuestion.find(question_ref)
  end
end
