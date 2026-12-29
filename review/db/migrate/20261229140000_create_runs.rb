class CreateRuns < ActiveRecord::Migration[8.1]
  def change
    create_table :runs, id: :uuid do |t|
      t.string :kind, null: false
      t.string :label, null: false, default: ""
      t.text :question, null: false
      t.string :question_ref, null: false, default: ""
      t.datetime :created_at, null: false, default: -> { "now()" }

      t.check_constraint "kind IN ('ask', 'compare')", name: "runs_kind_known"
      # Both the review UI and the GraphQL API page through runs in this order.
      t.index [ :created_at, :id ], order: { created_at: :desc, id: :desc }
      t.index [ :label, :created_at ]
    end
  end
end
