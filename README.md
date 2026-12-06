# Premium Payment Tracking System – REST API (Django REST Framework)

## Setup
```bash
pip install -r requirements.txt
django-admin startproject config .
python manage.py startapp tracker      # then replace its files with the ones in tracker/
# apply settings_snippet.py to config/settings.py, add the api/ route to config/urls.py
python manage.py makemigrations tracker
python manage.py migrate
python manage.py createsuperuser       # then set role=ADMIN in /admin
python manage.py runserver
```

## Endpoints (prefix /api/, header: `Authorization: Token <token>`)
| Method | URL | Who | Purpose |
|---|---|---|---|
| POST | auth/login/ | all | Get token + role |
| CRUD | users/ | Admin | Manage users & roles |
| CRUD | policyholders/?search= | Staff write, others read own | Register / search holders |
| CRUD | policies/ | Staff write | Create policy (auto-generates schedule) |
| GET | policies/{id}/schedule/ | scoped | Premium due dates |
| GET | schedules/?status=OVERDUE | scoped | Filter schedules |
| GET | schedules/upcoming/?days=30 | scoped | Upcoming dues |
| GET | schedules/overdue/ | scoped | Overdue dues |
| POST | payments/ | Holder (own) / Accounts | Record payment (status = PENDING) |
| POST | payments/{id}/verify/ | Accounts, Admin | Mark SUCCESS, update schedule, generate receipt |
| POST | payments/{id}/reject/ | Accounts, Admin | Mark FAILED |
| GET | receipts/ , reminders/ | scoped | Receipts / reminder log |
| POST | reminders/generate/ | Staff | Create due-soon & overdue reminders |
| GET | reports/collection/?from=&to= | Accounts, Manager, Admin | Collection report |
| GET | reports/outstanding/ | Accounts, Manager, Admin | Outstanding premiums |

## Example flow
```bash
curl -X POST localhost:8000/api/auth/login/ -H "Content-Type: application/json" \
  -d '{"username":"accounts1","password":"secret123"}'

curl -X POST localhost:8000/api/policies/ -H "Authorization: Token <t>" -H "Content-Type: application/json" \
  -d '{"policy_number":"POL-2026-0148","holder":1,"policy_type":"Life Insurance",
       "start_date":"2026-12-15","term_years":1,"premium_amount":"12000","frequency":"ANNUAL"}'

curl -X POST localhost:8000/api/payments/ -H "Authorization: Token <t>" -H "Content-Type: application/json" \
  -d '{"schedule":1,"payment_date":"2026-12-12","amount_paid":"12000","mode":"ONLINE","transaction_reference":"TXN784512"}'

curl -X POST localhost:8000/api/payments/1/verify/ -H "Authorization: Token <t>"
```
Re-posting `TXN784512` returns a duplicate error (TC07); a wrong password returns 400 (TC02); a policyholder calling a staff-only endpoint gets 403 (TC12).
