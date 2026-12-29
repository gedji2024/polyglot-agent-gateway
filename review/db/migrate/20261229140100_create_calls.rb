class CreateCalls < ActiveRecord::Migration[8.1]
  def change
    create_table :calls, id: :uuid do |t|
      t.references :run, type: :uuid, null: false, foreign_key: { on_delete: :cascade }
      t.string :agent_id, null: false
      t.string :framework, null: false, default: ""
      t.string :framework_version, null: false, default: ""
      t.string :model, null: false, default: ""
      t.string :status, null: false
      t.text :error, null: false, default: ""
      t.text :answer, null: false, default: ""
      t.integer :prompt_tokens, null: false, default: 0
      t.integer :completion_tokens, null: false, default: 0
      t.integer :model_calls, null: false, default: 0
      t.bigint :queue_ms, null: false, default: 0
      t.bigint :first_token_ms, null: false, default: 0
      t.bigint :latency_ms, null: false, default: 0
      t.jsonb :notes, null: false, default: {}
      t.datetime :started_at, null: false
      t.datetime :created_at, null: false, default: -> { "now()" }

      t.index [ :agent_id, :created_at ]
    end
  end
end
