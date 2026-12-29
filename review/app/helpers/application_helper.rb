module ApplicationHelper
  # Milliseconds under a second, then seconds with one decimal.
  def duration(milliseconds)
    return "none" if milliseconds.nil?

    milliseconds < 1000 ? "#{milliseconds.round} ms" : "#{number_with_precision(milliseconds / 1000.0, precision: 1)} s"
  end

  def rating_name(rating)
    rating.to_s.humanize
  end
end
