from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from flask import Flask, flash, redirect, render_template, request, url_for

app = Flask(__name__)
app.config["SECRET_KEY"] = "replace-this-key-before-deployment"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / "students.csv"
CHART_FILE = BASE_DIR / "static" / "results_chart.png"

SUBJECTS = ["Python", "IWT", "Operating System", "BOM", "Job Readiness"]
COLUMNS = [
    "Roll No", "Name", "Department", "Semester",
    *SUBJECTS, "Total", "Percentage", "Grade", "Result",
]


def initialize_data_file():
    """Create the CSV file and its header when it does not exist."""
    DATA_DIR.mkdir(exist_ok=True)
    if not DATA_FILE.exists():
        pd.DataFrame(columns=COLUMNS).to_csv(DATA_FILE, index=False)


def read_students():
    """Read student records from CSV using Pandas."""
    initialize_data_file()
    dataframe = pd.read_csv(DATA_FILE).fillna("")
    if not dataframe.empty:
        dataframe["Roll No"] = dataframe["Roll No"].astype(str)
    return dataframe


def calculate_result(marks):
    """Calculate total, percentage, grade, and pass/fail status."""
    total = sum(marks.values())
    percentage = round(total / len(SUBJECTS), 2)

    if percentage >= 90:
        grade = "A+"
    elif percentage >= 80:
        grade = "A"
    elif percentage >= 70:
        grade = "B"
    elif percentage >= 60:
        grade = "C"
    elif percentage >= 50:
        grade = "D"
    else:
        grade = "F"

    result = "Pass" if all(mark >= 40 for mark in marks.values()) else "Fail"
    return total, percentage, grade, result


def get_form_student():
    """Validate submitted form fields and return one student record."""
    roll_no = request.form.get("roll_no", "").strip()
    name = request.form.get("name", "").strip()
    department = request.form.get("department", "BCA").strip()
    semester = request.form.get("semester", "").strip()

    if not roll_no or not name or not semester:
        raise ValueError("Roll number, name, and semester are required.")

    marks = {}
    for subject in SUBJECTS:
        try:
            mark = float(request.form.get(subject, ""))
        except ValueError as error:
            raise ValueError(f"Enter a valid mark for {subject}.") from error

        if not 0 <= mark <= 100:
            raise ValueError(f"{subject} marks must be between 0 and 100.")

        marks[subject] = mark

    total, percentage, grade, result = calculate_result(marks)

    return {
        "Roll No": roll_no,
        "Name": name,
        "Department": department,
        "Semester": semester,
        **marks,
        "Total": total,
        "Percentage": percentage,
        "Grade": grade,
        "Result": result,
    }


def create_percentage_chart(dataframe):
    """Create a Matplotlib bar chart for student percentages."""
    if dataframe.empty:
        if CHART_FILE.exists():
            CHART_FILE.unlink()
        return

    chart_data = dataframe.copy()
    chart_data["Percentage"] = pd.to_numeric(
        chart_data["Percentage"], errors="coerce"
    )

    figure, axis = plt.subplots(figsize=(9, 4.8))
    axis.bar(chart_data["Name"].astype(str), chart_data["Percentage"])
    axis.set_title("Student Percentage")
    axis.set_xlabel("Student")
    axis.set_ylabel("Percentage")
    axis.set_ylim(0, 100)
    axis.tick_params(axis="x", labelrotation=25)

    figure.tight_layout()
    figure.savefig(CHART_FILE)
    plt.close(figure)


@app.route("/")
def dashboard():
    """Show dashboard cards, student table, search, and chart."""
    all_students = read_students()
    search_query = request.args.get("q", "").strip().lower()

    displayed_students = all_students
    if search_query and not all_students.empty:
        name_matches = all_students["Name"].astype(str).str.lower().str.contains(
            search_query, na=False
        )
        roll_matches = all_students["Roll No"].astype(str).str.lower().str.contains(
            search_query, na=False
        )
        displayed_students = all_students[name_matches | roll_matches]

    create_percentage_chart(all_students)

    if all_students.empty:
        average_percentage = 0
        passed_count = 0
        failed_count = 0
    else:
        percentages = pd.to_numeric(
            all_students["Percentage"], errors="coerce"
        )
        average_percentage = round(percentages.mean(), 2)
        passed_count = int((all_students["Result"] == "Pass").sum())
        failed_count = int((all_students["Result"] == "Fail").sum())

    summary = {
        "total_students": len(all_students),
        "passed": passed_count,
        "failed": failed_count,
        "average": average_percentage,
    }

    return render_template(
        "index.html",
        students=displayed_students.to_dict("records"),
        summary=summary,
        query=search_query,
        chart_exists=CHART_FILE.exists(),
    )


@app.route("/add", methods=["GET", "POST"])
def add_student():
    """Add a new student result."""
    if request.method == "POST":
        try:
            student = get_form_student()
            dataframe = read_students()

            if student["Roll No"] in dataframe["Roll No"].astype(str).values:
                raise ValueError("That roll number already exists.")

            dataframe = pd.concat(
                [dataframe, pd.DataFrame([student])], ignore_index=True
            )
            dataframe.to_csv(DATA_FILE, index=False)
            flash("Student result added successfully.", "success")
            return redirect(url_for("dashboard"))

        except ValueError as error:
            flash(str(error), "error")

    return render_template(
        "student_form.html",
        student=None,
        subjects=SUBJECTS,
        page_title="Add Student",
    )


@app.route("/edit/<roll_no>", methods=["GET", "POST"])
def edit_student(roll_no):
    """Edit an existing student result."""
    dataframe = read_students()
    row_mask = dataframe["Roll No"].astype(str) == str(roll_no)
    matching_rows = dataframe[row_mask]

    if matching_rows.empty:
        flash("Student record was not found.", "error")
        return redirect(url_for("dashboard"))

    existing_student = matching_rows.iloc[0].to_dict()

    if request.method == "POST":
        try:
            updated_student = get_form_student()
            updated_student["Roll No"] = str(roll_no)

            dataframe.loc[row_mask, COLUMNS] = [
                updated_student[column] for column in COLUMNS
            ]
            dataframe.to_csv(DATA_FILE, index=False)
            flash("Student result updated successfully.", "success")
            return redirect(url_for("dashboard"))

        except ValueError as error:
            flash(str(error), "error")

    return render_template(
        "student_form.html",
        student=existing_student,
        subjects=SUBJECTS,
        page_title="Edit Student",
    )


@app.route("/delete/<roll_no>", methods=["POST"])
def delete_student(roll_no):
    """Delete a student record."""
    dataframe = read_students()
    dataframe = dataframe[dataframe["Roll No"].astype(str) != str(roll_no)]
    dataframe.to_csv(DATA_FILE, index=False)

    flash("Student record deleted.", "success")
    return redirect(url_for("dashboard"))


@app.route("/student/<roll_no>")
def student_details(roll_no):
    """Display marks and calculated result for one student."""
    dataframe = read_students()
    matching_rows = dataframe[
        dataframe["Roll No"].astype(str) == str(roll_no)
    ]

    if matching_rows.empty:
        flash("Student record was not found.", "error")
        return redirect(url_for("dashboard"))

    student = matching_rows.iloc[0].to_dict()
    return render_template(
        "student_details.html",
        student=student,
        subjects=SUBJECTS,
    )


if __name__ == "__main__":
    initialize_data_file()
    app.run(debug=True)
