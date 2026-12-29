# Store times with their offset. Rails defaults to "timestamp without time zone",
# which is safe only while every program writes UTC; the Go gateway writes here too.
ActiveSupport.on_load(:active_record_postgresqladapter) do
  self.datetime_type = :timestamptz
end
