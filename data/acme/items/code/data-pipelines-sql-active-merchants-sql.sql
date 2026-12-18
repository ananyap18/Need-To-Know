-- active merchants (maintainer: Oscar Lindgren)
SELECT date_trunc('day', created_at) AS day, count(*) AS n
FROM payments
WHERE status = 'settled'
GROUP BY 1
ORDER BY 1;
