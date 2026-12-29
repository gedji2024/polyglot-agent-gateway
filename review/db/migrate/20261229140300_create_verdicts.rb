class CreateVerdicts < ActiveRecord::Migration[8.1]
  def change
    create_table :verdicts do |t|
      t.references :call, type: :uuid, null: false, index: false, foreign_key: { on_delete: :cascade }
      t.string :reviewer, null: false
      t.string :rating, null: false
      t.text :comment, null: false, default: ""
      t.timestamps

      t.check_constraint "rating IN ('correct', 'partly_correct', 'incorrect')", name: "verdicts_rating_known"
      # One verdict per person and per call, even if two requests race.
      t.index [ :call_id, :reviewer ], unique: true
    end
  end
end
