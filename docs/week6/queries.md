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