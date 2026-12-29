# A document of the corpus, read from corpus/manifest.json.
CorpusDocument = Data.define(:id, :title, :url) do
  def self.find(id)
    all[id]
  end

  def self.all
    @all ||= JSON.parse(Rails.configuration.x.evaluation_root.join("corpus/manifest.json").read).to_h do |row|
      [ row["doc_id"], new(row["doc_id"], row["title"], row["url"]) ]
    end
  end
end
