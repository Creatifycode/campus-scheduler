# CampusScheduler

![Django CI](https://github.com/Creatifycode/campus-scheduler/actions/workflows/ci.yml/badge.svg)

A Django-based campus resource booking system for college clubs: role-based booking approvals, live availability checks, and conflict-free booking creation.

## Screenshots

![CampusScheduler interface](websiteImg/Screenshot%202026-12-18%20235255.png)

## Key Features

- **Role-based access:** `STUDENT_LEAD`, `FACULTY_ADMIN`, and `AV_STAFF` roles on `UserProfile` (auto-created by `scheduler/signals.py`). Superusers and admin/staff roles share campus-wide management permissions; student leads see only their own bookings. Profile edits cannot change role or staff flags.
- **Live availability API:** `GET /api/resources/<int:resource_id>/bookings/` returns upcoming `PENDING`/`APPROVED` bookings as JSON. The booking form uses it to populate a sticky "Already Booked Slots" panel and real-time amber/red warnings before submission.
- **Server-side validation:** `Booking.clean()` (invoked via `full_clean()`) rejects inactive resources, start times more than 14 days ahead, `end_time <= start_time`, and overlaps with existing `PENDING`/`APPROVED` bookings on the same resource. Errors are rendered on the form even without JavaScript.
- **Concurrency protection:** Booking creation runs in `transaction.atomic()` with `Resource.objects.select_for_update()`, locking the target resource row so simultaneous requests for the same resource are serialized.
- **Approval & cancellation workflow:** Admins review bookings via status tabs (`ALL`, `PENDING`, `APPROVED`, `REJECTED`, `CANCELLED`), approve/reject requests, and add or activate/deactivate resources. Owners can cancel only their own future `PENDING` bookings; admins can cancel from management flows.
- **Resource browsing & filters:** `GET /resources/` filters active `ROOM`/`EQUIPMENT` resources by type, minimum capacity, and date, showing that date's `PENDING`/`APPROVED` slots.
- **UI:** Server-rendered Django templates with a responsive warm terracotta/amber and sage design system (Plus Jakarta Sans), a persisted light/dark theme toggle, and lightweight vanilla-JS enhancements (`static/js/ui.js`).

## Tech Stack

| Layer | Details |
|---|---|
| Backend | Python 3, **Django 6.1.4** (sole dependency in `requirements.txt`) |
| Database | SQLite (`db.sqlite3`) via Django's default ORM backend |
| Templates & frontend | Django Templates, HTML5, CSS3 (`static/css/style.css`), vanilla JavaScript (`static/js/ui.js` and inline script in `booking_form.html`), Plus Jakarta Sans (Google Fonts) |
| Auth & timezone | Django built-in auth/sessions + `UserProfile` roles; `TIME_ZONE='Asia/Kolkata'`, `USE_TZ=True` |

## Architecture

```mermaid
flowchart TD
    Browser["Browser"] --> Views["views.py (scheduler/views.py)"]
    Browser -->|"GET /api/resources/:id/bookings/"| API["resource_bookings_api (JSON)"]
    Views --> Role{"Role check: is_admin / _require_admin"}
    Role -->|"GET / HTML"| Templates["Django templates (templates/scheduler/)"]
    Role -->|"POST /bookings/new/"| Form["BookingForm → Booking.clean()"]
    Form -->|"invalid → form errors"| Templates
    Form -->|"valid"| Lock["transaction.atomic() + Resource.objects.select_for_update()"]
    Lock --> Save["booking.full_clean() → booking.save()"]
    Save --> DB[("SQLite (dev) / PostgreSQL (prod)")]
    API --> DB
    Role -->|"POST admin actions"| Admin["manage_bookings / manage_resources / cancel_booking"]
    Admin --> DB
    Templates --> Browser
```

### Core Data Flow: Conflict-Free Booking Creation

1. **UI pre-check (advisory):** Selecting a resource on `/bookings/new/` (including `?resource=<id>` links) fetches `/api/resources/<int:resource_id>/bookings/`, which returns upcoming `PENDING`/`APPROVED` windows. The form lists them in the "Already Booked Slots" panel and warns about invalid time ranges or overlaps client-side.
2. **Server-side validation (authoritative):** `BookingForm` limits choices to active resources. `create_booking_view` assigns `user` and `PENDING` status, then calls `booking.full_clean()` → `Booking.clean()` to enforce the active-resource, 14-day advance, valid-range, and overlap rules. Any `ValidationError` is attached to the form fields.
3. **Atomic row locking (race protection):** Within `transaction.atomic()`, `Resource.objects.select_for_update().get(pk=booking.resource_id)` locks the resource row before `full_clean()` and `save()`, serializing concurrent submissions for that resource so the overlap query sees committed conflicts. This gives true row-level locking on PostgreSQL; SQLite locking is coarser.

### Key Design Trade-offs

- **Server-rendered templates + vanilla JS vs. SPA:** No build pipeline or client-side framework; authentication, CSRF, and role checks stay on the server. Interactivity is limited to the availability panel, overlap warnings, theme toggle, and card effects, at the cost of full-page navigation.
- **SQLite locally vs. PostgreSQL in production:** Zero-config local development and demos; effective `select_for_update()` row locking under real concurrent writes requires PostgreSQL. `config/settings.py` currently hardcodes SQLite, so a DB backend switch (and driver) is needed for production.

## Project Structure

```text
.
├── config/                          # Django project settings & root URL config
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py                      # /admin/ + include('scheduler.urls')
│   └── wsgi.py
├── scheduler/                       # Core app
│   ├── __init__.py
│   ├── admin.py
│   ├── apps.py                      # wires signals in ready()
│   ├── forms.py
│   ├── models.py                    # UserProfile, Resource, Booking
│   ├── signals.py                   # creates Student Lead profile on User creation
│   ├── tests.py                     # core validation, auth, and API tests
│   ├── urls.py
│   ├── views.py
│   ├── management/
│   │   ├── __init__.py
│   │   └── commands/
│   │       ├── __init__.py
│   │       └── seed_data.py         # idempotent demo data
│   ├── migrations/
│   │   ├── __init__.py
│   │   └── 0001_initial.py
│   └── templatetags/
│       ├── __init__.py
│       └── scheduler_extras.py
├── templates/
│   ├── base.html
│   └── scheduler/
│       ├── booking_form.html        # live availability + overlap warnings
│       ├── dashboard.html
│       ├── login.html
│       ├── manage_bookings.html
│       ├── manage_resources.html
│       ├── password_change.html
│       ├── profile.html
│       ├── register.html
│       └── resources.html
├── static/
│   ├── css/style.css
│   └── js/ui.js
├── websiteImg/
│   └── Screenshot 2026-12-18 235255.png
├── manage.py
├── requirements.txt
├── .github/workflows/ci.yml         # GitHub Actions CI (check + test)
├── .gitignore
└── README.md
```

## Routes & Access Overview

| Route | Method(s) | Allowed roles / purpose |
|---|---|---|
| `/admin/` | GET, POST | Django admin (superusers / `is_staff` users) |
| `/register/` | GET, POST | Public; creates a `STUDENT_LEAD` account |
| `/login/` | GET, POST | Public |
| `/logout/` | POST | Authenticated |
| `/` | GET | Authenticated; role-aware dashboard |
| `/profile/` | GET, POST | Authenticated; own details (plus club name for students) |
| `/profile/password/` | GET, POST | Authenticated; password change |
| `/resources/` | GET | Authenticated; `type`, `min_capacity`, `date` filters |
| `/bookings/new/` | GET, POST | Authenticated; `?resource=<id>` preselection |
| `/api/resources/<int:resource_id>/bookings/` | GET | Authenticated; JSON booked slots (404 if resource missing) |
| `/bookings/<int:pk>/cancel/` | POST | Admin/staff (any booking) or owner (future `PENDING` only) |
| `/manage/bookings/` | GET | Admin/staff; `?status=` filter tabs |
| `/manage/bookings/<int:pk>/status/` | POST | Admin/staff; `APPROVED` or `REJECTED` |
| `/manage/resources/` | GET, POST | Admin/staff; `action=add` or `action=toggle` |

Admin/staff means `FACULTY_ADMIN`, `AV_STAFF`, or superuser (`is_admin()` in `scheduler/views.py`); non-admin requests to management views receive HTTP 403.

## 2-Minute Local Setup (Windows PowerShell)

> Prerequisite: Python 3 installed and available as `py`. No `.env` file is required for local development; `config/settings.py` ships with development defaults.

```powershell
git clone https://github.com/Creatifycode/campus-scheduler.git
cd campus-scheduler
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
py manage.py migrate
py manage.py seed_data
py manage.py runserver
```

If script activation is blocked by PowerShell's execution policy, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first.

Open the app at `http://127.0.0.1:8000/`.

## Demo Accounts

`py manage.py seed_data` is idempotent: it creates/ensures these 4 users, 7 resources, and 4 future bookings. The demo password is set **only when a user is first created**.

| Username | Password | Role | Club / Notes |
|---|---|---|---|
| `faculty_admin` | `demo1234` | `FACULTY_ADMIN` | Admin dashboard and management access |
| `av_staff` | `demo1234` | `AV_STAFF` | Admin dashboard and management access |
| `priya` | `demo1234` | `STUDENT_LEAD` | Robotics Club |
| `arjun` | `demo1234` | `STUDENT_LEAD` | Coding Club |

## Running Tests

Run the automated suite (`scheduler/tests.py`, 5 tests):

```powershell
py manage.py test
```

Run this with the virtual environment activated; if `py` resolves to a system Python without Django, use `.\venv\Scripts\python.exe manage.py test` instead.

The suite covers:
- Overlapping bookings rejected by `Booking.full_clean()` against existing `PENDING` and `APPROVED` bookings on the same resource.
- Start times more than 14 days ahead rejected.
- Role-based access to `/manage/bookings/` (`STUDENT_LEAD` → HTTP 403, `FACULTY_ADMIN` → HTTP 200).
- Student owners cannot cancel another user's booking (redirect with an error message; status stays `PENDING`).
- `GET /api/resources/<int:resource_id>/bookings/` returns only `PENDING` and `APPROVED` bookings, excluding `REJECTED` and `CANCELLED`.

Tests also run automatically on every push and pull request to `main` via GitHub Actions (`.github/workflows/ci.yml`).

## Scaling & Production Considerations

The local setup (`runserver` + SQLite) is for development and demos. Before deploying:

1. **Switch SQLite → PostgreSQL:** Update `config/settings.py` and add a PostgreSQL driver (e.g., `psycopg2-binary`; `requirements.txt` currently contains only Django). PostgreSQL provides real row-level `select_for_update()` locking during booking creation and avoids SQLite write-lock contention.
2. **Use a production WSGI server and static hosting:** Replace `runserver` with Gunicorn (Linux) or Waitress (Windows), and serve `static/` with WhiteNoise or a CDN/static host (set `STATIC_ROOT` and run `collectstatic`; currently only `STATIC_URL` and `STATICFILES_DIRS` are configured).
3. **Harden settings:** Set `DEBUG=False`, configure `ALLOWED_HOSTS`, and move `SECRET_KEY` and database credentials to environment variables — `config/settings.py` currently hardcodes `SECRET_KEY = 'django-insecure-change-me'` and `DEBUG = True`. Note there is no `.env.example` in the repo.

## License & Notes

- **Timezone:** `TIME_ZONE = 'Asia/Kolkata'` with `USE_TZ = True`; datetimes are stored in UTC and displayed/converted to local time in validation messages and the availability API.
- **Caveats:** SQLite locking is coarser than PostgreSQL; approving a booking via `update_booking_status_view` changes status without re-running `Booking.clean()` overlap validation; the campus background image in `static/css/style.css` is referenced from a remote URL (`sreenidhi.edu.in`), not bundled locally.
- **License:** No `LICENSE` file exists yet; add one before public distribution.
