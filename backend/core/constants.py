"""Shared domain constants, status enums, IMAP presets, and default email scan filters."""

VALID_APP_STATUSES = ("applied", "interviewing", "offer", "rejected", "ghosted")
VALID_INTERVIEW_STATUSES = ("upcoming", "completed", "cancelled")
VALID_ALERT_STATUSES = ("suggested", "applied", "dismissed")
VALID_DISCOVERED_JOB_STATUSES = ("new", "saved", "applied", "dismissed")
VALID_LLM_BACKENDS = ("rules", "llama_cpp_python")
VALID_SENIORITY_LEVELS = (
    "intern",
    "junior",
    "mid_level",
    "senior",
    "staff",
    "lead",
    "manager",
    "executive",
)
VALID_WORKPLACE_TYPES = ("remote", "hybrid", "on_site")

DEFAULT_SCAN_SENDER_KEYWORDS: tuple[str, ...] = (
    "recruit",
    "talent",
    "career",
    "hiring",
    "jobs@",
    "job-alert",
    "jobalert",
    "jobs-noreply",
    "people@",
    "hr@",
    "humanresources",
    "interview",
    "staffing",
    "greenhouse",
    "lever.co",
    "ashbyhq",
    "workday",
    "smartrecruiters",
    "icims",
    "jobvite",
    "rippling",
    "bamboohr",
    "linkedin.com",
    "indeed.com",
    "wellfound.com",
    "angel.co",
    "glassdoor.com",
    "ziprecruiter.com",
    "otta.com",
    "welcometothejungle.com",
    "builtin.com",
    "dice.com",
    "workatastartup.com",
    "naukri.com",
    "instahyre.com",
    "hirist",
    "foundit.in",
)

DEFAULT_SCAN_SUBJECT_KEYWORDS: tuple[str, ...] = (
    "application",
    "applied",
    "applying",
    "interview",
    "phone screen",
    "technical screen",
    "recruiter",
    "assessment",
    "coding challenge",
    "take-home",
    "offer",
    "candidate",
    "position",
    "opportunity",
    "opening",
    "hiring",
    "job alert",
    "jobs alert",
    "new jobs",
    "jobs for you",
    "recommended jobs",
    "similar jobs",
    "progressing",
    "moving forward",
    "unfortunately",
    "regret to inform",
    "we're sorry",
    "calendly",
    "schedule a call",
    "next steps",
    "job",
    "career",
    "role",
)

DEFAULT_SCAN_EXCLUDE_KEYWORDS: tuple[str, ...] = ()

IMAP_PRESETS = {
    "gmail": {
        "label": "Gmail",
        "host": "imap.gmail.com",
        "port": 993,
        "use_ssl": True,
        "help": "Needs a 16-letter Google App Password (not your regular Gmail password).",
    },
    "outlook": {
        "label": "Outlook / Hotmail",
        "host": "outlook.office365.com",
        "port": 993,
        "use_ssl": True,
        "help": "Use your Microsoft email and an App Password if two-step login is on.",
    },
    "yahoo": {
        "label": "Yahoo Mail",
        "host": "imap.mail.yahoo.com",
        "port": 993,
        "use_ssl": True,
        "help": "Needs a generated App Password from Yahoo Account Security.",
    },
    "custom": {
        "label": "Other Email",
        "host": "",
        "port": 993,
        "use_ssl": True,
        "help": "Enter the IMAP server address and port (usually 993) from your email provider.",
    },
}
