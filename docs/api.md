# CleanQ API

A JSON API for laundry tickets and services. Base URL while developing: `http://127.0.0.1:5000`

**There is no login yet** (FR-17 is planned for later), so use it for local development and demonstration only.

## Endpoints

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

## Conventions

- Requests with a body must be JSON with `Content-Type: application/json`. Keys use `snake_case`.
- Dates are ISO 8601 strings with a time zone.
- **Every error has the same shape.** `errors` appears only for 422:

```json
{ "title": "Invalid ticket.", "status": 422, "errors": { "kilos": "Required, between 0.1 and 50." } }
```

| Code | Meaning |
|---|---|
| 400 | The body or a query value cannot be read |
| 404 | No such ticket, service or URL |
| 405 | The URL does not allow that method |
| 409 | The request is valid but conflicts with the current state |
| 422 | Valid JSON, but a value is wrong |
| 500 | Server error, with no details shown |

- Ticket responses **never include the customer's name or mobile number**.

### Stages

`received` → `washing` → `drying` → `folding` → `ready` → `claimed`

`left` means cancelled. A ticket moves one step forward, or to `left` at any time before `claimed`. `claimed` and `left` are final.

### Ticket object

| Field | Type | Notes |
|---|---|---|
| `id` | integer | The ticket number |
| `status` | string | One of the stages above, or `left` |
| `service_id`, `service` | integer, string | |
| `kilos` | number | |
| `paid` | boolean | |
| `position`, `in_line` | integer or null | Place in line out of the line's size. Only while `received`, otherwise `null` |
| `created_at` | string | |
| `started_at`, `ready_at`, `claimed_at` | string or null | Set when the ticket reaches that stage |

### Service object

`id`, `name`, `price_per_kilo` (number), `hours` (turnaround), `is_active` (boolean), `sort_order` (integer).

---

### GET /api/v1/services

Lists the active services, in display order.

**200 OK**

```json
[
  { "id": 1, "name": "Wash, dry & fold", "price_per_kilo": 65.0, "hours": 3, "is_active": true, "sort_order": 0 },
  { "id": 2, "name": "Wash only", "price_per_kilo": 35.0, "hours": 2, "is_active": true, "sort_order": 0 }
]
```

(The real response lists all active services.) There are no error responses for this endpoint.

---

### GET /api/v1/tickets

Lists tickets, oldest first.

**Query parameters**

| Name | Default | Notes |
|---|---|---|
| `status` | `received` | One of the stages, or `left` |
| `service_id` | all | Only tickets for this service |
| `limit` | 20 | 1 to 100 |
| `offset` | 0 | For paging |

**Example:** `GET /api/v1/tickets?status=received&service_id=1&limit=2`

**200 OK**

```json
{
  "items": [
    { "id": 1, "status": "received", "service_id": 1, "service": "Wash, dry & fold",
      "kilos": 2.5, "paid": false, "position": 1, "in_line": 2,
      "created_at": "2026-12-02T02:57:19.031986+00:00",
      "started_at": null, "ready_at": null, "claimed_at": null },
    { "id": 3, "status": "received", "service_id": 1, "service": "Wash, dry & fold",
      "kilos": 3.0, "paid": false, "position": 2, "in_line": 2,
      "created_at": "2026-12-02T02:57:19.057036+00:00",
      "started_at": null, "ready_at": null, "claimed_at": null }
  ],
  "total": 2,
  "limit": 2,
  "offset": 0
}
```

**400 Bad Request:** `GET /api/v1/tickets?status=banana`

```json
{ "title": "Unknown status 'banana'.", "status": 400 }
```

---

### POST /api/v1/tickets

Creates a laundry order. If the mobile number already belongs to a customer, that customer is reused. The service's current price is saved on the ticket.

**Body**

| Field | Required | Rules |
|---|---|---|
| `name` | yes | Up to 60 characters |
| `phone` | yes | A Philippine mobile number, such as `0917 123 4567` |
| `service_id` | yes | An active service |
| `kilos` | yes | 0.1 to 50 |
| `paid` | no | `true` or `false`, default `false` |
| `notes` | no | Up to 200 characters |

```json
{ "name": "Ana Cruz", "phone": "0917 123 4567", "service_id": 1, "kilos": 2.5, "paid": false, "notes": "Separate whites" }
```

**201 Created** · `Location: /api/v1/tickets/1`

```json
{
  "id": 1, "status": "received", "service_id": 1, "service": "Wash, dry & fold",
  "kilos": 2.5, "paid": false, "position": 1, "in_line": 1,
  "created_at": "2026-12-02T02:57:19.031986+00:00",
  "started_at": null, "ready_at": null, "claimed_at": null
}
```

**422 Unprocessable Entity:** every wrong field is listed

```json
{
  "title": "Invalid ticket.",
  "status": 422,
  "errors": {
    "name": "Required, up to 60 characters.",
    "phone": "Enter a valid mobile number, like 0917 123 4567.",
    "service_id": "No such service.",
    "kilos": "Required, between 0.1 and 50."
  }
}
```

**400 Bad Request:** the body is not a JSON object

```json
{ "title": "Body must be a JSON object.", "status": 400 }
```

**409 Conflict** is returned in the rare case where two orders for the same new mobile number are saved at the same moment. Send the request again.

---

### GET /api/v1/tickets/{id}

Returns one ticket.

**200 OK:** `GET /api/v1/tickets/3`

```json
{
  "id": 3, "status": "received", "service_id": 1, "service": "Wash, dry & fold",
  "kilos": 3.0, "paid": false, "position": 2, "in_line": 2,
  "created_at": "2026-12-02T02:57:19.057036+00:00",
  "started_at": null, "ready_at": null, "claimed_at": null
}
```

**404 Not Found:** `GET /api/v1/tickets/99999`

```json
{ "title": "Not Found", "status": 404 }
```

---

### PATCH /api/v1/tickets/{id}

Changes the stage, the payment, or both. Send at least one field.

**Body**

| Field | Rules |
|---|---|
| `status` | The next stage, or `left` (see Stages) |
| `paid` | `true` or `false` |

**200 OK:** `{ "status": "washing" }`

```json
{
  "id": 1, "status": "washing", "service_id": 1, "service": "Wash, dry & fold",
  "kilos": 2.5, "paid": false, "position": null, "in_line": null,
  "created_at": "2026-12-02T02:57:19.031986+00:00",
  "started_at": "2026-12-02T02:57:19.080876+00:00", "ready_at": null, "claimed_at": null
}
```

**409 Conflict:** `{ "status": "claimed" }` on a ticket that is only washing

```json
{ "title": "Cannot go from washing to claimed.", "status": 409 }
```

**422 Unprocessable Entity:** `{ "status": "banana" }`

```json
{
  "title": "Invalid change.",
  "status": 422,
  "errors": { "status": "Must be one of ['claimed', 'drying', 'folding', 'left', 'ready', 'received', 'washing']." }
}
```

**400** is returned for a body that is not a JSON object, and **404** for an unknown ticket.

---

### DELETE /api/v1/tickets/{id}

Permanently deletes a ticket, for a test ticket or one made by mistake. To cancel an order but keep the record, use `PATCH` with `{ "status": "left" }`.

**204 No Content:** an empty body.

**404 Not Found:** the ticket does not exist, such as when you delete it twice

```json
{ "title": "Not Found", "status": 404 }
```

---

### POST /api/v1/services/{id}/call-next

Starts the oldest `received` ticket for the service by moving it to `washing`. This uses a row lock, so two staff members can never start the same ticket.

**200 OK:** `POST /api/v1/services/1/call-next`

```json
{
  "id": 3, "status": "washing", "service_id": 1, "service": "Wash, dry & fold",
  "kilos": 3.0, "paid": false, "position": null, "in_line": null,
  "created_at": "2026-12-02T02:57:19.057036+00:00",
  "started_at": "2026-12-02T02:57:19.094451+00:00", "ready_at": null, "claimed_at": null
}
```

**409 Conflict:** no one is waiting for this service

```json
{ "title": "No one is waiting for this service.", "status": 409 }
```

**404** is returned for an unknown service.

---

### POST /api/v1/services

Adds a laundry service.

**Body**

| Field | Required | Rules |
|---|---|---|
| `name` | yes | Up to 40 characters, unique |
| `price_per_kilo` | yes | 0.01 to 9999 |
| `hours` | yes | Whole number, 1 to 168 |
| `sort_order` | no | 0 to 999, default 0 |
| `is_active` | no | `true` or `false`, default `true` |

```json
{ "name": "Iron only", "price_per_kilo": 45, "hours": 2 }
```

**201 Created**

```json
{ "id": 5, "name": "Iron only", "price_per_kilo": 45.0, "hours": 2, "is_active": true, "sort_order": 0 }
```

**409 Conflict:** a service with that name already exists

```json
{ "title": "A service named 'Iron only' already exists.", "status": 409 }
```

**422** is returned for wrong values, listed by field, and **400** for a body that is not a JSON object.

---

### PATCH /api/v1/services/{id}

Changes any of the fields above. Send at least one. Switching a service off with `{ "is_active": false }` hides it from `GET /services` and from new orders, but keeps old tickets.

**200 OK:** `{ "price_per_kilo": 50, "is_active": false }`

```json
{ "id": 5, "name": "Iron only", "price_per_kilo": 50.0, "hours": 2, "is_active": false, "sort_order": 0 }
```

**422 Unprocessable Entity:** `{ "hours": 0 }`

```json
{ "title": "Invalid change.", "status": 422, "errors": { "hours": "Required integer, 1 to 168." } }
```

**404** is returned for an unknown service, **409** for a name already in use, and **400** for a body that is not a JSON object.