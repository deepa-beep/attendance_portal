import csv
import io
import os
from datetime import datetime, timezone, timedelta
from flask import Flask, Response, render_template_string, request, redirect, url_for, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///attendance.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

db = SQLAlchemy(app)
IST = timezone(timedelta(hours=5, minutes=30))


def now_ist():
    return datetime.now(IST)


def save_uploaded_file(file_obj):
    if not file_obj or not file_obj.filename:
        return None
    safe_name = f"{int(now_ist().timestamp())}_{secure_filename(file_obj.filename)}"
    file_obj.save(os.path.join(app.config["UPLOAD_FOLDER"], safe_name))
    return safe_name


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    emp_code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    date = db.Column(db.String(20), nullable=False)
    check_in = db.Column(db.String(20), nullable=True)
    check_out = db.Column(db.String(20), nullable=True)
    employee = db.relationship("Employee", backref="attendances")


class LeaveRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    start_date = db.Column(db.String(20), nullable=False)
    end_date = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(20), default="Pending")
    proof_file = db.Column(db.String(255), nullable=True)
    employee = db.relationship("Employee", backref="leave_requests")


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    priority = db.Column(db.String(20), default="Medium")
    deadline = db.Column(db.String(20), nullable=True)
    status = db.Column(db.String(20), default="Pending")
    proof_file = db.Column(db.String(255), nullable=True)
    employee = db.relationship("Employee", backref="tasks")


with app.app_context():
    db.create_all()
    for tbl in ("leave_request", "task"):
        try:
            db.session.execute(text(f"ALTER TABLE {tbl} ADD COLUMN proof_file VARCHAR(255)"))
            db.session.commit()
        except Exception:
            db.session.rollback()

    default_employees = [
        ("CT-101", "Rohan Kulkarni"),
        ("CT-102", "Ananya Sharma"),
        ("CT-103", "Praveen Kumar"),
        ("CT-104", "Divya S"),
        ("CT-105", "Karthik R"),
        ("CT-106", "Swetha Priya"),
    ]
    for code, name in default_employees:
        if not Employee.query.filter_by(emp_code=code).first():
            db.session.add(Employee(emp_code=code, name=name))
    db.session.commit()
    HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CriticTech Work & Attendance Portal</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <style>
    body { background: #f1f5f9; font-family: 'Segoe UI', sans-serif; }
    .hero {
      background: linear-gradient(135deg, #4f46e5, #0f172a);
      color: #fff;
      padding: 1.75rem 2rem;
      border-radius: 1rem;
      margin-bottom: 1.5rem;
    }
    .card-box {
      background: #fff;
      border-radius: 1rem;
      padding: 1.5rem;
      margin-bottom: 1.5rem;
      box-shadow: 0 4px 20px rgba(15, 23, 42, 0.06);
    }
    .btn-pill { border-radius: 50px; padding: 5px 15px; font-weight: 500; }
    .soft-box { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 0.75rem; padding: 1rem; }
    .kanban-col { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 0.75rem; padding: 1rem; min-height: 220px; }
    .task-card { background: #fff; border-radius: 0.65rem; padding: 0.85rem; border: 1px solid #e2e8f0; box-shadow: 0 2px 6px rgba(0,0,0,0.03); }
  </style>
</head>
<body class="py-4">
  <div class="container">
    <div class="hero d-flex flex-wrap justify-content-between align-items-center shadow-sm">
      <div>
        <h3 class="mb-1 fw-bold">CriticTech Attendance & Work Portal</h3>
        <p class="mb-0 text-white-50 small">Date (IST): {{ today }} | Team: {{ employees|length }}</p>
      </div>
      <div class="d-flex flex-wrap gap-2 mt-2 mt-md-0 align-items-center">
        <span class="badge bg-success rounded-pill px-3 py-2">Present: {{ present_count }}</span>
        <span class="badge bg-danger rounded-pill px-3 py-2">Absent: {{ absent_count }}</span>
        <span class="badge bg-info text-dark rounded-pill px-3 py-2">Tasks: {{ tasks|length }}</span>
        <a href="{{ url_for('export_attendance_csv') }}" class="btn btn-light btn-sm btn-pill">Download Attendance CSV</a>
        <a href="{{ url_for('export_tasks_csv') }}" class="btn btn-outline-light btn-sm btn-pill">Download Tasks CSV</a>
      </div>
    </div>

    <div class="card-box">
      <h5 class="mb-3 fw-bold">Employee Attendance</h5>
      <div class="table-responsive">
        <table class="table table-hover align-middle mb-0">
          <thead class="table-light">
            <tr>
              <th>#</th><th>Emp ID</th><th>Name</th><th>Status</th><th>Check In</th><th>Check Out</th><th>Action</th>
            </tr>
          </thead>
          <tbody>
            {% for emp in employees %}
            <tr>
              <td>{{ loop.index }}</td>
              <td><span class="fw-semibold text-primary">{{ emp.emp_code }}</span></td>
              <td class="fw-medium">{{ emp.name }}</td>
              <td>
                {% if emp.status == 'Present' %}
                  <span class="badge bg-success-subtle text-success border border-success-subtle rounded-pill px-3 py-2">Present</span>
                {% else %}
                  <span class="badge bg-danger-subtle text-danger border border-danger-subtle rounded-pill px-3 py-2">Absent</span>
                {% endif %}
              </td>
              <td>{{ emp.check_in or '-' }}</td>
              <td>{{ emp.check_out or '-' }}</td>
              <td>
                {% if emp.status == 'Absent' %}
                  <form method="post" action="{{ url_for('check_in') }}" class="d-inline">
                    <input type="hidden" name="employee_id" value="{{ emp.id }}">
                    <button type="submit" class="btn btn-success btn-sm btn-pill">Check In</button>
                  </form>
                {% elif not emp.check_out %}
                  <form method="post" action="{{ url_for('check_out', att_id=emp.attendance_id) }}" class="d-inline">
                    <button type="submit" class="btn btn-warning btn-sm btn-pill">Check Out</button>
                  </form>
                {% else %}
                  <span class="badge bg-secondary-subtle text-secondary rounded-pill px-3 py-2">Completed</span>
                {% endif %}
              </td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card-box">
      <h5 class="mb-3 fw-bold">Task Board & Project Uploads</h5>
      <form method="post" action="{{ url_for('add_task') }}" class="soft-box mb-4">
        <div class="row g-2 align-items-end">
          <div class="col-md-4">
            <label class="form-label small fw-semibold text-muted">Task Title</label>
            <input type="text" name="title" class="form-control form-control-sm" placeholder="e.g. Build API endpoint" required>
          </div>
          <div class="col-md-3">
            <label class="form-label small fw-semibold text-muted">Assign To</label>
            <select name="employee_id" class="form-select form-select-sm" required>
              {% for emp in employees %}
                <option value="{{ emp.id }}">{{ emp.emp_code }} - {{ emp.name }}</option>
              {% endfor %}
            </select>
          </div>
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">Priority</label>
            <select name="priority" class="form-select form-select-sm">
              <option>Low</option><option selected>Medium</option><option>High</option><option>Urgent</option>
            </select>
          </div>
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">Deadline</label>
            <input type="date" name="deadline" class="form-control form-control-sm">
          </div>
          <div class="col-md-1">
            <button type="submit" class="btn btn-primary btn-sm w-100 btn-pill">Add</button>
          </div>
        </div>
      </form>

      <div class="row g-3">
        {% for col, badge_cls in [('Pending', 'bg-secondary'), ('In Progress', 'bg-primary'), ('Completed', 'bg-success')] %}
        <div class="col-md-4">
          <div class="kanban-col">
            <div class="d-flex justify-content-between align-items-center mb-3">
              <span class="fw-bold small text-uppercase text-muted">{{ col }}</span>
              <span class="badge {{ badge_cls }} rounded-pill">{{ tasks|selectattr('status', 'equalto', col)|list|length }}</span>
            </div>
            <div class="d-flex flex-column gap-2">
              {% for t in tasks if t.status == col %}
              <div class="task-card">
                <div class="d-flex justify-content-between align-items-start mb-1">
                  <strong class="small">{{ t.title }}</strong>
                  <span class="badge rounded-pill {% if t.priority == 'Urgent' %}bg-danger{% elif t.priority == 'High' %}bg-warning text-dark{% elif t.priority == 'Medium' %}bg-info text-dark{% else %}bg-light text-dark border{% endif %}">
                    {{ t.priority }}
                  </span>
                </div>
                <p class="text-muted mb-2" style="font-size: 12px;">
                  {{ t.employee.name }} • Due: {{ t.deadline or 'None' }}
                </p>
                {% if t.proof_file %}
                  <div class="mb-2">
                    <a href="{{ url_for('uploaded_file', filename=t.proof_file) }}" target="_blank" class="badge bg-primary-subtle text-primary text-decoration-none rounded-pill px-2 py-1">
                      View Uploaded File
                    </a>
                  </div>
                {% endif %}
                <form method="post" action="{{ url_for('update_task', task_id=t.id) }}" enctype="multipart/form-data" class="d-flex flex-column gap-1">
                  <select name="status" class="form-select form-select-sm">
                    <option value="Pending" {% if t.status == 'Pending' %}selected{% endif %}>Pending</option>
                    <option value="In Progress" {% if t.status == 'In Progress' %}selected{% endif %}>In Progress</option>
                    <option value="Completed" {% if t.status == 'Completed' %}selected{% endif %}>Completed</option>
                  </select>
                  <input type="file" name="proof" class="form-control form-control-sm">
                  <button type="submit" class="btn btn-outline-primary btn-sm btn-pill">Save / Upload</button>
                </form>
              </div>
              {% endfor %}
            </div>
          </div>
        </div>
        {% endfor %}
      </div>
    </div>

    <div class="card-box">
      <h5 class="mb-3 fw-bold">Leave Management (with Proof Upload)</h5>
      <form method="post" action="{{ url_for('apply_leave') }}" enctype="multipart/form-data" class="soft-box mb-4">
        <div class="row g-2 align-items-end">
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">Employee</label>
            <select name="employee_id" class="form-select form-select-sm" required>
              {% for emp in employees %}
                <option value="{{ emp.id }}">{{ emp.emp_code }} - {{ emp.name }}</option>
              {% endfor %}
            </select>
          </div>
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">Start Date</label>
            <input type="date" name="start_date" class="form-control form-control-sm" required>
          </div>
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">End Date</label>
            <input type="date" name="end_date" class="form-control form-control-sm" required>
          </div>
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">Reason</label>
            <input type="text" name="reason" class="form-control form-control-sm" placeholder="Reason" required>
          </div>
          <div class="col-md-2">
            <label class="form-label small fw-semibold text-muted">Medical / Proof</label>
            <input type="file" name="proof" class="form-control form-control-sm">
          </div>
          <div class="col-md-2">
            <button type="submit" class="btn btn-primary btn-sm w-100 btn-pill">Apply Leave</button>
          </div>
        </div>
      </form>

      <div class="table-responsive">
        <table class="table table-hover align-middle mb-0">
          <thead class="table-light">
            <tr><th>Employee</th><th>Period</th><th>Reason</th><th>Proof</th><th>Status</th><th>Action</th></tr>
          </thead>
          <tbody>
            {% for leave in leaves %}
            <tr>
              <td class="fw-medium">{{ leave.employee.name }} ({{ leave.employee.emp_code }})</td>
              <td>{{ leave.start_date }} to {{ leave.end_date }}</td>
              <td>{{ leave.reason }}</td>
              <td>
                {% if leave.proof_file %}
                  <a href="{{ url_for('uploaded_file', filename=leave.proof_file) }}" target="_blank" class="badge bg-info-subtle text-info-emphasis text-decoration-none rounded-pill px-2 py-1">View Proof</a>
                {% else %}
                  <span class="text-muted small">-</span>
                {% endif %}
              </td>
              <td>
                {% if leave.status == 'Approved' %}
                  <span class="badge bg-success-subtle text-success border border-success-subtle rounded-pill px-3 py-2">Approved</span>
                {% elif leave.status == 'Rejected' %}
                  <span class="badge bg-danger-subtle text-danger border border-danger-subtle rounded-pill px-3 py-2">Rejected</span>
                {% else %}
                  <span class="badge bg-warning-subtle text-warning-emphasis border border-warning-subtle rounded-pill px-3 py-2">Pending</span>
                {% endif %}
              </td>
              <td>
                {% if leave.status == 'Pending' %}
                  <form method="post" action="{{ url_for('review_leave', leave_id=leave.id, decision='Approved') }}" class="d-inline">
                    <button type="submit" class="btn btn-success btn-sm btn-pill">Approve</button>
                  </form>
                  <form method="post" action="{{ url_for('review_leave', leave_id=leave.id, decision='Rejected') }}" class="d-inline">
                    <button type="submit" class="btn btn-danger btn-sm btn-pill">Reject</button>
                  </form>
                {% else %}
                  <span class="text-muted small">Reviewed</span>
                {% endif %}
              </td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
  </div>
</body>
</html>
"""


@app.route("/")
def home():
    today = now_ist().strftime("%Y-%m-%d")
    employees = Employee.query.order_by(Employee.emp_code).all()
    records = {r.employee_id: r for r in Attendance.query.filter_by(date=today).all()}

    emp_list = []
    present_count = 0
    for emp in employees:
        rec = records.get(emp.id)
        if rec:
            present_count += 1
        emp_list.append({
            "id": emp.id,
            "emp_code": emp.emp_code,
            "name": emp.name,
            "status": "Present" if rec else "Absent",
            "check_in": rec.check_in if rec else None,
            "check_out": rec.check_out if rec else None,
            "attendance_id": rec.id if rec else None,
        })

    leaves = LeaveRequest.query.order_by(LeaveRequest.id.desc()).all()
    tasks = Task.query.order_by(Task.id.desc()).all()
    return render_template_string(
        HTML_TEMPLATE,
        today=today,
        employees=emp_list,
        present_count=present_count,
        absent_count=len(emp_list) - present_count,
        leaves=leaves,
        tasks=tasks,
    )


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/check-in", methods=["POST"])
def check_in():
    emp_id = request.form.get("employee_id")
    today = now_ist().strftime("%Y-%m-%d")
    if not Attendance.query.filter_by(employee_id=emp_id, date=today).first():
        db.session.add(Attendance(employee_id=emp_id, date=today, check_in=now_ist().strftime("%H:%M:%S")))
        db.session.commit()
    return redirect(url_for("home"))


@app.route("/check-out/<int:att_id>", methods=["POST"])
def check_out(att_id):
    rec = Attendance.query.get_or_404(att_id)
    if not rec.check_out:
        rec.check_out = now_ist().strftime("%H:%M:%S")
        db.session.commit()
    return redirect(url_for("home"))


@app.route("/add-task", methods=["POST"])
def add_task():
    db.session.add(Task(
        title=request.form.get("title"),
        employee_id=request.form.get("employee_id"),
        priority=request.form.get("priority", "Medium"),
        deadline=request.form.get("deadline"),
    ))
    db.session.commit()
    return redirect(url_for("home"))


@app.route("/update-task/<int:task_id>", methods=["POST"])
def update_task(task_id):
    task = Task.query.get_or_404(task_id)
    new_status = request.form.get("status")
    if new_status in ("Pending", "In Progress", "Completed"):
        task.status = new_status
    saved = save_uploaded_file(request.files.get("proof"))
    if saved:
        task.proof_file = saved
    db.session.commit()
    return redirect(url_for("home"))


@app.route("/apply-leave", methods=["POST"])
def apply_leave():
    saved = save_uploaded_file(request.files.get("proof"))
    db.session.add(LeaveRequest(
        employee_id=request.form.get("employee_id"),
        start_date=request.form.get("start_date"),
        end_date=request.form.get("end_date"),
        reason=request.form.get("reason"),
        proof_file=saved,
    ))
    db.session.commit()
    return redirect(url_for("home"))


@app.route("/review-leave/<int:leave_id>/<decision>", methods=["POST"])
def review_leave(leave_id, decision):
    leave = LeaveRequest.query.get_or_404(leave_id)
    if decision in ("Approved", "Rejected"):
        leave.status = decision
        db.session.commit()
    return redirect(url_for("home"))


@app.route("/export/attendance.csv")
def export_attendance_csv():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Emp ID", "Name", "Date", "Check In", "Check Out"])
    for rec in Attendance.query.order_by(Attendance.date.desc()).all():
        writer.writerow([rec.employee.emp_code, rec.employee.name, rec.date, rec.check_in or "-", rec.check_out or "-"])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=attendance_report.csv"},
    )


@app.route("/export/tasks.csv")
def export_tasks_csv():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Title", "Assigned To", "Emp ID", "Priority", "Deadline", "Status", "Proof File"])
    for t in Task.query.order_by(Task.id.desc()).all():
        writer.writerow([t.title, t.employee.name, t.employee.emp_code, t.priority, t.deadline or "-", t.status, t.proof_file or "-"])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=tasks_report.csv"},
    )


if __name__ == "__main__":
    app.run(debug=True)