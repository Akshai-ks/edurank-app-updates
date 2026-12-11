# School Result Management System

## Software Requirements Specification (SRS)

**Document version:** 1.0\
**Project type:** API-based web application\
**Primary users:** Teachers and Students

------------------------------------------------------------------------

## 1. Project Overview

The School Result Management System is a web application for managing
students, classes, divisions, subjects, examinations, marks, results,
certificates, notifications, and student performance.

The system will provide two separate portals:

1.  **Teacher Portal** -- for managing academic information and
    publishing results.
2.  **Student Portal** -- for viewing published results, certificates,
    notifications, and personal performance.

Both portals will use a centralized backend API and a shared database.

## 2. Technology Stack

  Layer                             Technology
  --------------------------------- -----------------------
  Backend                           Python, Django
  API                               Django REST Framework
  Frontend                          HTML, CSS, JavaScript
  Development database              SQLite
  Recommended production database   PostgreSQL
  Excel processing                  Python Excel library
  PDF generation                    Python PDF library

The frontend and backend should communicate through REST API endpoints.

## 3. User Roles and Permissions

### 3.1 Teacher

-   Each teacher has an individual account.
-   Teachers can manage all classes and divisions.
-   Teachers can create and manage students, subjects, examinations, and
    marks.
-   Teachers can publish and unpublish results directly.
-   Teachers can generate reports and certificates.
-   Teachers can send notifications to students.
-   Teachers can reset student passwords.

There will be no public teacher registration. Teacher accounts must be
created through an authorized setup process.

### 3.2 Student

-   Each student has an individual login account.
-   Students can view only their own information and published results.
-   Students can download their own available certificates.
-   Students can view notifications and performance graphs.
-   Students cannot edit marks, academic records, or other students'
    information.

## 4. School Academic Structure

-   The system must initially support Classes 11 and 12.
-   Each class must support divisions A, B, C, D, E, and F.
-   Authorized users must be able to add, edit, disable, or remove
    classes and divisions in the future.
-   Subjects must be configurable separately for each class and
    division.
-   Subject assignments must not be hardcoded.

For example, Class 11 A may have Computer Science while Class 11 B may
have Biology. The system must support such differences.

## 5. Authentication and Account Management

### 5.1 Teacher Accounts

The teacher authentication system must support:

-   Login and logout.
-   Individual teacher accounts.
-   Change password.
-   Secure password reset.
-   Profile management.
-   Session management.

### 5.2 Student Accounts

When a student record is created, the system must automatically create a
linked student login account.

-   Username: Student register number.
-   Initial password: A temporary password generated during account
    creation.
-   The student must change the temporary password on first login.
-   Passwords must be stored using Django's secure password hashing.
-   Teachers must be able to reset a student's password.
-   A register number change must update the linked username safely
    without losing academic history.

**Security recommendation:** Do not use a predictable password such as
`RegNo@RegNo` as a permanent credential. If used for initial setup, it
must be temporary, and the student must change it immediately. A
randomly generated temporary password is safer.

### 5.3 Student Login Validation

The student login screen may ask for:

-   Class
-   Division
-   Register number
-   Password

The backend must verify that the selected class and division match the
student's actual record. The selected class or division must never be
treated as proof of identity.

## 6. Student Management

Teachers must be able to:

-   Add a student manually.
-   View student lists.
-   Edit student information.
-   Delete an individual student.
-   Select and permanently delete multiple students.
-   Permanently delete all students in a selected class or division.
-   Search and filter students by name, register number, class, and
    division.

Suggested student fields:

-   Student name
-   Register number
-   Class
-   Division
-   Academic year
-   Date of birth (optional)
-   Gender (optional)
-   Phone number (optional)
-   Email address (optional)

Register numbers must be unique within the school.

### 6.1 Permanent Deletion

The user has selected permanent deletion for student records.

-   Show a confirmation before deleting.
-   For bulk deletion, show the number of students affected.
-   Deleting a student must also remove the linked login account and
    associated academic records according to the configured deletion
    rules.
-   Warn the teacher that marks, results, and certificates associated
    with the student may also be deleted.
-   Record the operation, responsible teacher, and timestamp in an
    activity log without unnecessarily retaining deleted personal
    information.

## 7. Excel Student Import

Teachers must be able to import students in bulk using Excel.

### 7.1 Template

Suggested columns:

  ----------------------------------------------------------------------------
  Student    Register   Class      Division   Date of    Phone      Email
  Name       Number                           Birth                 
  ---------- ---------- ---------- ---------- ---------- ---------- ----------

  ----------------------------------------------------------------------------

The system should allow teachers to:

1.  Select a class and division.
2.  Download a preformatted Excel template.
3.  Enter student details.
4.  Upload the completed file.
5.  Preview valid and invalid rows.
6.  Confirm the import.
7.  Download an error report if any rows are invalid.

### 7.2 Validation

The system must detect:

-   Missing required fields.
-   Duplicate register numbers.
-   Invalid class or division.
-   Invalid data formats.
-   Existing student records.

The import must use a database transaction to prevent incomplete or
partially applied imports. Student profiles and linked accounts must be
created only after successful validation and confirmation.

## 8. Subject Management

Teachers must be able to:

-   Add subjects.
-   Edit subject details.
-   Remove subjects that are no longer in use.
-   Assign subjects to specific classes and divisions.
-   Configure different subject combinations for different divisions.

Subject assignment must be reusable by examination and marks-management
modules.

## 9. Examination Management

Teachers must be able to create and manage examinations.

Suggested examination fields:

-   Examination name
-   Academic year
-   Class
-   Applicable divisions
-   Examination type
-   Start date
-   End date
-   Publication status

Example examination types:

-   First Terminal
-   Second Terminal
-   Christmas Examination
-   Annual Examination
-   Model Examination
-   Internal Examination

Teachers must be able to configure the subjects included in each
examination.

### 9.1 Flexible Maximum Marks

Maximum marks must be configurable for every subject in every
examination.

Examples:

-   English -- 100 marks
-   Computer Science Internal -- 20 marks
-   Mathematics Unit Test -- 25 marks
-   Chemistry Practical -- 30 marks

The system must never assume that every subject or examination is out of
100.

For each examination subject, teachers should configure:

-   Maximum marks
-   Pass marks, if applicable
-   Whether the subject is compulsory
-   Any applicable result rules

The system must reject marks greater than the configured maximum.

## 10. Marks Management

Teachers must be able to enter marks using two methods.

### 10.1 Manual Mark Entry

The teacher selects:

1.  Class
2.  Division
3.  Examination
4.  Subject

The system displays the student register and allows the teacher to enter
or edit marks.

### 10.2 Excel Mark Entry

The system must generate an Excel template containing:

-   School name
-   Academic year
-   Class and division
-   Examination name
-   Student register numbers
-   Student names
-   Applicable subject columns
-   Maximum marks for each subject

Example:

  Register Number   Student Name     English   Physics   Mathematics
  ----------------- -------------- --------- --------- -------------
  11001             Student A             85        78            90
  11002             Student B             72        81            88

### 10.3 Mark Values and Statuses

The system must distinguish the following values:

  Entry           Meaning
  --------------- -----------------------------
  Numeric value   Marks obtained
  `AB`            Student was absent
  Blank           Marks have not been entered
  `0`             Student obtained zero marks

A blank value must not automatically be treated as zero or absent.

Absent entries must be clearly displayed as **Absent** in the result and
certificate wherever applicable.

### 10.4 Mark Validation

The system must validate:

-   Marks do not exceed the configured maximum.
-   Register numbers belong to the selected class and division.
-   The examination and subject are valid.
-   Duplicate mark entries are not accepted.
-   Invalid formats are reported.
-   Blank and absent entries are handled according to the result rules.

The teacher must be able to preview an Excel upload before saving it.
The system should provide row-level error messages and support
correction and re-upload.

All mark uploads must be processed safely using database transactions.

## 11. Result Calculation and Grading

The system must automatically calculate:

-   Subject-wise marks
-   Subject-wise maximum marks
-   Total marks obtained
-   Total maximum marks
-   Percentage
-   Grade
-   Pass or fail status

### 11.1 Percentage Calculation

Percentage must be calculated using the actual maximum marks configured
for the examination.

\[ `\text{Percentage}`{=tex} =
`\frac{\text{Total Marks Obtained}}{\text{Total Maximum Marks}}`{=tex}
`\times 100`{=tex} \]

Example:

  Subject              Marks   Maximum   Percentage
  ------------------ ------- --------- ------------
  English                 85       100          85%
  Computer Science        17        20          85%
  Mathematics             20        25          80%

The system must calculate percentages correctly even when subjects have
different maximum marks.

### 11.2 Grade Configuration

-   Grades must be based on percentage, not raw marks.
-   Grade ranges must be configurable.
-   The same percentage should receive the same grade under the same
    grade configuration.
-   The system must support different grading scales if the school
    requires them.

### 11.3 Missing and Absent Marks

-   Missing marks must not be silently treated as zero.
-   Results should not be published while required marks are incomplete,
    unless an authorized result policy explicitly permits it.
-   Absent marks must be displayed as Absent.
-   The effect of absence on totals, percentage, and pass/fail status
    must follow configurable school rules.
-   The system must clearly distinguish absent, zero, and not-entered
    values.

## 12. Result Publication

Teachers can publish results directly. No additional approval stage is
required.

Suggested result statuses:

-   Draft
-   Ready
-   Published
-   Unpublished

Before publication, the system must check:

-   Required marks are entered.
-   Marks are within the configured maximum.
-   Subject and examination configurations are valid.
-   Result calculations can be completed.

After publication:

-   Students can view the result.
-   Available certificates or mark sheets become accessible.
-   Students receive a notification.

Teachers must be able to unpublish a result for corrections. Changes to
published marks must trigger a warning and require the result to be
checked and republished. Republished results should trigger an updated
notification.

## 13. Student Portal

### 13.1 Student Dashboard

The dashboard should display:

-   Student name
-   Register number
-   Class and division
-   Academic year
-   Latest published result
-   Latest percentage and grade
-   Available examinations
-   Recent notifications

Main sections:

-   Dashboard
-   My Results
-   My Performance
-   Certificates
-   Notifications
-   My Profile
-   Change Password

### 13.2 Result Viewing

Students must be able to:

-   View all published examinations.
-   Select an examination.
-   View subject-wise marks and maximum marks.
-   View absent subjects.
-   View total marks and total maximum marks.
-   View percentage, grade, and result status.
-   View previous examination results.

Only published results may be visible to students.

## 14. Student Performance Graphs

The Student Portal should include a **My Performance** section with
graphs designed to help students understand their academic progress.

### 14.1 Subject-wise Comparison

For each subject in an examination, the graph may compare:

1.  The student's own marks.
2.  The class or division average.
3.  The highest mark in that class or division.

The comparison must use the same examination, class, and division.

### 14.2 Healthy and Privacy-conscious Design

To avoid encouraging unhealthy competition:

-   Do not display the highest-scoring student's name.
-   Do not display another student's register number or individual
    marks.
-   Use the label **Highest mark in your division** instead of naming or
    identifying a topper.
-   Do not create a public leaderboard or student ranking list.
-   Present the graph as a learning and improvement tool.
-   Provide constructive messages such as:
    -   "You scored above the class average."
    -   "You are close to the division's highest mark."
    -   "Your performance has improved."
    -   "Keep practising this subject."

### 14.3 Different Maximum Marks

When maximum marks differ between subjects or examinations, comparison
graphs should use percentages rather than raw marks.

For example, 17/20 and 85/100 should both be represented as 85%.

### 14.4 Privacy and API Design

The performance API must return only:

-   The logged-in student's own marks.
-   Aggregate class or division average.
-   Aggregate highest mark.

It must never return other students' individual records.

Suggested endpoint:

`GET /api/results/my-performance/`

The endpoint should support filtering by examination.

### 14.5 Personal Progress Graph

A separate graph comparing the student's own performance across previous
examinations is recommended. This encourages personal improvement
without focusing on competition with classmates.

## 15. Certificates and Mark Sheets

The system should generate PDF certificates or mark sheets.

Suggested content:

-   School name, logo, and address
-   Student name
-   Register number
-   Class and division
-   Academic year
-   Examination name
-   Subject-wise marks and maximum marks
-   Absent status, where applicable
-   Total marks and maximum marks
-   Percentage
-   Grade and result status
-   Issue date
-   Authorized signature area

Access rules:

-   Students can download only their own available certificates.
-   Teachers can download individual certificates and class-wise
    reports.
-   Certificates must be available only when the corresponding result is
    published.
-   The API must verify ownership and publication status before allowing
    downloads.

## 16. Notifications

Teachers must be able to send notifications to:

-   All students
-   Class 11
-   Class 12
-   A selected division
-   An individual student

Suggested notification fields:

-   Title
-   Message
-   Created date and time
-   Target audience
-   Read/unread status
-   Optional expiry date

Automatic notifications should be generated for:

-   Result publication
-   Result republication
-   Certificate availability
-   School announcements

Students must be able to view notifications, mark them as read, and see
the unread count.

## 17. Suggested Database Design

The database should include the following main entities:

  -----------------------------------------------------------------------
  Model / Table                       Purpose
  ----------------------------------- -----------------------------------
  User                                Authentication account

  TeacherProfile                      Teacher information

  StudentProfile                      Student information

  AcademicYear                        Academic year management

  Class                               Class management

  Division                            Division management

  Subject                             Subject master data

  ClassSubject                        Subject assignment to
                                      class/division

  Examination                         Examination details

  ExamSubject                         Subject configuration for an
                                      examination, including maximum and
                                      pass marks

  Marks                               Student marks and attendance status
                                      for a subject

  ResultPublication                   Publication status for
                                      class/division/examination

  GradeConfiguration                  Percentage-to-grade rules

  Notification                        Notification content and target

  NotificationRecipient               Student-specific read status

  Certificate                         Generated certificate records

  ActivityLog                         Important system actions
  -----------------------------------------------------------------------

### 17.1 Important Relationships and Constraints

-   A user account must be linked to one teacher or one student profile.
-   A class can contain multiple divisions.
-   Subjects can be assigned to multiple classes and divisions.
-   An examination can contain multiple examination subjects.
-   Each examination subject must store its own maximum marks and pass
    marks.
-   Marks must link a student to the relevant examination subject.
-   A student must not have duplicate marks for the same examination
    subject.
-   Register numbers must be unique within the school.
-   Student academic history must be preserved across academic years.

Use an academic-year enrollment model or an equivalent design so that
promoting a student does not overwrite their previous class and division
history.

## 18. Suggested API Endpoints

These are proposed endpoints. Exact endpoint names may be refined during
implementation.

### Authentication

  Method   Endpoint                       Purpose
  -------- ------------------------------ -----------------------
  POST     `/api/auth/teacher/login/`     Teacher login
  POST     `/api/auth/student/login/`     Student login
  POST     `/api/auth/logout/`            Logout
  POST     `/api/auth/change-password/`   Change password
  POST     `/api/auth/reset-password/`    Secure password reset
  GET      `/api/auth/profile/`           Current user profile

### Students

  -------------------------------------------------------------------------------
  Method                  Endpoint                        Purpose
  ----------------------- ------------------------------- -----------------------
  GET, POST               `/api/students/`                List and create
                                                          students

  GET, PUT, DELETE        `/api/students/{id}/`           Retrieve, update, or
                                                          delete a student

  POST                    `/api/students/bulk-delete/`    Permanently delete
                                                          selected students

  POST                    `/api/students/class-delete/`   Permanently delete
                                                          students in a selected
                                                          class/division

  POST                    `/api/students/import/`         Import students from
                                                          Excel

  GET                     `/api/students/template/`       Download student
                                                          template
  -------------------------------------------------------------------------------

### Academic Setup

  ------------------------------------------------------------------------
  Method                  Endpoint                 Purpose
  ----------------------- ------------------------ -----------------------
  GET, POST               `/api/classes/`          List and create classes

  GET, POST               `/api/divisions/`        List and create
                                                   divisions

  GET, POST               `/api/subjects/`         List and create
                                                   subjects

  GET, POST               `/api/class-subjects/`   Assign subjects

  GET, POST               `/api/examinations/`     Manage examinations

  GET, POST               `/api/exam-subjects/`    Configure exam subjects
                                                   and maximum marks
  ------------------------------------------------------------------------

### Marks and Results

  --------------------------------------------------------------------------------
  Method                  Endpoint                         Purpose
  ----------------------- -------------------------------- -----------------------
  GET, POST               `/api/marks/`                    View and enter marks

  PUT                     `/api/marks/{id}/`               Update marks

  POST                    `/api/marks/import/`             Import marks from Excel

  GET                     `/api/marks/template/`           Download marks template

  GET                     `/api/results/`                  View results

  POST                    `/api/results/publish/`          Publish results

  POST                    `/api/results/unpublish/`        Unpublish results

  GET                     `/api/results/my-results/`       View logged-in
                                                           student's results

  GET                     `/api/results/my-performance/`   View personal and
                                                           aggregate performance
                                                           data
  --------------------------------------------------------------------------------

### Notifications

  ---------------------------------------------------------------------------------
  Method                  Endpoint                          Purpose
  ----------------------- --------------------------------- -----------------------
  GET, POST               `/api/notifications/`             List and create
                                                            notifications

  PUT, DELETE             `/api/notifications/{id}/`        Update or delete
                                                            notification

  POST                    `/api/notifications/{id}/read/`   Mark notification as
                                                            read
  ---------------------------------------------------------------------------------

### Certificates

  Method   Endpoint                             Purpose
  -------- ------------------------------------ ------------------------------
  GET      `/api/certificates/`                 List accessible certificates
  GET      `/api/certificates/{id}/`            View certificate details
  GET      `/api/certificates/{id}/download/`   Download certificate
  POST     `/api/certificates/generate/`        Generate certificates
  GET      `/api/certificates/class-report/`    Download class-wise report

## 19. Frontend Structure

### 19.1 Teacher Portal Navigation

-   Dashboard
-   Student Management
-   Classes and Divisions
-   Subject Management
-   Examinations
-   Mark Entry
-   Excel Import and Export
-   Results and Reports
-   Notifications
-   Settings and Profile

### 19.2 Student Portal Navigation

-   Dashboard
-   My Results
-   My Performance
-   Certificates
-   Notifications
-   My Profile
-   Change Password

### 19.3 User Interface Requirements

-   Clean, modern, professional design.
-   Responsive layout for desktop, tablet, and mobile.
-   Simple navigation.
-   Search, filtering, and pagination for large lists.
-   Clear success and error messages.
-   Confirmation dialogs for destructive actions.
-   Loading states for long-running operations.
-   Accessible form labels and keyboard navigation.

## 20. Security Requirements

-   Use Django password hashing.
-   Enforce authentication and permission checks on every protected API.
-   Students must access only their own records, results, and
    certificates.
-   Teachers may manage all classes and divisions as authorized.
-   Do not expose temporary passwords in API responses, URLs, or Excel
    exports.
-   Validate and limit uploaded Excel files.
-   Protect PDF downloads with ownership and publication checks.
-   Use database transactions for imports and result publication.
-   Maintain activity logs for important actions.
-   Use HTTPS in production.
-   Maintain regular database backups and test restoration.
-   Prevent insecure direct object reference (IDOR) vulnerabilities.
-   Ensure performance statistics expose aggregate data only.

## 21. Non-functional Requirements

-   The application should load student lists and results efficiently.
-   The system should support future classes, divisions, subjects, and
    academic years.
-   Database operations must preserve data integrity.
-   Excel imports and result publication must be transaction-safe.
-   The application should support modern web browsers.
-   The codebase should be modular and maintainable.
-   The system should be tested for simultaneous student access during
    result publication.
-   Backup and recovery procedures must be documented.

## 22. Suggested Project Folder Structure

``` text
school_result_system/
│
├── backend/
│   ├── config/
│   ├── apps/
│   │   ├── accounts/
│   │   ├── students/
│   │   ├── academics/
│   │   ├── examinations/
│   │   ├── marks/
│   │   ├── results/
│   │   ├── notifications/
│   │   ├── certificates/
│   │   └── activity_logs/
│   ├── media/
│   ├── static/
│   ├── manage.py
│   └── requirements.txt
│
├── frontend/
│   ├── common/
│   ├── teacher/
│   ├── student/
│   ├── css/
│   ├── js/
│   └── assets/
│
├── documentation/
│   ├── SRS.md
│   ├── DATABASE.md
│   └── API_DOCUMENTATION.md
│
└── README.md
```

## 23. Development Roadmap

### Phase 1 -- Project Setup and Architecture

-   Set up Django and Django REST Framework.
-   Configure database and environment settings.
-   Create modular backend applications.
-   Establish frontend structure.
-   Design initial database models.

### Phase 2 -- Authentication and User Management

-   Implement teacher and student authentication.
-   Create student accounts automatically.
-   Implement password change and reset.
-   Configure roles and permissions.

### Phase 3 -- Student and Academic Management

-   Implement classes and divisions.
-   Implement student management.
-   Implement Excel student import.
-   Implement subject management and assignments.

### Phase 4 -- Examination Management

-   Create examinations.
-   Configure examination subjects.
-   Configure maximum and pass marks per subject.
-   Configure grade scales.

### Phase 5 -- Marks Management

-   Implement manual mark entry.
-   Generate Excel marks templates.
-   Import and validate marks.
-   Handle absent, zero, and blank values correctly.

### Phase 6 -- Results and Certificates

-   Calculate totals, percentages, grades, and pass/fail status.
-   Implement publication and unpublication.
-   Build student result pages.
-   Generate PDF certificates and reports.

### Phase 7 -- Notifications and Performance

-   Implement notifications.
-   Add subject-wise performance comparisons.
-   Add personal progress graphs.
-   Ensure aggregate-only performance API responses.

### Phase 8 -- Testing and Deployment

-   Test APIs and permissions.
-   Test Excel imports and error handling.
-   Test deletion and publication workflows.
-   Test student data privacy.
-   Test simultaneous result access.
-   Configure production database, HTTPS, backups, and deployment.

## 24. Project Milestones

  -----------------------------------------------------------------------
  Milestone               Included phases         Expected outcome
  ----------------------- ----------------------- -----------------------
  M1 -- Working           1--3                    Authentication, student
  Foundation                                      records, classes,
                                                  divisions, and subjects

  M2 -- Academic System   4--6                    Examinations, marks,
                                                  results, and
                                                  certificates

  M3 -- Production        7--8                    Notifications,
  Readiness                                       performance graphs,
                                                  testing, and deployment
  -----------------------------------------------------------------------

## 25. Acceptance Criteria

The system can be considered ready for initial release when:

-   Teachers can securely log in using individual accounts.
-   Teachers can manage students and import them through Excel.
-   Student accounts are created and linked correctly.
-   Classes, divisions, and subject assignments are configurable.
-   Teachers can create examinations with different maximum marks for
    each subject.
-   Marks can be entered manually and through Excel.
-   Blank, absent, and zero marks are handled distinctly.
-   Results calculate totals, percentages, and grades correctly.
-   Teachers can publish and unpublish results.
-   Students can access only their own published results.
-   Students can download only their own authorized certificates.
-   Performance graphs compare the student's marks with aggregate
    class/division statistics without revealing other students'
    identities.
-   Notifications work for announcements and result publication.
-   Security, backup, and recovery procedures have been tested.

------------------------------------------------------------------------

**End of Software Requirements Specification**
