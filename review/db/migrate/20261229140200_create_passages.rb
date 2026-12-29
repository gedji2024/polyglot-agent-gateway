class CreatePassages < ActiveRecord::Migration[8.1]
  def change
    create_table :passages do |t|
      t.references :call, type: :uuid, null: false, index: false, foreign_key: { on_delete: :cascade }
      t.integer :rank, null: false
      t.string :doc_id, null: false
      t.string :chunk_id, null: false
      t.float :score, null: false

      t.index [ :call_id, :rank ], unique: true
    end
  end
end
