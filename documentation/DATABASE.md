# Database Architecture

## Database Engines
- **Development:** SQLite (`backend/db.sqlite3`), used automatically when `DATABASE_URL` is not set.
- **Production:** PostgreSQL, configured via the `DATABASE_URL` environment variable using `dj-database-url`.

## Implemented Models (Module 11 — `apps.certificates` & `apps.notifications`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `Certificate` | `certificates_certificate` | Issued certificate records (`student`, `examination`, `division`, `certificate_number` unique). |
| `Notification` | `notifications_notification` | School announcements and automatic notifications (`target_type`, `notification_type`, `expires_at`). |
| `NotificationRecipient` | `notifications_notificationrecipient` | Per-student delivery and `is_read` / `read_at` tracking (`unique_notification_per_student`). |

## Implemented Models (Module 09 — `apps.results`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `ResultRuleConfig` | `results_resultruleconfig` | Configurable school rules (`include_absent_in_max_marks`, `absent_fails_subject`, `allow_publish_with_incomplete`). |
| `ResultPublication` | `results_resultpublication` | Tracks `draft`, `ready`, `published`, `unpublished` status per `(examination, division)`. |

## Implemented Models (Module 08 — `apps.marks`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `Mark` | `marks_mark` | Links `Student` and `ExamSubject` (`unique_mark_per_student_exam_subject`). Stores `status` (`entered`, `absent`, `blank`) and `marks_obtained` (`0` is `entered` with `0.00`; `AB` is `absent` with `NULL`; blank is `blank` with `NULL`). |

## Implemented Models (Module 07 — `apps.examinations`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `ExaminationType` | `examinations_examinationtype` | Configurable exam types (`name`, `code`, `is_active`), seeded with 6 default types. |
| `GradingScale` | `examinations_gradingscale` | Configurable percentage grading scales (`name`, `is_default`, `is_active`). |
| `GradeRule` | `examinations_graderule` | Percentage range (`min_percentage`–`max_percentage`) to `grade_name` per `GradingScale`. |
| `Examination` | `examinations_examination` | `name`, `academic_year`, `school_class`, `divisions` (M2M), `exam_type`, `grading_scale`, `start_date`, `end_date`, `publication_status`. Unique per `(name, academic_year, school_class)`. |
| `ExamSubject` | `examinations_examsubject` | Links `Examination` to `ClassSubject` with flexible `max_marks` (> 0), `pass_marks`, `is_compulsory`, and `result_rules`. |

## Implemented Models (Module 05 — `apps.students` & `apps.activity_logs`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `Student` | `students_student` | Core student record linked `OneToOne` to `StudentProfile`, `register_number` (unique), `school_class`, `division`, `academic_year`, optional demographic fields. |
| `StudentEnrollment` | `students_studentenrollment` | Preserves student class/division history per `AcademicYear` (`unique_student_enrollment_per_year`). |
| `ActivityLog` | `activity_logs_activitylog` | Audit trail (`actor`, `action`, `description`, `metadata`, `created_at`). |

## Implemented Models (Module 03 — `apps.accounts`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `TeacherProfile` | `accounts_teacherprofile` | `OneToOneField(User)`, `employee_id` (unique nullable), `phone`, `department`, `is_active`. |
| `StudentProfile` | `accounts_studentprofile` | `OneToOneField(User)`, `register_number` (unique), `school_class`, `division`, `academic_year`, `must_change_password`, `is_active`. |

## Implemented Models (Module 02 — `apps.academics`)

| Model | Table | Purpose & Key Constraints |
|---|---|---|
| `AcademicYear` | `academics_academicyear` | Stores `name` (unique), `start_date`, `end_date`, `is_active`. Conditional `UniqueConstraint` ensures at most one active academic year. |
| `Class` | `academics_class` | Stores `name` (unique), `display_order`, `description`, `is_active`. Seeded initially with `Class 11` and `Class 12`. |
| `Division` | `academics_division` | ForeignKey to `Class` (`CASCADE`), `name`, `is_active`. Unique constraint on `(school_class, name)`. Seeded initially with `A`–`F` per class. |
| `Subject` | `academics_subject` | Reusable subject master (`name`, `code` unique uppercase, `description`, `is_active`). |
| `ClassSubject` | `academics_classsubject` | Links `AcademicYear`, `Class`, `Division`, and `Subject` (`PROTECT` on delete). Unique constraint on `(academic_year, school_class, division, subject)`. |

## Migrations Applied
- `academics.0001_initial`: Creates all five academic structure tables and uniqueness constraints.
- `academics.0002_initial_classes_divisions`: Seeds `Class 11` and `Class 12` with divisions `A`, `B`, `C`, `D`, `E`, and `F`.
