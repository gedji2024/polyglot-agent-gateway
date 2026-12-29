class ReportsController < ApplicationController
  def show
    @label = params[:label].presence
    @rows = AgentReport.new(label: @label).rows
  end
end
