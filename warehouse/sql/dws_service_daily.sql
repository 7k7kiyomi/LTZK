SELECT service_date, unit_key, MAX(unit_name) AS unit_name, category,
 COUNT(*) AS service_count,
 SUM(CASE WHEN status IN (1,3) THEN 1 ELSE 0 END) AS completed_count,
 SUM(CASE WHEN status=2 THEN 1 ELSE 0 END) AS cancelled_count,
 SUM(CASE WHEN status=3 THEN 1 ELSE 0 END) AS archived_count,
 SUM(CASE WHEN status<>2 THEN 1 ELSE 0 END) AS eligible_count
FROM dwd_service_records GROUP BY service_date, unit_key, category
