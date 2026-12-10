"""
ResumeScan AI — Initial Platform Data Seeding Command
Provisions default subscription plans, dynamic system settings, and super admin credentials.
"""
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from billing.models import Plan
from platform_admin.models import Setting
from core.models import User


class Command(BaseCommand):
    help = 'Seeds initial subscription plans, platform settings, and super admin user.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding ResumeScan AI platform defaults...")

        # 1. Seed Plans
        plans_data = [
            {
                'name': 'Starter',
                'price_inr': Decimal('4999.00'),
                'resumes_per_month_limit': 200,
                'max_batch_size': 100,
                'features': '["200 Resumes / month", "Up to 100 resumes per batch", "AI & ML Fit Scoring", "Excel Export", "Rejection Email Dispatch", "Standard Support"]',
                'is_active': True,
                'is_featured': False,
                'sort_order': 1,
            },
            {
                'name': 'Growth',
                'price_inr': Decimal('14999.00'),
                'resumes_per_month_limit': 1000,
                'max_batch_size': 100,
                'features': '["1,000 Resumes / month", "Up to 100 resumes per batch", "Claude 3.5 Sonnet Scoring", "Excel & PDF Dossiers", "Bulk One-Click Rejections", "Priority Email Support"]',
                'is_active': True,
                'is_featured': True,
                'sort_order': 2,
            },
            {
                'name': 'Agency',
                'price_inr': Decimal('39999.00'),
                'resumes_per_month_limit': 5000,
                'max_batch_size': 100,
                'features': '["5,000 Resumes / month", "Unlimited batches", "Advanced Semantic Alignment", "Custom Rejection Templates", "Dedicated Account Manager", "Custom SLAs"]',
                'is_active': True,
                'is_featured': False,
                'sort_order': 3,
            },
        ]

        for p_data in plans_data:
            plan, created = Plan.objects.update_or_create(
                name=p_data['name'],
                defaults=p_data
            )
            action = "Created" if created else "Updated"
            self.stdout.write(f"  - {action} Plan: {plan.name} (Rs.{plan.price_inr:,.0f}/mo)")

        # 2. Seed Settings
        default_rejection_template = (
            "Dear {{candidate_name}},\n\n"
            "Thank you for taking the time to apply for the {{job_title}} role at {{company_name}}.\n\n"
            "We have carefully evaluated your resume and background against our target technical and functional qualifications. "
            "At this time, we have chosen to proceed with other candidates whose profiles align more directly with our immediate requirements.\n\n"
            "We truly appreciate your interest in our team and wish you every success in your job search.\n\n"
            "Sincerely,\n"
            "Talent Acquisition Team\n"
            "{{company_name}}"
        )

        settings_data = [
            ('rejection_email_template', default_rejection_template, 'Default Candidate Rejection Email', 'string'),
            ('welcome_email_template', 'Welcome to ResumeScan AI, {{company_name}}!', 'Recruiter Welcome Notice', 'string'),
            ('enable_auto_rejections', 'false', 'Allow automatic rejection dispatch without human review', 'boolean'),
            ('enable_pdf_reports', 'true', 'Enable in-memory PDF dossier downloads', 'boolean'),
            ('maintenance_mode', 'false', 'Lock new scans for platform maintenance', 'boolean'),
            ('max_batch_size', '100', 'Maximum resumes allowed per batch upload', 'integer'),
        ]

        for key, val, desc, stype in settings_data:
            Setting.set_val(key, val, desc, stype)
            self.stdout.write(f"  - Configured Setting: {key}")

        # 3. Seed Platform Superuser
        admin_email = 'admin@resumescan.ai'
        admin_user = User.objects.filter(email=admin_email).first()
        if admin_user and not admin_user.is_superuser:
            raise CommandError(
                f"Cannot seed platform superuser: {admin_email} is already a non-superuser account."
            )
        if not admin_user:
            admin_user = User.objects.create_superuser(
                email=admin_email,
                password='AdminPassword123!',
                first_name='Platform',
                last_name='Super Admin',
            )
            self.stdout.write(self.style.SUCCESS(f"  - Created Super Admin: {admin_email} (Password: AdminPassword123!)"))
        else:
            admin_user.set_password('AdminPassword123!')
            admin_user.is_active = True
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.save()
            self.stdout.write(f"  - Updated Super Admin: {admin_email}")

        # Also create Django superuser for /admin/
        if not User.objects.filter(email='superuser@resumescan.ai').exists():
            User.objects.create_superuser(
                email='superuser@resumescan.ai',
                password='SuperuserPassword123!',
                first_name='System',
                last_name='Superuser'
            )
            self.stdout.write(self.style.SUCCESS("  - Created Django Superuser: superuser@resumescan.ai (Password: SuperuserPassword123!)"))

        self.stdout.write(self.style.SUCCESS("Platform seeding completed successfully."))
