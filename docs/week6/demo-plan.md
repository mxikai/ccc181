# CleanQ: Week 6 demo plan

**Initial presentation:** 7 minutes (web app and API).
**Final demonstration, December 16:** the same plan, plus 2 to 3 minutes for the Flutter app, plus fixes from feedback.

## 7-minute plan

| Time | Part | What I will show |
|---|---|---|
| 1 min | Problem | Setting: a neighbourhood laundry shop in the Philippines where customers walk in, drop off a bag and come back later. Personas: Kim Possible, a student who wants to know when her laundry is ready without walking back to the shop, and Mort, the staff member at the counter. MVP: staff create a ticket and move it through the stages; Kim enters only her mobile number to see her own ticket. |
| 2 min | User flow | On a phone-width browser: open the Customer Dashboard, enter a mobile number, open the ticket and show "You are number X of Y" and the estimated pickup time. Switch to staff: New Order (with the live ticket preview), Dashboard, press "Start next", open Manage Queue, Advance through the stages, Mark as paid, Mark claimed. Go back to Kim's page to show the status updated by itself. |
| 1 min | Data | Show the ERD (`docs/week4/erd.png`). In psql: `SELECT id, status, service_id, kilos, paid FROM tickets ORDER BY id DESC LIMIT 3;`. Then open the Reports page: daily summary, today by service, and Mort's claimed and unpaid report. |
| 2 min | API | In the terminal run `npx newman run docs/week6/cleanq.postman_collection.json` (27 requests, 60 assertions, 0 failed). Then send one request that must fail: `POST /api/v1/tickets` with an empty name, phone `123` and kilos `60`, which returns **422** with an error for each bad field. Backup: `PATCH` a washing ticket to `claimed`, which returns **409**. |
| 1 min | Code | `call_next()` in `queries.py`: it selects the oldest waiting ticket for a service with `FOR UPDATE SKIP LOCKED`, so two staff members pressing "Start next" at the same time never get the same ticket (NFR-08). |

Rehearse once with a timer. If I run long, shorten the Data part to the Reports page only.

## Failure plan
- Before my turn: run `docker compose up -d`, then `docker ps` and check that `cleanq-db` says `(healthy)`. Start Flask with `flask --app app run --debug`, and make sure the services are seeded and there are a few tickets in the queue (including some `received` ones).
- Open these tabs in advance: the Customer Dashboard (phone-width), the staff Dashboard, Reports, a terminal with psql ready, a terminal for Newman, and the pull request on GitHub.
- If the Docker database is not running, the Staff pages load forever. That is the first thing to check.
- If the network or Docker fails: use the screenshots in `docs/week6/screenshots/` (dashboard, my-ticket, reports, api-success, api-error, postman-run, skip-locked) and walk through them.
- Newman and the API demo leave test rows behind (a switched-off service called "Postman ..." and a customer "Postman Test"). Run Newman once before the presentation and delete the leftover services on the Services page, so the screens look clean.
- Use fake customer names and numbers only.

## Answers to likely questions

**Data: Why these tables and keys? What happens on delete?**
There are three tables. `customers` has one row per mobile number, `services` has the price per kilo and turnaround hours, and `tickets` links one customer and one service to each order. A customer can have many tickets, so `tickets.customer_id` and `tickets.service_id` are foreign keys. Each ticket saves its own `price_per_kilo`, so changing a service price later does not change old orders. A service is switched off (`is_active = false`) instead of removed, so old tickets stay valid. TODO: open `docs/week4/persistence.md` and `models.py` and say exactly what happens when a ticket is deleted (it is a hard delete, FR-19) and what stops deleting a service that has tickets.

**Queries: Walk me through this join. Where is your index used?**
The dashboard query joins `tickets` to `customers` and `services` so that each active ticket shows its service name, and filters out `claimed` and `left` tickets. The partial index `ix_tickets_waiting` is on `(service_id, created_at)` for rows where `status = 'received'`. It is used by the waiting line, the "You are number X of Y" query and Start next. On 200,000 test tickets, `EXPLAIN ANALYZE` went from a parallel sequential scan (21.8 ms) to a bitmap index scan on `ix_tickets_waiting` (10.6 ms).

**Concurrency: What if two users do this at the same moment?**
Two staff members press "Start next" for the same service. `call_next()` picks the oldest `received` ticket with `FOR UPDATE SKIP LOCKED`. The first request locks that row, and the second skips it and takes the next one, or gets "no one waiting". I tested it with two psql terminals: with plain `FOR UPDATE`, terminal 2 waited and got the same ticket #4, and with `SKIP LOCKED` it got #5. A second race is two orders for the same new mobile number: a UNIQUE constraint on `customers.phone` lets only one insert win, and the other request gets a 409 and a retry.

**API design: Why this status code? Why PATCH and not PUT?**
201 with a `Location` header for a created ticket. 400 when the body is not JSON or a query value cannot be read. 422 when the JSON is fine but a value is wrong (kilos 60, empty name). 409 when the request is valid but conflicts with the current state, for example moving a washing ticket straight to claimed, or a duplicate service name. 404 for an unknown id. 204 with no body for a delete. PATCH changes only the fields I send, such as a status or a paid flag, while PUT would replace the whole ticket and force the client to send everything again.

**Validation: What stops bad data if someone skips your form?**
The form and the API use the same server-side checks: name up to 60 characters, a Philippine mobile number that passes `normalize_phone`, an active service, kilos from 0.1 to 50, and notes up to 200 characters. The database backs this up with constraints (for example, `claimed_at` cannot be earlier than `created_at`) and a unique mobile number per customer.

**Process: Show the issue, branch and pull request for this feature.**
Issue #5, branch `feature/week6-api`, with one commit per part, then a pull request into `main`. Open the PR in a tab before presenting.

## Rehearsal
- [ ] Rehearsed once with a timer. Time: TODO
- [ ] Said each of the six answers aloud