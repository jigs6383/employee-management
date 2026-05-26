import os
from datetime import date, datetime
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash


load_dotenv()

app = Flask(__name__, instance_relative_config=True)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", "sqlite:///employee_management.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

API_KEY = os.getenv("API_KEY", "dev-api-key")
ROLES = ("admin", "hr", "employee")
ATTENDANCE_STATUSES = ("Present", "Absent", "Leave")


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    department = db.Column(db.String(100), nullable=False)
    designation = db.Column(db.String(100), nullable=False)
    salary = db.Column(db.Float, default=0)
    role = db.Column(db.String(30), default="employee", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    attendance = db.relationship("Attendance", backref="employee", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "department": self.department,
            "designation": self.designation,
            "salary": self.salary,
            "role": self.role,
            "created_at": self.created_at.isoformat(),
        }


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    date = db.Column(db.Date, default=date.today, nullable=False)
    check_in = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default="Present", nullable=False)
    note = db.Column(db.String(255), default="")

    __table_args__ = (db.UniqueConstraint("employee_id", "date", name="unique_daily_attendance"),)

    def to_dict(self):
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "employee_name": self.employee.name if self.employee else None,
            "date": self.date.isoformat(),
            "check_in": self.check_in.isoformat() if self.check_in else None,
            "status": self.status,
            "note": self.note,
        }


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(Employee, user_id)


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                return redirect(url_for("login"))
            if user.role not in allowed_roles:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def api_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if request.headers.get("X-API-Key") != API_KEY:
            return jsonify({"error": "Invalid or missing API key"}), 401
        return view(*args, **kwargs)

    return wrapped


@app.route("/")
def home():
    if current_user():
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = Employee.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            session["user_id"] = user.id
            flash("Login successful.", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    employees_count = Employee.query.count()
    today_count = Attendance.query.filter_by(date=date.today()).count()
    departments = db.session.query(Employee.department).distinct().count()
    recent_attendance = Attendance.query.order_by(Attendance.check_in.desc()).limit(8).all()
    return render_template(
        "dashboard.html",
        employees_count=employees_count,
        today_count=today_count,
        departments=departments,
        recent_attendance=recent_attendance,
    )


@app.route("/employees")
@login_required
def employees():
    query = Employee.query
    search = request.args.get("q", "").strip()
    if search:
        query = query.filter(
            db.or_(
                Employee.name.ilike(f"%{search}%"),
                Employee.email.ilike(f"%{search}%"),
                Employee.department.ilike(f"%{search}%"),
            )
        )
    return render_template("employees.html", employees=query.order_by(Employee.id.desc()).all())


@app.route("/employees/new", methods=["GET", "POST"])
@roles_required("admin", "hr")
def new_employee():
    if request.method == "POST":
        employee = employee_from_form()
        db.session.add(employee)
        if commit_or_flash("Employee created."):
            return redirect(url_for("employees"))
    return render_template("employee_form.html", employee=None, roles=ROLES)


@app.route("/employees/<int:employee_id>/edit", methods=["GET", "POST"])
@roles_required("admin", "hr")
def edit_employee(employee_id):
    employee = db.get_or_404(Employee, employee_id)
    if request.method == "POST":
        update_employee_from_form(employee)
        if commit_or_flash("Employee updated."):
            return redirect(url_for("employees"))
    return render_template("employee_form.html", employee=employee, roles=ROLES)


@app.route("/employees/<int:employee_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_employee(employee_id):
    employee = db.get_or_404(Employee, employee_id)
    if employee.id == session.get("user_id"):
        flash("You cannot delete your own account.", "error")
    else:
        db.session.delete(employee)
        db.session.commit()
        flash("Employee deleted.", "success")
    return redirect(url_for("employees"))


@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    if request.method == "POST":
        employee_id = int(request.form.get("employee_id") or session["user_id"])
        status = request.form.get("status", "Present")
        note = request.form.get("note", "").strip()
        if current_user().role == "employee":
            employee_id = current_user().id
        mark_attendance(employee_id, status, note)
        return redirect(url_for("attendance"))

    employee_filter = request.args.get("employee_id")
    query = Attendance.query.order_by(Attendance.date.desc(), Attendance.check_in.desc())
    if employee_filter:
        query = query.filter_by(employee_id=employee_filter)
    employees_list = Employee.query.order_by(Employee.name).all()
    return render_template(
        "attendance.html",
        attendance_records=query.limit(100).all(),
        employees=employees_list,
        statuses=ATTENDANCE_STATUSES,
    )


@app.route("/api/employees", methods=["GET", "POST"])
@api_required
def api_employees():
    if request.method == "POST":
        data = request.get_json(force=True)
        employee = Employee(
            name=data["name"],
            email=data["email"].lower(),
            password_hash=generate_password_hash(data.get("password", "employee123")),
            department=data.get("department", "General"),
            designation=data.get("designation", "Employee"),
            salary=float(data.get("salary", 0)),
            role=data.get("role", "employee"),
        )
        db.session.add(employee)
        db.session.commit()
        return jsonify(employee.to_dict()), 201
    return jsonify([employee.to_dict() for employee in Employee.query.order_by(Employee.id).all()])


@app.route("/api/employees/<int:employee_id>", methods=["GET", "PUT", "DELETE"])
@api_required
def api_employee(employee_id):
    employee = db.get_or_404(Employee, employee_id)
    if request.method == "GET":
        return jsonify(employee.to_dict())
    if request.method == "DELETE":
        db.session.delete(employee)
        db.session.commit()
        return jsonify({"deleted": True})

    data = request.get_json(force=True)
    for field in ("name", "email", "department", "designation", "role"):
        if field in data:
            setattr(employee, field, data[field])
    if "salary" in data:
        employee.salary = float(data["salary"])
    if data.get("password"):
        employee.password_hash = generate_password_hash(data["password"])
    db.session.commit()
    return jsonify(employee.to_dict())


@app.route("/api/attendance", methods=["GET", "POST"])
@api_required
def api_attendance():
    if request.method == "POST":
        data = request.get_json(force=True)
        record = mark_attendance(
            int(data["employee_id"]),
            data.get("status", "Present"),
            data.get("note", ""),
            quiet=True,
        )
        return jsonify(record.to_dict()), 201
    records = Attendance.query.order_by(Attendance.date.desc(), Attendance.check_in.desc()).all()
    return jsonify([record.to_dict() for record in records])


def employee_from_form():
    return Employee(
        name=request.form["name"].strip(),
        email=request.form["email"].strip().lower(),
        password_hash=generate_password_hash(request.form.get("password") or "employee123"),
        department=request.form["department"].strip(),
        designation=request.form["designation"].strip(),
        salary=float(request.form.get("salary") or 0),
        role=request.form.get("role", "employee"),
    )


def update_employee_from_form(employee):
    employee.name = request.form["name"].strip()
    employee.email = request.form["email"].strip().lower()
    employee.department = request.form["department"].strip()
    employee.designation = request.form["designation"].strip()
    employee.salary = float(request.form.get("salary") or 0)
    employee.role = request.form.get("role", "employee")
    if request.form.get("password"):
        employee.password_hash = generate_password_hash(request.form["password"])


def mark_attendance(employee_id, status="Present", note="", quiet=False):
    status = status if status in ATTENDANCE_STATUSES else "Present"
    record = Attendance.query.filter_by(employee_id=employee_id, date=date.today()).first()
    if record:
        record.status = status
        record.note = note
        record.check_in = datetime.utcnow()
        message = "Attendance updated."
    else:
        record = Attendance(employee_id=employee_id, status=status, note=note)
        db.session.add(record)
        message = "Attendance marked."
    db.session.commit()
    if not quiet:
        flash(message, "success")
    return record


def commit_or_flash(success_message):
    try:
        db.session.commit()
        flash(success_message, "success")
        return True
    except IntegrityError:
        db.session.rollback()
        flash("Email already exists. Use a different email.", "error")
        return False


def seed_admin():
    if Employee.query.filter_by(email="admin@example.com").first():
        return
    admin = Employee(
        name="Admin User",
        email="admin@example.com",
        password_hash=generate_password_hash("admin123"),
        department="Management",
        designation="System Administrator",
        salary=0,
        role="admin",
    )
    db.session.add(admin)
    db.session.commit()


with app.app_context():
    db.create_all()
    seed_admin()


if __name__ == "__main__":
    app.run(debug=True, port=5002, use_reloader=False)

