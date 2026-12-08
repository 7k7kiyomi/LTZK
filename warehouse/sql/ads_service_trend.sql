SELECT service_date, SUM(service_count) AS service_count,
 SUM(completed_count) AS completed_count, SUM(cancelled_count) AS cancelled_count,
 SUM(archived_count) AS archived_count, SUM(eligible_count) AS eligible_count,
 CASE WHEN SUM(eligible_count)=0 THEN NULL
 ELSE 1.0*SUM(completed_count)/SUM(eligible_count) END AS completion_rate
FROM dws_service_daily GROUP BY service_date
