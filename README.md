# School Result Management System

A complete, production-oriented School Result Management System built with **Python**, **Django**, **Django REST Framework**, **openpyxl**, **ReportLab**, and a separated **HTML5 / CSS3 / Vanilla JavaScript** frontend.

## Portals & Modules
- **Teacher Portal**: Dashboard, Academic Years, Classes & Divisions, Subject Master & Division Assignments, Student Management & Excel Import, Examination & Grade Configuration, Manual & Excel Mark Entry, Result Calculation & Publication, PDF Certificates & Class Reports, Targeted Notifications.
- **Student Portal**: Dashboard, My Published Results, My Performance (Chart.js aggregate comparisons & personal progress), PDF Mark Sheet Downloads, Notifications (read/unread & history), Profile, Change Password.

## Quick Start (Local Development)

```powershell
# 1. Apply migrations
.\.venv\Scripts\python.exe backend\manage.py migrate

# 2. Create an authorized Teacher account
.\.venv\Scripts\python.exe backend\manage.py create_teacher --username teacher1 --password "StrongPassword123!" --first-name Admin --last-name Teacher

# 3. Start Backend API
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000

# 4. Start Frontend Server (in a second terminal)
.\.venv\Scripts\python.exe -m http.server 5500 --directory frontend
```

Open `http://127.0.0.1:5500/` in your browser.

## Running Tests
```powershell
.\.venv\Scripts\python.exe backend\manage.py test school_result_system apps.academics apps.accounts apps.students apps.examinations apps.marks apps.results apps.certificates apps.notifications
```

## Documentation
- [SRS.md](documentation/SRS.md)
- [API_DOCUMENTATION.md](documentation/API_DOCUMENTATION.md)
- [DATABASE.md](documentation/DATABASE.md)
- [DEPLOYMENT.md](documentation/DEPLOYMENT.md)
- [TESTING.md](documentation/TESTING.md)
