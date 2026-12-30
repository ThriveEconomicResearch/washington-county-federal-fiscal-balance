SELECT t.award_transaction_id,pop.award_transaction_id AS pop_link,
       p.state_fips::text,pop.location_scope::text,
       (p.place_id IS NOT NULL AND p.state_fips='53'
         AND p.county_fips::text ~ '^53[0-9]{3}$'
         AND sr.state_fips=p.state_fips AND cr.full_fips=p.county_fips
         AND cr.state_id=pop.state_id AND pop.county_code=p.county_fips
         AND pop.location_scope IN ('OBSERVED','DERIVED_FROM_FIPS','DERIVED_FROM_ZIP')) AS valid_wa_county
FROM procurement.award_transaction t
LEFT JOIN procurement.place_of_performance pop ON pop.award_transaction_id=t.award_transaction_id
LEFT JOIN procurement.place p ON p.place_id=pop.place_id
LEFT JOIN reference.state_registry sr ON sr.state_id=pop.state_id
LEFT JOIN reference.county_registry cr ON cr.county_id=pop.county_id
WHERE t.fiscal_year=%s;
-- %s is the fiscal year parameter.
