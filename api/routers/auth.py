import re
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.database import get_db
from api.models import Company, DEFAULT_COMPANY_ID, Employee, Ticket
from api.services.auth import (
    CurrentUser,
    VALID_AUTH_ROLES,
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    hash_password,
    require_role,
    verify_password,
)
from api.services.notifications import notify

router = APIRouter(prefix="/auth", tags=["Auth & RBAC"])


_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _validate_email(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid work email address (e.g. name@company.com).",
        )
    return cleaned


def _validate_password_strength(password: str) -> str:
    if len(password or "") < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters and include at least 1 letter and 1 number.",
        )
    return password


class LoginRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None  # backwards-compatible for automated tests
    password: str


@router.post("/login")
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticate a company user (Employee or HR) by work email and password and issue a signed JWT."""
    if req.email is not None:
        clean_email = _validate_email(req.email)
        stmt = select(Employee).where(Employee.email == clean_email)
    elif req.identifier:
        ident = req.identifier.strip()
        stmt = select(Employee).where(
            or_(Employee.email == ident.lower(), Employee.id == ident)
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Work email and password are required.",
        )

    res = await db.execute(stmt)
    emp = res.scalar_one_or_none()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if emp.password_hash:
        if not verify_password(req.password, emp.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
    else:
        if req.password != settings.DEMO_DEFAULT_PASSWORD:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        emp.password_hash = hash_password(req.password)
        await db.commit()

    auth_role = emp.auth_role if emp.auth_role in VALID_AUTH_ROLES else "employee"
    company_id = getattr(emp, "company_id", None) or DEFAULT_COMPANY_ID
    comp_res = await db.execute(select(Company).where(Company.id == company_id))
    comp = comp_res.scalar_one_or_none()
    if auth_role != "admin" and comp and comp.allowed_domain:
        emp_domain = emp.email.split("@")[-1].lower() if "@" in emp.email else ""
        if emp_domain != comp.allowed_domain.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Sign-in restricted to @{comp.allowed_domain} domain emails.",
            )
    user = CurrentUser(
        id=emp.id,
        name=emp.name,
        email=emp.email,
        department=emp.department,
        role=emp.role,
        auth_role=auth_role,
        company_id=company_id,
        company_name=comp.name if comp else "Company Workspace",
    )
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user.model_dump(),
    }


class EmployeeSignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    department: str = Field(..., min_length=2, max_length=100)
    role: str = Field(default="Staff", min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)


@router.post("/signup-employee", status_code=status.HTTP_201_CREATED)
async def signup_employee(req: EmployeeSignupRequest, db: AsyncSession = Depends(get_db)):
    """
    Self-service Employee Sign Up: matches the employee's work email domain
    to their registered Company workspace and always assigns auth_role='employee'.
    """
    email = _validate_email(req.email)
    _validate_password_strength(req.password)
    email_domain = email.split("@")[-1].lower()

    comp = (
        await db.execute(
            select(Company).where(func.lower(Company.allowed_domain) == email_domain).limit(1)
        )
    ).scalar_one_or_none()
    if not comp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"No company workspace is registered for '@{email_domain}'. "
                "Please ask your company HR to register the company first."
            ),
        )

    existing = (await db.execute(select(Employee).where(Employee.email == email))).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please sign in instead.",
        )

    emp_id = f"EMP-{uuid.uuid4().hex[:6].upper()}"
    emp = Employee(
        id=emp_id,
        company_id=comp.id,
        name=req.name.strip(),
        email=email,
        department=req.department.strip(),
        role=req.role.strip(),
        auth_role="employee",
        password_hash=hash_password(req.password),
    )
    db.add(emp)
    await db.commit()

    user = CurrentUser(
        id=emp.id,
        name=emp.name,
        email=emp.email,
        department=emp.department,
        role=emp.role,
        auth_role="employee",
        company_id=comp.id,
        company_name=comp.name,
    )
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user.model_dump(),
    }


@router.get("/me")
async def get_me(
    current_user: CurrentUser = Depends(
        require_role("employee", "hr_reviewer", "hr_leadership", "admin")
    ),
):
    """Return the currently authenticated user's identity and RBAC role."""
    return current_user.model_dump()


@router.get("/demo-users")
async def list_demo_users(db: AsyncSession = Depends(get_db)):
    """
    Returns Employee, HR Reviewer, and HR Leadership demo accounts.
    """
    stmt = (
        select(Employee)
        .where(Employee.id.in_(["EMP001", "EMP005", "EMP030"]))
        .order_by(Employee.id.asc())
    )
    res = await db.execute(stmt)
    users = res.scalars().all()
    comp_res = await db.execute(select(Company))
    comp_map = {c.id: c for c in comp_res.scalars().all()}
    return {
        "demo_password_hint": settings.DEMO_DEFAULT_PASSWORD if settings.ENVIRONMENT == "development" else None,
        "users": [
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "department": u.department,
                "role": u.role,
                "auth_role": u.auth_role if u.auth_role in VALID_AUTH_ROLES else "employee",
                "company_id": getattr(u, "company_id", DEFAULT_COMPANY_ID),
                "company_name": comp_map[getattr(u, "company_id", DEFAULT_COMPANY_ID)].name
                if getattr(u, "company_id", DEFAULT_COMPANY_ID) in comp_map
                else "ACME Corp",
                "allowed_domain": comp_map[getattr(u, "company_id", DEFAULT_COMPANY_ID)].allowed_domain
                if getattr(u, "company_id", DEFAULT_COMPANY_ID) in comp_map
                else "company.org",
            }
            for u in users
        ],
    }


class AdminCreateCompanyRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    allowed_domain: str = Field(..., min_length=3, max_length=120)


class AdminCreateUserRequest(BaseModel):
    company_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    department: str = Field(..., min_length=2, max_length=100)
    role: str = Field(default="Staff", min_length=2, max_length=100)
    auth_role: str = Field(default="employee")  # employee | hr_reviewer
    password: str = Field(..., min_length=8, max_length=128)


@router.get("/admin/companies")
async def admin_list_companies(
    current_user: CurrentUser = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only: list all registered companies in PostgreSQL."""
    companies = (await db.execute(select(Company).order_by(Company.created_at.desc()))).scalars().all()
    employees = (await db.execute(select(Employee))).scalars().all()
    counts = {}
    for e in employees:
        counts[e.company_id] = counts.get(e.company_id, 0) + 1
    return {
        "companies": [
            {
                "id": c.id,
                "name": c.name,
                "slug": c.slug,
                "allowed_domain": c.allowed_domain,
                "user_count": counts.get(c.id, 0),
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in companies
        ]
    }


@router.post("/admin/companies", status_code=status.HTTP_201_CREATED)
async def admin_create_company(
    req: AdminCreateCompanyRequest,
    current_user: CurrentUser = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only: create a new isolated company tenant."""
    domain = req.allowed_domain.strip().lower().lstrip("@")
    if "." not in domain or " " in domain:
        raise HTTPException(status_code=400, detail="Enter a valid company email domain (e.g. acme.com).")

    base_slug = re.sub(r"[^a-z0-9]+", "-", req.name.strip().lower()).strip("-") or "company"
    slug = base_slug
    suffix = 1
    while (await db.execute(select(Company).where(Company.slug == slug))).scalar_one_or_none():
        suffix += 1
        slug = f"{base_slug}-{suffix}"

    company_id = f"COMP-{uuid.uuid4().hex[:8].upper()}"
    company = Company(
        id=company_id,
        name=req.name.strip(),
        slug=slug,
        allowed_domain=domain,
    )
    db.add(company)
    await db.commit()
    return {
        "id": company.id,
        "name": company.name,
        "slug": company.slug,
        "allowed_domain": company.allowed_domain,
        "user_count": 0,
    }


@router.get("/admin/users")
async def admin_list_users(
    company_id: Optional[str] = None,
    current_user: CurrentUser = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only: list all Employee and HR users from PostgreSQL."""
    stmt = select(Employee).order_by(Employee.joined_at.desc())
    if company_id:
        stmt = stmt.where(Employee.company_id == company_id)
    rows = (await db.execute(stmt)).scalars().all()
    comps = {c.id: c.name for c in (await db.execute(select(Company))).scalars().all()}
    return {
        "users": [
            {
                "id": u.id,
                "company_id": u.company_id,
                "company_name": comps.get(u.company_id, u.company_id),
                "name": u.name,
                "email": u.email,
                "department": u.department,
                "role": u.role,
                "auth_role": u.auth_role,
                "joined_at": u.joined_at.isoformat() if u.joined_at else None,
            }
            for u in rows
        ]
    }


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
async def admin_create_user(
    req: AdminCreateUserRequest,
    current_user: CurrentUser = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only: create an Employee or HR account inside a specific company."""
    if req.auth_role not in ("employee", "hr_reviewer", "hr_leadership"):
        raise HTTPException(
            status_code=400,
            detail="auth_role must be 'employee', 'hr_reviewer', or 'hr_leadership'.",
        )

    comp = (await db.execute(select(Company).where(Company.id == req.company_id))).scalar_one_or_none()
    if not comp:
        raise HTTPException(status_code=404, detail="Selected company not found.")

    email = _validate_email(req.email)
    _validate_password_strength(req.password)
    if comp.allowed_domain:
        emp_domain = email.split("@")[-1].lower()
        if emp_domain != comp.allowed_domain.lower():
            raise HTTPException(
                status_code=400,
                detail=f"Email must match {comp.name}'s domain (@{comp.allowed_domain}).",
            )

    if (await db.execute(select(Employee).where(Employee.email == email))).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    uid_prefix = (
        "LEAD" if req.auth_role == "hr_leadership"
        else ("HR" if req.auth_role == "hr_reviewer" else "EMP")
    )
    uid = f"{uid_prefix}-{uuid.uuid4().hex[:6].upper()}"
    user = Employee(
        id=uid,
        company_id=comp.id,
        name=req.name.strip(),
        email=email,
        department=req.department.strip(),
        role=req.role.strip(),
        auth_role=req.auth_role,
        password_hash=hash_password(req.password),
    )
    db.add(user)
    await db.commit()
    return {
        "id": user.id,
        "company_id": user.company_id,
        "company_name": comp.name,
        "name": user.name,
        "email": user.email,
        "department": user.department,
        "role": user.role,
        "auth_role": user.auth_role,
    }


@router.delete("/admin/users/{user_id}")
async def admin_delete_user(
    user_id: str,
    current_user: CurrentUser = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only: remove an Employee or HR account from PostgreSQL."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own active Admin account.")

    emp = (await db.execute(select(Employee).where(Employee.id == user_id))).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="User not found.")

    has_ticket = (
        await db.execute(select(Ticket.id).where(Ticket.employee_id == user_id).limit(1))
    ).scalar_one_or_none()
    if has_ticket:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete a user who has existing conflict tickets in the audit log.",
        )

    await db.delete(emp)
    await db.commit()
    return {"status": "deleted", "user_id": user_id}


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


@router.post("/forgot-password")
async def forgot_password(req: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    """
    Request a time-limited password reset link. Always returns a generic confirmation
    message to avoid leaking whether an email is registered.
    Sends via SMTP when NOTIFICATION_BACKEND=live and SMTP_HOST is configured;
    logs to console otherwise.
    """
    clean_email = _validate_email(req.email)
    emp = (await db.execute(select(Employee).where(Employee.email == clean_email))).scalar_one_or_none()
    response_payload = {
        "status": "ok",
        "message": "If an account exists for that email, a password reset link has been sent.",
    }
    if emp:
        reset_token = create_password_reset_token(emp.id, emp.email, expires_minutes=15)
        reset_link = f"http://localhost:3000/?reset_token={reset_token}"
        email_body = (
            f"Hello {emp.name},\n\n"
            f"We received a request to reset your ResolveAI password.\n"
            f"Use this link (valid for 15 minutes) to set a new password:\n{reset_link}\n\n"
            f"If you did not request this, you can safely ignore this email."
        )
        await notify(
            "email",
            email_body,
            subject="ResolveAI — Password Reset Request",
            recipients=[emp.email],
        )
        if settings.ENVIRONMENT.strip().lower() == "development":
            response_payload["dev_reset_token"] = reset_token
    return response_payload


@router.post("/reset-password")
async def reset_password(req: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Verify a signed 15-minute reset token and update the user's password in PostgreSQL."""
    _validate_password_strength(req.new_password)
    payload = decode_password_reset_token(req.token)
    emp = (
        await db.execute(
            select(Employee).where(
                Employee.id == payload["sub"],
                func.lower(Employee.email) == payload["email"].lower(),
            )
        )
    ).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Account not found.")
    emp.password_hash = hash_password(req.new_password)
    await db.commit()
    return {
        "status": "password_updated",
        "message": "Your password has been updated. You can now sign in with your new password.",
    }


class CreateCompanyEmployeeRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    department: str = Field(..., min_length=2, max_length=100)
    role: str = Field(default="Staff", min_length=2, max_length=100)
    auth_role: str = Field(default="employee")  # employee | hr_reviewer
    password: str = Field(..., min_length=8, max_length=128)


@router.get("/company/employees")
async def list_company_employees(
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """List all employees belonging strictly to the authenticated HR user's company."""
    comp = (await db.execute(select(Company).where(Company.id == current_user.company_id))).scalar_one_or_none()
    stmt = (
        select(Employee)
        .where(Employee.company_id == current_user.company_id)
        .order_by(Employee.joined_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "company_id": current_user.company_id,
        "company_name": current_user.company_name,
        "allowed_domain": comp.allowed_domain if comp else None,
        "employees": [
            {
                "id": e.id,
                "name": e.name,
                "email": e.email,
                "department": e.department,
                "role": e.role,
                "auth_role": e.auth_role,
                "joined_at": e.joined_at.isoformat() if e.joined_at else None,
            }
            for e in rows
        ],
    }


@router.post("/company/employees", status_code=status.HTTP_201_CREATED)
async def create_company_employee(
    req: CreateCompanyEmployeeRequest,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Add a new Employee or HR member strictly inside the authenticated HR user's company."""
    if req.auth_role not in ("employee", "hr_reviewer", "hr_leadership"):
        raise HTTPException(
            status_code=400,
            detail="auth_role must be 'employee', 'hr_reviewer', or 'hr_leadership'.",
        )

    email = _validate_email(req.email)
    _validate_password_strength(req.password)
    comp = (await db.execute(select(Company).where(Company.id == current_user.company_id))).scalar_one_or_none()
    if comp and comp.allowed_domain:
        emp_domain = email.split("@")[-1].lower()
        if emp_domain != comp.allowed_domain.lower():
            raise HTTPException(
                status_code=400,
                detail=f"Work email must use your company domain (@{comp.allowed_domain}).",
            )
    existing = (await db.execute(select(Employee).where(Employee.email == email))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    emp_id = f"{'HR' if req.auth_role == 'hr_reviewer' else 'EMP'}-{uuid.uuid4().hex[:6].upper()}"
    emp = Employee(
        id=emp_id,
        company_id=current_user.company_id,
        name=req.name.strip(),
        email=email,
        department=req.department.strip(),
        role=req.role.strip(),
        auth_role=req.auth_role,
        password_hash=hash_password(req.password),
    )
    db.add(emp)
    await db.commit()
    return {
        "id": emp.id,
        "company_id": emp.company_id,
        "name": emp.name,
        "email": emp.email,
        "department": emp.department,
        "role": emp.role,
        "auth_role": emp.auth_role,
    }


@router.delete("/company/employees/{employee_id}")
async def remove_company_employee(
    employee_id: str,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Remove an employee from the authenticated HR user's company (if they have no tickets)."""
    if employee_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot remove your own active HR account.")

    stmt = select(Employee).where(
        Employee.id == employee_id,
        Employee.company_id == current_user.company_id,
    )
    emp = (await db.execute(stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found in your company.")

    has_ticket = (
        await db.execute(
            select(Ticket.id).where(
                Ticket.employee_id == employee_id,
                Ticket.company_id == current_user.company_id,
            ).limit(1)
        )
    ).scalar_one_or_none()
    if has_ticket:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete an employee who has existing conflict tickets in the audit log.",
        )

    await db.delete(emp)
    await db.commit()
    return {"status": "deleted", "employee_id": employee_id}
