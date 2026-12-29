class VerdictsController < ApplicationController
  before_action :set_call

  # Records a verdict, or amends the one this reviewer already gave.
  def create
    @verdict = @call.verdicts.find_or_initialize_by(reviewer: Verdict.normalize_value_for(:reviewer, verdict_params[:reviewer]))
    @verdict.assign_attributes(verdict_params)

    if @verdict.save
      cookies.signed.permanent[:reviewer] = { value: @verdict.reviewer, httponly: true, same_site: :lax }
      redirect_to run_path(@call.run, blind: params[:blind].presence, anchor: helpers.dom_id(@call)),
        flash: { saved_call: @call.id }, status: :see_other
    else
      render :new, status: :unprocessable_entity
    end
  rescue ActiveRecord::RecordNotUnique
    # The same reviewer sent two requests at once and the other one won.
    # The row exists now, so the second attempt amends it.
    retry
  end

  private
    def set_call
      @call = Call.find(params[:call_id])
    end

    def verdict_params
      params.expect(verdict: [ :reviewer, :rating, :comment ])
    end
end
