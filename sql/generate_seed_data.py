"""
Generates the sample data for both operational schemas and writes it as SQL scripts:

    sql/03_seed_agency_platform.sql   company, candidate, job_posting, application, interview
    sql/04_seed_partner_board.sql     referral_source, applicant, vacancy, submission

Run:   .venv\\Scripts\\python sql\\generate_seed_data.py
Load:  .venv\\Scripts\\python tools\\run_sql.py sql\\03_seed_agency_platform.sql sql\\04_seed_partner_board.sql

All people, companies and jobs are invented; e-mail addresses use the reserved example.com /
example.org / example.net domains. A fixed random seed makes every run produce the same files.

Both schemas describe the SAME job market, and the data is deliberately imperfect so the
warehouse ETL has real cleansing and reconciliation work to do:
  * people on both platforms     60 partner applicants are also agency candidates
                                 (same e-mail but different letter case / spaces, name written differently)
  * jobs on both platforms       25 partner vacancies are agency job postings
                                 (company name spelled differently, reworded text, salary as text)
  * applications on both         about 50 times the same person applied to the same job on both platforms
  * duplicates inside a schema   6 agency candidates registered twice; 15 agency applications and
                                 12 partner submissions were saved twice
  * inconsistent values          free-text stages, salary ranges, experience and dates, city spelling,
                                 swapped salary min/max, missing e-mails, phones and CVs
"""
import datetime as dt
import random
from collections import namedtuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
rng = random.Random(8417)                  # fixed seed: same data on every run
TODAY = dt.date(2026, 11, 25)              # "now" for the sample data
FIRST_DAY = dt.date(2025, 1, 5)            # first job posting
BAHRAIN = dt.timezone(dt.timedelta(hours=3))

# ============================================================================ reference data
Role = namedtuple("Role", "title category skills duties salary modes")
ROLES = [
    Role("Data Analyst", "Data & Analytics", ["SQL", "Python", "Excel", "Power BI", "Tableau"],
         ["build dashboards and reports for business teams", "write SQL queries to answer business questions",
          "clean and combine data from several systems", "explain trends and insights to managers"],
         (650, 1200), ["remote", "hybrid", "onsite"]),
    Role("Senior Data Analyst", "Data & Analytics", ["SQL", "Python", "Power BI", "statistics", "data modelling"],
         ["lead analysis projects from question to recommendation", "design KPIs and self-service dashboards",
          "mentor junior analysts", "work with data engineers on data quality"],
         (1100, 1800), ["remote", "hybrid"]),
    Role("Data Engineer", "Data & Analytics", ["Python", "SQL", "Spark", "Databricks", "Airflow"],
         ["build and maintain ETL pipelines", "model data in the data warehouse",
          "automate data quality checks", "move on-premise data to the cloud"],
         (1000, 1900), ["remote", "hybrid", "onsite"]),
    Role("BI Developer", "Data & Analytics", ["Power BI", "DAX", "SQL Server", "SSIS", "data modelling"],
         ["design semantic models and Power BI reports", "develop SSIS packages for data loads",
          "speed up slow reports and queries", "gather reporting requirements from users"],
         (900, 1600), ["hybrid", "onsite"]),
    Role("Data Scientist", "Data & Analytics", ["Python", "machine learning", "scikit-learn", "statistics", "SQL"],
         ["build models that predict customer churn and demand", "run A/B tests and statistical analysis",
          "deploy models into production with engineers", "present findings to senior management"],
         (1200, 2200), ["remote", "hybrid"]),
    Role("Database Administrator", "IT Infrastructure", ["PostgreSQL", "SQL Server", "backup and recovery", "performance tuning", "Linux"],
         ["install, upgrade and patch database servers", "monitor performance and tune slow queries",
          "manage backups, recovery and high availability", "control user access and database security"],
         (1000, 1800), ["onsite", "hybrid"]),
    Role("Software Engineer", "Software Development", ["Java", "Python", "Git", "REST APIs", "unit testing"],
         ["design and build new product features", "write clean, well-tested code",
          "review code from other developers", "fix production issues quickly"],
         (900, 1800), ["remote", "hybrid", "onsite"]),
    Role("Backend Developer", "Software Development", ["Python", "Django", "PostgreSQL", "REST APIs", "Docker"],
         ["develop REST APIs and backend services", "design database tables and queries",
          "integrate payment and third-party services", "improve the speed and reliability of the platform"],
         (900, 1700), ["remote", "hybrid", "onsite"]),
    Role("Frontend Developer", "Software Development", ["JavaScript", "React", "TypeScript", "HTML", "CSS"],
         ["build responsive web pages and components", "turn designs into working interfaces",
          "improve page speed and accessibility", "work closely with backend developers and designers"],
         (800, 1500), ["remote", "hybrid", "onsite"]),
    Role("Full Stack Developer", "Software Development", ["JavaScript", "Node.js", "React", "MongoDB", "SQL"],
         ["build features end to end, from database to user interface", "maintain internal web applications",
          "write automated tests", "deploy releases to the cloud"],
         (900, 1700), ["remote", "hybrid"]),
    Role("Mobile App Developer", "Software Development", ["Flutter", "Kotlin", "Swift", "REST APIs", "Firebase"],
         ["develop iOS and Android apps", "publish releases to the app stores",
          "connect the apps to backend APIs", "fix crashes reported by users"],
         (900, 1600), ["hybrid", "onsite"]),
    Role("QA Engineer", "Software Development", ["test automation", "Selenium", "Postman", "manual testing", "Jira"],
         ["write and run test plans", "automate regression tests",
          "report and track defects", "check releases before they go live"],
         (700, 1300), ["hybrid", "onsite"]),
    Role("DevOps Engineer", "IT Infrastructure", ["Docker", "Kubernetes", "CI/CD", "Terraform", "AWS"],
         ["build CI/CD pipelines", "run containers on Kubernetes",
          "automate cloud infrastructure with Terraform", "monitor systems and respond to incidents"],
         (1100, 2000), ["remote", "hybrid"]),
    Role("Cloud Engineer", "IT Infrastructure", ["AWS", "Azure", "networking", "Terraform", "Linux"],
         ["design and run cloud environments", "migrate servers and applications to the cloud",
          "control cloud costs", "keep cloud accounts secure"],
         (1100, 1900), ["remote", "hybrid", "onsite"]),
    Role("Network Engineer", "IT Infrastructure", ["Cisco", "routing and switching", "firewalls", "VPN", "network monitoring"],
         ["configure routers, switches and firewalls", "monitor the network and fix outages",
          "set up VPN access for remote staff", "document the network design"],
         (800, 1500), ["onsite"]),
    Role("IT Support Specialist", "IT Infrastructure", ["Windows", "Microsoft 365", "hardware troubleshooting", "Active Directory", "ticketing systems"],
         ["help staff with computer and software problems", "set up laptops, printers and accounts",
          "manage user accounts in Active Directory", "record and close support tickets"],
         (450, 800), ["onsite"]),
    Role("Cybersecurity Analyst", "IT Infrastructure", ["SIEM", "incident response", "vulnerability scanning", "firewalls", "ISO 27001"],
         ["monitor security alerts in the SIEM", "investigate and respond to incidents",
          "run vulnerability scans and track fixes", "prepare for ISO 27001 audits"],
         (1000, 1900), ["hybrid", "onsite"]),
    Role("Project Manager", "Business & Projects", ["project planning", "Agile", "Scrum", "stakeholder management", "MS Project"],
         ["plan projects and track progress", "manage budgets, risks and timelines",
          "lead weekly meetings with stakeholders", "keep teams focused on delivery"],
         (1200, 2100), ["hybrid", "onsite"]),
    Role("Business Analyst", "Business & Projects", ["requirements gathering", "process mapping", "SQL", "user stories", "UAT"],
         ["gather requirements from business users", "map current and future processes",
          "write user stories for developers", "organise user acceptance testing"],
         (800, 1500), ["remote", "hybrid", "onsite"]),
    Role("Product Owner", "Business & Projects", ["product backlog", "Scrum", "user research", "roadmap planning", "Jira"],
         ["own and prioritise the product backlog", "talk to customers to understand their needs",
          "plan the product roadmap", "accept finished work from the team"],
         (1200, 2000), ["hybrid"]),
    Role("Digital Marketing Specialist", "Marketing & Sales", ["SEO", "Google Ads", "social media", "content marketing", "Google Analytics"],
         ["run paid campaigns on Google and social media", "improve the website's search ranking",
          "measure campaign results in Google Analytics", "write content for newsletters and the blog"],
         (600, 1100), ["remote", "hybrid", "onsite"]),
    Role("Social Media Coordinator", "Marketing & Sales", ["Instagram", "TikTok", "content calendars", "copywriting", "Canva"],
         ["plan the monthly content calendar", "create posts and short videos",
          "reply to comments and messages", "report on followers and engagement"],
         (450, 800), ["remote", "hybrid", "onsite"]),
    Role("Sales Executive", "Marketing & Sales", ["B2B sales", "negotiation", "CRM", "lead generation", "Arabic and English"],
         ["find and contact new business clients", "prepare quotations and close deals",
          "keep the CRM up to date", "meet monthly sales targets"],
         (500, 1000), ["onsite"]),
    Role("Account Manager", "Marketing & Sales", ["client relationships", "upselling", "CRM", "presentations", "contract renewals"],
         ["look after a portfolio of key clients", "renew and grow existing contracts",
          "present new services to clients", "solve client issues with internal teams"],
         (800, 1400), ["hybrid", "onsite"]),
    Role("Accountant", "Finance", ["IFRS", "accounts payable", "reconciliations", "VAT", "Excel"],
         ["prepare monthly closing entries", "reconcile bank and supplier accounts",
          "file VAT returns", "support the annual audit"],
         (600, 1100), ["onsite", "hybrid"]),
    Role("Financial Analyst", "Finance", ["financial modelling", "budgeting", "forecasting", "Excel", "Power BI"],
         ["build financial models and forecasts", "prepare the annual budget",
          "analyse costs and profitability", "present monthly results to management"],
         (900, 1600), ["hybrid", "onsite"]),
    Role("HR Coordinator", "HR & Recruitment", ["recruitment", "onboarding", "HR systems", "payroll support", "labour law"],
         ["organise onboarding for new employees", "keep employee records up to date",
          "support payroll every month", "answer staff questions about HR policies"],
         (500, 900), ["onsite"]),
    Role("Talent Acquisition Specialist", "HR & Recruitment", ["sourcing", "interviewing", "LinkedIn Recruiter", "employer branding", "ATS"],
         ["source candidates on LinkedIn and job boards", "screen CVs and run first interviews",
          "manage the applicant tracking system", "promote the company as an employer"],
         (700, 1200), ["remote", "hybrid", "onsite"]),
    Role("Customer Service Representative", "Customer Service", ["customer care", "call handling", "CRM", "Arabic and English", "complaint resolution"],
         ["answer customer calls, chats and e-mails", "solve complaints quickly and politely",
          "record every case in the CRM", "escalate difficult cases to supervisors"],
         (350, 600), ["onsite", "remote"]),
    Role("Operations Coordinator", "Operations & Logistics", ["scheduling", "process improvement", "reporting", "Excel", "vendor management"],
         ["coordinate daily operations between teams", "track orders and service levels",
          "prepare weekly operations reports", "work with vendors and suppliers"],
         (550, 1000), ["onsite"]),
    Role("Logistics Coordinator", "Operations & Logistics", ["shipping", "customs clearance", "warehouse management", "ERP", "inventory"],
         ["arrange shipments and deliveries", "handle customs clearance documents",
          "track stock levels in the ERP", "plan warehouse space"],
         (500, 950), ["onsite"]),
    Role("UX/UI Designer", "Design", ["Figma", "user research", "wireframes", "prototyping", "design systems"],
         ["design user journeys and wireframes", "build clickable prototypes in Figma",
          "test designs with real users", "maintain the design system"],
         (800, 1500), ["remote", "hybrid"]),
    Role("Graphic Designer", "Design", ["Adobe Photoshop", "Illustrator", "branding", "social media design", "print"],
         ["design social media posts and adverts", "create brochures and print material",
          "keep designs on brand", "prepare files for printers"],
         (450, 850), ["hybrid", "onsite"]),
]
ROLES_BY_CATEGORY = {}
for _r in ROLES:
    ROLES_BY_CATEGORY.setdefault(_r.category, []).append(_r)
# how each category is written inside a sentence, and the name of the team that hires for it
CATEGORY_WORDS = {"Data & Analytics": ("data and analytics", "data"),
                  "Software Development": ("software development", "software"),
                  "IT Infrastructure": ("IT infrastructure", "IT"),
                  "Business & Projects": ("business and projects", "projects"),
                  "Marketing & Sales": ("marketing and sales", "marketing and sales"),
                  "Finance": ("finance", "finance"), "HR & Recruitment": ("HR and recruitment", "HR"),
                  "Customer Service": ("customer service", "customer service"),
                  "Operations & Logistics": ("operations and logistics", "operations"),
                  "Design": ("design", "design")}

# which job categories each industry usually hires for (more weight = listed twice)
INDUSTRY_CATEGORIES = {
    "Information Technology": ["Data & Analytics", "Data & Analytics", "Software Development", "Software Development",
                               "IT Infrastructure", "Business & Projects", "Design"],
    "Banking & Finance": ["Finance", "Finance", "Data & Analytics", "Business & Projects", "Software Development", "Customer Service"],
    "Insurance": ["Finance", "Data & Analytics", "Customer Service", "Marketing & Sales"],
    "Healthcare": ["Customer Service", "HR & Recruitment", "Operations & Logistics", "IT Infrastructure", "Finance"],
    "Logistics": ["Operations & Logistics", "Operations & Logistics", "Customer Service", "Data & Analytics", "IT Infrastructure"],
    "Aviation": ["Operations & Logistics", "Customer Service", "IT Infrastructure", "Data & Analytics"],
    "Retail": ["Marketing & Sales", "Marketing & Sales", "Customer Service", "Operations & Logistics", "Finance"],
    "Hospitality": ["Customer Service", "Marketing & Sales", "Operations & Logistics", "HR & Recruitment"],
    "Food & Beverage": ["Marketing & Sales", "Operations & Logistics", "Finance", "Customer Service"],
    "Marketing": ["Marketing & Sales", "Marketing & Sales", "Design", "Data & Analytics"],
    "Media": ["Design", "Marketing & Sales", "Software Development"],
    "Engineering": ["Business & Projects", "Operations & Logistics", "Finance", "HR & Recruitment"],
    "Construction": ["Business & Projects", "Operations & Logistics", "Finance"],
    "Manufacturing": ["Operations & Logistics", "Finance", "IT Infrastructure", "HR & Recruitment"],
    "Energy": ["Business & Projects", "Data & Analytics", "Operations & Logistics"],
    "Education": ["HR & Recruitment", "Customer Service", "IT Infrastructure", "Marketing & Sales"],
    "Telecommunications": ["IT Infrastructure", "IT Infrastructure", "Customer Service", "Marketing & Sales", "Data & Analytics"],
    "Security": ["IT Infrastructure", "IT Infrastructure", "Marketing & Sales"],
    "Consulting": ["Business & Projects", "Data & Analytics", "Finance"],
    "Real Estate": ["Marketing & Sales", "Finance", "Customer Service"],
    "Tourism": ["Customer Service", "Marketing & Sales"],
    "Automotive": ["Customer Service", "Marketing & Sales", "Operations & Logistics"],
    "Events": ["Marketing & Sales", "Design", "Operations & Logistics"],
}

# (name, industry, city, size) - invented employers
AGENCY_COMPANIES = [
    ("Gulfwave Data Solutions", "Information Technology", "Manama", "51-200"),
    ("Pearlstone Analytics", "Information Technology", "Manama", "11-50"),
    ("Crescent Health Clinics", "Healthcare", "Manama", "201-1000"),
    ("Bluedune Logistics", "Logistics", "Muharraq", "201-1000"),
    ("Palmgate Retail Group", "Retail", "Manama", "1000+"),
    ("Coralbay Engineering", "Engineering", "Riffa", "51-200"),
    ("Skyharbor Aviation Services", "Aviation", "Muharraq", "1000+"),
    ("Nimbus Cloud Works", "Information Technology", "Manama", "51-200"),
    ("Tidewater Financial Partners", "Banking & Finance", "Manama", "201-1000"),
    ("Seabreeze Hospitality", "Hospitality", "Muharraq", "201-1000"),
    ("Brightpath Learning Centre", "Education", "Isa Town", "11-50"),
    ("Sandcastle Digital Marketing", "Marketing", "Saar", "11-50"),
    ("Ironpalm Industrial Supplies", "Manufacturing", "Sitra", "51-200"),
    ("Lighthouse Telecom Services", "Telecommunications", "Hamad Town", "201-1000"),
    ("Saffron Media House", "Media", "Manama", "11-50"),
    ("Sunreef Green Energy", "Energy", "Budaiya", "51-200"),
    ("Codecraft Software Labs", "Information Technology", "Manama", "11-50"),
    ("Oasis Bay Resorts", "Hospitality", "Zallaq", "201-1000"),
    ("Harborline Insurance", "Insurance", "Manama", "201-1000"),
    ("Dinarly Fintech", "Banking & Finance", "Manama", "11-50"),
    ("Northstar Business Consulting", "Consulting", "Manama", "11-50"),
    ("Anchorpoint Shipping", "Logistics", "Sitra", "51-200"),
    ("Date Palm Foods", "Food & Beverage", "Riffa", "201-1000"),
    ("Stonebridge Construction Group", "Construction", "Isa Town", "1000+"),
    ("Sentinel Security Systems", "Security", "Muharraq", "51-200"),
    ("Keystone Property Management", "Real Estate", "Muharraq", "11-50"),
    ("Portside Freight Services", "Logistics", "Muharraq", "51-200"),
    ("Carewell Medical Supplies", "Healthcare", "Manama", "51-200"),
    ("Cipherwall Cyber Defence", "Information Technology", "Manama", "11-50"),
    ("Inkwell Creative Studio", "Media", "Manama", "1-10"),
]
PARTNER_ONLY_COMPANIES = [
    ("Bayview Dental Care", "Healthcare", "Manama"),
    ("Quickcart Delivery", "Logistics", "Riffa"),
    ("Silverline Electronics", "Retail", "Manama"),
    ("Greenleaf Pharmacy", "Healthcare", "Isa Town"),
    ("Horizon Travel Agency", "Tourism", "Manama"),
    ("Falcon Auto Services", "Automotive", "Sitra"),
    ("Bluepeak Accounting", "Banking & Finance", "Manama"),
    ("Mosaic Events", "Events", "Muharraq"),
]

NAMES = {   # first names (male, female) and family names per group, with the group's share of people
    "arab": (0.6, ["Ali", "Mohamed", "Ahmed", "Hasan", "Hussain", "Abdulla", "Yusuf", "Ebrahim", "Salman", "Khalid",
                   "Omar", "Faisal", "Jasim", "Mahmood", "Nasser", "Ammar", "Majeed", "Sami"],
             ["Fatima", "Maryam", "Zainab", "Noor", "Sara", "Aisha", "Layla", "Huda", "Amina", "Reem", "Dana",
              "Hawra", "Batool", "Ruqaya", "Latifa", "Shaikha", "Nada", "Mariam"],
             ["Al-Hashimi", "Al-Mansoori", "Al-Shehabi", "Al-Haddad", "Al-Najjar", "Al-Ameeri", "Salman", "Mahdi",
              "Jaffar", "Radhi", "Al-Asfoor", "Al-Moosawi", "Abdulrahman", "Al-Aradi", "Yateem", "Al-Mutawa",
              "Al-Bassam", "Khalaf", "Al-Doseri", "Al-Qattan"]),
    "south_asian": (0.2, ["Arjun", "Rahul", "Imran", "Vikram", "Faisal", "Suresh", "Kiran", "Anil"],
                    ["Priya", "Anjali", "Ayesha", "Deepa", "Sana", "Meera", "Fatima", "Kavya"],
                    ["Sharma", "Nair", "Patel", "Khan", "Menon", "Iyer", "Qureshi", "Pillai", "Reddy", "Siddiqui"]),
    "filipino": (0.1, ["Jose", "Mark", "John Paul", "Carlo", "Miguel"],
                 ["Maria", "Angela", "Kristine", "Joy", "Patricia"],
                 ["Reyes", "Santos", "Cruz", "Bautista", "Garcia", "Mendoza", "Dela Cruz"]),
    "western": (0.1, ["James", "Daniel", "Thomas", "Oliver", "Lucas"],
                ["Emma", "Sophie", "Hannah", "Chloe", "Olivia"],
                ["Smith", "Brown", "Taylor", "Wilson", "Evans", "Walker", "Clarke"]),
}
CITIES = ["Manama"] * 6 + ["Muharraq"] * 3 + ["Riffa"] * 3 + ["Isa Town"] * 2 + ["Hamad Town"] * 2 + \
         ["Sitra", "Budaiya", "Saar", "Juffair", "Seef", "Amwaj", "A'ali", "Zallaq"]
EDUCATION = ["Diploma", "Bachelor's degree", "Bachelor's degree", "Bachelor's degree", "Master's degree", "Professional certificate"]
EMAIL_DOMAINS = ["example.com", "example.com", "example.org", "example.net"]
RECRUITERS = ["Noora Al-Mansoori", "Hamad Salman", "Priya Nair", "Fatema Jaffar", "Omar Haddad", "Grace Santos"]
INTERVIEWERS = ["Khalid Al-Aradi", "Sara Mahdi", "Vikram Menon", "Emma Clarke", "Ahmed Yateem", "Layla Al-Bassam",
                "Joy Mendoza", "Nasser Khalaf"]
AGENCY_CHANNELS = [("LinkedIn", 35), ("Company website", 20), ("Referral", 15), ("Agency recruiter", 13),
                   ("Job fair", 7), ("Instagram", 7), ("Walk-in", 3)]
MESSY_CHANNEL = {"LinkedIn": ["linkedin", "LinkedIn ", "Linked In"], "Company website": ["company website", "Website"],
                 "Referral": ["referral", "Employee referral"], "Instagram": ["instagram", "IG"]}
PARTNER_SOURCES = [  # source_code, label, type, monthly fee, contact e-mail, share of submissions
    ("PB-WEB", "Partner board website", "online", 0.00, "web-team@partnerboard.example.org", 40),
    ("PB-APP", "Partner board mobile app", "mobile", 0.00, "app-team@partnerboard.example.org", 25),
    ("PB-SOC", "Social media campaign", "social", 350.00, "social@partnerboard.example.org", 15),
    ("PB-UNI", "University career office", "partner", 120.00, "careers@university.example.edu", 8),
    ("PB-EMP", "Employer referral", "employer", 0.00, None, 7),
    ("PB-NEWS", "Weekly job alert e-mail", "email", 60.00, "alerts@partnerboard.example.org", 5),
]
STAGE_TEXT = {  # canonical status -> how the partner board's users typed it
    "applied": ["Applied", "applied", "APPLIED", "New", "new application", ""],
    "screening": ["Phone screen", "phone screen", "Screening", "CV reviewed", "Shortlisted"],
    "interview": ["Interview", "interview", "Interview - 1st round", "Interview - 2nd round",
                  "INTERVIEW SCHEDULED"],
    "offer": ["Offer", "Offer made", "offer sent"],
    "hired": ["Hired", "hired", "Placed", "Started"],
    "rejected": ["Rejected", "rejected", "Not selected", "Rejected - no show", "Unsuccessful"],
    "withdrawn": ["Withdrawn", "Candidate withdrew"],
}


# ============================================================================ small helpers
def weighted(pairs):
    """Pick a value from [(value, weight), ...]."""
    values, weights = zip(*pairs)
    return rng.choices(values, weights=weights)[0]


def random_day(start, end, recent_bias=1.6):
    """A date between start and end; later dates are more likely (the business is growing)
    and July/August are quieter (summer)."""
    span = (end - start).days
    while True:
        day = start + dt.timedelta(days=int(span * rng.random() ** (1 / recent_bias)))
        if day.month in (7, 8) and rng.random() < 0.35:
            continue
        return day


def at_time(day, first_hour=7, last_hour=23):
    """A random time on that day in Bahrain time, between first_hour and last_hour."""
    return dt.datetime(day.year, day.month, day.day, rng.randint(first_hour, last_hour), rng.randint(0, 59),
                       rng.randint(0, 59), tzinfo=BAHRAIN)


def bahrain_phone():
    """A random Bahrain mobile number, e.g. '+973 3456 7890'."""
    return f"+973 3{rng.randint(100, 999)} {rng.randint(1000, 9999)}"


def years_text(years):
    """Years of experience in words: 'less than a year', '1 year' or '5 years'."""
    return "less than a year" if years == 0 else "1 year" if years == 1 else f"{years} years"


# ============================================================================ people
Person = namedtuple("Person", "first last email phone city years education role pref_mode resume registered")
_used_emails = set()


def new_person(registered_from, registered_to):
    """An invented person with a unique e-mail, a role, a resume and a registration date."""
    group = weighted([(g, share) for g, (share, *_rest) in NAMES.items()])
    _, males, females, lasts = NAMES[group]
    first = rng.choice(males if rng.random() < 0.55 else females)
    last = rng.choice(lasts)
    base = f"{first}.{last}".lower().replace(" ", "").replace("-", "").replace("'", "")
    email = f"{base}@{rng.choice(EMAIL_DOMAINS)}"
    while email in _used_emails:
        email = f"{base}{rng.randint(2, 99)}@{rng.choice(EMAIL_DOMAINS)}"
    _used_emails.add(email)
    category = weighted([("Data & Analytics", 22), ("Software Development", 18), ("IT Infrastructure", 13),
                         ("Business & Projects", 8), ("Marketing & Sales", 11), ("Finance", 8), ("HR & Recruitment", 5),
                         ("Customer Service", 6), ("Operations & Logistics", 5), ("Design", 4)])
    role = rng.choice(ROLES_BY_CATEGORY[category])
    years = min(25, int(rng.expovariate(1 / 5)))
    city = rng.choice(CITIES)
    pref = rng.choice(role.modes)
    return Person(first, last, email, bahrain_phone(), city, years, rng.choice(EDUCATION), role, pref,
                  resume_text(role, years, pref, city), random_day(registered_from, registered_to, 1.3))


def resume_text(role, years, pref, city):
    """A short resume summary built from the role, the years, the preferred work mode and the city."""
    skills = rng.sample(role.skills, 3)
    duty = rng.choice(role.duties)
    industry = rng.choice(list(INDUSTRY_CATEGORIES)).lower()
    level = "Junior " if years < 2 and not role.title.startswith("Senior") else ""
    mode = {"remote": "a remote", "hybrid": "a hybrid", "onsite": "an office-based"}[pref]
    past = "During my internship I helped" if years == 0 else "In my last job I helped"
    opening = rng.choice([
        f"{level}{role.title} with {years_text(years)} of experience in {industry}.",
        f"{level}{role.title} who has spent {years_text(years)} working in {industry}.",
        f"Experienced {role.title.lower()} ({years_text(years)}) from the {industry} sector." if years >= 2 else
        f"Recent graduate looking for a first {role.title.lower()} job.",
    ])
    return (f"{opening} Skilled in {skills[0]}, {skills[1]} and {skills[2]}. "
            f"{past} {duty}. "
            f"Looking for {mode} {CATEGORY_WORDS[role.category][0]} role in or near {city}.")


# ============================================================================ agency_platform
def make_companies():
    """The agency's client companies, numbered in the order they were created."""
    rows = []
    for i, (name, industry, city, size) in enumerate(AGENCY_COMPANIES, start=1):
        created = at_time(dt.date(2024, 6, 1) + dt.timedelta(days=rng.randint(0, 200)), 8, 17)
        website = "https://www." + name.lower().replace(" ", "") + ".example.com"
        rows.append(dict(company_id=i, company_name=name, industry=industry, city=city, country="Bahrain",
                         website=website, company_size=size, created_at=created,
                         account_manager_code=f"AM-{rng.randint(100, 140)}", crm_sync_flag=rng.random() < 0.7))
    rows.sort(key=lambda r: r["created_at"])
    for new_id, r in enumerate(rows, start=1):
        r["company_id"] = new_id
    return rows


def job_description(company, title, role, city, mode, min_years):
    """The advert text of an agency job: duties, skills, years of experience and work mode."""
    duties = rng.sample(role.duties, 3)
    skills = rng.sample(role.skills, 4)
    team = CATEGORY_WORDS[role.category][1]
    mode_text = {"remote": "This is a fully remote role open to candidates anywhere in Bahrain.",
                 "hybrid": "Hybrid working: three days in the office and two days from home.",
                 "onsite": f"The role is based full-time at our office in {city}."}[mode]
    return (f"{company} is looking for a {title} to join its {team} team in {city}. "
            f"You will {duties[0]}, {duties[1]} and {duties[2]}. "
            f"Required skills: {', '.join(skills)}. Experience: {min_years}+ years. {mode_text}")


def make_jobs(companies, count=110):
    """Agency job postings (Junior and Senior titles follow the years asked for), with a few messy
    salaries."""
    jobs = []
    for _ in range(count):
        company = rng.choice(companies)
        role = rng.choice(ROLES_BY_CATEGORY[rng.choice(INDUSTRY_CATEGORIES[company["industry"]])])
        min_years = rng.choice([0, 1, 2, 2, 3, 3, 5, 5, 7])
        title = role.title
        if title.startswith("Senior"):
            min_years = max(min_years, 5)
        elif min_years >= 5:
            title = "Senior " + title
        elif min_years == 0:
            title = "Junior " + title
        mode = rng.choice(role.modes)
        city = company["city"] if mode != "remote" else rng.choice([company["city"], "Manama"])
        posted = random_day(FIRST_DAY, TODAY - dt.timedelta(days=3))
        low, high = role.salary
        lift = 1.25 if title.startswith("Senior") else 0.8 if title.startswith("Junior") else 1.0
        salary_min = round(low * lift / 50) * 50
        salary_max = round(high * lift / 50) * 50
        jobs.append(dict(job_id=0, company_id=company["company_id"], company=company, role=role, title=title,
                         job_category=role.category,
                         description=job_description(company["company_name"], title, role, city, mode, min_years),
                         location_city=city, work_mode=mode,
                         employment_type=weighted([("full-time", 80), ("contract", 10), ("part-time", 5), ("internship", 5)]),
                         salary_min=salary_min, salary_max=salary_max, currency="BHD", posted_date=posted,
                         closing_date=posted + dt.timedelta(days=rng.choice([30, 45, 60])), status="open",
                         internal_budget_code=f"BUD-{rng.randint(2025, 2026)}-{rng.randint(10, 99)}",
                         posting_fee=rng.choice([75.00, 100.00, 150.00, 200.00]), min_years=min_years))
    jobs.sort(key=lambda j: j["posted_date"])
    for new_id, j in enumerate(jobs, start=1):
        j["job_id"] = new_id
    # messy: a few salaries entered the wrong way round, a few left empty ("negotiable")
    for j in rng.sample(jobs, 4):
        j["salary_min"], j["salary_max"] = j["salary_max"], j["salary_min"]
    for j in rng.sample(jobs, 8):
        j["salary_min"] = j["salary_max"] = None
    return jobs


def make_candidates(people):
    """Agency candidates from the invented people, with messy city spellings and 6 people registered twice."""
    rows = []
    for p in people:
        city = p.city
        if rng.random() < 0.10:                                   # messy city spelling
            city = rng.choice([city.lower(), city.upper(), city + " "])
        rows.append(dict(candidate_id=0, person=p, first_name=p.first, last_name=p.last, email=p.email,
                         phone=p.phone if rng.random() > 0.08 else None, city=city, country="Bahrain",
                         years_experience=p.years, education_level=p.education if rng.random() > 0.10 else None,
                         resume_summary=p.resume, endorsement_count=0, profile_likes=0,
                         registered_at=at_time(p.registered), marketing_opt_in=rng.random() < 0.4,
                         legacy_crm_id=f"CRM{rng.randint(10000, 99999)}" if rng.random() < 0.5 else None))
    # 6 people registered a second time with the same e-mail in another letter case
    for original in rng.sample(rows, 6):
        local, domain = original["email"].split("@")
        twin = dict(original)
        twin["email"] = local.title() + "@" + domain.upper()
        twin["registered_at"] = original["registered_at"] + dt.timedelta(days=rng.randint(30, 200))
        twin["phone"] = original["phone"].replace(" ", "") if original["phone"] else bahrain_phone()
        twin["legacy_crm_id"] = None
        twin["twin_of"] = original
        rows.append(twin)
    rows.sort(key=lambda r: r["registered_at"])
    for new_id, r in enumerate(rows, start=1):
        r["candidate_id"] = new_id
    return rows


def pick_status(applied, job):
    """Status of an application, depending on how old it is and whether the job has closed."""
    age = (TODAY - applied.date()).days
    if job["closing_date"] < TODAY:
        return weighted([("rejected", 72), ("withdrawn", 14), ("interview", 6), ("screening", 5), ("offer", 3)])
    if age > 21:
        return weighted([("screening", 25), ("interview", 25), ("rejected", 30), ("withdrawn", 8), ("offer", 7), ("applied", 5)])
    return weighted([("applied", 55), ("screening", 30), ("interview", 15)])


def make_applications(candidates, jobs):
    """5 to 17 tries per job, mostly people from the same field; a closed job usually gets one hire. 15
    applications are saved twice."""
    apps = []
    active = [c for c in candidates if "twin_of" not in c]
    for job in jobs:
        last_day = min(job["closing_date"], TODAY)
        n = rng.randint(5, 17)
        same_field = [c for c in active if c["person"].role.category == job["job_category"]]
        chosen = set()
        for _ in range(n):
            pool = same_field if same_field and rng.random() < 0.7 else active
            cand = rng.choice(pool)
            if cand["candidate_id"] in chosen:
                continue
            day = job["posted_date"] + dt.timedelta(days=min(int(rng.expovariate(1 / 9)), (last_day - job["posted_date"]).days))
            applied = at_time(day)
            if cand["registered_at"] > applied:                    # cannot apply before registering
                continue
            twins = [t for t in candidates if t.get("twin_of") is cand and t["registered_at"] < applied]
            if twins and rng.random() < 0.5:                       # used the second registration
                cand_row = twins[0]
            else:
                cand_row = cand
            chosen.add(cand["candidate_id"])
            low, high = job["role"].salary
            expected = round(rng.uniform(low, high) / 25) * 25 if rng.random() > 0.2 else None
            if expected and rng.random() < 0.03:
                expected = 0                                       # messy: 0 typed instead of "unknown"
            channel = weighted(AGENCY_CHANNELS)
            if channel in MESSY_CHANNEL and rng.random() < 0.12:
                channel = rng.choice(MESSY_CHANNEL[channel])
            apps.append(dict(application_id=0, candidate=cand_row, person=cand["person"], job=job,
                             candidate_id=cand_row["candidate_id"], job_id=job["job_id"], applied_at=applied,
                             status=pick_status(applied, job), source_channel=channel, expected_salary=expected,
                             assigned_recruiter=rng.choice(RECRUITERS), last_updated=applied,
                             recruiter_quota=rng.randint(5, 20),
                             internal_notes=rng.choice([None, None, None, "Called candidate, waiting for CV update",
                                                        "Salary expectation above budget", "Strong profile, fast-track",
                                                        "Asked to reschedule", "Notice period 2 months"])))
        # a job whose closing date has passed was usually filled: exactly one hire
        job_apps = [a for a in apps if a["job"] is job]
        if job["closing_date"] < TODAY and job_apps and rng.random() < 0.65:
            rng.choice(job_apps)["status"] = "hired"
            job["status"] = "filled"
        elif job["closing_date"] < TODAY:
            job["status"] = "closed"
    for a in apps:
        steps = {"applied": 0, "screening": 3, "interview": 10, "offer": 20, "hired": 30, "rejected": 12, "withdrawn": 6}
        a["last_updated"] = max(a["applied_at"],         # never before the application itself
                                min(a["applied_at"] + dt.timedelta(days=steps[a["status"]], hours=rng.randint(1, 9)),
                                    at_time(TODAY, 8, 9)))
    # 15 applications saved twice (double click on "Apply"): same values, a few seconds apart
    for original in rng.sample(apps, 15):
        twin = dict(original)
        twin["applied_at"] = original["applied_at"] + dt.timedelta(seconds=rng.randint(4, 90))
        twin["status"] = "applied"
        twin["last_updated"] = twin["applied_at"]
        twin["is_duplicate"] = True
        apps.append(twin)
    apps.sort(key=lambda a: a["applied_at"])
    for new_id, a in enumerate(apps, start=1):
        a["application_id"] = new_id
    return apps


def make_interviews(apps):
    """Interviews that match each application's status (offers and hires get more of them)."""
    rows = []
    for a in apps:
        if a.get("is_duplicate"):
            continue
        rounds = {"interview": rng.randint(1, 2), "offer": rng.randint(2, 3), "hired": rng.randint(2, 3),
                  "rejected": 1 if rng.random() < 0.4 else 0}.get(a["status"], 0)
        when = a["applied_at"] + dt.timedelta(days=rng.randint(4, 12))
        for r in range(1, rounds + 1):
            slot = dt.datetime(when.year, when.month, when.day, rng.choice([9, 10, 11, 13, 14, 15]),
                               rng.choice([0, 30]), tzinfo=BAHRAIN)
            if a["status"] == "interview" and r == rounds:
                outcome = "pending" if slot.date() >= TODAY - dt.timedelta(days=3) else rng.choice(["passed", "pending"])
            elif a["status"] == "rejected":
                outcome = rng.choice(["failed", "failed", "no-show"])
            else:
                outcome = "passed"
            rows.append(dict(interview_id=0, application_id=a["application_id"], interview_round=r,
                             interview_type="phone" if r == 1 and rng.random() < 0.5 else rng.choice(["video", "onsite"]),
                             scheduled_at=slot, interviewer=rng.choice(INTERVIEWERS), outcome=outcome,
                             room_booking_ref=f"RM-{rng.randint(100, 450)}" if rng.random() < 0.6 else None,
                             feedback_form_url=f"https://forms.agency.example.com/f/{rng.randint(10000, 99999)}"))
            when = when + dt.timedelta(days=rng.randint(4, 10))
    rows.sort(key=lambda r: r["scheduled_at"])
    for new_id, r in enumerate(rows, start=1):
        r["interview_id"] = new_id
    return rows


def keep_interviews_before_decisions(interviews, apps):
    """An interview cannot come after its application was decided (offer, hired, rejected,
    withdrawn). Rounds were planned forward from the application date, so a few landed after the
    decision; such a round moves to the day before the decision, at the same time of day (or
    halfway between the previous step and the decision when that day is too early). This runs
    after the ids are given and uses no random numbers, so no other value changes."""
    decided = {a["application_id"]: a for a in apps if a["status"] in ("offer", "hired", "rejected", "withdrawn")}
    for app_id, a in decided.items():
        previous = a["applied_at"]
        for r in sorted((r for r in interviews if r["application_id"] == app_id), key=lambda r: r["interview_round"]):
            if r["scheduled_at"] > a["last_updated"]:
                day = a["last_updated"].astimezone(BAHRAIN).date() - dt.timedelta(days=1)
                moved = dt.datetime.combine(day, r["scheduled_at"].astimezone(BAHRAIN).timetz())
                if not previous < moved < a["last_updated"]:
                    moved = previous + (a["last_updated"] - previous) / 2
                r["scheduled_at"] = moved
            previous = r["scheduled_at"]


# ============================================================================ partner_board
def messy_company_name(name):
    """The company name as the partner board stored it: other letter case, extra spaces or a legal ending."""
    return rng.choice([name, name, name + " W.L.L.", name.upper(), name + " ", name + " Co.", name.lower(),
                       name.replace(" ", "  ", 1)])


def messy_email(email):
    """The e-mail as the partner board stored it: other letter case or extra spaces."""
    return rng.choice([email, email.upper(), " " + email, email.title(), email + " "])


def messy_full_name(first, last):
    """The full name as typed on the partner board: other letter case or order, or extra spaces."""
    return rng.choice([f"{first} {last}", f"{first} {last}".lower(), f"{last.upper()}, {first}",
                       f"{first}  {last.replace('-', ' ')}", f"{first} {last}"])


def experience_text(years):
    """Experience as free text, e.g. '3 yrs', '10+ years' or 'fresh graduate' (sometimes empty)."""
    if rng.random() < 0.08:
        return None
    if years == 0:
        return rng.choice(["fresh graduate", "0", "none"])
    if years >= 10:
        return rng.choice(["10+ years", "10+ yrs", f"{years} years"])
    return rng.choice([f"{years} years", f"{years} yrs", str(years), f"{years}+ years"])


def location_text(city):
    """The location as free text, e.g. 'Manama, Bahrain' or 'manama' (sometimes empty)."""
    if rng.random() < 0.04:
        return None
    return rng.choice([f"{city}, Bahrain", f"{city}, Bahrain", city.lower(), f"{city} - BH", f"{city},Bahrain"])


def registered_text(day):
    """The registration date as text: mostly dd/mm/yyyy, a few in ISO format."""
    if rng.random() < 0.05:
        return day.isoformat()                   # messy: a few dates in ISO format
    return day.strftime("%d/%m/%Y")


def salary_text(low, high):
    """The salary range as text in one of three styles, or 'Negotiable'."""
    if low is None or rng.random() < 0.10:
        return "Negotiable"
    low, high = sorted((low, high))
    return rng.choice([f"{low:.0f}-{high:.0f} BHD", f"BHD {low:,.0f} - {high:,.0f}", f"{low:.0f} to {high:.0f} BD"])


def remote_text(mode):
    """The remote_allowed flag as the board's users typed it: Y, yes, N, no or empty."""
    return {"remote": rng.choice(["Y", "yes", "Y"]), "hybrid": rng.choice(["Y", "N"]),
            "onsite": rng.choice(["N", "no", "", None])}[mode]


def vacancy_details(title, role, sector, city, mode, min_years):
    """The partner board's own advert text for a vacancy."""
    duties = rng.sample(role.duties, 3)
    skills = rng.sample(role.skills, 4)
    remote = "Remote work possible." if mode == "remote" else f"Office based in {city}."
    return (f"Position: {title}. Our client, a {sector.lower()} company, needs a motivated person to "
            f"{duties[0]}, {duties[1]} and {duties[2]}. Must know: {' / '.join(skills)}. "
            f"At least {min_years} years experience. {remote}")


def make_vacancies(jobs, overlap_jobs):
    """Partner vacancies: reworded copies of the agency jobs in overlap_jobs, plus 45 jobs found only on the
    board (a few of them without details)."""
    rows = []
    for job in overlap_jobs:                                      # the SAME job as on the agency platform
        title = rng.choice([job["title"], job["title"], f"{job['title']} ({job['work_mode']})",
                            job["title"].replace("Senior", "Sr."), f"{job['title']} - {job['location_city']}"])
        posted = job["posted_date"] + dt.timedelta(days=rng.randint(0, 5))
        rows.append(dict(company_name=messy_company_name(job["company"]["company_name"]),
                         company_sector=job["company"]["industry"], job_title=title,
                         job_details=vacancy_details(title, job["role"], job["company"]["industry"], job["location_city"],
                                                     job["work_mode"], job["min_years"]),
                         city=job["location_city"], remote_allowed=remote_text(job["work_mode"]),
                         salary_range=salary_text(job["salary_min"], job["salary_max"]), posted_on=posted,
                         closing_on=posted + dt.timedelta(days=rng.choice([30, 45])), agency_job=job,
                         role=job["role"], work_mode=job["work_mode"]))
    companies = [(c["company_name"], c["industry"], c["city"]) for c in
                 [j["company"] for j in jobs]] + PARTNER_ONLY_COMPANIES * 12
    for _ in range(45):                                           # jobs that exist only on the partner board
        name, sector, city = rng.choice(companies)
        role = rng.choice(ROLES_BY_CATEGORY[rng.choice(INDUSTRY_CATEGORIES[sector])])
        mode = rng.choice(role.modes)
        min_years = rng.choice([0, 1, 2, 3, 3, 5])
        title = ("Senior " if min_years >= 5 and not role.title.startswith("Senior") else "") + role.title
        posted = random_day(FIRST_DAY, TODAY - dt.timedelta(days=3))
        low, high = role.salary
        rows.append(dict(company_name=messy_company_name(name), company_sector=sector, job_title=title,
                         job_details=vacancy_details(title, role, sector, city, mode, min_years) if rng.random() > 0.05 else None,
                         city=city, remote_allowed=remote_text(mode), salary_range=salary_text(low, high),
                         posted_on=posted, closing_on=posted + dt.timedelta(days=rng.choice([30, 45, 60])),
                         agency_job=None, role=role, work_mode=mode))
    rows.sort(key=lambda r: r["posted_on"])
    for i, r in enumerate(rows, start=1):
        r["vacancy_code"] = f"VAC-{1000 + i}"
        r["board_fee"] = rng.choice([15.00, 25.00, 40.00, 60.00])
        r["featured_until"] = r["posted_on"] + dt.timedelta(days=7) if rng.random() < 0.3 else None
    return rows


def make_applicants(shared_people, own_people, register_before):
    """register_before: {e-mail: date} for people who must already be registered on that date."""
    rows = []
    for p, shared in [(p, True) for p in shared_people] + [(p, False) for p in own_people]:
        registered = p.registered + dt.timedelta(days=rng.randint(0, 120)) if shared else p.registered
        if p.email in register_before:
            registered = min(registered, register_before[p.email] - dt.timedelta(days=rng.randint(4, 25)))
        rows.append(dict(person=p, shared=shared, full_name=messy_full_name(p.first, p.last),
                         email_address=None if (not shared and rng.random() < 0.08) else messy_email(p.email),
                         mobile=None if rng.random() < 0.10 else rng.choice([p.phone, p.phone.replace("+973 ", "").replace(" ", "")]),
                         location=location_text(p.city), experience=experience_text(p.years),
                         cv_text=None if rng.random() < 0.06 else p.resume, registered=min(registered, TODAY),
                         newsletter_flag=rng.choice(["Y", "N", "N"]),
                         referral_code=rng.choice([None, None, "WELCOME10", "UNI2025", "FRIEND"])))
    rows.sort(key=lambda r: r["registered"])
    for i, r in enumerate(rows, start=1):
        r["applicant_ref"] = f"PBA-{i:05d}"
        r["registered_on"] = registered_text(r["registered"])
    return rows


def make_submissions(applicants, vacancies, cross_pairs):
    """Partner submissions: the same person applying to the same job on both platforms (cross_pairs), then
    more for every vacancy. 12 are saved twice."""
    subs = []
    by_person = {a["person"].email: a for a in applicants}
    vacancy_of_job = {v["agency_job"]["job_id"]: v for v in vacancies if v["agency_job"]}
    for app in cross_pairs:                                       # same person, same job, both platforms
        vac = vacancy_of_job[app["job"]["job_id"]]
        applicant = by_person[app["person"].email]
        when = app["applied_at"] + dt.timedelta(days=rng.randint(-3, 10), minutes=rng.randint(0, 600))
        when = max(when, at_time(vac["posted_on"]))
        subs.append(dict(applicant=applicant, vacancy=vac, submitted=min(when, at_time(TODAY, 7, 8)),
                         status=app["status"] if rng.random() < 0.6 else pick_status(when, {"closing_date": vac["closing_on"]})))
    for vac in vacancies:
        last_day = min(vac["closing_on"], TODAY)
        same_field = [a for a in applicants if a["person"].role.category == vac["role"].category]
        taken = {s["applicant"]["applicant_ref"] for s in subs if s["vacancy"] is vac}
        for _ in range(rng.randint(4, 13)):
            pool = same_field if same_field and rng.random() < 0.7 else applicants
            applicant = rng.choice(pool)
            if applicant["applicant_ref"] in taken:
                continue
            day = vac["posted_on"] + dt.timedelta(days=min(int(rng.expovariate(1 / 8)), (last_day - vac["posted_on"]).days))
            if applicant["registered"] > day:
                continue
            taken.add(applicant["applicant_ref"])
            when = at_time(day)
            subs.append(dict(applicant=applicant, vacancy=vac, submitted=when,
                             status=pick_status(when, {"closing_date": vac["closing_on"]})))
    for s in subs:
        s["stage"] = None if rng.random() < 0.03 else rng.choice(STAGE_TEXT[s["status"]])
        s["stage_updated"] = max(s["submitted"],          # never before the submission itself
                                 min(s["submitted"] + dt.timedelta(days=rng.randint(0, 25), hours=rng.randint(1, 8)),
                                     at_time(TODAY, 8, 9)))
        s["source_code"] = None if rng.random() < 0.05 else weighted([(src[0], src[5]) for src in PARTNER_SOURCES])
        s["screening_script_id"] = f"SCR-{rng.randint(100, 160)}" if rng.random() < 0.7 else None
        s["partner_commission"] = rng.choice([None, 25.00, 50.00, 75.00])
    for original in rng.sample(subs, 12):                         # saved twice, exactly the same values
        subs.append(dict(original))
    subs.sort(key=lambda s: s["submitted"])
    for i, s in enumerate(subs, start=1):
        s["submission_id"] = i
    return subs


# ============================================================================ SQL writing
def sql_value(v, local_time=False):
    """One Python value as a SQL literal. local_time=True writes a time without the +03 offset (the partner
    board stores local time)."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return f"{v:.2f}" if isinstance(v, float) else str(v)
    if isinstance(v, dt.datetime):
        if local_time:
            return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "+03'"
    if isinstance(v, dt.date):
        return f"'{v.isoformat()}'"
    return "'" + str(v).replace("'", "''") + "'"


def insert_sql(table, columns, rows, local_time=False, batch=200):
    """INSERT statements for the rows, 200 rows per statement."""
    parts = []
    for i in range(0, len(rows), batch):
        values = ",\n".join("(" + ", ".join(sql_value(r[c], local_time) for c in columns) + ")" for r in rows[i:i + batch])
        parts.append(f"insert into {table} ({', '.join(columns)}) values\n{values};\n")
    return "\n".join(parts)


def reset_identity(table, column):
    """Move an identity column past the highest sample id, so a new row gets a free id."""
    return (f"select setval(pg_get_serial_sequence('{table}', '{column}'), "
            f"(select max({column}) from {table}));\n")


HEADER = """-- =====================================================================================
-- IT8417 Job Portal - sample data for schema {schema}
-- GENERATED by sql/generate_seed_data.py (fixed random seed) - do not edit by hand.
-- {counts}
-- Safe to re-run: the tables are emptied first.
-- =====================================================================================
"""


def main():
    """Make the agency data, then the partner board copies and its own data, and write the two SQL files."""
    companies = make_companies()
    agency_people = [new_person(dt.date(2024, 9, 1), dt.date(2026, 10, 31)) for _ in range(294)]
    candidates = make_candidates(agency_people)
    jobs = make_jobs(companies)
    apps = make_applications(candidates, jobs)
    interviews = make_interviews(apps)
    keep_interviews_before_decisions(interviews, apps)

    # jobs and people that ALSO appear on the partner board
    busy_jobs = [j for j in jobs if sum(1 for a in apps if a["job"] is j and not a.get("is_duplicate")) >= 5]
    overlap_jobs = sorted(rng.sample(busy_jobs, 25), key=lambda j: j["job_id"])
    cross_pairs = []
    for job in overlap_jobs:                     # some applicants applied on both platforms
        job_apps = [a for a in apps if a["job"] is job and not a.get("is_duplicate")]
        cross_pairs += rng.sample(job_apps, min(len(job_apps), rng.choice([1, 2, 2, 3])))
    shared_people = []
    for a in cross_pairs:
        if a["person"] not in shared_people:
            shared_people.append(a["person"])
    others = [p for p in agency_people if p not in shared_people]
    shared_people += rng.sample(others, max(0, 60 - len(shared_people)))
    own_people = [new_person(dt.date(2024, 9, 1), dt.date(2026, 10, 31)) for _ in range(100)]
    register_before = {}
    for a in cross_pairs:                        # registered on the board before the cross-platform submission
        first = min(a["applied_at"].date(), a["job"]["posted_date"] + dt.timedelta(days=3))
        register_before[a["person"].email] = min(register_before.get(a["person"].email, first), first)

    vacancies = make_vacancies(jobs, overlap_jobs)
    applicants = make_applicants(shared_people, own_people, register_before)
    submissions = make_submissions(applicants, vacancies, cross_pairs)

    # Nobody can register after the last day of the sample data. A second registration is dated
    # 30-200 days after the first, so two fell after TODAY; they move to TODAY at the same time of
    # day. This runs after every random choice, so no other value changes.
    for c in candidates:
        c["registered_at"] = min(c["registered_at"],
                                 dt.datetime.combine(TODAY, c["registered_at"].astimezone(BAHRAIN).timetz()))

    # ---------------------------------------------------------------- agency_platform file
    counts = (f"{len(companies)} companies, {len(candidates)} candidates, {len(jobs)} job postings, "
              f"{len(apps)} applications, {len(interviews)} interviews")
    out = [HEADER.format(schema="agency_platform", counts=counts),
           "truncate agency_platform.interview, agency_platform.application, agency_platform.job_posting,\n"
           "         agency_platform.candidate, agency_platform.company restart identity cascade;\n",
           insert_sql("agency_platform.company", ["company_id", "company_name", "industry", "city", "country", "website",
                                                  "company_size", "created_at", "account_manager_code", "crm_sync_flag"],
                      companies),
           insert_sql("agency_platform.candidate", ["candidate_id", "first_name", "last_name", "email", "phone", "city",
                                                    "country", "years_experience", "education_level", "resume_summary",
                                                    "endorsement_count", "profile_likes", "registered_at",
                                                    "marketing_opt_in", "legacy_crm_id"], candidates),
           insert_sql("agency_platform.job_posting", ["job_id", "company_id", "title", "job_category", "description",
                                                      "location_city", "work_mode", "employment_type", "salary_min",
                                                      "salary_max", "currency", "posted_date", "closing_date", "status",
                                                      "internal_budget_code", "posting_fee"], jobs),
           insert_sql("agency_platform.application", ["application_id", "candidate_id", "job_id", "applied_at", "status",
                                                      "source_channel", "expected_salary", "assigned_recruiter",
                                                      "last_updated", "recruiter_quota", "internal_notes"], apps),
           insert_sql("agency_platform.interview", ["interview_id", "application_id", "interview_round", "interview_type",
                                                    "scheduled_at", "interviewer", "outcome", "room_booking_ref",
                                                    "feedback_form_url"], interviews),
           "-- let new rows continue after the highest sample id\n",
           reset_identity("agency_platform.company", "company_id"),
           reset_identity("agency_platform.candidate", "candidate_id"),
           reset_identity("agency_platform.job_posting", "job_id"),
           reset_identity("agency_platform.application", "application_id"),
           reset_identity("agency_platform.interview", "interview_id")]
    (HERE / "03_seed_agency_platform.sql").write_text("\n".join(out), encoding="utf-8")

    # ---------------------------------------------------------------- partner_board file
    sources = [dict(source_code=s[0], source_label=s[1], source_type=s[2], monthly_fee=s[3], contact_email=s[4])
               for s in PARTNER_SOURCES]
    for s in submissions:
        s.update(applicant_ref=s["applicant"]["applicant_ref"], vacancy_code=s["vacancy"]["vacancy_code"],
                 submitted_on=s["submitted"], stage_updated_on=s["stage_updated"])
    counts = (f"{len(sources)} referral sources, {len(applicants)} applicants, {len(vacancies)} vacancies, "
              f"{len(submissions)} submissions")
    out = [HEADER.format(schema="partner_board", counts=counts),
           "truncate partner_board.submission, partner_board.vacancy, partner_board.applicant,\n"
           "         partner_board.referral_source restart identity cascade;\n",
           insert_sql("partner_board.referral_source", ["source_code", "source_label", "source_type", "monthly_fee",
                                                        "contact_email"], sources),
           insert_sql("partner_board.applicant", ["applicant_ref", "full_name", "email_address", "mobile", "location",
                                                  "experience", "cv_text", "registered_on", "newsletter_flag",
                                                  "referral_code"], applicants),
           insert_sql("partner_board.vacancy", ["vacancy_code", "company_name", "company_sector", "job_title",
                                                "job_details", "city", "remote_allowed", "salary_range", "posted_on",
                                                "closing_on", "board_fee", "featured_until"], vacancies),
           insert_sql("partner_board.submission", ["submission_id", "applicant_ref", "vacancy_code", "source_code",
                                                   "submitted_on", "stage", "stage_updated_on", "screening_script_id",
                                                   "partner_commission"], submissions, local_time=True),
           "-- let new rows continue after the highest sample id\n",
           reset_identity("partner_board.submission", "submission_id")]
    (HERE / "04_seed_partner_board.sql").write_text("\n".join(out), encoding="utf-8")

    cross_people = {a["person"].email for a in cross_pairs}
    print(f"agency_platform: companies {len(companies)}, candidates {len(candidates)} (6 registered twice), jobs {len(jobs)}, "
          f"applications {len(apps)} (15 saved twice), interviews {len(interviews)}")
    print(f"partner_board:   sources {len(sources)}, applicants {len(applicants)} ({len(shared_people)} also agency "
          f"candidates), vacancies {len(vacancies)} ({len(overlap_jobs)} also agency jobs), "
          f"submissions {len(submissions)} (12 saved twice)")
    print(f"same person + same job on both platforms: {len(cross_pairs)} ({len(cross_people)} people)")


if __name__ == "__main__":
    main()
