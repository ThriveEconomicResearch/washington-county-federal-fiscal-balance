SELECT t.award_transaction_id,r.raw_award_transaction_id,
       r.raw_record->>'funding_agency_code',
       r.raw_record->>'prime_award_transaction_place_of_performance_state_fips_code',
       r.raw_record->>'prime_award_transaction_place_of_performance_county_fips_code',
       r.raw_record->>'primary_place_of_performance_state_code'
FROM procurement.award_transaction t
JOIN procurement.award_transaction_observation o ON o.award_transaction_id=t.award_transaction_id
JOIN procurement.raw_award_transaction r ON r.raw_award_transaction_id=o.raw_award_transaction_id
WHERE t.fiscal_year=%s
ORDER BY t.award_transaction_id,r.raw_award_transaction_id;
