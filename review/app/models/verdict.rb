# What a person thinks of one answer. Each person has one verdict per call and
# may change it.
class Verdict < ApplicationRecord
  RATINGS = { correct: "correct", partly_correct: "partly_correct", incorrect: "incorrect" }.freeze

  belongs_to :call

  # validate: true turns an unknown rating into a form error, not an exception.
  enum :rating, RATINGS, validate: true

  # "  Ana  Diaz " and "Ana Diaz" are the same person.
  normalizes :reviewer, with: ->(name) { name.squish }

  validates :reviewer, presence: true, length: { maximum: 60 }, uniqueness: { scope: :call_id }
  validates :comment, length: { maximum: 2_000 }
  validates :comment, presence: { message: "is needed to explain this rating" }, if: :needs_explanation?

  private
    def needs_explanation?
      incorrect? || partly_correct?
    end
end
