# Testing Guide

## Running the Complete Automated Test Suite
From the project root:
```powershell
.\.venv\Scripts\python.exe backend\manage.py test school_result_system apps.academics apps.accounts apps.students apps.examinations apps.marks apps.results apps.certificates apps.notifications
```

## Coverage by Test Module
- `school_result_system.tests`:
  - App registration & `/api/health/` + CORS verification
  - Teacher Dashboard real database counts & auth checks
  - End-to-end academic lifecycle + simultaneous student result/performance/certificate reads
- `apps.academics.tests`:
  - Initial `Class 11` / `Class 12` & `A`–`F` division seeding
  - Single-active `AcademicYear` & historical preservation
  - Division-specific subject assignments & `sync` endpoint
- `apps.accounts.tests`:
  - Teacher & Student login (class/division validation), logout token invalidation, role restrictions (`401`/`403`), first-login password change, teacher reset of student password, self-service email reset
- `apps.students.tests`:
  - Student CRUD, auto account creation, enrollment history, search/filter/pagination, bulk & class permanent deletion with `ActivityLog`, `openpyxl` template, validation, transaction rollback, error report
- `apps.examinations.tests`:
  - Configurable exam types, flexible max/pass marks, `ClassSubject` scoping, non-overlapping percentage grade scales
- `apps.marks.tests`:
  - Numeric, `0`, `AB`, and blank states; over-max & negative rejection; `openpyxl` template & atomic Excel import
- `apps.results.tests`:
  - Actual-max-marks percentage formula, database grade boundaries, absent/blank rules, publish/unpublish/republish, `needs_republication`, student ownership, aggregate-only `/api/results/my-performance/` privacy
- `apps.certificates.tests`:
  - ReportLab `%PDF-` generation, ownership/IDOR check, unpublished block, class-wise PDF report
- `apps.notifications.tests`:
  - All/Class/Division/Student targeting, expiry filtering, read/unread count
