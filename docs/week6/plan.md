# CleanQ: Week 6 plan

## Words used in this plan

| Idea | In CleanQ |
|---|---|
| Waiting (in line) | `received`: dropped off, not yet started |
| Call next | Start the oldest `received` ticket for a service (it becomes `washing`) |
| Served | `claimed` |
| Left | `left`: cancelled by staff or customer |

CleanQ has no no-show status. The line is counted per service, ordered by `created_at`, then `id`.

Waiting time is the time from drop-off (`created_at`) to the start of washing. This needs a new `tickets.started_at` column, added through a migration.

## 1a. The questions the app asks

| Question | Who asks | Requirement | Kind of query |
|---|---|---|---|
| Which tickets are active, with their customer and service? | Staff (Mort) | FR-02 | JOIN of three tables |
| What number am I in line, out of how many? | Customer (Kim) | FR-08 | Window function |
| How many orders came in each day, and how many of those are now claimed or cancelled? | Staff (Mort) | FR-20 | Aggregate with FILTER, in a CTE |
| How many tickets did each service get today, including services with none, and what was the average wait? | Staff (Mort) | FR-21 | LEFT JOIN with GROUP BY |
| Which tickets in line have waited longer than average? | Staff (Mort) | FR-22 | Scalar subquery |
| Per day and service, how many kilos and how much in sales were claimed, and how many claimed orders and pesos are still unpaid? | Staff (Mort) | FR-23 | CTE and GROUP BY with FILTER (Mort's report) |

## 1b. API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
|---|---|---|---|---|
| `GET /api/v1/services` | List active services | 200 | | FR-12, FR-24 |
| `GET /api/v1/tickets?status=received` | List tickets, filtered and paged | 200 | 400 | FR-02, FR-24 |
| `POST /api/v1/tickets` | Create a laundry order | 201 | 400, 422 | FR-01, FR-24 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-08, FR-24 |
| `PATCH /api/v1/tickets/{id}` | Move to the next stage, cancel, or mark as paid | 200 | 400, 404, 409, 422 | FR-04, FR-05, FR-09, FR-13, FR-24 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-19, FR-24 |
| `POST /api/v1/services/{id}/call-next` | Start the oldest waiting ticket for a service | 200 | 404, 409 | FR-10, FR-24 |
| `POST /api/v1/services` | Add a laundry service | 201 | 400, 409, 422 | FR-12, FR-24 |
| `PATCH /api/v1/services/{id}` | Change a service's name, price per kilo, turnaround, or switch it on or off | 200 | 400, 404, 409, 422 | FR-12, FR-24 |

**CleanQ's own resource:** laundry services, with their price per kilo and turnaround time. It has a list endpoint and two endpoints that change data.

### Allowed status changes

| From | To |
|---|---|
| `received` | `washing`, `left` |
| `washing` | `drying`, `left` |
| `drying` | `folding`, `left` |
| `folding` | `ready`, `left` |
| `ready` | `claimed`, `left` |
| `claimed` | none |
| `left` | none |

Any other status change returns 409. `left` through this API is a staff cancellation. The customer web page still only lets customers leave before the ticket is ready.

### Privacy and limits

- Ticket responses never include the customer's name or mobile number.
- The API has no login yet (FR-17 is planned for later), so it is for local development and demonstration only.