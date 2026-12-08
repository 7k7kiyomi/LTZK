SELECT v.changed_date AS business_date, p.product_type, COUNT(*) AS version_count
FROM dwd_version_records v JOIN dwd_product_metadata p ON v.product_id=p.id
GROUP BY v.changed_date, p.product_type
