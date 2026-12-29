# A piece of a document that an agent retrieved before answering.
class Passage < ApplicationRecord
  include RecordedByGateway

  belongs_to :call

  def document
    CorpusDocument.find(doc_id)
  end
end
