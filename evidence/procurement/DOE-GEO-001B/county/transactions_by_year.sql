SELECT t.award_transaction_id,t.federal_action_obligation
FROM procurement.award_transaction t
WHERE t.fiscal_year=%s;
