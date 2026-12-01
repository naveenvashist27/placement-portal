"""Idempotent synthetic demo data seeder for IIPS DAVV Placement Intelligence Portal.

Run: cd backend && .venv\\Scripts\\python.exe -m scripts.seed_demo_data
Safe to run multiple times; preserves all existing records and never overwrites .env.
All seeded records are synthetic demonstration data.
"""

import asyncio
import json
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app import models  # noqa: F401
from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash
from app.models.audit import AuditLog
from app.models.company import Company, CompanyRole, CompanyYear
from app.models.content import (
    Event,
    InterviewExperience,
    InterviewQuestion,
    InterviewRound,
    Notification,
    QuestionSubmission,
    Registration,
    RegistrationForm,
    Topic,
)
from app.models.enums import (
    ApplicationStatus,
    Difficulty,
    EventStatus,
    ExperienceStatus,
    FormStatus,
    PlacementStatus,
    QuestionSubmissionStatus,
    UserRole,
    UserStatus,
)
from app.models.placement import PlacementRecord
from app.models.user import ApprovalRequest, StudentProfile, User
from app.utils.text_normalize import normalize_question_text

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Ananya", "Ankit", "Anushka", "Arjun", "Aryan", "Ayush", "Bhavna",
    "Chetan", "Deepak", "Devansh", "Divya", "Gaurav", "Harsh", "Harshita", "Ishaan", "Jatin", "Kajal",
    "Kartik", "Khushi", "Kriti", "Lakshya", "Manish", "Megha", "Mohit", "Muskan", "Naman", "Nandini",
    "Nikhil", "Nisha", "Palak", "Piyush", "Pooja", "Prachi", "Pranav", "Priya", "Rahul", "Rashi",
    "Rishabh", "Riya", "Rohan", "Rohit", "Sakshi", "Samarth", "Sanya", "Shreya", "Siddharth", "Simran",
    "Sneha", "Tanvi", "Tushar", "Udit", "Vaibhav", "Vanshika", "Varun", "Vedant", "Vikas", "Yash",
]
LAST_NAMES = [
    "Sharma", "Verma", "Joshi", "Patel", "Gupta", "Tiwari", "Agrawal", "Mishra", "Dubey", "Shukla",
    "Saxena", "Chouhan", "Rathore", "Solanki", "Jain", "Kulkarni", "Deshmukh", "Pandey", "Trivedi", "Bhatt",
]
COURSES = [
    ("M.Tech (IT)", "Information Technology", "2022-2027", 2027, 7),
    ("MCA", "Computer Applications", "2024-2026", 2026, 5),
    ("MBA (MS)", "Management Science", "2023-2027", 2027, 7),
    ("B.Com (Hons)", "Commerce", "2023-2026", 2026, 6),
]

COMPANIES_DATA = [
    ("TCS", "IT Services & Consulting", "https://www.tcs.com", "Campus Hiring Desk · careers@tcs.example", "Tata Consultancy Services – Ninja, Digital & Prime campus recruitment."),
    ("Infosys", "IT Services & Consulting", "https://www.infosys.com", "InfyTQ Team · campus@infosys.example", "Global leader in next-generation digital services and consulting."),
    ("Wipro", "IT Services", "https://www.wipro.com", "Wipro Campus · talent@wipro.example", "Technology services and consulting company hiring engineering & MCA graduates."),
    ("Accenture", "Consulting & Technology", "https://www.accenture.com", "Accenture Early Careers · hr@accenture.example", "Global professional services company with leading digital capabilities."),
    ("Cognizant", "IT Services", "https://www.cognizant.com", "GenC Recruitment · genc@cognizant.example", "Multinational IT services and consulting firm."),
    ("Capgemini", "Consulting & Engineering", "https://www.capgemini.com", "Campus Connect · campus@capgemini.example", "Global leader in partnering with companies to transform business through technology."),
    ("Deloitte", "Audit & Advisory", "https://www2.deloitte.com", "Deloitte USI · usi@deloitte.example", "Consulting, risk advisory, and technology analyst roles."),
    ("Persistent Systems", "Software Engineering", "https://www.persistent.com", "Campus Hiring · hiring@persistent.example", "Digital engineering and enterprise modernization partner."),
    ("Zoho", "SaaS & Product", "https://www.zoho.com", "Zoho University · jobs@zoho.example", "Product-first software company building cloud business applications."),
    ("Yash Technologies", "IT Services (Indore)", "https://www.yash.com", "Indore Campus Team · hr@yash.example", "Indore-headquartered global technology services and SAP partner."),
    ("Impetus Technologies", "Big Data & Cloud (Indore)", "https://www.impetus.com", "Talent Acquisition · indore@impetus.example", "Data engineering, cloud, and AI-focused software company in Indore."),
    ("Tech Mahindra", "IT & Telecom", "https://www.techmahindra.com", "Campus Team · campus@techm.example", "Digital transformation, consulting, and business re-engineering."),
    ("LTIMindtree", "IT Services", "https://www.ltimindtree.com", "Grad Hiring · grads@ltimindtree.example", "Global technology consulting and digital solutions company."),
    ("HCLTech", "IT Services", "https://www.hcltech.com", "HCL Early Career · careers@hcl.example", "Global technology company delivering digital, engineering, and cloud solutions."),
]

TOPICS_DATA = [
    ("Data Structures & Algorithms", "Arrays, trees, graphs, dynamic programming, sorting and searching."),
    ("Database Management (DBMS)", "SQL queries, normalization, indexing, ACID properties, transactions."),
    ("Operating Systems", "Processes, threads, scheduling, deadlocks, virtual memory."),
    ("Computer Networks", "TCP/IP, HTTP/HTTPS, DNS, OSI model, routing."),
    ("Object-Oriented Programming", "Encapsulation, inheritance, polymorphism, design patterns."),
    ("System Design", "Scalability, caching, load balancing, database sharding."),
    ("Aptitude & Reasoning", "Quantitative aptitude, logical reasoning, probability."),
    ("HR & Behavioral", "Leadership, teamwork, conflict resolution, career goals."),
]

QUESTIONS_DATA = [
    ("Reverse a linked list iteratively and recursively.", "Technical Round 1", Difficulty.EASY, 0),
    ("Detect a cycle in a singly linked list using Floyd's algorithm.", "Technical Round 1", Difficulty.MEDIUM, 0),
    ("Find the kth largest element in an unsorted array.", "Technical Round 1", Difficulty.MEDIUM, 0),
    ("Implement an LRU Cache with O(1) get and put.", "Technical Round 2", Difficulty.HARD, 0),
    ("Check if a binary tree is height-balanced.", "Technical Round 1", Difficulty.MEDIUM, 0),
    ("Merge two sorted arrays without extra space.", "Online Assessment", Difficulty.MEDIUM, 0),
    ("Find the longest substring without repeating characters.", "Online Assessment", Difficulty.MEDIUM, 0),
    ("Level order traversal of a binary tree.", "Technical Round 1", Difficulty.EASY, 0),
    ("Find the lowest common ancestor of two nodes in a BST.", "Technical Round 2", Difficulty.MEDIUM, 0),
    ("Explain Kadane's algorithm for maximum subarray sum.", "Technical Round 1", Difficulty.EASY, 0),
    ("Write an SQL query to find the second highest salary.", "Technical Round 1", Difficulty.EASY, 1),
    ("Explain 1NF, 2NF, 3NF, and BCNF with examples.", "Technical Round 1", Difficulty.MEDIUM, 1),
    ("What are ACID properties in a database transaction?", "Technical Round 1", Difficulty.EASY, 1),
    ("Difference between clustered and non-clustered indexes.", "Technical Round 2", Difficulty.MEDIUM, 1),
    ("Difference between DELETE, TRUNCATE, and DROP in SQL.", "Technical Round 1", Difficulty.EASY, 1),
    ("What is a deadlock and what are Coffman's four conditions?", "Technical Round 1", Difficulty.MEDIUM, 2),
    ("Difference between process and thread.", "Technical Round 1", Difficulty.EASY, 2),
    ("Explain virtual memory and page replacement algorithms (LRU, FIFO).", "Technical Round 2", Difficulty.MEDIUM, 2),
    ("What is a semaphore vs a mutex?", "Technical Round 2", Difficulty.MEDIUM, 2),
    ("Explain CPU scheduling algorithms: FCFS, SJF, Round Robin.", "Technical Round 1", Difficulty.EASY, 2),
    ("Explain the 7 layers of the OSI model and their protocols.", "Technical Round 1", Difficulty.EASY, 3),
    ("What happens when you type a URL in the browser?", "Technical Round 2", Difficulty.MEDIUM, 3),
    ("Explain TCP 3-way handshake and difference from UDP.", "Technical Round 1", Difficulty.EASY, 3),
    ("What is the difference between HTTP and HTTPS (TLS)?", "Technical Round 1", Difficulty.EASY, 3),
    ("Explain DNS resolution step by step.", "Technical Round 2", Difficulty.MEDIUM, 3),
    ("Explain the four pillars of OOP with real-world examples.", "Technical Round 1", Difficulty.EASY, 4),
    ("Difference between abstract class and interface.", "Technical Round 1", Difficulty.EASY, 4),
    ("Explain method overloading vs method overriding.", "Technical Round 1", Difficulty.EASY, 4),
    ("Implement Singleton pattern in a thread-safe way.", "Technical Round 2", Difficulty.MEDIUM, 4),
    ("What is SOLID principles in software design?", "Technical Round 2", Difficulty.MEDIUM, 4),
    ("Design a URL shortener like bit.ly.", "System Design", Difficulty.MEDIUM, 5),
    ("How does consistent hashing work in distributed caches?", "System Design", Difficulty.HARD, 5),
    ("Vertical scaling vs horizontal scaling trade-offs.", "Technical Round 2", Difficulty.EASY, 5),
    ("How would you design a notification service for a college portal?", "System Design", Difficulty.MEDIUM, 5),
    ("What is a load balancer and common routing strategies?", "System Design", Difficulty.EASY, 5),
    ("Two trains moving in opposite directions: relative speed problem.", "Aptitude Test", Difficulty.EASY, 6),
    ("Probability of drawing two aces from a standard 52-card deck.", "Aptitude Test", Difficulty.MEDIUM, 6),
    ("Work and time: A and B complete a task together in 12 days.", "Aptitude Test", Difficulty.EASY, 6),
    ("Permutations of the word PLACEMENT with vowels together.", "Aptitude Test", Difficulty.MEDIUM, 6),
    ("Tell me about yourself and your Semester VII project.", "HR Round", Difficulty.EASY, 7),
    ("Describe a time you resolved a conflict in a team.", "HR Round", Difficulty.EASY, 7),
    ("Why do you want to join our company?", "HR Round", Difficulty.EASY, 7),
    ("Where do you see yourself in the next 3 years?", "HR Round", Difficulty.EASY, 7),
    ("What is your biggest technical failure and what did you learn?", "HR Round", Difficulty.MEDIUM, 7),
    ("Are you comfortable relocating or working in rotational shifts?", "HR Round", Difficulty.EASY, 7),
]


async def seed() -> None:
    rng = random.Random(42)
    now = datetime.now(timezone.utc)
    pw_hash = get_password_hash("Demo@12345")

    async with AsyncSessionLocal() as db:
        # Locate or create reviewer staff
        tpo = (await db.execute(select(User).where(User.role == UserRole.TPO))).scalars().first()
        pcell = (await db.execute(select(User).where(User.role == UserRole.PCELL_MEMBER, User.status == UserStatus.ACTIVE))).scalars().first()
        reviewer_id = (pcell or tpo).id if (pcell or tpo) else None

        # 1. Seed 85 synthetic students
        students: list[User] = []
        for i in range(1, 86):
            email = f"student{i:02d}@demo.iips.edu.in"
            existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if existing:
                students.append(existing)
                continue

            fn = FIRST_NAMES[(i - 1) % len(FIRST_NAMES)]
            ln = LAST_NAMES[(i * 3) % len(LAST_NAMES)]
            course, branch, batch, grad_yr, sem = COURSES[(i - 1) % len(COURSES)]
            if i <= 73:
                status = UserStatus.ACTIVE
            elif i <= 81:
                status = UserStatus.PENDING
            else:
                status = UserStatus.REJECTED

            u = User(
                email=email,
                hashed_password=pw_hash,
                full_name=f"{fn} {ln}",
                role=UserRole.STUDENT,
                status=status,
            )
            db.add(u)
            await db.flush()

            cgpa = round(6.4 + (i % 30) * 0.1, 2)
            has_atkt = (i % 13 == 0)
            db.add(
                StudentProfile(
                    user_id=u.id,
                    course=course,
                    batch=batch,
                    branch=branch,
                    graduation_year=grad_yr,
                    roll_number=f"IT-2K23-{100 + i}",
                    phone=f"98{70000000 + i * 12345}"[:10],
                    cgpa=cgpa,
                    tenth_percentage=round(72.0 + (i % 24), 1),
                    twelfth_percentage=round(70.0 + (i % 25), 1),
                    has_atkt=has_atkt,
                    atkt_count=1 if has_atkt else 0,
                    current_semester=sem,
                    city="Indore",
                    bio=f"Final-year {course} student at IIPS DAVV interested in software engineering and analytics.",
                )
            )
            db.add(
                ApprovalRequest(
                    user_id=u.id,
                    requested_role=UserRole.STUDENT,
                    status=status,
                    reviewed_by_id=reviewer_id if status != UserStatus.PENDING else None,
                    review_note="Verified enrollment" if status == UserStatus.ACTIVE else ("Incomplete academic details" if status == UserStatus.REJECTED else None),
                )
            )
            students.append(u)

        active_students = [s for s in students if s.status == UserStatus.ACTIVE]

        # 2. Seed 14 companies + visit years + roles
        companies: list[Company] = []
        roles_by_company: dict[int, list[tuple[CompanyYear, CompanyRole]]] = {}
        role_templates = [
            ("Software Engineer", "CGPA >= 7.0, No active ATKT", "Online Test -> 2 Technical Rounds -> HR"),
            ("Associate Analyst", "CGPA >= 6.5, All branches eligible", "Aptitude -> Case Study -> HR"),
        ]
        for idx, (name, ind, web, hr, desc) in enumerate(COMPANIES_DATA):
            comp = (await db.execute(select(Company).where(Company.name == name))).scalar_one_or_none()
            if not comp:
                comp = Company(name=name, industry=ind, website=web, hr_contact=hr, description=desc, is_active=True)
                db.add(comp)
                await db.flush()
            companies.append(comp)
            roles_by_company[comp.id] = []

            for yr in (2025, 2026):
                cy = (
                    await db.execute(select(CompanyYear).where(CompanyYear.company_id == comp.id, CompanyYear.visit_year == yr))
                ).scalar_one_or_none()
                if not cy:
                    cy = CompanyYear(company_id=comp.id, visit_year=yr, notes=f"Campus recruitment {yr}")
                    db.add(cy)
                    await db.flush()
                for r_title, r_elig, r_sel in role_templates[: (2 if idx % 2 == 0 else 1)]:
                    cr = (
                        await db.execute(select(CompanyRole).where(CompanyRole.company_year_id == cy.id, CompanyRole.title == r_title))
                    ).scalar_one_or_none()
                    if not cr:
                        cr = CompanyRole(company_year_id=cy.id, title=r_title, eligibility=r_elig, selection_info=r_sel)
                        db.add(cr)
                        await db.flush()
                    roles_by_company[comp.id].append((cy, cr))

        # 3. Seed 16 placement drives (RegistrationForm)
        forms: list[RegistrationForm] = []
        creator_id = reviewer_id or active_students[0].id
        for idx in range(16):
            comp = companies[idx % len(companies)]
            _, cr = roles_by_company[comp.id][-1]
            title = f"{comp.name} {cr.title} Drive 2026"
            existing_form = (await db.execute(select(RegistrationForm).where(RegistrationForm.title == title))).scalar_one_or_none()
            if existing_form:
                forms.append(existing_form)
                continue

            if idx < 10:
                status = FormStatus.OPEN
                deadline = now + timedelta(days=5 + idx * 2)
            elif idx < 14:
                status = FormStatus.CLOSED
                deadline = now - timedelta(days=3 + idx)
            else:
                status = FormStatus.DRAFT
                deadline = now + timedelta(days=20)

            elig = {
                "min_cgpa": 6.5 if idx % 3 == 0 else 7.0,
                "no_atkt": True,
                "courses": ["M.Tech (IT)", "MCA", "MBA (MS)"],
                "passing_years": [2026, 2027],
            }
            fields = [
                {"key": "roll_number", "label": "Roll Number", "type": "text", "required": True, "profile_key": "roll_number", "options": []},
                {"key": "cgpa", "label": "Current CGPA", "type": "number", "required": True, "profile_key": "cgpa", "options": []},
                {"key": "preferred_location", "label": "Preferred Job Location", "type": "select", "required": True, "profile_key": None, "options": ["Indore", "Pune", "Bengaluru", "Hyderabad"]},
            ]
            form = RegistrationForm(
                title=title,
                description=f"Official campus placement drive for {comp.name} ({cr.title}). Package: {4.5 + (idx % 6) * 1.5:.1f} LPA. Location: Indore / Pune / Bengaluru.",
                company_id=comp.id,
                role_id=cr.id,
                registration_deadline=deadline,
                form_fields_json=json.dumps(fields),
                eligibility_json=json.dumps(elig),
                status=status,
                created_by_id=creator_id,
            )
            db.add(form)
            await db.flush()
            forms.append(form)

        # 4. Seed ~120 applications across drives
        statuses_pool = [
            ApplicationStatus.APPLIED,
            ApplicationStatus.APPLIED,
            ApplicationStatus.SHORTLISTED,
            ApplicationStatus.INTERVIEW_SCHEDULED,
            ApplicationStatus.SELECTED,
            ApplicationStatus.REJECTED,
        ]
        for f_idx, form in enumerate(forms[:14]):
            for s_offset in range(9):
                stu = active_students[(f_idx * 5 + s_offset) % len(active_students)]
                exists_reg = (
                    await db.execute(select(Registration.id).where(Registration.form_id == form.id, Registration.student_id == stu.id))
                ).scalar_one_or_none()
                if exists_reg:
                    continue
                st = statuses_pool[(f_idx + s_offset) % len(statuses_pool)]
                interview_at = (now + timedelta(days=2 + s_offset)) if st == ApplicationStatus.INTERVIEW_SCHEDULED else None
                interview_details = "IIPS Auditorium / Seminar Hall 2" if st == ApplicationStatus.INTERVIEW_SCHEDULED else None
                db.add(
                    Registration(
                        form_id=form.id,
                        student_id=stu.id,
                        responses_json=json.dumps({"preferred_location": ["Indore", "Pune", "Bengaluru"][s_offset % 3]}),
                        status=st,
                        review_note="Shortlisted based on academic criteria" if st != ApplicationStatus.APPLIED else None,
                        interview_at=interview_at,
                        interview_details=interview_details,
                    )
                )

        # 5. Seed 36 synthetic PlacementRecords
        for p_idx in range(36):
            stu = active_students[p_idx % len(active_students)]
            comp = companies[p_idx % len(companies)]
            cy, cr = roles_by_company[comp.id][-1]
            dup = (
                await db.execute(
                    select(PlacementRecord.id).where(
                        PlacementRecord.student_id == stu.id,
                        PlacementRecord.company_year_id == cy.id,
                        PlacementRecord.role_id == cr.id,
                    )
                )
            ).scalar_one_or_none()
            if dup:
                continue
            pkg = Decimal(str(round(3.8 + (p_idx % 9) * 1.35, 2)))
            p_status = [PlacementStatus.OFFERED, PlacementStatus.ACCEPTED, PlacementStatus.JOINED, PlacementStatus.ACCEPTED][p_idx % 4]
            db.add(
                PlacementRecord(
                    student_id=stu.id,
                    company_id=comp.id,
                    company_year_id=cy.id,
                    role_id=cr.id,
                    package_lpa=pkg,
                    placement_type="Full-Time",
                    placement_status=p_status,
                )
            )

        # 6. Seed 18 Interview Experiences + Rounds
        existing_exp_count = await db.scalar(select(func.count()).select_from(InterviewExperience)) or 0
        if existing_exp_count < 15:
            diffs = [Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD]
            for e_idx in range(18 - existing_exp_count):
                stu = active_students[(e_idx * 3) % len(active_students)]
                comp = companies[e_idx % len(companies)]
                cy, cr = roles_by_company[comp.id][-1]
                exp_status = ExperienceStatus.APPROVED if e_idx < 15 else ExperienceStatus.PENDING
                exp = InterviewExperience(
                    student_id=stu.id,
                    company_id=comp.id,
                    company_year_id=cy.id,
                    role_id=cr.id,
                    overall_experience=f"Synthetic demo interview experience for {comp.name} ({cr.title}). The process included an online coding/aptitude round followed by technical and HR interviews focusing on CS fundamentals and project architecture.",
                    preparation_advice="Focus on DSA, SQL joins, OS/DBMS basics, and be ready to explain your Semester VII project clearly.",
                    difficulty=diffs[e_idx % 3],
                    selection_outcome="Selected" if e_idx % 3 != 2 else "Waitlisted",
                    status=exp_status,
                    reviewer_id=reviewer_id if exp_status == ExperienceStatus.APPROVED else None,
                )
                db.add(exp)
                await db.flush()
                db.add_all([
                    InterviewRound(experience_id=exp.id, round_number=1, round_type="Online Assessment", description="Aptitude MCQs and 2 coding problems on arrays/strings.", difficulty=Difficulty.MEDIUM),
                    InterviewRound(experience_id=exp.id, round_number=2, round_type="Technical Interview", description="Deep dive into DBMS normalization, OOP, and project architecture.", difficulty=diffs[e_idx % 3]),
                    InterviewRound(experience_id=exp.id, round_number=3, round_type="HR Round", description="Behavioral questions, teamwork, and location preference.", difficulty=Difficulty.EASY),
                ])

        # 7. Seed Topics, 45 Interview Questions & 10 Question Submissions
        topics: list[Topic] = []
        for t_name, t_desc in TOPICS_DATA:
            top = (await db.execute(select(Topic).where(Topic.name == t_name))).scalar_one_or_none()
            if not top:
                top = Topic(name=t_name, description=t_desc)
                db.add(top)
                await db.flush()
            topics.append(top)

        canon_questions: list[InterviewQuestion] = []
        for q_idx, (q_text, r_label, diff, t_idx) in enumerate(QUESTIONS_DATA):
            norm = normalize_question_text(q_text)
            qobj = (await db.execute(select(InterviewQuestion).where(InterviewQuestion.normalized_text == norm))).scalar_one_or_none()
            if not qobj:
                comp = companies[q_idx % len(companies)]
                cy, cr = roles_by_company[comp.id][-1]
                qobj = InterviewQuestion(
                    company_id=comp.id,
                    company_year_id=cy.id,
                    role_id=cr.id,
                    round_label=r_label,
                    question_text=q_text,
                    normalized_text=norm,
                    topic_id=topics[t_idx].id,
                    difficulty=diff,
                    frequency=1 + (q_idx % 5),
                    is_public=True,
                )
                db.add(qobj)
                await db.flush()
            canon_questions.append(qobj)

        existing_sub_count = await db.scalar(select(func.count()).select_from(QuestionSubmission)) or 0
        if existing_sub_count < 8:
            for s_idx in range(8 - existing_sub_count):
                stu = active_students[s_idx]
                q_ref = canon_questions[s_idx]
                is_dup = s_idx % 3 == 0
                db.add(
                    QuestionSubmission(
                        student_id=stu.id,
                        submitted_text=q_ref.question_text if is_dup else f"Explain how indexing improves query performance in PostgreSQL (sample {s_idx + 1}).",
                        normalized_text=q_ref.normalized_text if is_dup else normalize_question_text(f"explain how indexing improves query performance in postgresql sample {s_idx + 1}"),
                        status=QuestionSubmissionStatus.DUPLICATE if is_dup else QuestionSubmissionStatus.PENDING,
                        canonical_question_id=q_ref.id if is_dup else None,
                        company_id=q_ref.company_id,
                        topic_id=topics[1].id,
                        difficulty=Difficulty.MEDIUM,
                    )
                )

        # 8. Seed 9 Career Events
        events_seed = [
            ("Pre-Placement Talk: TCS Digital & Prime", "Overview of hiring tracks, CTC structure, and eligibility.", 4, EventStatus.PUBLISHED),
            ("Resume Review & ATS Optimization Clinic", "Hands-on session by PCELL mentors on structuring technical resumes.", 7, EventStatus.PUBLISHED),
            ("Mock Technical Interview Marathon", "1-on-1 mock interviews covering DSA, DBMS, and OS.", 10, EventStatus.PUBLISHED),
            ("System Design Bootcamp for Final Year", "Scalability fundamentals, caching, and API design patterns.", 14, EventStatus.PUBLISHED),
            ("Infosys InfyTQ Preparation Workshop", "Practice problems and previous-year coding patterns.", 18, EventStatus.PUBLISHED),
            ("HR & Behavioral Interview Etiquette", "Preparing STAR-format answers and group discussion tips.", 22, EventStatus.PUBLISHED),
            ("Campus Coding Challenge — Round 1", "Timed 90-minute DSA assessment on arrays, trees, and DP.", -4, EventStatus.PUBLISHED),
            ("Alumni Panel: Cracking Product Companies", "Q&A with IIPS DAVV alumni at Zoho and Persistent.", -9, EventStatus.CLOSED),
            ("Spring Placement Orientation 2027", "Draft orientation schedule for upcoming batch.", 30, EventStatus.DRAFT),
        ]
        for idx, (ev_title, ev_desc, day_off, ev_status) in enumerate(events_seed):
            ev = (await db.execute(select(Event).where(Event.title == ev_title))).scalar_one_or_none()
            if not ev:
                db.add(
                    Event(
                        title=ev_title,
                        description=ev_desc,
                        company_id=companies[idx % len(companies)].id if idx < 5 else None,
                        registration_deadline=now + timedelta(days=day_off),
                        status=ev_status,
                        created_by_id=creator_id,
                    )
                )

        # 9. Ensure demo student has sample notifications & TPO has audit logs
        demo_student = (await db.execute(select(User).where(User.email == "student@college.demo"))).scalar_one_or_none()
        if demo_student:
            notif_count = await db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == demo_student.id)) or 0
            if notif_count == 0:
                db.add_all([
                    Notification(user_id=demo_student.id, title="New Placement Drive Open", message="TCS Software Engineer Drive 2026 is now open for eligible students.", notification_type="DEADLINE"),
                    Notification(user_id=demo_student.id, title="Mock Interview Schedule", message="Mock Technical Interview Marathon is scheduled at IIPS Auditorium.", notification_type="INFO"),
                ])

        audit_count = await db.scalar(select(func.count()).select_from(AuditLog)) or 0
        if audit_count < 5 and tpo:
            db.add_all([
                AuditLog(actor_id=tpo.id, actor_role=UserRole.TPO, action="SEED_DEMO_PORTAL", entity_type="system", details="Synthetic demonstration dataset initialized"),
                AuditLog(actor_id=tpo.id, actor_role=UserRole.TPO, action="APPROVE_STUDENT_BATCH", entity_type="user", details="Approved verified IIPS DAVV student batch"),
                AuditLog(actor_id=tpo.id, actor_role=UserRole.TPO, action="PUBLISH_DRIVE", entity_type="registration_form", details="Published TCS Software Engineer Drive 2026"),
            ])

        await db.commit()
        print("Synthetic demo data seeded successfully.")


if __name__ == "__main__":
    asyncio.run(seed())
