WITH t AS MATERIALIZED (
 SELECT award_transaction_id AS id,fiscal_year,load_batch_id,source_row_number,
  federal_action_obligation AS amount
 FROM procurement.award_transaction WHERE fiscal_year BETWEEN 2018 AND 2024
),
obs AS (
 SELECT t.id,count(*) AS link_rows,count(DISTINCT r.raw_award_transaction_id) AS distinct_raw
 FROM t JOIN procurement.award_transaction_observation o ON o.award_transaction_id=t.id
 JOIN procurement.raw_award_transaction r ON r.raw_award_transaction_id=o.raw_award_transaction_id
 GROUP BY t.id
),
direct AS (
 SELECT t.id,count(*) AS link_rows FROM t JOIN procurement.raw_award_transaction r
 ON r.load_batch_id=t.load_batch_id AND r.source_row_number=t.source_row_number
 GROUP BY t.id
)
SELECT fiscal_year,t.load_batch_id,count(*) AS transactions,
 count(*) FILTER (WHERE obs.id IS NULL) AS missing_observation,
 coalesce(sum(amount) FILTER (WHERE obs.id IS NULL),0) AS missing_observation_net_usd,
 coalesce(sum(abs(amount)) FILTER (WHERE obs.id IS NULL),0) AS missing_observation_abs_usd,
 count(*) FILTER (WHERE obs.link_rows>1) AS multiple_observations,
 count(*) FILTER (WHERE obs.link_rows>obs.distinct_raw) AS repeated_raw_links,
 count(*) FILTER (WHERE direct.id IS NULL) AS missing_direct,
 coalesce(sum(amount) FILTER (WHERE direct.id IS NULL),0) AS missing_direct_net_usd,
 coalesce(sum(abs(amount)) FILTER (WHERE direct.id IS NULL),0) AS missing_direct_abs_usd,
 count(*) FILTER (WHERE direct.link_rows>1) AS multiple_direct
FROM t LEFT JOIN obs ON obs.id=t.id LEFT JOIN direct ON direct.id=t.id
GROUP BY fiscal_year,t.load_batch_id ORDER BY 1,2;
