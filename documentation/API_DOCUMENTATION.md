# API Documentation

Base URL (development): `http://127.0.0.1:8000/api/`

## Standard Response Envelope

All API responses use a consistent JSON structure defined in `backend/school_result_system/responses.py`.

### Success Response
```json
{
  "success": true,
  "message": "Human-readable status message",
  "data": {}
}
```

### Error Response
```json
{
  "success": false,
  "message": "Error summary",
  "code": "error_code",
  "errors": {}
}
```

---

## Foundation Endpoints (Module 01)

### `GET /api/health/`
- **Authentication:** Public (`AllowAny`)
- **Purpose:** Verifies API availability, database connectivity, and registered apps.

---

## Authentication & User Management Endpoints (Module 03)

All protected endpoints require `Authorization: Token <token>`.

### Public Auth & Login Helpers
- `GET /api/auth/login-options/` — Returns active classes and divisions for the student login selector.
- `POST /api/auth/teacher/login/` — Teacher login (`username` or email, `password`). Returns `{ token, role, user }`.
- `POST /api/auth/student/login/` — Student login (`class_id`, `division_id`, `register_number`, `password`). Validates class/division match and returns `{ token, role, must_change_password, user }`.

### Session, Password & Profile
- `POST /api/auth/logout/` *(Authenticated)* — Deletes the current API token.
- `POST /api/auth/change-password/` *(Authenticated)* — Changes password (`current_password`, `new_password`, `confirm_password`), clears `must_change_password`, and rotates the API token.
- `POST /api/auth/reset-password/`:
  - *(Authenticated Teacher)* Resets a student's password by `register_number`, returning a new random `temporary_password` and setting `must_change_password: true`.
  - *(Public)* Initiates a teacher password reset email by `email`.
- `POST /api/auth/reset-password/confirm/` *(Public)* — Completes teacher password reset (`uid`, `token`, `new_password`, `confirm_password`).
- `GET / PATCH /api/auth/profile/` *(Authenticated)* — Retrieves or updates the logged-in user's own profile.

---

## Certificates, Notifications & Performance Endpoints (Module 11)

### Certificates & PDF Reports
- `GET /api/certificates/` — List accessible certificates (Teachers: all; Students: own published only).
- `GET /api/certificates/{id}/` — Retrieve certificate details.
- `GET /api/certificates/{id}/download/` — Download official ReportLab PDF mark sheet (verifies ownership and published status).
- `POST /api/certificates/generate/` *(Teacher)* — Generate certificates for a published `{ examination, division }` and notify students.
- `GET /api/certificates/class-report/?examination={id}&division={id}` *(Teacher)* — Download class-wise PDF summary report.

### Notifications
- `GET /api/notifications/` — Teachers view sent notifications; Students view their own notifications (`?include_expired=true` for history) and `meta.unread_count`.
- `POST /api/notifications/` *(Teacher)* — Send notification (`title`, `message`, `target_type`: `all|class|division|student`, optional `expires_at`).
- `PUT / PATCH / DELETE /api/notifications/{id}/` *(Teacher)* — Update or delete notification.
- `POST /api/notifications/{id}/read/` *(Student)* — Mark notification as read.

### Student Performance
- `GET /api/results/my-performance/` *(Student)* — Returns percentage-based subject comparisons (`your_marks_percentage`, `class_average_percentage`, `division_highest_percentage`) and `personal_progress` across published examinations (optional `?examination={id}`). Never exposes other students' individual data.

---

## Result Calculation & Rule Endpoints (Module 09)

*Requires Teacher authentication (`IsTeacherUser`).*

- `GET /api/results/?examination={id}&division={id}` *(Teacher)* — Calculate and preview subject-wise and overall results (totals, percentage using actual configured maximum marks, database grade, pass/fail/incomplete status, and publication readiness).
- `POST /api/results/publish/` *(Teacher)* — Validate completeness and publish/republish results for `{ examination, division }`.
- `POST /api/results/unpublish/` *(Teacher)* — Unpublish results for `{ examination, division }` for mark corrections.
- `GET /api/results/my-results/` *(Student)* — Return only published results belonging to the authenticated student (optional `?examination={id}`).
- `GET /api/student/dashboard/` *(Student)* — Return student profile summary, latest published result, available examinations, and recent notifications.
- `GET/POST /api/result-rules/`, `GET/PUT/PATCH /api/result-rules/{id}/` *(Teacher)* — Configure school rules for absent-in-max-marks, absent-fails-subject, and allow-publish-with-incomplete.

---

## Marks Management & Excel Processing Endpoints (Module 08)

*Requires Teacher authentication (`IsTeacherUser`).*

- `GET /api/marks/` — List marks (`?examination=&division=&exam_subject=&student=&status=`).
- `POST /api/marks/` — Save a single mark (`{ student, exam_subject, value }`) or a register batch atomically (`{ exam_subject, entries: [...] }`). Distinguishes numeric, `0`, `AB`, and blank (`""`).
- `PUT / PATCH /api/marks/{id}/` — Update an existing mark entry.
- `GET /api/marks/register/?exam_subject={id}` — Retrieve all students in the subject's division with their current mark state.
- `GET /api/marks/template/?examination={id}&division={id}` — Download `.xlsx` marks template pre-populated with students, configured exam subjects, and maximum marks.
- `POST /api/marks/import/` — Validate (`mode=preview`) or transactionally save (`mode=confirm`) marks from `.xlsx` (`allow_update=true|false`).
- `POST /api/marks/import-errors/` — Download `.xlsx` error report for invalid rows.

---

## Examination Management & Grading Endpoints (Module 07)

*Requires Teacher authentication (`IsTeacherUser`).*

- `GET/POST /api/examination-types/`, `GET/PUT/PATCH/DELETE /api/examination-types/{id}/` — Configurable examination types.
- `GET/POST /api/grading-scales/`, `GET/PUT/PATCH/DELETE /api/grading-scales/{id}/` — Configurable percentage grading scales.
- `GET/POST /api/grade-rules/`, `GET/PUT/PATCH/DELETE /api/grade-rules/{id}/` — Percentage range grade rules (`?grading_scale=`).
- `GET/POST /api/examinations/`, `GET/PUT/PATCH/DELETE /api/examinations/{id}/` — Manage examinations (filters: `?academic_year=&school_class=&division=&exam_type=&publication_status=&search=`).
- `GET /api/examinations/{id}/available-subjects/` — Lists active `ClassSubject` assignments for the examination's academic year, class, and applicable divisions.
- `GET/POST /api/exam-subjects/`, `GET/PUT/PATCH/DELETE /api/exam-subjects/{id}/` — Configure `max_marks` (> 0), `pass_marks` (<= `max_marks`), `is_compulsory`, and `result_rules` per `ClassSubject` (`?examination=&division=&school_class=&subject=`).

---

## Student Management & Excel Import Endpoints (Module 05)

*Requires Teacher authentication (`IsTeacherUser`).*

- `GET /api/students/` — Paginated student list (search: `?search=`, filters: `?school_class=&division=&academic_year=`, pagination: `?page=&page_size=`).
- `POST /api/students/` — Create student + linked login account (`User` with `username=register_number` and random temporary password) + `StudentEnrollment`.
- `GET /api/students/{id}/` — Retrieve student profile and enrollment history.
- `PUT / PATCH /api/students/{id}/` — Update student and sync linked account & enrollment history.
- `DELETE /api/students/{id}/` — Permanently delete student + linked account and record in `ActivityLog`.
- `POST /api/students/bulk-delete/` — Permanently delete selected students (`student_ids: [...]`) and record in `ActivityLog`.
- `POST /api/students/class-delete/` — Permanently delete all students in a selected `school_class` (and optional `division`, `academic_year`) and record in `ActivityLog`.
- `GET /api/students/template/` — Download `.xlsx` student import template (`?school_class=&division=`).
- `POST /api/students/import/` — Validate (`mode=preview`) or transactionally import (`mode=confirm`) students from `.xlsx`. Aborts entire import if any row fails validation.
- `POST /api/students/import-errors/` — Generate downloadable `.xlsx` error report for invalid rows.

---

## Teacher Dashboard Endpoint (Module 04)

### `GET /api/teacher/dashboard/`
- **Authentication:** Teacher (`IsTeacherUser`)
- **Query Params:** `?search=<keyword>` (filters `recent_activities` and `recent_announcements`)
- **Purpose:** Returns the active academic year, real database counts (`total_students`, `total_classes`, `total_divisions`, `total_subjects`, `total_examinations`, `published_results`, `draft_results`), `recent_activities`, and `recent_announcements`.

---

## Academic Structure Endpoints (Module 02)

*Requires Teacher authentication (`IsTeacherUser`).*

### Academic Years
- `GET /api/academic-years/` — List academic years (filter: `?is_active=true|false`)
- `POST /api/academic-years/` — Create academic year (`name`, `start_date`, `end_date`, `is_active`)
- `GET /api/academic-years/{id}/` — Retrieve academic year
- `PUT / PATCH /api/academic-years/{id}/` — Update academic year
- `DELETE /api/academic-years/{id}/` — Delete academic year (`409` if referenced)
- `POST /api/academic-years/{id}/activate/` — Atomically set this academic year as active and deactivate others

### Classes
- `GET /api/classes/` — List classes (filters: `?is_active=true|false&search=...`)
- `POST /api/classes/` — Create class (`name`, `display_order`, `description`, `is_active`)
- `GET /api/classes/{id}/` — Retrieve class
- `PUT / PATCH /api/classes/{id}/` — Update or disable class
- `DELETE /api/classes/{id}/` — Delete class (`409` if referenced)

### Divisions
- `GET /api/divisions/` — List divisions (filters: `?school_class={id}&is_active=true|false`)
- `POST /api/divisions/` — Create division (`school_class`, `name`, `is_active`)
- `GET /api/divisions/{id}/` — Retrieve division
- `PUT / PATCH /api/divisions/{id}/` — Update or disable division
- `DELETE /api/divisions/{id}/` — Delete division (`409` if referenced)

### Subjects
- `GET /api/subjects/` — List subjects (filters: `?is_active=true|false&search=...`)
- `POST /api/subjects/` — Create subject (`name`, `code`, `description`, `is_active`)
- `GET /api/subjects/{id}/` — Retrieve subject
- `PUT / PATCH /api/subjects/{id}/` — Update or disable subject
- `DELETE /api/subjects/{id}/` — Delete subject (`409` if assigned to a class/division)

### Class Subject Assignments
- `GET /api/class-subjects/` — List subject assignments (filters: `?academic_year={id}&school_class={id}&division={id}&subject={id}&is_active=true|false`)
- `POST /api/class-subjects/` — Assign single subject (`academic_year`, `school_class`, `division`, `subject`) or multiple subjects atomically (`academic_year`, `school_class`, `division`, `subject_ids: [...]`)
- `POST /api/class-subjects/sync/` — Atomically synchronize (replace/update) the subject combination for a class and division (`academic_year`, `school_class`, `division`, `subject_ids: [...]`)
- `PUT / PATCH /api/class-subjects/{id}/` — Update assignment (e.g., enable/disable)
- `DELETE /api/class-subjects/{id}/` — Remove assignment
