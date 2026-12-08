SELECT unit_key, MAX(unit_name) AS unit_name, SUM(eligible_count) AS service_count
FROM dws_service_daily WHERE unit_key<>'name:UNKNOWN'
GROUP BY unit_key HAVING SUM(eligible_count)>0
