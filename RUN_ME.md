# ResumeScan AI - Run Instructions

## 📋 Project Overview
ResumeScan AI is a multi-tenant resume screening SaaS prototype that ingests candidate resumes (PDF/DOCX), compares them with job descriptions, and classifies candidates as **Selected**, **Rejected**, or **Needs Review** using AI scoring.

---

## ✅ Prerequisites
- Windows 10/11
- Python 3.14+
- PowerShell




---

## 🛠️ Installation & Setup

### 1. Activate Virtual Environment
```powershell
# From the project root (C:\Users\AKSHAY\Desktop\Resume Scan1)
& 'C:\Users\AKSHAY\Desktop\Resume Scan1\env\Scripts\Activate.ps1'
```

### 2. Install Dependencies
```powershell
python -m pip install -r config/requirements.txt
```
> **Note:** All requirements are already installed in the environment.

### 3. Environment Configuration
```powershell
# Copy example if .env doesn't exist
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

# Or generate a secret key
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```
> Edit `.env` file with your settings:
> - `SECRET_KEY`
> - `DEBUG=True` (development) or `False` (production)
> - `ANTHROPIC_API_KEY` (required for AI scoring)
> - `DATABASE_URL` (or leave for SQLite default)
> - `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` (for billing)

### 4. Database Migrations
```powershell
python manage.py migrate
```

### 5. (Optional) Seed Default Data
```powershell
python manage.py seed_data
```
> Seeds default plans, admin accounts, and sample data.

---

## 🚀 Running the Project

### Start Development Server
```powershell
python manage.py runserver 127.0.0.1:8000
```

### Access the Application
- **Recruiter Portal:** http://127.0.0.1:8000 (landing page; sign in at `/login/`)
- **Platform Control (Super Admin):** http://127.0.0.1:8000/platform-control/

---

## 👤 Default Login Credentials

| Role | Email | Password |
|------|-------|----------|
| **Recruiter** | ak@gmail.com | Recruiter123! |
| **Seeded platform superuser** | admin@resumescan.ai | AdminPassword123! |
| **Seeded superuser** | superuser@resumescan.ai | SuperuserPassword123! |

Both seeded accounts are Django superusers and can sign in to Platform Control. Recruiter and superuser sessions are replaced when valid credentials are submitted at the other role's login form.

---

## 📁 Project Structure Highlights

```
ResumeScan1/
├── config/                   # Django project config
│   ├── manage.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── config/requirements.txt   # Python dependencies
├── env/                      # Virtual environment
├── apps/                     # Application modules
│   ├── authentication/      # Login/registration
│   ├── core/                # Multi-tenancy, middleware
│   ├── screening/           # Resume parsing, AI scoring
│   ├── communication/       # Email templates
│   ├── reporting/           # Excel/PDF exports
│   ├── billing/             # Plans, usage metering
│   └── platform_admin/      # Super Admin dashboard
├── config/project_run.txt    # **This file** - step-by-step run instructions
├── config/README.md          # Complete engineering blueprint
└── static/                   # Frontend assets (CSS/JS)
```

---

## 🧪 Running Tests

```powershell
python manage.py test
```

> **Expected output:** `Ran 97 tests in ~87s OK`

---

## 📦 Requirements Overview

| Category | Key Packages |
|----------|-------------|
| **Framework** | Django>=5.0,<6.0, djangorestframework>=3.14,<4.0 |
| **Database** | psycopg2-binary>=2.9 (PostgreSQL), SQLite for local |
| **Document Parsing** | pdfplumber>=0.10, pypdf>=3.0, python-docx>=1.0 |
| **AI/ML** | anthropic>=0.25, scikit-learn>=1.3, nltk>=3.8 |
| **Reporting** | openpyxl>=3.1, reportlab>=4.0 |
| **Billing** | razorpay>=1.4, celery>=5.3, redis>=5.0 |
| **Web Server** | gunicorn>=21.2 |

---

## ⚠️ Important Notes

### Multi-Tenancy
- Every query must enforce a tenant boundary (`client_id`)
- Client A can never view Client B's data
- Uses custom `TenantManager` and `TenantQuerySet`

### File Upload Limits
- Maximum 100 files per batch
- Only `.pdf` and `.docx` formats allowed
- Files processed in-memory; zero persistent storage

### AI Scoring
- Uses Anthropic Claude API for structured JSON output
- Falls back to "Needs Review" on API errors
- ML similarity score (TF-IDF) provides supporting context

### Zero-Retention Policy
- Resume files are NOT stored persistently
- Only SHA-256 fingerprints stored in database
- Temporary files cleaned up after processing

### Billing & Quotas
- Monthly resume limits per subscription tier
- Starter: 200 resumes/month
- Growth: 1,000 resumes/month  
- Agency: 5,000 resumes/month
- Quotas reset on billing anniversary

---

## 🔧 Development Commands Reference

```powershell
# From project root with venv activated

# Check system
python manage.py check

# Make migrations  
python manage.py makemigrations

# Migrate database
python manage.py migrate

# Create superuser
python manage.py createsuperuser

# Run server
python manage.py runserver 127.0.0.1:8000

# Test suite
python manage.py test

# Reset monthly quotas
python manage.py reset_monthly_quotas
```

---

## 📱 Feature Walkthrough

### Recruiter Flow
1. **Login:** http://127.0.0.1:8000/login/
2. **New Batch:** http://127.0.0.1:8000/batches/new/
3. Upload resumes (max 100) + paste job description
4. Click "Start AI Evaluation"
5. View results at: http://127.0.0.1:8000/batches/{batch_id}/
6. Export: Excel, PDF, or send rejection emails

### Super Admin Flow
1. **Login:** http://127.0.0.1:8000/platform-control/login/
2. Manage plans: http://127.0.0.1:8000/platform-control/plans/
3. Edit email templates: http://127.0.0.1:8000/platform-control/email-templates/
4. Feature flags: http://127.0.0.1:8000/platform-control/settings/
5. Client management: http://127.0.0.1:8000/platform-control/clients/

---