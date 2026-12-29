# GymSlot

[![GymSlot CI](https://github.com/krishhh1089/Gym-app/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/krishhh1089/Gym-app/actions/workflows/ci.yml)

GymSlot manages recurring gym memberships at SRM University-AP. Students book a training slot and show a rotating QR pass at the door. Trainers check in the students on their roster. Administrators set capacity, open registration, and review attendance.

[Open GymSlot](https://gym-app-kappa-gilt.vercel.app/) · [Run locally](#run-locally) · [Architecture](#architecture) · [Testing](#testing) · [Deployment](#deployment)

The public site is a hosted demo. Signing in requires a verified Google Workspace account in the configured university domain.

## How a booking works

A **slot** is a recurring training time. A **registration window** controls when students can apply. A **session** is one occurrence of the slot on a particular day.

1. **Set up a gym.** A Super Admin assigns the Trainer role in **Accounts**. In **Facilities**, an admin adds the gym, assigns the trainer by email, and creates a slot, for example Monday to Friday from 06:00 to 07:00 IST.
2. **Open registration.** Under **Booking registration**, the admin chooses slots, seats, eligibility rules, and whether to allow a waitlist.
3. **Book a place.** A student signs in with Google, completes their profile, and selects **Find a slot**. With 20 available seats, the next eligible applicant after those seats fill joins the waitlist if enabled. A cancellation can promote the next eligible student.
4. **Check in.** The trainer opens the session in **Trainer desk** and scans the student's QR pass. Manual check-in requires a registration number and a reason.
5. **Review attendance.** Students can view attendance, request leave, and appeal a membership review. Admins can correct attendance and export reports.

### What happens when two students request the last seat?

The [allocation service](services/allocation-service/app/main.py) locks the student and then the slot inside a database transaction. After acquiring the slot lock, it refreshes the registration window and checks capacity again. New applicants cannot bypass an existing queue. A retry with the same idempotency key returns the original booking for that window.

### What does the QR code contain?

The [student pass](frontend/src/main.tsx) displays a random token that refreshes every 45 seconds. Redis associates each token with a membership for up to 60 seconds. Verification consumes the token and checks the slot, membership, and eligibility. The [attendance service](services/attendance-service/app/main.py) checks the trainer's assignment and session timing before recording attendance.

## Run locally

Install Git, Python 3.12, and Docker with Linux containers and Compose v2.24.4 or later. Docker builds the frontend and backend, so Node.js is optional for a full Compose startup.

### 1. Clone and generate local credentials

```sh
git clone https://github.com/krishhh1089/Gym-app.git
cd Gym-app
python configure.py
```

Use `python3` if that is your Python 3 command. Run [configure.py](configure.py) **once on a fresh checkout**. It creates a private `.env` from [.env.example](.env.example) and generates service credentials. Keep this file out of Git and retain it with your database backups. Regenerating secrets against existing volumes can break access.

### 2. Configure Google sign-in

Create a Google OAuth **Web application** client. For the default local setup, register the exact redirect URI `http://localhost:8080/api/auth/callback`. Set these values in `.env` before testing login.

| Variable | Value |
| --- | --- |
| `ORIGIN` | `http://localhost:8080` with no trailing slash |
| `DOMAIN` | `srmap.edu.in` or the Google Workspace domain you administer |
| `GOOGLE_ID`, `GOOGLE_SECRET` | Web client credentials, kept on the backend |
| `BOOTSTRAP_EMAIL` | The first Super Admin's email in that domain |

If port 8080 is occupied, set `PORT_8080=18080`, change `ORIGIN` to `http://localhost:18080`, and register `http://localhost:18080/api/auth/callback` in Google. The gateway and service ports can also be changed with `PORT_8000` through `PORT_8008`.

### 3. Start and verify

```sh
docker compose config -q
docker compose up -d --build --wait --wait-timeout 240
docker compose ps -a
```

Open [the local portal](http://localhost:8080/) and [the readiness endpoint](http://localhost:8080/api/ready). A healthy response lists eight services and Redis as `true`. The one-time `migrate` container should exit with code 0.

Sign in first with the bootstrap email and confirm **Accounts** appears. Then clear `BOOTSTRAP_EMAIL` in `.env` and run `docker compose up -d --force-recreate identity`. If you recreate a service and the proxy still uses its previous address, restart the gateway and frontend.

### 4. Manage the local stack

| Task | Command |
| --- | --- |
| Stop while keeping data | `docker compose stop` |
| Restart existing containers | `docker compose start` |
| Apply source or configuration changes | `docker compose up -d --build` |
| Diagnose startup | `docker compose logs --tail 60 migrate gateway identity` |
| Inspect background delivery | `docker compose logs --tail 60 worker notification` |

Avoid `docker compose down -v` unless you intend to remove the project's data volumes.

## Accounts and student records

- **Accounts** controls sign-in and permissions. **People** holds academic profiles. Promoting a student to Trainer hides their profile from student searches and eligibility lists. Switching back restores it.
- **Student signup** displays a fixed `AP` prefix. Enter 11 digits or paste a full number such as `AP23110001234`. The server validates the format.
- **Bulk import** accepts CSV or Excel. Preview the data before committing. Use these column names in the first row.

```csv
registration,name,email,department,programme,year,semester,gender
```

- **Delete account** revokes sessions and blocks login while retaining history. Resolve linked trainer assignments, memberships, or waitlist entries first. A Super Admin can restore access by saving the same email with the correct role and **Active** checked.

## Architecture

```mermaid
flowchart TD
    UI["React and TypeScript"] -->|"/api/*"| Proxy["Vercel rewrites or local Nginx"]
    Proxy --> Gateway["FastAPI gateway"]
    Gateway --> Services["Eight domain services"]
    Worker["Background worker"] --> Services
    Services --> DB[("PostgreSQL")]
    Services --> Cache[("Redis")]
    Gateway --> Cache
    Services --> Google["Google sign-in"]
    Services --> Mail["Brevo API or SMTP"]
```

| Component | Responsibility |
| --- | --- |
| [React frontend](frontend/src/main.tsx) | Vite, React Router, TanStack Query, Axios, Zustand, and role-specific dashboards |
| [Gateway](gateway/api-gateway/app/main.py) | Routes requests, limits traffic, and aggregates readiness |
| [Identity](services/identity-service/app/main.py) | Google sign-in, session cookies, refresh, roles, and account lifecycle |
| [Student](services/student-service/app/main.py) | Profiles, search, import, eligibility, and photo requests |
| [Slot](services/slot-service/app/main.py) | Gyms, trainer assignments, operating days, closures, and capacity |
| [Allocation](services/allocation-service/app/main.py) | Registration windows, memberships, waitlists, transfers, passes, and appeals |
| [Attendance](services/attendance-service/app/main.py) | Sessions, QR and manual check-in, points, corrections, and leave |
| [Notification](services/notification-service/app/main.py) | Announcements, personal alerts, and email delivery |
| [Complaint](services/complaint-service/app/main.py) | Tickets, comments, status changes, and feedback |
| [Report](services/report-service/app/main.py) | Background report generation and downloads |
| [Worker](workers/background-worker/app/main.py) | Scheduled jobs, notification forwarding, and retries |

The services use Python, FastAPI, Pydantic, SQLAlchemy, and asyncpg. Each owns a separate PostgreSQL database. [Migrations](database/migrate.py) apply Alembic revisions and provision restricted runtime roles. [Shared code](common/core.py) handles transactions, access checks, and the notification outbox. [Service permissions](common/peers.py) restrict internal calls by caller and action.

## Notifications

Publishing an **Inbox announcement** makes it visible in GymSlot. It does not send a mass email. Personal events such as a booking, attendance adjustment, or complaint update can also trigger email.

| Environment | Configuration |
| --- | --- |
| Local Compose | Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_MODE`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM`. Use `starttls` on 587 or `tls` on 465. |
| Railway with Brevo | Set `BREVO_API_KEY` and `SMTP_FROM` on the backend. Use a verified sender and leave `SMTP_HOST` unset. Only new personal notices queued with Brevo enabled are eligible. |

Check the provider's delivery log to verify inbox delivery. The readiness endpoint checks application services and Redis, not the email provider.

## Testing

Run the backend suite from the repository root in a Python 3.12 virtual environment.

```sh
python -m pip install -r requirements.txt
python -m pytest -q tests
```

For the frontend, use Node.js 22 and run the following from the repository root.

```sh
cd frontend
npm ci
npm run build
```

[GitHub Actions](.github/workflows/ci.yml) builds the Railway image, runs backend tests, checks TypeScript and the frontend build, exercises the QR scanner with synthetic video in Chrome, and audits dependencies. A simulated scan does not verify a physical camera. See [the verification guide](docs/GO-LIVE.md) for the isolated Compose workflow and hardware checks. Keep synthetic data away from live systems.

## Deployment

| Environment | Layout |
| --- | --- |
| [Local Compose](docker-compose.yml) | Separate containers for the frontend, gateway, services, worker, PostgreSQL, and Redis |
| [Vercel](frontend/vercel.json) | Build the `frontend` directory with Vite. Requests under `/api/` go to the Railway gateway. Other application routes fall back to `index.html`. |
| [Railway demo](railway/README.md) | One backend container runs the gateway, eight service processes, and worker alongside separate PostgreSQL and Redis services. |
| [Self-hosted Compose](compose.production.yml) | Use the production overlay behind a trusted HTTPS reverse proxy. Follow the [deployment guide](docs/GO-LIVE.md). |

**Deploying a fork?** Change the destination in [frontend/vercel.json](frontend/vercel.json) to your own gateway before publishing. Set `ORIGIN` to your frontend's HTTPS origin and register that origin plus `/api/auth/callback` with Google. Local database volumes do not transfer automatically.

## Contributing

Create a feature branch, push it, and open a pull request against `main`. The protected branch requires **GymSlot checks** to pass before merging. Include a regression test for behavior changes and use synthetic student data in examples.

[API notes](docs/API.md) · [Security checklist](docs/SECURITY.md) · [Railway setup](railway/README.md) · [CI runs](https://github.com/krishhh1089/Gym-app/actions)
