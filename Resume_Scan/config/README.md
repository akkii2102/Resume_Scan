# ResumeScan AI — Complete Engineering & Implementation Blueprint
### *Multi-Tenant Resume Screening SaaS Prototype*

---

## 1. Executive Summary & Architectural Overview

**ResumeScan AI** is a multi-tenant subscription SaaS prototype designed for recruitment teams and staffing agencies. It ingests candidate resumes in bulk (up to 100 documents per batch in PDF/DOCX formats), compares them with a target Job Description (JD), and classifies candidates as **Selected**, **Rejected**, or **Needs Review** with evidence-based reasoning. It also provides recruiter workflows, confirmed rejection-email dispatch, and on-demand Excel/PDF reports.

### Fundamental Invariants & System Laws
1. **Zero-retention objective (not a physical-erasure guarantee):** The application does not intentionally persist original resume files or raw resume text in its database. It processes uploads in memory or temporary upload files and removes temporary files in cleanup paths. Python and operating-system memory, swap, crash dumps, temporary storage sectors, reverse-proxy logs, and external AI-provider retention are outside this application's erasure guarantee. Production operators must review those systems and the applicable provider terms before handling real resumes.
2. **Strict Multi-Tenant Isolation:** Complete logical partitioning across all database transactions. Every query must enforce a tenant boundary (`client_id`). Client A can never view, mutate, or deduce Client B’s data.
3. **Dual Administrative Segregation:** Two completely decoupled authentication and presentation layers:
   - **Client Portal:** Tenant recruiters, dashboard, batch upload, candidate management, usage counters, and billing.
   - **Super Admin Panel (Shopify-Style):** Platform owner portal for dynamic plan management, template editing, client account suspension/activation, global feature flags, and MRR analytics.
4. **Human-in-the-Loop Contact Guardrail:** Rejections may be dispatched in bulk upon explicit recruiter confirmation. **Selected candidates must NEVER be auto-messaged**; contact is strictly recruiter-initiated via explicit "Email" / "Call" triggers.

---

## 2. Technology Stack & Technical Rationale

| Layer | Technology | Engineering Rationale |
| :--- | :--- | :--- |
| **Backend Framework** | **Python 3.14 / Django 5.x** | Django is constrained to `>=5.0,<6.0` in `requirements.txt`; use a Python 3.14 virtual environment. |
| **Database** | **PostgreSQL** *(SQLite for local development)* | Relational integrity, ACID compliance, indexed foreign keys for sub-millisecond multi-tenant queries. |
| **Frontend Architecture** | **Semantic HTML5 + Vanilla CSS3 (Custom Design System) + ES6+ JavaScript** | Zero framework bloat, sub-100ms first contentful paint (FCP), complete custom styling control (dark/light themes, glassmorphic cards, accessible tables, micro-interactions). |
| **Asynchronous Engine** | **Celery + Redis** | Used for background email delivery. Resume ingestion and screening currently run synchronously in the web request. |
| **Document Parsing** | **pdfplumber**, **PyPDF2**, **python-docx** | Robust, fault-tolerant text extraction across modern, legacy, and edge-case document formats. |
| **AI / Decision Engine** | **Anthropic Claude API** (model selected by `ANTHROPIC_MODEL`) | Evidence-based screening with structured response validation and manual-review fallbacks. |
| **ML Similarity Engine** | **Scikit-Learn (TF-IDF & Cosine Similarity)** | Similarity score used as supporting context, not a sole rejection decision. |
| **Document Generation** | **openpyxl** (Excel) & **ReportLab** (PDF) | High-speed, in-memory stream report generation (`BytesIO`) with zero disk persistence. |
| **Billing & Payments** | **Razorpay SDK** *(or Stripe)* | Webhook-driven subscription life cycle, automatic tier upgrade, invoice generation (INR default). |
| **Email Infrastructure** | **Django SMTP / SendGrid API** | Asynchronous email dispatch with dynamic template interpolation (`{{candidate_name}}`). |

---

## 3. System Architecture & High-Level Data Flow

```
                      +------------------------------------------+
                      |         Recruiter Client Browser         |
                      +------------------------------------------+
                                     |            ^
          1. Multi-part Upload       |            | 8. Real-time Batch Status
             (Max 100 Files + JD)    v            |    & Results View
                      +------------------------------------------+
                      |         Django Application Gateway       |
                      |   (Tenant Middleware & Rate Limiter)     |
                      +------------------------------------------+
                                     |
               2. Stream into transient RAM/Temp Buffer
                                     v
                      +------------------------------------------+
                      |          Resume Ingestion Engine         |
                      |  - SHA-256 Fingerprint Generator         |
                      |  - pdfplumber / python-docx Extractors   |
                      |  - In-memory Buffer Sanitizer            |
                      +------------------------------------------+
                                     |
               3. Extracted Raw Text + Target Job Description
                                     v
                      +------------------------------------------+
                      |           AI & ML Scoring Pipeline       |
                      |  - Step A: TF-IDF & Cosine Similarity    |
                      |  - Step B: Claude API JSON Structuring   |
                      |  - Candidate Metadata & Decision Parsing |
                      +------------------------------------------+
                                     |
            +------------------------+------------------------+
            |                                                 |
   4. Instant Wipe Buffer                            5. Persist Output Record
            v                                                 v
  +--------------------+                             +--------------------+
  |  HARD PURGE OF     |                             | PostgreSQL / DB    |
  |  PHYSICAL FILE     |                             | Candidates Table   |
  +--------------------+                             | (Hash, Not File!)  |
                                                     +--------------------+
                                                              |
                                                     6. Recruiter Operations
                                                              |
                             +--------------------------------+-------------------------------+
                             |                                                                |
                             v                                                                v
                 +-----------------------+                                        +-----------------------+
                 | Bulk Rejection Emails |                                        | On-Demand Reports     |
                 | (Editable Template)   |                                        | (Excel / PDF Exports) |
                 +-----------------------+                                        +-----------------------+
```

---

## 4. Multi-Tenant Database Schema

Every entity that stores recruiter activity is bound to a `client_id` (foreign key to `Client`). The Super Admin tables (`plans`, `admins`, `settings`) govern platform-wide configuration.

### Entity Relationship Model

```mermaid
erDiagram
    CLIENT ||--o{ USER : "employs"
    CLIENT ||--o{ BATCH : "runs"
    CLIENT }|--|| PLAN : "subscribes to"
    BATCH ||--o{ CANDIDATE : "contains"
    
    CLIENT {
        uuid id PK
        string company_name
        uuid plan_id FK
        int resumes_scanned_this_month
        string status
        string api_key_hash
        datetime renewal_date
        datetime created_at
    }

    USER {
        uuid id PK
        uuid client_id FK
        string name
        string email UK
        string password_hash
        string role
        boolean is_active
        datetime created_at
    }

    PLAN {
        uuid id PK
        string name
        decimal price
        int resumes_per_month_limit
        boolean is_active
    }

    BATCH {
        uuid id PK
        uuid client_id FK
        text job_description
        string batch_name
        int total_resumes
        int selected_count
        int rejected_count
        datetime created_at
    }

    CANDIDATE {
        uuid id PK
        uuid batch_id FK
        uuid client_id FK
        string candidate_name
        string email
        string phone
        string status
        text reason
        string resume_file_hash
        datetime scanned_at
    }

    ADMIN {
        uuid id PK
        string name
        string email UK
        string password_hash
        datetime created_at
    }

    SETTING {
        string key PK
        text value
        string description
        datetime updated_at
    }
```

### Exact Model Specifications

#### 1. `Client` (Tenant)
- `id`: UUID (Primary Key)
- `company_name`: `CharField(max_length=255)`
- `plan`: `ForeignKey('Plan', on_delete=models.PROTECT)`
- `resumes_scanned_this_month`: `PositiveIntegerField(default=0)`
- `status`: `CharField(choices=['active', 'suspended', 'trial', 'cancelled'])`
- `api_key_hash`: `CharField(max_length=255, blank=True, null=True)`
- `current_period_start`: `DateTimeField`
- `current_period_end`: `DateTimeField`

#### 2. `User` (Recruiter / Client Team)
- `id`: UUID (Primary Key)
- `client`: `ForeignKey('Client', on_delete=models.CASCADE, related_name='users')`
- `name`: `CharField(max_length=150)`
- `email`: `EmailField(unique=True)`
- `password`: `CharField(max_length=128)`
- `role`: `CharField(choices=['owner', 'recruiter'], default='recruiter')`

#### 3. `Plan` (Subscription Tier)
- `id`: UUID (Primary Key)
- `name`: `CharField(max_length=100)` (e.g., Starter, Growth, Agency)
- `price_inr`: `DecimalField(max_digits=10, decimal_places=2)`
- `resumes_per_month_limit`: `PositiveIntegerField`
- `is_active`: `BooleanField(default=True)`

#### 4. `Batch`
- `id`: UUID (Primary Key)
- `client`: `ForeignKey('Client', on_delete=models.CASCADE, related_name='batches')`
- `job_description`: `TextField()`
- `batch_name`: `CharField(max_length=255)`
- `total_files`: `PositiveIntegerField(default=0)`
- `created_at`: `DateTimeField(auto_now_add=True)`

#### 5. `Candidate` (Results Record — Zero Retention Compliant)
- `id`: UUID (Primary Key)
- `batch`: `ForeignKey('Batch', on_delete=models.CASCADE, related_name='candidates')`
- `client`: `ForeignKey('Client', on_delete=models.CASCADE, related_name='candidates')`
- `candidate_name`: `CharField(max_length=200, default="Unknown Candidate")`
- `email`: `EmailField(blank=True, null=True)`
- `phone`: `CharField(max_length=50, blank=True, null=True)`
- `status`: `CharField(choices=['Selected', 'Rejected', 'Needs Review'])`
- `reason`: `TextField()` (1-2 clear, evidence-based sentences)
- `resume_file_hash`: `CharField(max_length=64)` (SHA-256 fingerprint)
- `scanned_at`: `DateTimeField(auto_now_add=True)`

#### 6. `Admin` (Super Admin)
- `id`: UUID (Primary Key)
- `email`: `EmailField(unique=True)`
- `password_hash`: `CharField(max_length=128)`
- `is_superadmin`: `BooleanField(default=True)`

#### 7. `Setting` (Dynamic Shopify-Style Configuration)
- `key`: `CharField(max_length=100, primary_key=True)` (e.g., `rejection_email_template`, `enable_auto_rejections`, `max_batch_size`)
- `value`: `TextField()`

---

## 5. Security & Multi-Tenancy Architecture

### Dual-Token Paradigm
1. **Authentication Token (Session / JWT):**
   Identifies the operator session. On request, custom middleware extracts the tenant:
   ```python
   # core/middleware.py
   class TenantMiddleware:
       def __init__(self, get_response):
           self.get_response = get_response

       def __call__(self, request):
           if request.user.is_authenticated and hasattr(request.user, 'client'):
               request.tenant = request.user.client
           else:
               request.tenant = None
           return self.get_response(request)
   ```
2. **Quota / Billing Meter:**
   A numerical balance tracker on `Client.resumes_scanned_this_month`. Before every scan batch is initiated:
   - Validate: `client.resumes_scanned_this_month + incoming_files_count <= client.plan.resumes_per_month_limit`.
   - If exceeded: Abort upload with HTTP 403 Forbidden: `"Monthly quota limit reached. Please upgrade your subscription."`

### Isolation Golden Rule
Never write `Candidate.objects.all()` or `Batch.objects.all()`.
All model queries must pass through a custom TenantManager:
```python
class TenantQuerySet(models.QuerySet):
    def for_tenant(self, client):
        return self.filter(client=client)

class TenantManager(models.Manager):
    def get_queryset(self):
        return TenantQuerySet(self.model, using=self._db)

    def for_tenant(self, client):
        return self.get_queryset().for_tenant(client)
```

---

## 6. End-to-End Implementation Roadmap

Follow this strictly sequential task breakdown to complete the project from zero to production deployment.

```mermaid
flowchart TD
    P1[Phase 1: Foundation & Django Scaffold] --> P2[Phase 2: Multi-Tenancy & Auth]
    P2 --> P3[Phase 3: Ephemeral File Ingestion & Parsing]
    P3 --> P4[Phase 4: AI/ML Decision Engine]
    P4 --> P5[Phase 5: Recruiter Client App & Modern UI]
    P5 --> P6[Phase 6: Reporting & Email Subsystems]
    P6 --> P7[Phase 7: Shopify-Style Super Admin Dashboard]
    P7 --> P8[Phase 8: Billing, Subscriptions & Metering]
    P8 --> P9[Phase 9: End-to-End Verification & DoD Audit]
```

---

### PHASE 1: Project Initialization & Architectural Foundation

#### [Task 1.1] Environment Setup & Directory Scaffolding
- **Objective:** Create an isolated Python environment and establish the Django project structure.
- **Dependencies:** Python 3.11+, `pip`, `venv`.
- **Command Sequence:**
  ```powershell
  py -3.14 -m venv env
  .\env\Scripts\Activate.ps1
  python -m pip install -r requirements.txt
  django-admin startproject config .
  ```
- **Folder Structure to Create:**
  ```
  ResumeScan_AI/
  ├── config/                 # Project configurations, URLs, WSGI/ASGI
  │   ├── settings.py
  │   ├── urls.py
  │   └── wsgi.py
  ├── apps/
  │   ├── authentication/     # Recruiter login, registration, password handling
  │   ├── core/               # Base middleware, tenant helpers, security
  │   ├── screening/          # Batch upload, document parsing, AI scoring
  │   ├── communication/      # Email templating and dispatch
  │   ├── reporting/          # Excel & PDF generation
  │   ├── billing/            # Plans, usage metering, payment webhooks
  │   └── platform_admin/     # Super Admin dashboard & global settings
  ├── static/
  │   ├── css/
  │   │   ├── main.css        # Core design tokens, typography, utilities
  │   │   ├── dashboard.css   # Recruiter and Admin UI layouts
  │   │   └── components.css  # Buttons, modals, tables, progress bars
  │   └── js/
  │       ├── upload.js       # Drag-and-drop batch handler + live progress
  │       └── results.js      # Filterable tables, email trigger, exports
  ├── templates/
  │   ├── base.html
  │   ├── auth/
  │   ├── client/
  │   └── admin_portal/
  ├── requirements.txt
  └── README.md
  ```
- **Acceptance Criteria:** Django runs cleanly via `python manage.py runserver` on port 8000.

#### [Task 1.2] Settings & Environment Architecture
- **Objective:** Configure production-grade settings with environment variables (`.env`).
- **Implementation:**
  - Create `.env.example` defining `SECRET_KEY`, `DEBUG`, `DATABASE_URL`, `ANTHROPIC_API_KEY`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`.
  - Configure `FILE_UPLOAD_MAX_MEMORY_SIZE = 52428800` (50MB) and `DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000`.
- **Acceptance Criteria:** All sensitive secrets are decoupled from codebase; tests pass with `.env`.

---

### PHASE 2: Authentication & Multi-Tenant Core Engine

#### [Task 2.1] Multi-Tenant Data Models Implementation
- **Objective:** Build the models described in Section 4 across `apps/core/models.py`, `apps/billing/models.py`, and `apps/screening/models.py`.
- **Key Files:**
  - `apps/core/models.py`: `Client`, `User`, `AdminUser`.
  - `apps/billing/models.py`: `Plan`.
  - `apps/screening/models.py`: `Batch`, `Candidate`.
  - `apps/platform_admin/models.py`: `Setting`.
- **Acceptance Criteria:** `makemigrations` and `migrate` execute with zero integrity or circular dependency warnings.

#### [Task 2.2] Tenant Scoping Middleware & Decorators
- **Objective:** Prevent data contamination across client tenants.
- **Implementation:**
  - Build `TenantMiddleware` to attach `request.tenant` based on `request.user.client`.
  - Build `@tenant_required` decorator that rejects any unauthorized cross-tenant request.
  - Implement custom `TenantModel` abstract base class overriding `.objects` with `TenantManager`.
- **Acceptance Criteria:** Unit test proving Client 1 cannot query or inspect Client 2's `Batch` or `Candidate` objects.

#### [Task 2.3] Client Registration & Authentication Flow
- **Objective:** Deliver recruiter Sign Up and Login pages.
- **Frontend Pages:**
  - `templates/auth/signup.html`: Company Name, Full Name, Work Email, Password. Automatically provisions a `Client` entity on default "Starter" trial tier.
  - `templates/auth/login.html`: Email and password with session and JWT token generation.
- **Acceptance Criteria:** New company registration creates tenant row, recruiter user row, and redirects to `Client Dashboard`.

---

### PHASE 3: Zero-Retention Ingestion & Ephemeral Parsing Pipeline

#### [Task 3.1] Secure In-Memory File Receiver
- **Objective:** Accept up to 100 files without saving them to persistent server storage.
- **Validation Rules:**
  - File count check: If `len(files) > 100`, reject with `{"error": "Please upload 100 resumes or fewer per batch."}`.
  - Extension check: Allow only `.pdf` and `.docx`. All other formats rejected with `{"error": "Invalid file format. Only PDF and DOCX files are supported."}`.
- **In-Memory Handling:** Process files directly from `InMemoryUploadedFile` / `TemporaryUploadedFile` streams.
- **SHA-256 Fingerprinting:**
  ```python
  import hashlib

  def generate_file_hash(file_bytes: bytes) -> str:
      return hashlib.sha256(file_bytes).hexdigest()
  ```
- **Acceptance Criteria:** Files are streamed into processing workers and immediately closed; zero files left in disk storage.

#### [Task 3.2] Robust Fault-Tolerant Text Extraction
- **Objective:** Extract raw text from PDF and Word documents without batch crashes.
- **Implementation (`apps/screening/services/parser.py`):**
  ```python
  import io
  import pdfplumber
  import docx

  def extract_text_from_file(file_name: str, file_bytes: bytes) -> str:
      text = ""
      try:
          if file_name.lower().endswith('.pdf'):
              with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                  for page in pdf.pages:
                      extracted = page.extract_text()
                      if extracted:
                          text += extracted + "\n"
          elif file_name.lower().endswith('.docx'):
              doc = docx.Document(io.BytesIO(file_bytes))
              text = "\n".join([p.text for p in doc.paragraphs if p.text])
      except Exception as exc:
          return "" # Signal unreadable/corrupted file
      return text.strip()
  ```
- **Fallback Rule:** If extraction yields empty text (scanned image / unreadable file), candidate is immediately recorded with:
  - `status = "Rejected"`
  - `reason = "Could not read this resume file (may be a scanned image). Please review manually."`
- **Acceptance Criteria:** A corrupted or image-only PDF does not raise an unhandled exception or break the scan batch.

---

### PHASE 4: AI & Machine Learning Decision Pipeline

#### [Task 4.1] Machine Learning Baseline & Cosine Similarity Pre-Scorer
- **Objective:** Compute mathematical similarity and TF-IDF feature overlap between candidate profile and JD.
- **Implementation (`apps/screening/services/ml_engine.py`):**
  - Use `scikit-learn` `TfidfVectorizer` to vectorize both the JD and the resume text.
  - Calculate `cosine_similarity(resume_vec, jd_vec)[0][0]`.
  - Pass the numerical similarity score as supporting context into the LLM prompt.
- **Acceptance Criteria:** Rapid calculation of cosine score (<10ms) per resume without external API overhead.

#### [Task 4.2] Claude API Structured JSON Prompt Engine
- **Objective:** Utilize Anthropic Claude to determine `Selected` vs `Rejected` status with rigorous 1-2 sentence justification.
- **Implementation (`apps/screening/services/ai_scorer.py`):**
  ```python
  import json
  import anthropic
  from django.conf import settings

  client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

  PROMPT_SYSTEM = """
  You are an expert technical recruiter and talent screening engine.
  Your task is to compare a candidate's resume against a target Job Description.
  You must output ONLY valid JSON. No conversational preamble, no markdown code block wraps.
  Strict JSON schema:
  {
      "name": "Candidate Full Name or 'Unknown Candidate'",
      "email": "Extracted email or null",
      "phone": "Extracted phone or null",
      "status": "Selected" | "Rejected",
      "reason": "1-2 concise, clear sentences referencing specific qualifications or missing requirements."
  }
  """

  def score_candidate_with_ai(resume_text: str, job_description: str, ml_score: float) -> dict:
      user_prompt = f"""
      Job Description:
      {job_description}

      Resume Content:
      {resume_text}

      Calculated Semantic Similarity: {ml_score:.2f}

      Evaluate candidate fit. Respond strictly with the required JSON schema.
      """
      try:
          response = client.messages.create(
              model="claude-3-5-sonnet-20241022",
              max_tokens=600,
              system=PROMPT_SYSTEM,
              messages=[{"role": "user", "content": user_prompt}],
              temperature=0.1
          )
          content = response.content[0].text.strip()
          # Sanitize markdown code fences if present
          if content.startswith("```json"):
              content = content[7:-3].strip()
          elif content.startswith("```"):
              content = content[3:-3].strip()
          return json.loads(content)
      except Exception as err:
          # Resilient fallback: Never crash the batch
          return {
              "name": "Candidate (Unparsed)",
              "email": None,
              "phone": None,
              "status": "Needs Review",
              "reason": f"Automated scoring encountered an evaluation error: {str(err)}. Flagged for manual review."
          }
  ```
- **Acceptance Criteria:** Returns strictly structured dicts. Gracefully falls back to `"Needs Review"` upon API rate limits or network errors.

#### [Task 4.3] Resume Content Cleanup
- **Objective:** Verify application cleanup paths without claiming physical memory erasure.
- **Workflow:**
  1. Extract text and compute SHA-256 fingerprint.
  2. Send to AI/ML engine.
  3. Store result payload in `Candidate` model.
  4. Immediately destroy in-memory buffer (`file_bytes = None`, `del file_bytes`). If written to temp storage during large upload chunking, invoke `os.remove(temp_path)` in a `finally:` block.
- **Acceptance Criteria:** Automated tests verify configured temporary-file cleanup and that extracted resume text is not stored as candidate data. Operating-system memory, swap, crash dumps, and storage-device erasure are outside the application's guarantee.

---

### PHASE 5: Recruiter Client App (Modern UI & Workflow)

#### [Task 5.1] Premium Vanilla CSS Design System
- **Objective:** Create a modern, aesthetic, and responsive interface without external CSS libraries.
- **Design Tokens (`static/css/main.css`):**
  - Dark/Light mode support with curated HSL color palette:
    - Primary: `hsl(220, 90%, 56%)` (Deep Indigo)
    - Success/Selected: `hsl(150, 80%, 40%)` (Emerald Green)
    - Danger/Rejected: `hsl(350, 80%, 55%)` (Crimson)
    - Background: `hsl(220, 20%, 97%)` (Light) / `hsl(222, 47%, 11%)` (Dark Slate)
    - Card Glassmorphism: `rgba(255, 255, 255, 0.85)` with `backdrop-filter: blur(12px)`
  - Modern typography: Google Fonts (`Outfit` + `Inter`).
  - Subtle micro-animations, accessible buttons, and responsive grid system.
- **Acceptance Criteria:** Pristine visual styling across desktop, tablet, and mobile browsers.

#### [Task 5.2] Batch Upload & Live Progress Screen
- **Objective:** Deliver interactive drag-and-drop batch upload with real-time progress feedback.
- **Screens:**
  - `New Batch` (`templates/client/new_batch.html`):
    - Drag-and-drop file zone supporting multi-file selection (capped at 100).
    - File list preview with remove buttons and counter indicator.
    - Large rich textarea for Job Description input.
    - Prominent `"Start Scan"` CTA with validation triggers.
  - `Processing Overlay / Screen` (`templates/client/processing.html`):
    - Animated progress bar indicating parsed/evaluated files (`Processing resume X of N...`).
    - Prevents premature navigation while scan runs.
- **Acceptance Criteria:** User receives instant feedback if file limit exceeds 100 or non-allowed extensions are selected.

#### [Task 5.3] Results Matrix & Review Station
- **Objective:** Interactive table of analyzed candidates with status indicators and action buttons.
- **Screen:** `templates/client/results.html`
- **Elements:**
  - Candidate Name, Status Pill (`Selected` / `Rejected` / `Needs Review`), Reason snippet, Email, Phone.
  - Action Bar:
    - `"Send Rejection Emails"` button (opens confirmation modal with editable template).
    - `"Download Excel"` button.
    - `"Download PDF"` button.
  - Row-Level Candidate Actions:
    - Selected Candidates: Distinct `"Email"` (`mailto:`) and `"Call"` (`tel:`) action triggers.
    - Review Before Send: Ensure system **never** triggers auto-email to selected candidates.
- **Acceptance Criteria:** Results table renders completely within milliseconds of batch scan completion.

#### [Task 5.4] Batch History & Client Dashboard
- **Objective:** Historical batch oversight without stored resume files.
- **Screens:**
  - `Batch History`: List of historical batches (`batch_name`, `created_at`, `total_files`, `selected_count`, `rejected_count`, view results link).
  - `Client Settings`: Company profile, team member invites, API key generator (stored securely hashed), monthly usage progress bar (`X / Limit resumes used this month`).
- **Acceptance Criteria:** Recruiter can inspect past batch results and stats without stored raw files.

---

### PHASE 6: Communication & On-Demand Reporting Engine

#### [Task 6.1] Email Dispatch Engine & Template Interpolator
- **Objective:** Deliver one-click rejection emails with dynamic field interpolation.
- **Implementation (`apps/communication/services/mailer.py`):**
  - Fetch rejection template from `Setting.objects.get(key='rejection_email_template')` or custom client override.
  - Support template variables: `{{candidate_name}}`, `{{company_name}}`, `{{job_title}}`.
  - Dispatch via asynchronous Celery task or batch thread pool.
  - **Selected Candidate Guardrail:** Selected candidates are strictly excluded from batch dispatchers.
- **Acceptance Criteria:** Recruiter clicks "Send Rejection Emails", reviews/edits text in modal, confirms, and all rejected candidates receive personalized emails.

#### [Task 6.2] On-Demand Excel Export (`openpyxl`)
- **Objective:** Generate structured `.xlsx` batch report in memory.
- **Implementation (`apps/reporting/services/excel.py`):**
  - Columns: `Candidate Name`, `Status`, `Reason`, `Email`, `Phone`, `Scanned Date`, `Document Fingerprint (SHA-256)`.
  - Style header row with brand colors and auto-fit column widths.
  - Stream directly to HTTP response via `io.BytesIO()`:
    ```python
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename=Batch_{batch.id}_Report.xlsx'
    ```
- **Acceptance Criteria:** Instant browser download; no persistent file stored on server disk.

#### [Task 6.3] On-Demand PDF Export (`ReportLab`)
- **Objective:** Generate a formatted PDF summary document in memory.
- **Implementation (`apps/reporting/services/pdf.py`):**
  - Header with company logo, batch ID, scan date, total candidate count, and pass/fail summary statistics.
  - Structured table with auto-wrapped candidate rationale text.
  - Stream directly via `io.BytesIO()` as `application/pdf`.
- **Acceptance Criteria:** Formatted PDF generated and downloaded cleanly on demand.

---

### PHASE 7: Shopify-Style Super Admin Dashboard

The Super Admin Dashboard is an isolated internal management console enabling platform owners to configure business logic, pricing, and messaging without modifying code or redeploying.

```mermaid
graph LR
    SuperAdmin[Super Admin Portal] --> PlansMgr[Plans & Pricing Editor]
    SuperAdmin --> TemplateMgr[Email Template Editor]
    SuperAdmin --> FlagsMgr[Feature Flags & Settings]
    SuperAdmin --> ClientMgr[Client Account Manager]
    SuperAdmin --> AnalyticsMgr[MRR & Usage Analytics]
```

#### [Task 7.1] Admin Authentication & Segregated Routing
- **Objective:** Maintain complete separation between internal admin users and client users.
- **Implementation:**
  - Route: `/platform-control/` (obscured, distinct from standard `/login/`).
  - Strict authentication: Uses Django authentication and permits only active users with `is_superuser=True`. Recruiter accounts and legacy `AdminUser` records cannot access the portal.
- **Acceptance Criteria:** Client credentials cannot authenticate into the Admin portal.

#### [Task 7.2] Dynamic Plans & Pricing Editor
- **Objective:** Modify subscription plans and quotas directly from the browser.
- **Capabilities:**
  - Add new plans, modify plan names, change INR prices, adjust monthly resume limits.
  - Instant persistence to `Plan` database table without requiring application restart.
- **Acceptance Criteria:** Plan price change in Admin portal immediately reflects in client pricing tables.

#### [Task 7.3] Dynamic Email Template Editor
- **Objective:** Edit system emails (rejection notice, welcome email, renewal reminder) via a web interface.
- **Capabilities:**
  - Rich text or clean textarea editor with placeholder tags (`{{candidate_name}}`, `{{company_name}}`).
  - Persists directly into `Setting` key-value records.
- **Acceptance Criteria:** Updating the rejection template instantly alters the wording in subsequent recruiter email workflows.

#### [Task 7.4] Feature Flags & Global Settings
- **Objective:** Control platform-wide switches dynamically.
- **Toggles:**
  - `enable_auto_rejections` (Boolean: On/Off)
  - `enable_pdf_reports` (Boolean: On/Off)
  - `maintenance_mode` (Boolean: On/Off)
  - `max_batch_size` (Integer: Default 100)
- **Acceptance Criteria:** Toggling maintenance mode immediately locks client scans while preserving read-only dashboard access.

#### [Task 7.5] Client Usage Management & Analytics
- **Objective:** Inspect client operational metrics and account statuses.
- **Capabilities:**
  - Client List: View company name, current plan, resumes scanned this month, signup date, active/suspended status.
  - Manual Account Suspension: One-click toggle to suspend or reactivate client accounts.
  - **Strict Privacy Invariant:** Super Admin can inspect usage counters, but **CANNOT** view candidate CV content (resumes are not stored anyway).
  - High-level KPIs: Total Clients, Active Subscriptions, Total Resumes Scanned Platform-wide, Monthly Recurring Revenue (MRR).
- **Acceptance Criteria:** Super Admin can suspend a client, instantly blocking subsequent batch scans for that client.

---

### PHASE 8: Billing, Subscription Metering & Payment Gateway

#### [Task 8.1] Usage Quota Counter & Gatekeeper
- **Objective:** Enforce monthly scanning caps per subscription tier.
- **Logic:**
  ```python
  def can_client_scan(client: Client, requested_resumes: int) -> tuple[bool, str]:
      if client.status != 'active':
          return False, "Your account is currently inactive or suspended. Please contact support."
      limit = client.plan.resumes_per_month_limit
      used = client.resumes_scanned_this_month
      if (used + requested_resumes) > limit:
          return False, f"Upload exceeds your monthly quota ({used}/{limit} used). Please upgrade your plan."
      return True, ""
  ```
- **Incrementation:** After a batch is scanned, update atomic counter:
  `Client.objects.filter(id=client.id).update(resumes_scanned_this_month=F('resumes_scanned_this_month') + actual_scanned_count)`
- **Acceptance Criteria:** A client with 190/200 resumes scanned is blocked from uploading a 20-resume batch.

#### [Task 8.2] Razorpay / Stripe Subscription Integration
- **Objective:** Webhook-driven billing and tier updates.
- **Default Currency:** INR (₹).
- **Tier Structure:**
  - **Starter:** 200 resumes/month — ₹[X]/month
  - **Growth:** 1,000 resumes/month — ₹[X]/month
  - **Agency:** 5,000 resumes/month — ₹[X]/month
- **Webhook Workflow:**
  - Endpoint: `/api/billing/webhook/` (verifies cryptographic webhook signature).
  - Event `subscription.charged` / `payment.captured`:
    - Fetch associated `Client`.
    - Update `client.plan_id = new_plan.id`.
    - Set `client.status = 'active'`.
  - Event `subscription.halted` / `payment.failed`:
    - Mark `client.status = 'inactive'`.
- **Acceptance Criteria:** Verified payment updates client plan limit without manual database intervention.

#### [Task 8.3] Monthly Quota Reset Automated Job
- **Objective:** Reset `resumes_scanned_this_month` to 0 on client billing anniversary.
- **Implementation:**
  - Django Management Command: `python manage.py reset_monthly_quotas`.
  - Configured via Celery Beat or cron job running daily at midnight UTC:
    ```python
    # apps/billing/management/commands/reset_monthly_quotas.py
    from django.core.management.base import BaseCommand
    from django.utils import timezone
    from apps.core.models import Client

    class Command(BaseCommand):
        def handle(self, *args, **options):
            today = timezone.now().date()
            renewals = Client.objects.filter(current_period_end__date__lte=today)
            for client in renewals:
                client.resumes_scanned_this_month = 0
                client.current_period_end = client.current_period_end + timezone.timedelta(days=30)
                client.save()
            self.stdout.write(self.style.SUCCESS(f"Reset quotas for {renewals.count()} clients."))
    ```
- **Acceptance Criteria:** Client counter resets to 0 precisely when billing cycle renews.

#### Phase 8 implementation notes
- `Starter`, `Growth`, and `Agency` are seeded with quotas of 200, 1,000, and 5,000 resumes/month. Growth and Agency start with an unset (`₹0`) price; configure their INR prices in `/platform-control/` before enabling checkout.
- Price edits apply to future checkouts; existing Razorpay subscriptions keep their current provider plan unless the subscriber changes plans.
- Uploads reserve quota atomically before ingestion. Successful files are settled against the billing period; unused reservations are released. Suspended and past-due companies cannot process uploads.
- Razorpay settings are `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` in `.env`. The webhook endpoint is `/api/billing/webhook/`; it verifies the signature and records event IDs for idempotent processing.
- The `reset_monthly_quotas` command advances calendar-month anniversaries in each company's billing timezone (including month-end and DST transitions). Celery Beat runs this check daily; run a Celery worker and Beat process for scheduled renewals.
- Configure the Razorpay webhook to send subscription activation/charge/cancel/halt and payment captured/failed events. Only server-verified payment results activate paid plans.

---

### PHASE 9: Quality Assurance, Security Audit & Definition of Done

#### [Task 9.1] Multi-Tenancy Boundary Isolation Test
- **Objective:** Prove zero data cross-talk between tenants.
- **Test Procedure:**
  1. Register `CompanyAlpha` and `CompanyBeta`.
  2. Upload Batch 1 under `CompanyAlpha`.
  3. Login as `CompanyBeta` recruiter.
  4. Query `/api/batches/` and `/batches/<id-of-alpha>/`.
  5. **Verification:** Response must return HTTP 404 or empty list. Zero leakage permitted.

#### [Task 9.2] Resume Content Retention Audit
- **Objective:** Verify application-managed cleanup and document the boundaries of that verification.
- **Test Procedure:**
  1. Process synthetic PDF and DOCX fixtures, including malformed and image-only files.
  2. Verify the configured upload-temp directory is empty after processing.
  3. Verify the candidate schema stores structured metadata and a SHA-256 fingerprint, not a raw-document field.
  4. Review application log statements and queued task arguments for resume text.
  5. Separately review reverse-proxy, host swap/crash-dump, backup, and AI-provider retention settings.
  6. **Verification:** Application-level cleanup is tested; physical memory/disk erasure and external provider retention are not guaranteed by this application.

#### [Task 9.3] Batch Stress & Error Resilience Test
- **Objective:** Verify system stability during partial failures.
- **Test Scenarios:**
  - Batch with 1 valid PDF, 1 corrupted PDF, 1 empty DOCX, and 1 image-only PDF.
  - Simulated Claude API rate limit (HTTP 429) on resume #2.
  - **Verification:** Batch finishes processing; candidate #2 marked "Needs Review"; unreadable files marked "Rejected (Could not read)"; valid files scored normally. **Batch does not crash.**

---

## 7. Definition of Done (DoD) Launch Checklist

Before deploying to production, every item on this checklist must be verified:

- [ ] **1. Authentication Scoping:** Two distinct companies can sign up separately and cannot access each other's data under any condition.
- [ ] **2. Hard Limit Guardrail:** Batch upload strictly enforces the 100-file ceiling and rejects unsupported file types with clear feedback.
- [ ] **3. Fault Tolerance:** Corrupted or image-only documents never break the batch; clear fallback reason provided.
- [ ] **4. Zero-Retention Operations Review:** Confirm application cleanup in configured temporary directories, database, logs, task payloads, proxies, backups, and AI-provider terms. A filesystem check cannot prove physical memory or disk erasure.
- [ ] **5. Contact Guardrail:** Selected candidates are **never** auto-emailed. Rejection emails require explicit recruiter confirmation.
- [ ] **6. In-Memory Report Generation:** Both Excel (`.xlsx`) and PDF reports generate on-demand without persistent storage on the host.
- [ ] **7. Subscription Quota Enforcement:** Client scanning is automatically blocked when the monthly plan limit is exhausted.
- [ ] **8. Shopify-Style Admin Functions:** Super Admin can adjust plan prices and modify rejection email templates dynamically without redeploying code.
- [ ] **9. Admin Login Isolation:** Platform control panel is completely segregated from the recruiter client application.

---

## 8. Production Deployment & Operations Runbook

### Environment Configuration
```ini
# Production Environment Variables (.env)
DJANGO_SETTINGS_MODULE=config.production
# Supply a unique secret through the deployment secret manager; do not commit it.
SECRET_KEY=<secret-manager-provided-value>
DEBUG=False
ALLOWED_HOSTS=resumescan.yourdomain.com

DATABASE_URL=postgresql://resumescan_user:securepassword@db:5432/resumescan_prod
REDIS_URL=redis://redis:6379/0

ANTHROPIC_API_KEY=<secret-manager-provided-value>
ANTHROPIC_MODEL=<supported-model-id>
RAZORPAY_KEY_ID=<secret-manager-provided-value>
RAZORPAY_KEY_SECRET=<secret-manager-provided-value>
RAZORPAY_WEBHOOK_SECRET=<secret-manager-provided-value>

EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.sendgrid.net
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=apikey
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL=ResumeScan AI <notifications@resumescan.yourdomain.com>
```

### Process Management Architecture
- **Web Server:** Install and pin a production WSGI server (Gunicorn is not in `requirements.txt`) behind a TLS-terminating reverse proxy.
  ```powershell
  gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 4 --timeout 120
  ```
- Run `python manage.py collectstatic --noinput` during deployment and serve `STATIC_ROOT` through the reverse proxy or a static-file service.
- `python manage.py check --deploy --settings=config.production` currently reports `security.W004` because HSTS is not configured. Configure HSTS at the trusted TLS edge, or enable Django HSTS only after verifying every production hostname is HTTPS-only.
- **Asynchronous Worker:** Celery worker process for background email delivery:
  ```powershell
  celery -A config worker --loglevel=info -c 4
  ```
- **Scheduler:** Celery Beat for daily quota renewal checks:
  ```powershell
  celery -A config beat --loglevel=info
  ```

---

## 9. Developer Workflow & Daily Command Reference

```powershell
# Run from the repository root.
# 1. Activate Environment (create it first if needed)
py -3.14 -m venv env
.\env\Scripts\Activate.ps1

# 2. Install dependencies and configure local environment
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Generate a local key, then put its output in .env without committing that file.
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# 3. Check and migrate the database
python manage.py check
python manage.py migrate

# 4. Launch Development Server
python manage.py runserver 127.0.0.1:8000

# 5. Execute the full test suite
python manage.py test
```

For local development, `.env` is read from the repository root. Keep it untracked. Registration is available at `/register/`; the public landing page is `/`, recruiter login is `/login/`, and the separate platform portal is `/platform-control/` (login form: `/platform-control/login/`). Platform access requires an active Django superuser. Provision one interactively without putting a password in shell history:

```powershell
python manage.py createsuperuser
```

The legacy `AdminUser` model is retained for existing database data but is not an authentication source.

The current prototype does not queue resume screening to Celery; large batches occupy a web worker until processing completes. Do not treat this implementation as production-ready for large or sensitive workloads without addressing that limitation and reviewing temporary storage, proxy/body logging, provider retention, deployment hardening, and live payment/email integrations.

---

*Authored by: Lead Software Architect & Systems Engineering Team*  
*Document Version: 1.1 (Production Standard) • September 2026*
