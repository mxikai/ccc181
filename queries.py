"""SQL queries for CleanQ, written with text() and named parameters."""
from sqlalchemy import text

from models import Ticket, db

WAITING_LIST = text("""
    SELECT t.id,
           c.name AS person,
           s.name AS service,
           t.status,
           t.created_at,
           t.id IN (
                SELECT w.id
                FROM tickets AS w
                WHERE w.status = 'received'
                AND w.created_at < now() - (
                    SELECT AVG(started_at - created_at)
                    FROM tickets
                    WHERE started_at IS NOT NULL
                )
                ORDER BY w.created_at, w.id
            ) AS waiting_long
    FROM tickets t
    JOIN customers c ON c.id = t.customer_id
    JOIN services s  ON s.id = t.service_id
    WHERE t.status IN ('received', 'washing', 'drying', 'folding', 'ready')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None):
    """Active tickets with customer and service names, oldest first."""
    return db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings().all()



POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
        FROM tickets
        WHERE status = 'received'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)



DAILY_SUMMARY = text("""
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
    LIMIT 7
""")


def daily_summary():
    """The last 7 days that had orders, grouped by the day each order came in."""
    return db.session.execute(DAILY_SUMMARY).mappings().all()


SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id) AS tickets,
           AVG(t.started_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.id, s.name
    ORDER BY tickets DESC, s.name
""")


def services_today():
    """Today's tickets and average wait for every service, including empty ones."""
    return db.session.execute(SERVICES_TODAY).mappings().all()


CLAIMED_BY_SERVICE = text("""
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
           COUNT(*)                                          AS orders,
           SUM(c.kilos)                                      AS kilos,
           COALESCE(SUM(c.total) FILTER (WHERE c.paid), 0)     AS collected,
           COUNT(*) FILTER (WHERE NOT c.paid)                AS unpaid_orders,
           COALESCE(SUM(c.total) FILTER (WHERE NOT c.paid), 0) AS unpaid_amount
    FROM claimed c
    JOIN services s ON s.id = c.service_id
    WHERE c.day >= (now() AT TIME ZONE 'Asia/Manila')::date - 6
    GROUP BY c.day, s.id, s.name
    ORDER BY c.day DESC, s.name
""")


def claimed_by_service():
    """Mort's report: claimed kilos, sales and unpaid orders per day and service."""
    return db.session.execute(CLAIMED_BY_SERVICE).mappings().all()



def call_next(service_id):
    """Start the oldest waiting load for a service. Two staff can never get the same one."""
    stmt = (db.select(Ticket)
            .filter_by(service_id=service_id, status="received")
            .order_by(Ticket.created_at, Ticket.id)
            .limit(1)
            .with_for_update(skip_locked=True))
    t = db.session.scalars(stmt).first()
    if t is None:
        return None
    t.status = "washing"
    t.started_at = db.func.now()
    db.session.commit()
    return t