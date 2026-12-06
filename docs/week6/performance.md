# CleanQ: Week 6 performance

Test data: 200,000 generated tickets spread over 90 days, in the development database only.

Query measured: the waiting line for one service.

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'received'
ORDER BY created_at, id;
```

## Before the indexes

```text
                                                    QUERY PLAN                                                            
---------------------------------------------------------------------------------------------------------------------------------
 Gather Merge  (cost=5300.35..5645.92 rows=3005 width=12) (actual time=18.429..21.480 rows=5009 loops=1)
   Workers Planned: 1
   Workers Launched: 1
   ->  Sort  (cost=4300.34..4307.85 rows=3005 width=12) (actual time=16.000..16.261 rows=2504 loops=2)
         Sort Key: created_at, id
         Sort Method: quicksort  Memory: 193kB
         Worker 0:  Sort Method: quicksort  Memory: 109kB
         ->  Parallel Seq Scan on tickets  (cost=0.00..4126.75 rows=3005 width=12) (actual time=0.018..14.957 rows=2504 loops=2)
               Filter: ((service_id = 2) AND ((status)::text = 'received'::text))
               Rows Removed by Filter: 97498
 Planning Time: 0.228 ms
 Execution Time: 21.847 ms
(12 rows)
```

## After the indexes

```text
                                                             QUERY PLAN                                                                
-----------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=2863.32..2875.82 rows=5001 width=12) (actual time=9.788..10.215 rows=5009 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 349kB
   ->  Bitmap Heap Scan on tickets  (cost=119.05..2556.06 rows=5001 width=12) (actual time=5.237..8.314 rows=5009 loops=1)
         Recheck Cond: ((service_id = 2) AND ((status)::text = 'received'::text))
         Heap Blocks: exact=2069
         ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..117.79 rows=5001 width=0) (actual time=4.892..4.893 rows=5009 loops=1)
               Index Cond: (service_id = 2)
 Planning Time: 0.382 ms
 Execution Time: 10.594 ms
(10 rows)
```

## Comparison

Before, PostgreSQL used a sequential scan on `tickets` and filtered out the rows that did not match. After, it used `ix_tickets_waiting` to find the waiting tickets for the service. Execution time changed from 21.8 ms to 10.6 ms on 200,000 tickets.

## Indexes added

| Index | Purpose |
|---|---|
| `ix_tickets_waiting` | Partial index on `received` tickets, by `service_id` then `created_at` |
| `ix_tickets_customer_id` | Helps find a customer's tickets (foreign keys are not indexed automatically) |
| `ix_tickets_created_at` | Helps queries that filter or sort directly by `created_at` |

Only `ix_tickets_waiting` was measured here. Indexes use disk space and add work to writes.