# Correlation

Per change (max 100): temporal proximity 0–30 (exponential decay over the look-back, small credit for changes shortly
*after* the selected time because users report approximate times), category relevance 0–20 (per problem type),
magnitude 0–20 (from significance), persistence 0–10 (still present / survived a reboot), resource shift 0–15
(a relevant metric rose after the change), same-activity 0–5.
Bands: ≥70 strongly, ≥45 moderately, ≥20 weakly correlated, otherwise unlikely.
The score is correlation strength, **not** probability of causation; this is stated in the UI, CLI and every report.
