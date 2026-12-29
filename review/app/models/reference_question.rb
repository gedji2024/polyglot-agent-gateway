# A question of the evaluation set and its expected answer, read from
# eval/questions/*.jsonl. Not a table: the files are the source of truth.
ReferenceQuestion = Data.define(:id, :question, :answerable, :reference) do
  def self.find(id)
    all[id]
  end

  def self.all
    @all ||= Rails.configuration.x.evaluation_root.glob("eval/questions/*.jsonl").flat_map(&:readlines).to_h do |line|
      row = JSON.parse(line)
      [ row["id"], new(row["id"], row["question"], row["answerable"], row["reference"]) ]
    end
  end
end
