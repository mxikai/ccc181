# CleanQ: Week 6 concurrency

## Two-terminal test

Both terminals selected the oldest `received` ticket for Wash only (`service_id = 2`).

### FOR UPDATE

Terminal 1 got ticket #4 and locked it. Terminal 2 waited. After Terminal 1 committed, Terminal 2 got ticket #4, because the test did not change its status.

![Terminal 2 waiting](screenshots/for-update-waiting.png)

![Terminal 2 after the commit](screenshots/for-update-after-commit.png)

### FOR UPDATE SKIP LOCKED

Terminal 1 got ticket #4 and locked it. Terminal 2 did not wait. It skipped the locked row and got ticket #5.

![Skip locked result](screenshots/skip-locked.png)

## How Start next uses it

`call_next` selects the oldest `received` ticket for one service with `with_for_update(skip_locked=True)`, changes it to `washing`, sets `started_at`, and commits. The lock is held only until the commit. If another request holds the only waiting ticket, the second request is told no one is waiting.

## A race in CleanQ: two orders for the same new customer

If two orders with the same new mobile number are saved at the same moment, both requests can find no existing customer, and both try to create one.

**Protection: a UNIQUE constraint on `customers.phone`.** A row lock does not help here, because there is no customer row to lock yet. PostgreSQL allows only one insert to succeed. The app catches the other request's `IntegrityError`, rolls it back, returns 409 and asks the staff member to try again. On the retry, the existing customer is reused.