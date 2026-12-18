# CampusScheduler

CampusScheduler is a Django-based college club resource and room booking management system. It helps student clubs reserve campus rooms and shared equipment without scheduling conflicts by checking availability before and during booking, while giving faculty/admin and AV staff a role-based approval workflow.

## Key Features

- **Role-based access & dashboards** (`STUDENT_LEAD`, `FACULTY_ADMIN`, `AV_STAFF`)
  - Separate dashboard experiences by role: student leads see their own booking stats and bookings, while faculty admins/AV staff see campus-wide stats and a pending approval queue.
  - Registration creates student-lead accounts with an optional club name; profiles display role and club details.

- **Resource browsing & filtering** (type, minimum capacity, date, bento-style resource cards with live availability dots)
  - Browse active rooms and equipment from the resources page.
  - Filter by resource type (`Room` / `Equipment`), minimum capacity, and a selected date.
  - Resource cards show capacity/description and, for a selected date, the booked `PENDING`/`APPROVED` slots for that resource.

- **Live availability checking** (`GET /api/resources/<id>/bookings/`, sticky "Already Booked Slots" panel, real-time amber/red overlap warnings)
  - JSON endpoint returns upcoming `PENDING` and `APPROVED` bookings for a selected resource.
  - The New Booking page dynamically loads booked slots when a resource is selected (including preselected `?resource=<id>` links).
  - A sticky "Already Booked Slots" panel and real-time amber/red overlap warning help users avoid conflicting time windows before submitting.

- **Server-side validation (`Booking.clean()`)** (inactive resources, 14-day advance window, overlap prevention, valid time range)
  - Blocks bookings for inactive resources.
  - Enforces a 14-day advance booking window.
  - Prevents overlaps against existing `PENDING` and `APPROVED` bookings on the same resource.
  - Validates that the end time is after the start time.

- **Concurrency & race-condition protection** (`transaction.atomic()` + `Resource.objects.select_for_update()`)
  - Booking creation runs inside an atomic transaction and locks the target resource row, serializing simultaneous booking requests for the same resource to prevent double-bookings under concurrent access.

- **Admin approval workflow & safe cancellation rules**
  - Faculty admins/AV staff can review bookings with status filter tabs (`ALL`, `PENDING`, `APPROVED`, `REJECTED`, `CANCELLED`), approve/reject requests, add resources, and activate/deactivate resources.
  - Student owners can cancel only their own **future** `PENDING` bookings; admin/staff can cancel bookings from management flows.

- **Modern UI & Design System**
  - Warm terracotta/coral (`#ea580c` → `#f59e0b`) and sage green (`#059669` / `#10b981`) palette with Plus Jakarta Sans typography.
  - Frosted-glass cards (`backdrop-filter`) over a fixed SNIST campus background image with theme-aware overlays.
  - Persisted **Light / Dark mode toggle** (`localStorage`, no-FOUC bootstrap, system-preference default).
  - Single-row sticky frosted header, split login/register auth layout, subtle 3D cursor-reactive card tilt (`static/js/ui.js`), pulsing live-availability dots, and `prefers-reduced-motion` accessibility support.

## Tech Stack

- **Backend:** Python, Django 6.1.4
- **Database:** SQLite (default Django configuration for local development)
- **Frontend:** HTML5, Django Templates, CSS3 (custom design system), Vanilla JavaScript (`static/js/ui.js`)
- **Fonts:** Google Fonts (Plus Jakarta Sans)
- **Auth:** Django built-in authentication + `UserProfile` roles

## Local Setup Instructions (Windows PowerShell)

> Prerequisites: Python 3 installed and available as `py`.

1. **Clone the repository**

   ```powershell
   git clone <your-repo-url>
   cd "campus schedular new"
   ```

2. **Create and activate a virtual environment**

   ```powershell
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**

   ```powershell
   pip install -r requirements.txt
   ```

4. **Apply database migrations**

   ```powershell
   py manage.py migrate
   ```

5. **Seed demo data (idempotent)**

   ```powershell
   py manage.py seed_data
   ```

6. **Run the development server**

   ```powershell
   py manage.py runserver
   ```

7. Open the app at: `http://127.0.0.1:8000/`

## Demo Accounts

The `seed_data` command creates/ensures these demo users (password is set to `demo1234` only when a user is first created):

| Username | Password | Role | Club / Notes |
|---|---|---|---|
| `faculty_admin` | `demo1234` | `FACULTY_ADMIN` | Admin dashboard access |
| `av_staff` | `demo1234` | `AV_STAFF` | Admin/staff dashboard access |
| `priya` | `demo1234` | `STUDENT_LEAD` | Robotics Club |
| `arjun` | `demo1234` | `STUDENT_LEAD` | Coding Club |

## Project Structure

```text
campus schedular new/
├── config/                  # Django project settings and root URL config
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── scheduler/               # Core app (models, views, forms, auth/role logic, admin)
│   ├── management/
│   │   ├── __init__.py
│   │   └── commands/
│   │       ├── __init__.py
│   │       └── seed_data.py
│   ├── migrations/
│   │   ├── __init__.py
│   │   └── 0001_initial.py
│   ├── templatetags/
│   │   ├── __init__.py
│   │   └── scheduler_extras.py
│   ├── __init__.py
│   ├── admin.py
│   ├── apps.py
│   ├── forms.py
│   ├── models.py
│   ├── signals.py
│   ├── urls.py
│   └── views.py
├── templates/
│   ├── base.html
│   └── scheduler/
│       ├── booking_form.html
│       ├── dashboard.html
│       ├── login.html
│       ├── manage_bookings.html
│       ├── manage_resources.html
│       ├── profile.html
│       ├── register.html
│       └── resources.html
├── static/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   └── ui.js
│   └── snist.jpeg           # Campus background image used by the UI
├── manage.py
├── requirements.txt
└── README.md
```

## Main Routes

- `/` — Dashboard (role-aware)
- `/register/` — Student registration
- `/login/` — Login
- `/logout/` — Logout (POST)
- `/profile/` — User profile
- `/resources/` — Resource browsing + filters
- `/bookings/new/` — New booking request form
- `/api/resources/<int:resource_id>/bookings/` — Live booked-slots JSON API
- `/manage/bookings/` — Admin booking management (status tabs)
- `/manage/resources/` — Admin resource management

## Scaling & Production Deployment (300–800+ Users)

The local setup (`py manage.py runserver` + SQLite) is intended for development and demos. For a real-world campus deployment serving 300–800+ users, make these changes:

1. **Use PostgreSQL for concurrent writes and real row locking**
   - Switch the database in `config/settings.py` from **SQLite** to **PostgreSQL**.
   - PostgreSQL handles concurrent writes safely (avoids SQLite lock/contention issues) and enables effective database-level row locking used by `select_for_update()` during booking creation.

2. **Run behind a production WSGI server and serve static files properly**
   - Use a production WSGI server such as **Gunicorn** (Linux hosts like Render/Railway) or **Waitress** (Windows).
   - Serve static files with **WhiteNoise** (or equivalent static hosting/CDN setup) instead of Django's development static serving.

3. **Harden configuration with environment-based settings**
   - Set `DEBUG=False`.
   - Configure `ALLOWED_HOSTS` for your domain/host.
   - Store `SECRET_KEY` and `DATABASE_URL` (and other secrets) in environment variables, not in source code.

## Screenshots

Add screenshots to a `docs/` folder and update the paths below:

- `docs/student-dashboard.png` — Student dashboard (stats + My Bookings)
- `docs/resources-page.png` — Resource browsing with filters and booked slots
- `docs/new-booking-live-slots.png` — New Booking form with live booked-slots panel and overlap warning
- `docs/admin-dashboard.png` — Admin dashboard (pending approval queue)
- `docs/manage-bookings.png` — Manage Bookings (status filters and actions)
- `docs/manage-resources.png` — Manage Resources (add/toggle active)

## Notes

- The app uses Django's local timezone setting (`Asia/Kolkata`) for display/validation behavior.
- Booking conflict checks run both in the UI (live warning) and on the server (`Booking.clean()` + `full_clean()`), so invalid overlaps are still blocked even if JavaScript is disabled.
- The concurrency guard (`transaction.atomic()` + `select_for_update()`) is most effective with PostgreSQL in production; SQLite remains suitable for local development and demos.
