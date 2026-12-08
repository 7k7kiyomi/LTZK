SELECT created_date AS business_date, product_type, COUNT(*) AS new_product_count,
 SUM(file_size) AS new_product_bytes
FROM dwd_product_metadata GROUP BY created_date, product_type
