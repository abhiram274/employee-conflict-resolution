import os
from pathlib import Path

SAMPLE_POLICY_TEXT = """
ACME ENTERPRISE HR POLICIES & CODE OF WORKPLACE CONDUCT
Version: 1.0 (2026 Edition)
Effective Date: January 1, 2026

1.1 Equal Opportunity & Anti-Discrimination
Acme Enterprise provides equal employment opportunity to all employees and applicants without regard to race, color, religion, sex, sexual orientation, gender identity, national origin, age, disability, or genetic information. Any adverse employment decision—including hiring, promotion, salary determination, task assignment, or termination—based on a protected characteristic is strictly illegal, constitutes gross misconduct, and is subject to immediate disciplinary and corrective action.

1.2 Workplace Harassment & Hostile Environment
Acme Enterprise enforces a zero-tolerance standard against harassment in any form. Harassment includes unwelcome verbal conduct, derogatory comments, slurs, offensive jokes, intimidating gestures, physical posturing, or display of offensive imagery. A hostile work environment is created when such behavior unreasonably interferes with an employee's work performance or creates an intimidating, hostile, or offensive working atmosphere. Reports will trigger an immediate HR investigation.

1.3 Sexual Harassment & Non-Fraternization
Sexual harassment comprises unwelcome sexual advances, requests for sexual favors, inappropriate physical contact, sexually explicit communications, or propositions made under explicit or implied employment conditionality (quid pro quo). Consensual romantic relationships between direct managers and subordinate team members must be formally disclosed to HR to reassign reporting lines and avoid conflicts of interest.

1.4 Whistleblower Protection & Non-Retaliation
Employees who report suspected fraud, unlawful behavior, ethical breaches, or safety violations in good faith are protected under company whistleblower rules. Any act of retaliation—including termination, demotion, pay reduction, unfavorable shift reassignment, exclusion from project meetings, or hostility—against a reporting employee will result in immediate termination of the retaliating party.

2.1 Workplace Bullying & Psychological Harassment
Workplace bullying involves persistent, malicious behavior intended to demean, humiliate, or undermine an individual or group. Examples include screaming, public ridicule, deliberate social isolation, assigning impossible deadlines solely designed to manufacture failure, or withholding critical operational information. Bullying is an actionable breach of conduct subject to formal grievance.

2.2 Physical Safety & Threats of Violence
The company maintains an absolute zero-tolerance policy towards physical violence, brandishing weapons, stalking, or credible threats of physical harm. Any employee engaging in physical altercations or expressing credible intent to inflict physical injury will be immediately escorted off premises, placed on unpaid suspension, and reported to law enforcement.

3.1 Working Hours, Overtime & Rest Periods
Standard operational hours are 40 hours per week for full-time employees. Non-exempt employees are legally entitled to 1.5 times their regular hourly rate for all hours worked in excess of 40 hours within a single workweek. Mandatory unpaid overtime, off-the-clock work demands, or tampering with timesheets by supervisors is strictly prohibited and constitutes an actionable labor violation.

3.2 Paid Time Off (PTO) & Leave Accrual
Full-time personnel accrue paid vacation, personal, and sick time as outlined in their offer letters. Managers must review and approve leave requests within 3 business days. Approved PTO cannot be arbitrarily cancelled by management within 14 days of the start date without executive HR clearance and full reimbursement of non-refundable employee travel expenses.

3.3 Medical & Parental Leave (FMLA/Maternity/Paternity)
Employees with at least 12 months of service are eligible for up to 12 weeks of job-protected medical and family leave for childbirth, adoption, or serious personal health conditions. During authorized leave, health benefits are preserved, and employees are guaranteed reinstatement to their exact position or an equivalent role without penalty to tenure or seniority.

4.1 Remote & Hybrid Work Expectations
Hybrid and remote team members are expected to be available for synchronous collaboration during core operating hours (10:00 AM to 4:00 PM local time). Remote employees must maintain a distraction-free home workspace and uphold data privacy standards. Denial of hybrid work eligibility cannot be used punitively without documented performance justification.

4.2 Expense Reimbursement & Travel Policy
All reasonable, business-related travel, meal, software, and hardware expenses incurred during authorized company duties will be reimbursed within 14 business days of receipt submission. Submitting fabricated, inflated, or unauthorized personal expense claims constitutes financial fraud and grounds for summary termination.

5.1 Conflicts of Interest & Moonlighting
Employees must not engage in outside commercial activities, consulting, or moonlighting that directly compete with Acme Enterprise or interfere with regular duties. Any secondary employment or advisory engagements must be disclosed in writing to the Chief Compliance Officer.

5.2 Confidentiality & Intellectual Property
All source code, algorithm designs, trade secrets, client rosters, and financial records generated during employment belong exclusively to Acme Enterprise under work-for-hire doctrine. Unauthorized distribution or exfiltration of proprietary data to competitors or third parties is subject to civil litigation and criminal referral.

6.1 Performance Improvement Plans (PIP) & Due Process
Before termination for chronic performance issues, non-probationary employees must be placed on a formal Performance Improvement Plan (PIP) lasting no fewer than 30 calendar days. The PIP must define specific, quantifiable targets and include documented weekly progress reviews. Immediate termination without due process or severance is restricted exclusively to gross misconduct.

6.2 Disciplinary Actions & Right of Appeal
Disciplinary escalation follows four standardized tiers: verbal warning, written warning, final written warning, and termination. Employees have the absolute right to submit a formal written appeal against any written disciplinary sanction within 10 business days of issuance to the Independent Grievance Panel.

7.1 Formal Grievance Escalation Procedure
An employee who has suffered unfair treatment, harassment, pay disparity, or safety violations may file a formal grievance via the HR Intake Portal. HR must acknowledge the complaint within 24 hours, initiate an investigation within 3 business days, and deliver written resolution findings within 14 business days.

7.2 Neutral Mediation & Dispute Resolution
For peer conflicts or interpersonal workplace frictions that do not involve statutory harassment, employees may opt for confidential, non-binding mediation facilitated by an accredited HR Ombudsperson before initiating adversarial proceedings.

8.1 Substance Abuse & Impairment at Work
Employees must not report to duty or operate company machinery/equipment while impaired by alcohol, illegal narcotics, or misuse of prescription drugs. Violations posing immediate safety hazards warrant immediate removal and mandatory drug/alcohol evaluation.

8.2 Acceptable Use of Company Devices & Monitoring
Laptops, cloud accounts, and internal communications tools provided by the company are company property. While reasonable personal use is permitted, employees have no expectation of privacy when using company-issued systems. The company reserves the right to audit network activity to safeguard company security.

8.3 Social Media & Public Representation
Employees may not publish defamatory, discriminatory, or confidential business details on personal social media accounts. When expressing opinions on industry topics, employees must clearly state that views expressed are solely their own and do not represent Acme Enterprise.
"""


def generate_sample_documents(output_dir: str = "."):
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    txt_file = out_path / "sample_hr_policy.txt"
    with open(txt_file, "w", encoding="utf-8") as f:
        f.write(SAMPLE_POLICY_TEXT.strip())
    print(f"Created {txt_file}")

    # Generate DOCX if python-docx is installed
    try:
        import docx
        docx_file = out_path / "sample_hr_policy.docx"
        doc = docx.Document()
        doc.add_heading("ACME ENTERPRISE HR POLICIES & CODE OF WORKPLACE CONDUCT", 0)
        
        for line in SAMPLE_POLICY_TEXT.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            if line.startswith(("1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.")):
                doc.add_heading(line, level=1)
            else:
                doc.add_paragraph(line)
        doc.save(str(docx_file))
        print(f"Created {docx_file}")
    except ImportError:
        print("python-docx not installed, skipping .docx generation (txt available).")


if __name__ == "__main__":
    generate_sample_documents()
