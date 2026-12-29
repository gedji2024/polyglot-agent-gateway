Rails.application.routes.draw do
  root "runs#index"

  resources :runs, only: %i[ index show ]
  resources :calls, only: [] do
    resources :verdicts, only: :create
  end
  resource :report, only: :show

  get "up" => "rails/health#show", as: :rails_health_check
end
