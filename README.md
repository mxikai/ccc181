# CleanQ

A laundry order queue and pickup tracker for small neighborhood laundry shops in the Philippines, built with Flask, Jinja2 and Bootstrap 5 for **CCC181** (Git, GitHub & Flask foundations).

Staff log orders and move them through stages. Customers enter their mobile number to see their own tickets, the current stage, the estimated pickup time and how many tickets are ahead of them.

## Requirements

The full list of what CleanQ must do is in [docs/requirements.md](docs/requirements.md).

## API

- [API documentation](docs/api.md)
- [Postman collection](docs/week6/cleanq.postman_collection.json): 27 requests, 60 tests

## Run it

1. Copy `.env.example` to `.env` and set your own password.
2. `docker compose up -d`
3. `flask --app app db upgrade`
4. `flask --app app seed`
5. `flask --app app run --debug`

## Known limits

Staff pages (`/staff`, `/queue`, `/staff/services`) are open to everyone for now. 

## Features

**Staff**
- **New Order** (`/join`): create a ticket with name, mobile number, service, weight, payment status and notes. The server checks every field.
- **Dashboard** (`/staff`): active tickets in order, a filter by service with a count of waiting tickets, a "Start next" button for each service, Advance and Cancel buttons on each row, and a "Claimed today" log with kilos, sales collected and unpaid totals.
- **Manage Queue** (`/queue`): one ticket's full details, a stage list, an Advance button (pinned to the bottom on phones) and a Mark as paid button.

**Customers**
- **Customer Dashboard** (`/track`): enter a mobile number to see only your own tickets.
- **Ticket page** (`/track/<id>`): large ticket number, service, current stage in words, estimated pickup and position in line, such as "You are number 2 of 3 in line" (while not yet started). The page refreshes its status every 10 seconds without a reload. Customers can leave the queue.
- Customers never see mobile numbers, names, prices or other people's tickets.

## Stages

`received → washing → drying → folding → ready → claimed`

A ticket that is cancelled by staff or by the customer gets the status `left`.

## Services

| Service | Price per kilo | Turnaround |
|---|---|---|
| Wash, dry & fold | ₱65 | 3 hours |
| Wash only | ₱35 | 2 hours |
| Dry only | ₱30 | 1 hour |
| Comforter / bulky | ₱100 | 6 hours |

## Routes

| URL | Method | What it does |
|---|---|---|
| `/` | GET | Welcome page |
| `/join` | GET, POST | New Order form and ticket creation |
| `/staff` | GET | Staff Dashboard (`?service_id=` filters by service) |
| `/staff/call-next` | POST | Safely start the oldest "received" ticket for one service |
| `/staff/tickets/<id>/<action>` | POST | `advance`, `cancel` or `pay` for one ticket |
| `/staff/reports` | GET | Daily summary, today by service, and claimed and unpaid report |
| `/queue` | GET | Manage Queue tab: opens the oldest active ticket |
| `/queue/<id>` | GET | Manage Queue for one ticket (404 if unknown) |
| `/track` | GET | Customer lookup (`?phone=`); a plain visit always starts blank |
| `/track/<id>` | GET | Customer ticket page, only for the number they looked up |
| `/track/<id>/status.json` | GET | Status, position and number in line used by the live refresh |
| `/track/<id>/leave` | POST | Customer cancels their own ticket |
| `/api/v1/...` | GET, POST, PATCH, DELETE | JSON API for services and tickets (documented in `docs/api.md` in Part 9) |

Every action that changes data uses POST, never a plain link.

## Project structure

```
ccc181/
├── app.py                   # routes, helpers and the seed command
├── models.py                # SQLAlchemy models (customers, staff, services, tickets)
├── compose.yaml             # PostgreSQL 17 in Docker
├── requirements.txt
├── .env.example             # variable names only; copy to .env and set your own values
├── .gitignore               # keeps .env, .venv and __pycache__ out of Git
├── README.md
├── migrations/
│   ├── alembic.ini
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── dbaed13c4eba_initial_tables.py
│       └── 4790d08730d0_add_services_sort_order.py
├── templates/
│   ├── base.html            # layout, navbar, flash messages, skip link
│   ├── index.html           # welcome page
│   ├── join.html            # New Order form
│   ├── staff_dashboard.html # staff Dashboard
│   ├── ticket.html          # Manage Queue (staff)
│   ├── services.html        # Manage services (staff)
│   ├── track.html           # customer lookup and ticket list
│   └── track_ticket.html    # customer ticket page
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── main.js          # double-submit guard and confirm dialogs
└── docs/
    ├── requirements.md      # living requirements list
    ├── week1/
    │   └── proposal.md
    ├── week3/
    │   ├── personas.md
    │   ├── feedback.md      # wireframe self-review
    │   ├── accessibility.md
    │   ├── usability-test.md
    │   ├── report.md
    │   ├── screenshots/     # before/after, persona images
    │   └── wireframes/      # wireframe images and descriptions
    └── week4/
        ├── schema.md        # nouns, tables, constraints, ERD, normalization
        ├── erd.png
        ├── schema-review.md
        ├── validation.md    # three-layer validation tests
        ├── persistence.md   # restart test and rebuild from scratch
        ├── report.md
        └── screenshots/
```