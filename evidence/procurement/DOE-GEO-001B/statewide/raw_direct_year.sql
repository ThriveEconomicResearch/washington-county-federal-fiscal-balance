SELECT t.award_transaction_id,r.raw_award_transaction_id,
       r.raw_record->>'funding_agency_code',r.raw_record->>'awarding_agency_code'
FROM procurement.award_transaction t
JOIN procurement.raw_award_transaction r
  ON r.load_batch_id=t.load_batch_id AND r.source_row_number=t.source_row_number
WHERE t.fiscal_year=%s
ORDER BY t.award_transaction_id,r.raw_award_transaction_id;
-- %s is the fiscal year parameter.
