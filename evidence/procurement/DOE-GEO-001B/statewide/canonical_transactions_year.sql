SELECT t.award_transaction_id,t.federal_action_obligation,
       fa.agency_code,aa.agency_code
FROM procurement.award_transaction t
LEFT JOIN procurement.award aw ON aw.award_id=t.award_id
LEFT JOIN procurement.agency fa ON fa.agency_id=aw.funding_agency_id
LEFT JOIN procurement.agency aa ON aa.agency_id=aw.awarding_agency_id
WHERE t.fiscal_year=%s;
-- %s is the fiscal year parameter.
