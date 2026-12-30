SELECT cr.full_fips::text, cr.county_name
FROM reference.county_registry cr
JOIN reference.state_registry sr ON sr.state_id=cr.state_id
WHERE sr.state_fips='53'
ORDER BY cr.full_fips;
