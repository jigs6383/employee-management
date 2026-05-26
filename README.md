# Employee Management System

Flask employee management system with login/authentication, role-based access, employee CRUD, attendance tracking, REST APIs, and MySQL support.

## Quick Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open:

```text
http://127.0.0.1:5002
```

Default admin login:

```text
Email: admin@example.com
Password: admin123
```

## MySQL Setup

Create database:

```sql
CREATE DATABASE employee_management;
```

Set `.env`:

```text
DATABASE_URL=mysql+pymysql://root:password@localhost:3306/employee_management
SECRET_KEY=your-secret-key
```

Run:

```bash
python app.py
```

Tables are created automatically and the default admin is seeded.

## REST APIs

Use header:

```text
X-API-Key: dev-api-key
```

Endpoints:

```text
GET    /api/employees
POST   /api/employees
GET    /api/employees/<id>
PUT    /api/employees/<id>
DELETE /api/employees/<id>
GET    /api/attendance
POST   /api/attendance
```

Sample employee JSON:

```json
{
  "name": "Hari Kumar",
  "email": "hari@example.com",
  "department": "Engineering",
  "designation": "Developer",
  "salary": 45000,
  "role": "employee"
}
```

Sample attendance JSON:

```json
{
  "employee_id": 1,
  "status": "Present"
}
```

