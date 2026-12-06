from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from helpers import normalize_phone
from models import Customer, Service, Ticket, db
from queries import call_next, queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")


def problem(status, title, errors=None):
    """Every API error has the same shape: {"title": ..., "status": ..., "errors": {...}}."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # A wrong URL or method never reaches the blueprint, so catch it app-wide
    # and answer in JSON only for API paths. Other pages keep Flask's HTML page.
    if request.path.startswith(api.url_prefix):
        return problem(e.code, e.name)
    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)
    return problem(500, "Something went wrong.")


def service_json(s):
    return {
        "id": s.id,
        "name": s.name,
        "price_per_kilo": float(s.price_per_kilo),
        "hours": s.hours,
        "is_active": s.is_active,
        "sort_order": s.sort_order,
    }


def ticket_json(t):
    position, in_line = queue_position(t.id)
    return {
        "id": t.id,
        "status": t.status,
        "service_id": t.service_id,
        "service": t.service.name,
        "kilos": float(t.kilos),
        "paid": t.paid,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "started_at": t.started_at.isoformat() if t.started_at else None,
        "ready_at": t.ready_at.isoformat() if t.ready_at else None,
        "claimed_at": t.claimed_at.isoformat() if t.claimed_at else None,
    }


STATUSES = {"received", "washing", "drying", "folding", "ready", "claimed", "left"}


# ---------- Read ----------

@api.get("/services")
def list_services():
    stmt = (db.select(Service).where(Service.is_active)
            .order_by(Service.sort_order, Service.id))
    return [service_json(s) for s in db.session.scalars(stmt)]


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "received")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    base = db.select(Ticket).filter_by(status=status)
    service_id = request.args.get("service_id", type=int)
    if service_id:
        base = base.filter_by(service_id=service_id)
    total = db.session.scalar(db.select(func.count()).select_from(base.subquery()))
    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset)).all()
    return {"items": [ticket_json(t) for t in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    return ticket_json(db.get_or_404(Ticket, ticket_id))


# ---------- Create, change and delete tickets ----------

def parse_decimal(value):
    """A JSON number or numeric string as a Decimal with 2 places, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def validate_ticket(data):
    errors = {}
    name = data.get("name")
    if isinstance(name, str):
        name = " ".join(name.split())
    if not isinstance(name, str) or not name or len(name) > 60:
        errors["name"] = "Required, up to 60 characters."
    phone = normalize_phone(data["phone"]) if isinstance(data.get("phone"), str) else None
    if phone is None:
        errors["phone"] = "Enter a valid mobile number, like 0917 123 4567."
    sid = data.get("service_id")
    if not isinstance(sid, int) or isinstance(sid, bool):
        errors["service_id"] = "Required integer."
    else:
        s = db.session.get(Service, sid)
        if s is None or not s.is_active:
            errors["service_id"] = "No such service."
    kilos = parse_decimal(data.get("kilos"))
    if kilos is None or not (Decimal("0.1") <= kilos <= Decimal("50")):
        errors["kilos"] = "Required, between 0.1 and 50."
    if "paid" in data and not isinstance(data["paid"], bool):
        errors["paid"] = "Must be true or false."
    if "notes" in data and (not isinstance(data["notes"], str) or len(data["notes"].strip()) > 200):
        errors["notes"] = "Text of up to 200 characters."
    return errors, name, phone, kilos


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors, name, phone, kilos = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)
    service = db.session.get(Service, data["service_id"])
    customer = db.session.scalar(db.select(Customer).filter_by(phone=phone))
    if customer is None:
        customer = Customer(name=name, phone=phone)
    t = Ticket(
        customer=customer, service=service, kilos=kilos,
        price_per_kilo=service.price_per_kilo,  # price at the time of the order
        notes=data.get("notes", "").strip(), paid=data.get("paid", False),
    )
    db.session.add(t)
    try:
        db.session.commit()
    except IntegrityError:
        # Two orders for the same new mobile number at the same moment.
        db.session.rollback()
        return problem(409, "Could not save the ticket. Please try again.")
    return ticket_json(t), 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}


# The allowed stage changes: one step forward, or leave at any time before claimed.
NEXT = {
    "received": {"washing", "left"},
    "washing": {"drying", "left"},
    "drying": {"folding", "left"},
    "folding": {"ready", "left"},
    "ready": {"claimed", "left"},
}
STAGE_TIME = {"washing": "started_at", "ready": "ready_at", "claimed": "claimed_at"}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = {}
    if "status" not in data and "paid" not in data:
        errors["status"] = "Send status, paid, or both."
    if "status" in data and data["status"] not in STATUSES:
        errors["status"] = f"Must be one of {sorted(STATUSES)}."
    if "paid" in data and not isinstance(data["paid"], bool):
        errors["paid"] = "Must be true or false."
    if errors:
        return problem(422, "Invalid change.", errors)
    new = data.get("status")
    if new is not None and new not in NEXT.get(t.status, set()):
        return problem(409, f"Cannot go from {t.status} to {new}.")
    if new is not None:
        t.status = new
        if new in STAGE_TIME:
            setattr(t, STAGE_TIME[new], func.now())  # the database fills in the time
    if "paid" in data:
        t.paid = data["paid"]
    db.session.commit()
    return ticket_json(t)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    db.session.delete(db.get_or_404(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)
    t = call_next(service_id)
    if t is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(t)


# ---------- Create and change services (CleanQ's own resource) ----------

def validate_service(data, partial=False):
    """Check the service fields that were sent. Returns (values, errors)."""
    values, errors = {}, {}
    if "name" in data or not partial:
        name = data.get("name")
        name = " ".join(name.split()) if isinstance(name, str) else None
        if not name or len(name) > 40:
            errors["name"] = "Required, up to 40 characters."
        else:
            values["name"] = name
    if "price_per_kilo" in data or not partial:
        price = parse_decimal(data.get("price_per_kilo"))
        if price is None or not (Decimal("0") < price <= Decimal("9999")):
            errors["price_per_kilo"] = "Required, between 0.01 and 9999."
        else:
            values["price_per_kilo"] = price
    if "hours" in data or not partial:
        hours = data.get("hours")
        if not isinstance(hours, int) or isinstance(hours, bool) or not (1 <= hours <= 168):
            errors["hours"] = "Required integer, 1 to 168."
        else:
            values["hours"] = hours
    if "sort_order" in data:
        order = data["sort_order"]
        if not isinstance(order, int) or isinstance(order, bool) or not (0 <= order <= 999):
            errors["sort_order"] = "Integer, 0 to 999."
        else:
            values["sort_order"] = order
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            errors["is_active"] = "Must be true or false."
        else:
            values["is_active"] = data["is_active"]
    return values, errors


@api.post("/services")
def create_service():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    values, errors = validate_service(data)
    if errors:
        return problem(422, "Invalid service.", errors)
    s = Service(**values)
    db.session.add(s)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, f"A service named '{values['name']}' already exists.")
    return service_json(s), 201


@api.patch("/services/<int:service_id>")
def update_service(service_id):
    s = db.get_or_404(Service, service_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    values, errors = validate_service(data, partial=True)
    if not data and not errors:
        errors["body"] = "Send at least one field to change."
    if errors:
        return problem(422, "Invalid change.", errors)
    for field, value in values.items():
        setattr(s, field, value)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "A service with that name already exists.")
    return service_json(s)