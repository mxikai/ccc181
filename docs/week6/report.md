# CleanQ: Week 6 Report

## Title details

- **App:** CleanQ, a laundry order queue and pickup tracker
- **Setting:** Small neighborhood laundry shops in the Philippines
- **Name:** Kate Mikaela R. Dagohoy
- **Student ID:** 2024-0018
- **Course:** CCC181
- **Section:** CS3B
- **Date:** 12/6/2026
- **PR Link:** https://github.com/mxikai/ccc181/pull/6

## Plan

This week I added advanced SQL queries and reports, made "Start next" safe for two staff members at once, added indexes, built a REST API with tests, and restyled the interface. Full plan: [plan.md](plan.md). API documentation: [api.md](../api.md).

- **Queries:** a three-table join (FR-02), a window function for "You are number X of Y" (FR-08), two reports (FR-20, FR-21), a scalar subquery for "Waiting long" (FR-22) and Mort's claimed and unpaid report (FR-23).
- **Concurrency:** `FOR UPDATE SKIP LOCKED` in Start next (FR-10, NFR-08).
- **Performance:** a partial index on waiting tickets, measured with `EXPLAIN ANALYZE` on 200,000 test tickets.
- **API:** nine endpoints under `/api/v1` with one error shape (FR-24).

## Queries

All the SQL is in `queries.py`, and the full text with explanations is in [queries.md](queries.md).

### 1. Join of three tables: active tickets (FR-02)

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

The staff Dashboard shows the active tickets in order and can filter by service. One join replaced extra queries per ticket: the number of SELECT statements for one dashboard load went from 9 to 4.

![Staff Dashboard](screenshots/dashboard.png)

### 2. Window function: place in line (FR-08)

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

The customer's ticket page shows "You are number X of Y" for tickets still waiting to start.

![Customer ticket page](screenshots/my-ticket.png)

### 3. Daily summary: CTE with FILTER (FR-20)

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

The Reports page shows this as the daily summary table.

![Reports page](screenshots/reports.png)

### 4. Today by service: LEFT JOIN with GROUP BY (FR-21)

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

The date condition is in `ON`, so services with no tickets today still appear. It is shown in the "Today by service" table on the Reports page (see the screenshot above).

### 5. Scalar subquery: "Waiting long" (FR-22)

```sql
t.status = 'received' AND t.created_at < now() - (
    SELECT AVG(started_at - created_at)
    FROM tickets
    WHERE started_at IS NOT NULL
) AS waiting_long
```

This is a column in the dashboard query. It marks waiting tickets that have waited longer than the average wait, and the Dashboard shows a "Waiting long" badge on them (see the Dashboard screenshot above).

### 6. Mort's report: claimed orders and unpaid amounts (FR-23)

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

Mort, the staff member, uses this to see how many kilos were claimed and how much is still unpaid. It is the "Claimed orders and unpaid amounts" table on the Reports page (see the Reports screenshot above).

## Correctness

I worked out the expected results by hand from the test data, then compared them with what each query returned.

| Query | Expected (by hand) | Actual | Match? |
|---|---|---|---|
| Daily summary, today | received 5, claimed 2, cancelled 1, 40.0% | received 5, claimed 2, cancelled 1, 40.0% | Yes |
| Today by service | Wash, dry & fold 3, Wash only 2, Dry only 0, Comforter / bulky 0 | Wash, dry & fold 3, Wash only 2, Dry only 0, Comforter / bulky 0 | Yes |
| Waiting long | #4 and #5 flagged | #4 and #5 flagged | Yes |
| Mort's report, today, Wash, dry & fold | 2 orders, 5.00 kg, ₱130.00 collected, 1 unpaid order, ₱195.00 unpaid | 2 orders, 5.00 kg, ₱130.00 collected, 1 unpaid order, ₱195.00 unpaid | Yes |
| Active tickets (psql count vs dashboard rows) | 3 | 3 | Yes |

## Concurrency

Full notes: [concurrency.md](concurrency.md).

**Two-terminal test.** Both terminals selected the oldest `received` ticket for Wash only.

With `FOR UPDATE`, Terminal 1 got ticket #4 and locked it, and Terminal 2 waited. After Terminal 1 committed, Terminal 2 got the same ticket #4.

![Terminal 2 waiting](screenshots/for-update-waiting.png)

![Terminal 2 after the commit](screenshots/for-update-after-commit.png)

With `FOR UPDATE SKIP LOCKED`, Terminal 1 got ticket #4 and locked it, and Terminal 2 did not wait. It skipped the locked row and got ticket #5.

![Skip locked result](screenshots/skip-locked.png)

**The race in my own setting.** Two staff members press "Start next" for the same service at the same moment. Without a lock, both read the same oldest ticket, and one customer's load would be started twice while another waits. `call_next()` uses `with_for_update(skip_locked=True)`, so each request gets a different ticket, or "no one is waiting" (NFR-08).

A second race is two orders for the same new mobile number: both requests find no customer and both try to create one. A row lock cannot help because there is no row to lock yet. A UNIQUE constraint on `customers.phone` lets only one insert succeed, and the app returns 409 for the other request, then reuses the existing customer on the retry.

## Performance

Full notes: [performance.md](performance.md). I generated 200,000 tickets over 90 days in my development database and measured the waiting line for one service.

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'received'
ORDER BY created_at, id;
```

**Before the indexes:** a Parallel Seq Scan on `tickets` that removed about 97,000 rows per worker. Execution time: **21.8 ms**.

```text
 Gather Merge  (cost=5300.35..5645.92 rows=3005 width=12) (actual time=18.429..21.480 rows=5009 loops=1)
   ->  Sort  (cost=4300.34..4307.85 rows=3005 width=12) (actual time=16.000..16.261 rows=2504 loops=2)
         ->  Parallel Seq Scan on tickets  (actual time=0.018..14.957 rows=2504 loops=2)
               Filter: ((service_id = 2) AND ((status)::text = 'received'::text))
               Rows Removed by Filter: 97498
 Execution Time: 21.847 ms
```

**After the indexes:** a Bitmap Index Scan on `ix_tickets_waiting`. Execution time: **10.6 ms**.

```text
 Sort  (cost=2863.32..2875.82 rows=5001 width=12) (actual time=9.788..10.215 rows=5009 loops=1)
   ->  Bitmap Heap Scan on tickets  (actual time=5.237..8.314 rows=5009 loops=1)
         ->  Bitmap Index Scan on ix_tickets_waiting  (actual time=4.892..4.893 rows=5009 loops=1)
               Index Cond: (service_id = 2)
 Execution Time: 10.594 ms
```

**What changed:** I added a migration with the partial index `ix_tickets_waiting` on `(service_id, created_at)` for `received` tickets, plus `ix_tickets_customer_id` and `ix_tickets_created_at`. About half the time was saved on this query. Only `ix_tickets_waiting` was measured. Indexes use disk space and add work to every write, so I kept them to the queries the app actually runs.

## API

Full documentation, with an example for every endpoint: [api.md](../api.md). The base path is `/api/v1`, and every error uses the same JSON shape: `title`, `status` and, for 422, an `errors` object.

| Method and path | Purpose | Success | Errors | Requirement |
|---|---|---|---|---|
| `GET /api/v1/services` | List active services | 200 | | FR-12, FR-24 |
| `GET /api/v1/tickets` | List tickets, filtered and paged | 200 | 400 | FR-02, FR-24 |
| `POST /api/v1/tickets` | Create a laundry order | 201 | 400, 409, 422 | FR-01, FR-24 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-08, FR-24 |
| `PATCH /api/v1/tickets/{id}` | Move to the next stage, cancel, or mark as paid | 200 | 400, 404, 409, 422 | FR-04, FR-05, FR-09, FR-13, FR-24 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-19, FR-24 |
| `POST /api/v1/services/{id}/call-next` | Start the oldest waiting ticket for a service | 200 | 404, 409 | FR-10, FR-24 |
| `POST /api/v1/services` | Add a laundry service | 201 | 400, 409, 422 | FR-12, FR-24 |
| `PATCH /api/v1/services/{id}` | Change a service, or switch it on or off | 200 | 400, 404, 409, 422 | FR-12, FR-24 |

**A success response** (`GET /api/v1/services`, 200):

![API success](screenshots/api-success.png)

**An error response** (`POST /api/v1/tickets` with an empty name, a bad phone number and 60 kilos, 422):

![API error](screenshots/api-error.png)

## Tests

I wrote a Postman collection with 27 requests and 60 tests. It covers a success and the main errors for every endpoint, and it checks the JSON error shape and that ticket responses never contain a name or mobile number. It is saved at [cleanq.postman_collection.json](cleanq.postman_collection.json).

Postman's Collection Runner would not load the collection on my computer (the Runner stayed empty and Postman showed "Fetch Failed"), so I ran the same collection file with Newman, Postman's command-line runner. Result: 27 requests, 60 assertions, 0 failed.

![Newman results for the Postman collection](screenshots/postman-run.png)

## Reflection

The hardest part was making Start next safe when two staff press it at the same moment. I only understood why SKIP LOCKED was needed after I saw Terminal 2 wait with plain FOR UPDATE and get the same ticket.

One thing I would change in the API before my Flutter app uses it: The API has no login yet, so anyone who can reach it can create, change or delete tickets. I would add a staff login (FR-17) and require a token before the Flutter app uses it.

## Declaration

I used Claude (Anthropic) to help guide me through the process on certain parts.