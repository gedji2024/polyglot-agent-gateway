class RunsController < ApplicationController
  def index
    @label = params[:label].presence
    @unreviewed = params[:unreviewed] == "1"

    runs = Run.newest_first.labelled(@label).older_than(params[:before] && Run.find(params[:before]))
    runs = runs.unreviewed if @unreviewed
    # One row more than a page tells whether there is a next one.
    @runs = runs.preload(calls: :verdicts).limit(Run::PAGE_SIZE + 1).to_a
    @more = @runs.size > Run::PAGE_SIZE
    @runs = @runs.first(Run::PAGE_SIZE)
  end

  def show
    @run = Run.find(params[:id])
    @blind = params[:blind] == "1"
    calls = @run.calls.includes(:passages, :verdicts)
    # Random IDs give an order that says nothing about the agents.
    @calls = @blind ? calls.order(:id) : calls.order(:agent_id, :started_at)
  end
end
