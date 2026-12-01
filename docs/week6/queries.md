# CleanQ: Week 6 queries

## 1. Staff dashboard: join of three tables (FR-02)

```sql
SELECT t.id,
       c.name AS person,
       s.name AS service,
       t.status,
       t.created_at
FROM tickets t
JOIN customers c ON c.id = t.customer_id
JOIN services s  ON s.id = t.service_id
WHERE t.status IN ('received', 'washing', 'drying', 'folding', 'ready')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.created_at, t.id;
```

The query returns the customer's name, but the dashboard table does not show it, to keep the list easy for Mort to scan.

### SELECT statements for one dashboard load

| | SELECT statements |
|---|---|
| Before | 9 |
| After | 4 |

Before, the app loaded the tickets and then ran more queries to get related customers and services (the N+1 problem). After, one join gets the active tickets with their names. The other queries load the service filter, the waiting counts and Claimed today.

### Row-count check

| Active tickets counted in psql | Rows in the dashboard's active table | Match? |
|---|---|---|
| 3 | 3 | Yes |


## 2. Position in line: window function (FR-08)

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
           COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
    FROM tickets
    WHERE status = 'received'
)
SELECT position, in_line FROM line WHERE id = :ticket_id;
```

The line is counted per service and includes only `received` tickets. Manual test: after the first of three tickets was started, the third ticket changed from 3 of 3 to 2 of 2 without a page reload.


## 3. Daily summary: CTE with FILTER (FR-20)

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*)                                     AS received,
           COUNT(*) FILTER (WHERE status = 'claimed')   AS claimed,
           COUNT(*) FILTER (WHERE status = 'left')      AS cancelled
    FROM tickets
    GROUP BY 1
)
SELECT day, received, claimed, cancelled,
       ROUND(100.0 * claimed / received, 1) AS claimed_pct
FROM daily
ORDER BY day DESC
LIMIT 7;
```

## 4. Today by service: LEFT JOIN with GROUP BY (FR-21)

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.started_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
       ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.id, s.name
ORDER BY tickets DESC, s.name;
```

The date condition is in `ON`, so services with no tickets today stay in the report.

## 5. Waiting long: scalar subquery (FR-22)

This is the `waiting_long` column in the dashboard query. It was added to the dashboard SQL shown in section 1.

```sql
t.status = 'received' AND t.created_at < now() - (
    SELECT AVG(started_at - created_at)
    FROM tickets
    WHERE started_at IS NOT NULL
) AS waiting_long
```

Only `received` tickets can be flagged. Tickets started before `started_at` was added have no start time, so they are left out of the average.

## 6. Mort's report: claimed orders and unpaid amounts (FR-23)

```sql
WITH claimed AS (
    SELECT (claimed_at AT TIME ZONE 'Asia/Manila')::date AS day,
           service_id,
           kilos,
           paid,
           ROUND(kilos * price_per_kilo, 2) AS total
    FROM tickets
    WHERE status = 'claimed'
)
SELECT c.day,
       s.name AS service,
       COUNT(*)                                            AS orders,
       SUM(c.kilos)                                        AS kilos,
       COALESCE(SUM(c.total) FILTER (WHERE c.paid), 0)     AS collected,
       COUNT(*) FILTER (WHERE NOT c.paid)                  AS unpaid_orders,
       COALESCE(SUM(c.total) FILTER (WHERE NOT c.paid), 0) AS unpaid_amount
FROM claimed c
JOIN services s ON s.id = c.service_id
WHERE c.day >= (now() AT TIME ZONE 'Asia/Manila')::date - 6
GROUP BY c.day, s.id, s.name
ORDER BY c.day DESC, s.name;
```

## Correctness check

| Query | Expected (by hand) | Actual | Match? |
|---|---|---|---|
| Daily summary, today | received 5, claimed 2, cancelled 1, 40.0% | received 5, claimed 2, cancelled 1, 40.0% | Yes |
| Today by service | Wash, dry & fold 3, Wash only 2, Dry only 0, Comforter / bulky 0 | Wash, dry & fold 3, Wash only 2, Dry only 0, Comforter / bulky 0 | Yes |
| Waiting long | #4 and #5 flagged | #4 and #5 flagged | Yes |
| Mort's report, today, Wash, dry & fold | 2 orders, 5.00 kg, ₱130.00 collected, 1 unpaid order, ₱195.00 unpaid | 2 orders, 5.00 kg, ₱130.00 collected, 1 unpaid order, ₱195.00 unpaid | Yes |