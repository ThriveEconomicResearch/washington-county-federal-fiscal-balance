SELECT t.fiscal_year, t.load_batch_id,
       count(*) AS transaction_count,
       count(DISTINCT t.award_transaction_id) AS distinct_transactions,
       count(*) FILTER (WHERE federal_action_obligation IS NULL) AS null_obligations,
       coalesce(sum(federal_action_obligation) FILTER (WHERE federal_action_obligation > 0),0) AS positive_usd,
       coalesce(sum(federal_action_obligation) FILTER (WHERE federal_action_obligation < 0),0) AS negative_usd,
       coalesce(sum(federal_action_obligation),0) AS net_usd
FROM procurement.award_transaction t
WHERE t.fiscal_year BETWEEN 2018 AND 2024
GROUP BY t.fiscal_year,t.load_batch_id
ORDER BY 1,2;
