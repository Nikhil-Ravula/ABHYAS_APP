# ABHYAS Database Schema (Phase 4)

The backend uses Django ORM configured for **SQLite (WAL mode)** on PythonAnywhere Free and **MySQL (`utf8mb4`, `STRICT_TRANS_TABLES`)** via environment variables when upgraded. Indexed string columns stay within `max_length=191` for MySQL `utf8mb4` index compatibility.

## Entity Relationship Overview

```text
Regulation 1──* Subject *──1 Branch (via M2M)
     │             │
     ├─────────────┼──* Paper ──1 User (uploaded_by)
     │             │       │
     │             │       ├──* Bookmark ──1 User
     │             │       └──* RecentPaperView ──1 User
     │             │
     ├─────────────┼──* ImportantQuestion ──1 User (uploaded_by)
     │
     ├──* PYQSubmission ──1 User (submitter / reviewed_by) ──0..1 Paper (published_paper)
     └──* IQSubmission  ──1 User (submitter / reviewed_by)
              └──* IQSubmissionQuestion
```

## Tables & Constraints

### 1. `accounts.User` (`AbstractUser`)
- `email` (`EmailField`, unique, normalized lowercase)
- `full_name` (`CharField(150)`)
- `preferred_branch` (`FK -> academics.Branch`, `SET_NULL`, nullable)
- `preferred_regulation` (`FK -> academics.Regulation`, `SET_NULL`, nullable)
- `updated_at` (`DateTimeField`)

### 2. `academics.Regulation`
- `code` (`CharField(16)`, unique, uppercased e.g. `R22`)
- `name` (`CharField(100)`)
- `is_active` (`BooleanField`, indexed), `display_order` (`PositiveSmallIntegerField`)

### 3. `academics.Branch`
- `code` (`CharField(20)`, unique, uppercased e.g. `CSE`)
- `name` (`CharField(120)`)
- `is_active` (`BooleanField`, indexed), `display_order` (`PositiveSmallIntegerField`)

### 4. `academics.Subject`
- `name` (`CharField(180)`, indexed)
- `code` (`CharField(32)`, indexed, optional subject code)
- `slug` (`SlugField(191)`, unique, auto-generated)
- `branches` (`M2M -> Branch`), `regulations` (`M2M -> Regulation`)
- `hashtags` (`CharField(500)`), `is_active` (`BooleanField`, indexed)
- Indexes: `(is_active, name)`, `(code)`

### 5. `papers.Paper`
- `subject` (`FK -> Subject`, `PROTECT`), `regulation` (`FK -> Regulation`, `PROTECT`), `branches` (`M2M -> Branch`)
- `year` (`PositiveSmallIntegerField`, 1990–2100, indexed), `paper_type` (`regular|supply|mid`, indexed)
- `title` (`CharField(220)`), `hashtags` (`CharField(500)`)
- Cloudinary fields: `cloudinary_public_id` (`CharField(191)`, unique, nullable), `cloudinary_resource_type`, `file_url` (`URLField(500)`), `original_filename`, `file_size`, `file_format`, `sha256_checksum` (indexed), `file_uploaded_at`
- Attribution & status: `uploaded_by` (`FK -> User`, `SET_NULL`), `display_name`, `is_active` (indexed), `view_count`, `download_count`, `created_at`, `updated_at`
- Indexes: `(subject, regulation, year, paper_type)`, `(is_active, updated_at)`

### 6. `papers.ImportantQuestion`
- `subject` (`FK -> Subject`, `PROTECT`), `regulation` (`FK -> Regulation`, `PROTECT`), `branches` (`M2M -> Branch`)
- `unit` (`1..5`, indexed), `question_type` (`short|long`, indexed), `question_number` (`>=1`)
- `question_text` (`TextField`), `hashtags` (`CharField(500)`)
- Optional Cloudinary attachment: `attachment_public_id`, `attachment_resource_type`, `attachment_url`, `attachment_filename`, `attachment_size`, `attachment_format`
- Unique constraint: `(subject, regulation, unit, question_type, question_number)`
- Validation: requires `question_text` or attachment

### 7. `uploads.PYQSubmission`, `uploads.IQSubmission`, `uploads.IQSubmissionQuestion`
- `status`: `pending | accepted | rejected` (indexed)
- `PYQSubmission` links `submitter`, optional `subject` + `subject_name`/`subject_code`, `regulation`, `branches`, `year`, `paper_type`, Cloudinary staging metadata, `show_name`, `display_name`, `review_note`, `reviewed_by`, `reviewed_at`, and `published_paper` (`OneToOneField -> Paper`).
- `IQSubmission` groups `IQSubmissionQuestion` rows with unique `(submission, question_number)`.

### 8. `bookmarks.Bookmark` & `bookmarks.RecentPaperView`
- `Bookmark`: unique `(user, paper)`
- `RecentPaperView`: unique `(user, paper)` with `last_viewed_at` indexed

