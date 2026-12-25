# Campus Complaint and Maintenance Management System

Students submit complaints about campus facilities (classrooms, labs, furniture, electricity, internet).
The administrator views complaints, updates their status, and sees a complaint summary.

## How to run (Windows / Mac / Linux)
1. Install Python 3.8 or newer (https://www.python.org). Nothing else is needed.
2. Open a terminal in this folder and run:  `python server.py`
   (on Mac/Linux you may need `python3 server.py`)
3. Open http://localhost:8000 in a browser.

**Admin login:** `admin` / `admin123`
**Students:** click "Create student account" on the login page.

## Run the automated tests
`python tests/test_app.py`

## Security note

This is an academic demonstration project intended for local use. The source code
contains a default demo administrator account (`admin` / `admin123`). Do not deploy
this version on a public server or use real student/personal data. The demo
credentials are visible in the source code.

## Technology
- Frontend: HTML, CSS, plain JavaScript
- Backend: Python standard library (`http.server`)
- Database: SQLite (one file, created automatically at `database/complaints.db`)

## Project limits (from the assignment)
- Modules (3): 1) Login and Accounts, 2) Complaint Submission, 3) Complaint Management and Summary
- Database: SQLite only, 3 tables (users, categories, complaints)
- Roles (2): student, admin
- Additional features (2): search/filter of complaints, admin remarks on each complaint
- No payment gateway, external APIs or cloud services

## Folder structure
```
server.py            backend and API
database/schema.sql  table definitions (database export)
database/complaints.db  created on first run
static/              HTML, CSS, JavaScript pages
tests/test_app.py    7 automated test cases
```
