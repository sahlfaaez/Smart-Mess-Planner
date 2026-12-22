import hmac
import re
import secrets
from datetime import date, datetime, timezone
from functools import wraps

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from postgrest.exceptions import APIError
from supabase import Client, create_client
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config

app = Flask(__name__)
app.config.from_object(Config)

MEAL_LABELS = {
    "breakfast": "Breakfast",
    "lunch": "Lunch",
    "dinner": "Dinner",
}

MEAL_TIMES = {
    "breakfast": "7:30 AM – 9:30 AM",
    "lunch": "12:30 PM – 2:30 PM",
    "dinner": "7:30 PM – 9:30 PM",
}

# Lazy-initialized Supabase client (safe for Vercel serverless cold starts)
_supabase_client: Client | None = None


def is_supabase_configured() -> bool:
    """Return True if non-placeholder Supabase credentials are present."""
    url = app.config["SUPABASE_URL"]
    key = app.config["SUPABASE_KEY"]
    if not url or not key:
        return False
    if "your-project-id" in url or "your-supabase" in key:
        return False
    return url.startswith("http://") or url.startswith("https://")


def get_supabase() -> Client:
    """Return a configured Supabase client or raise RuntimeError."""
    global _supabase_client
    if not is_supabase_configured():
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_KEY in your .env file "
            "or Vercel environment variables."
        )
    if _supabase_client is None:
        _supabase_client = create_client(
            app.config["SUPABASE_URL"],
            app.config["SUPABASE_KEY"],
        )
    return _supabase_client


# ---------------------------------------------------------------------------
# Security helpers: CSRF token, auth decorators, validation
# ---------------------------------------------------------------------------
def get_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["_csrf_token"] = token
    return token


def verify_csrf_token() -> bool:
    expected = session.get("_csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    if not expected or not submitted:
        return False
    return hmac.compare_digest(expected, submitted)


@app.context_processor
def inject_globals():
    return {
        "csrf_token": get_csrf_token,
        "current_user": session.get("user"),
        "meal_labels": MEAL_LABELS,
        "meal_times": MEAL_TIMES,
        "supabase_ready": is_supabase_configured(),
        "today_iso": date.today().isoformat(),
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            flash("Please log in to access your dashboard.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(required_role: str):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = session.get("user")
            if not user:
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            if user.get("role") != required_role:
                flash("You do not have permission to access that page.", "error")
                if user.get("role") == "cook":
                    return redirect(url_for("cook_dashboard"))
                return redirect(url_for("student_dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def parse_meal_date(raw: str | None) -> str:
    """Validate YYYY-MM-DD date string or default to today."""
    if not raw:
        return date.today().isoformat()
    raw = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        try:
            return date.fromisoformat(raw).isoformat()
        except ValueError:
            pass
    return date.today().isoformat()


def validate_registration_form(form_data):
    """Validate registration fields and return (cleaned_dict, error_message)."""
    full_name = form_data.get("full_name", "").strip()
    roll_number = form_data.get("roll_number", "").strip().upper()
    user_class = form_data.get("class_name", "").strip()
    hostel_bed = form_data.get("hostel_bed_number", "").strip()
    password = form_data.get("password", "")
    confirm_password = form_data.get("confirm_password", "")

    if not all([full_name, roll_number, user_class, hostel_bed, password, confirm_password]):
        return None, "All fields are required. Please fill out every field."

    if len(full_name) < 2 or len(full_name) > 120:
        return None, "Full Name must be between 2 and 120 characters."

    if len(roll_number) > 60:
        return None, "Roll Number must be 60 characters or fewer."

    if len(user_class) > 60:
        return None, "Class must be 60 characters or fewer."

    if len(hostel_bed) > 40:
        return None, "Hostel Bed Number must be 40 characters or fewer."

    if len(password) < 6:
        return None, "Password must be at least 6 characters long."

    if password != confirm_password:
        return None, "Password and Confirm Password do not match."

    return {
        "full_name": full_name,
        "roll_number": roll_number,
        "class": user_class,
        "hostel_bed_number": hostel_bed,
        "password": password,
    }, None


def handle_registration(role: str, template_name: str):
    """Shared registration logic for both Student and Cook roles."""
    if "user" in session:
        return redirect(
            url_for("cook_dashboard" if session["user"]["role"] == "cook" else "student_dashboard")
        )

    form_values = {}
    if request.method == "POST":
        if not verify_csrf_token():
            flash("Invalid form session. Please try again.", "error")
            return render_template(template_name, form_values=form_values)

        form_values = {
            "full_name": request.form.get("full_name", "").strip(),
            "roll_number": request.form.get("roll_number", "").strip(),
            "class_name": request.form.get("class_name", "").strip(),
            "hostel_bed_number": request.form.get("hostel_bed_number", "").strip(),
        }

        cleaned, error = validate_registration_form(request.form)
        if error:
            flash(error, "error")
            return render_template(template_name, form_values=form_values)

        try:
            sb = get_supabase()
            # Check for duplicate roll number (case-insensitive)
            existing = (
                sb.table("users")
                .select("id")
                .ilike("roll_number", cleaned["roll_number"])
                .execute()
            )
            if existing.data:
                flash(
                    "An account with this Roll Number already exists. Please use a unique Roll Number or log in.",
                    "error",
                )
                return render_template(template_name, form_values=form_values)

            password_hash = generate_password_hash(cleaned["password"])
            payload = {
                "full_name": cleaned["full_name"],
                "roll_number": cleaned["roll_number"],
                "class": cleaned["class"],
                "hostel_bed_number": cleaned["hostel_bed_number"],
                "password_hash": password_hash,
                "role": role,
            }
            sb.table("users").insert(payload).execute()

            role_label = "Student" if role == "student" else "Cook"
            flash(
                f"{role_label} account created successfully! Please log in with your credentials.",
                "success",
            )
            return redirect(url_for("login"))

        except APIError as exc:
            msg = str(exc)
            if "23505" in msg or "duplicate" in msg.lower():
                flash("This Roll Number is already registered.", "error")
            else:
                flash("Database error during registration. Please check your Supabase setup.", "error")
        except RuntimeError as exc:
            flash(str(exc), "error")
        except Exception:
            flash("An unexpected error occurred while creating your account. Please try again.", "error")

    return render_template(template_name, form_values=form_values)


def fetch_meal_options_map(sb: Client) -> dict:
    """Return dict keyed by meal_type with option_1..option_4 and updated_at."""
    result = sb.table("meal_options").select("*").execute()
    options_map = {}
    for row in result.data or []:
        options_map[row["meal_type"]] = {
            "options": [
                row.get("option_1", ""),
                row.get("option_2", ""),
                row.get("option_3", ""),
                row.get("option_4", ""),
            ],
            "option_1": row.get("option_1", ""),
            "option_2": row.get("option_2", ""),
            "option_3": row.get("option_3", ""),
            "option_4": row.get("option_4", ""),
            "updated_at": row.get("updated_at"),
        }
    return options_map


# ---------------------------------------------------------------------------
# Routes: Authentication
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    user = session.get("user")
    if user:
        if user.get("role") == "cook":
            return redirect(url_for("cook_dashboard"))
        return redirect(url_for("student_dashboard"))
    return redirect(url_for("login"))


@app.route("/register/student", methods=["GET", "POST"])
def student_register():
    return handle_registration("student", "student_register.html")


@app.route("/register/cook", methods=["GET", "POST"])
def cook_register():
    return handle_registration("cook", "cook_register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user" in session:
        return redirect(
            url_for("cook_dashboard" if session["user"]["role"] == "cook" else "student_dashboard")
        )

    form_values = {}
    if request.method == "POST":
        if not verify_csrf_token():
            flash("Invalid form session. Please try again.", "error")
            return render_template("login.html", form_values=form_values)

        roll_number = request.form.get("roll_number", "").strip()
        user_class = request.form.get("class_name", "").strip()
        password = request.form.get("password", "")
        form_values = {"roll_number": roll_number, "class_name": user_class}

        if not roll_number or not user_class or not password:
            flash("Please enter your Roll Number, Class, and Password.", "error")
            return render_template("login.html", form_values=form_values)

        try:
            sb = get_supabase()
            result = (
                sb.table("users")
                .select("id, full_name, roll_number, class, hostel_bed_number, password_hash, role")
                .ilike("roll_number", roll_number)
                .execute()
            )
            users = result.data or []
            matched_user = None
            for u in users:
                if (u.get("class") or "").strip().lower() == user_class.lower():
                    matched_user = u
                    break

            if not matched_user or not check_password_hash(
                matched_user.get("password_hash", ""), password
            ):
                flash("Invalid Roll Number, Class, or Password. Please try again.", "error")
                return render_template("login.html", form_values=form_values)

            # Rotate session cleanly on login
            session.clear()
            session.permanent = True
            session["user"] = {
                "id": matched_user["id"],
                "full_name": matched_user["full_name"],
                "roll_number": matched_user["roll_number"],
                "class": matched_user["class"],
                "hostel_bed_number": matched_user["hostel_bed_number"],
                "role": matched_user["role"],
            }
            session["_csrf_token"] = secrets.token_hex(32)

            flash(f"Welcome back, {matched_user['full_name']}!", "success")
            if matched_user["role"] == "cook":
                return redirect(url_for("cook_dashboard"))
            return redirect(url_for("student_dashboard"))

        except RuntimeError as exc:
            flash(str(exc), "error")
        except Exception:
            flash("Unable to verify credentials right now. Please check database connectivity.", "error")

    return render_template("login.html", form_values=form_values)


@app.route("/logout", methods=["POST"])
def logout():
    if not verify_csrf_token():
        flash("Invalid logout request. Please try again.", "error")
        return redirect(url_for("index"))
    session.clear()
    flash("You have been logged out securely.", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Routes: Student Dashboard
# ---------------------------------------------------------------------------
@app.route("/student/dashboard")
@login_required
@role_required("student")
def student_dashboard():
    selected_date = parse_meal_date(request.args.get("date"))
    user_id = session["user"]["id"]
    options_map = {}
    availability_map = {}
    reviews_map = {m: [] for m in Config.MEAL_TYPES}
    db_error = None

    try:
        sb = get_supabase()
        options_map = fetch_meal_options_map(sb)

        avail_res = (
            sb.table("meal_availability")
            .select("*")
            .eq("student_id", user_id)
            .eq("meal_date", selected_date)
            .execute()
        )
        for row in avail_res.data or []:
            availability_map[row["meal_type"]] = row

        rev_res = (
            sb.table("reviews")
            .select("*")
            .eq("student_id", user_id)
            .eq("meal_date", selected_date)
            .order("created_at", desc=True)
            .execute()
        )
        for row in rev_res.data or []:
            m = row.get("meal_type")
            if m in reviews_map:
                reviews_map[m].append(row)

    except RuntimeError as exc:
        db_error = str(exc)
    except Exception:
        db_error = "Could not load meal data from Supabase. Please verify your database connection and schema."

    return render_template(
        "student_dashboard.html",
        selected_date=selected_date,
        meal_types=Config.MEAL_TYPES,
        options_map=options_map,
        availability_map=availability_map,
        reviews_map=reviews_map,
        db_error=db_error,
    )


@app.route("/student/availability", methods=["POST"])
@login_required
@role_required("student")
def submit_availability():
    meal_date = parse_meal_date(request.form.get("meal_date"))
    if not verify_csrf_token():
        flash("Invalid form session. Please try again.", "error")
        return redirect(url_for("student_dashboard", date=meal_date))

    meal_type = request.form.get("meal_type", "").strip().lower()
    is_available_raw = request.form.get("is_available", "").strip().lower()
    selected_food = request.form.get("selected_food", "").strip()
    absence_reason = request.form.get("absence_reason", "").strip()

    if meal_type not in Config.MEAL_TYPES:
        flash("Invalid meal selected.", "error")
        return redirect(url_for("student_dashboard", date=meal_date))

    if is_available_raw not in ("yes", "no"):
        flash(f"Please select YES or NO for {MEAL_LABELS[meal_type]}.", "error")
        return redirect(url_for("student_dashboard", date=meal_date))

    is_available = is_available_raw == "yes"

    try:
        sb = get_supabase()
        if is_available:
            options_map = fetch_meal_options_map(sb)
            meal_opts = options_map.get(meal_type, {}).get("options", [])
            valid_opts = [o for o in meal_opts if o]
            if not valid_opts:
                flash(
                    f"The cook has not added food options for {MEAL_LABELS[meal_type]} yet.",
                    "error",
                )
                return redirect(url_for("student_dashboard", date=meal_date))
            if not selected_food or selected_food not in valid_opts:
                flash(
                    f"Please select one of the available food options for {MEAL_LABELS[meal_type]}.",
                    "error",
                )
                return redirect(url_for("student_dashboard", date=meal_date))
            absence_reason = None
        else:
            if not absence_reason:
                flash(
                    f"Please mention the reason for your absence from {MEAL_LABELS[meal_type]}.",
                    "error",
                )
                return redirect(url_for("student_dashboard", date=meal_date))
            if len(absence_reason) > 500:
                flash("Absence reason must be 500 characters or fewer.", "error")
                return redirect(url_for("student_dashboard", date=meal_date))
            selected_food = None

        payload = {
            "student_id": session["user"]["id"],
            "meal_type": meal_type,
            "meal_date": meal_date,
            "is_available": is_available,
            "selected_food": selected_food,
            "absence_reason": absence_reason,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        sb.table("meal_availability").upsert(
            payload, on_conflict="student_id,meal_type,meal_date"
        ).execute()

        if is_available:
            flash(
                f"{MEAL_LABELS[meal_type]} saved: Available — selected \"{selected_food}\".",
                "success",
            )
        else:
            flash(
                f"{MEAL_LABELS[meal_type]} saved: Not available. Reason recorded.",
                "success",
            )

    except RuntimeError as exc:
        flash(str(exc), "error")
    except Exception:
        flash("Could not save your meal availability. Please try again.", "error")

    return redirect(url_for("student_dashboard", date=meal_date, _anchor=f"meal-{meal_type}"))


@app.route("/student/review", methods=["POST"])
@login_required
@role_required("student")
def submit_review():
    meal_date = parse_meal_date(request.form.get("meal_date"))
    if not verify_csrf_token():
        flash("Invalid form session. Please try again.", "error")
        return redirect(url_for("student_dashboard", date=meal_date))

    meal_type = request.form.get("meal_type", "").strip().lower()
    rating_raw = request.form.get("rating", "").strip()
    feedback = request.form.get("feedback", "").strip()

    if meal_type not in Config.MEAL_TYPES:
        flash("Invalid meal selected for review.", "error")
        return redirect(url_for("student_dashboard", date=meal_date))

    try:
        rating = int(rating_raw)
    except ValueError:
        rating = 0

    if rating < 1 or rating > 5:
        flash(f"Please select a star rating between 1 and 5 for {MEAL_LABELS[meal_type]}.", "error")
        return redirect(url_for("student_dashboard", date=meal_date, _anchor=f"meal-{meal_type}"))

    if not feedback:
        flash(f"Please write your feedback for {MEAL_LABELS[meal_type]}.", "error")
        return redirect(url_for("student_dashboard", date=meal_date, _anchor=f"meal-{meal_type}"))

    if len(feedback) > 1000:
        flash("Feedback must be 1000 characters or fewer.", "error")
        return redirect(url_for("student_dashboard", date=meal_date, _anchor=f"meal-{meal_type}"))

    try:
        sb = get_supabase()
        payload = {
            "student_id": session["user"]["id"],
            "meal_type": meal_type,
            "meal_date": meal_date,
            "rating": rating,
            "feedback": feedback,
        }
        sb.table("reviews").insert(payload).execute()
        flash(
            f"Thank you! Your {rating}-star review for {MEAL_LABELS[meal_type]} has been saved.",
            "success",
        )
    except RuntimeError as exc:
        flash(str(exc), "error")
    except Exception:
        flash("Could not submit your review. Please try again.", "error")

    return redirect(url_for("student_dashboard", date=meal_date, _anchor=f"meal-{meal_type}"))


# ---------------------------------------------------------------------------
# Routes: Cook Dashboard
# ---------------------------------------------------------------------------
@app.route("/cook/dashboard")
@login_required
@role_required("cook")
def cook_dashboard():
    selected_date = parse_meal_date(request.args.get("date"))
    options_map = {}
    available_counts = {m: 0 for m in Config.MEAL_TYPES}
    records_map = {}
    reviews_by_meal = {m: [] for m in Config.MEAL_TYPES}
    db_error = None

    try:
        sb = get_supabase()
        options_map = fetch_meal_options_map(sb)

        # Count students who marked YES (available) per meal for selected_date
        avail_res = (
            sb.table("meal_availability")
            .select("meal_type")
            .eq("meal_date", selected_date)
            .eq("is_available", True)
            .execute()
        )
        for row in avail_res.data or []:
            m = row.get("meal_type")
            if m in available_counts:
                available_counts[m] += 1

        # Load saved meal records for selected_date
        rec_res = (
            sb.table("meal_records")
            .select("*")
            .eq("meal_date", selected_date)
            .execute()
        )
        for row in rec_res.data or []:
            records_map[row["meal_type"]] = row

        # Load student reviews with student full name
        rev_res = (
            sb.table("reviews")
            .select("id, meal_type, meal_date, rating, feedback, created_at, student_id")
            .order("created_at", desc=True)
            .execute()
        )
        rev_rows = rev_res.data or []
        student_ids = list({r["student_id"] for r in rev_rows if r.get("student_id")})
        name_map = {}
        if student_ids:
            users_res = (
                sb.table("users")
                .select("id, full_name")
                .in_("id", student_ids)
                .execute()
            )
            for u in users_res.data or []:
                name_map[u["id"]] = u["full_name"]

        for row in rev_rows:
            m = row.get("meal_type")
            if m in reviews_by_meal:
                reviews_by_meal[m].append(
                    {
                        "student_name": name_map.get(row.get("student_id"), "Student"),
                        "meal_type": m,
                        "meal_name": MEAL_LABELS.get(m, m.title()),
                        "meal_date": row.get("meal_date"),
                        "rating": row.get("rating", 0),
                        "feedback": row.get("feedback", ""),
                        "created_at": row.get("created_at", ""),
                    }
                )

    except RuntimeError as exc:
        db_error = str(exc)
    except Exception:
        db_error = "Could not load dashboard data from Supabase. Please verify your database connection and schema."

    return render_template(
        "cook_dashboard.html",
        selected_date=selected_date,
        meal_types=Config.MEAL_TYPES,
        options_map=options_map,
        available_counts=available_counts,
        records_map=records_map,
        reviews_by_meal=reviews_by_meal,
        db_error=db_error,
    )


@app.route("/cook/options", methods=["POST"])
@login_required
@role_required("cook")
def save_meal_options():
    meal_date = parse_meal_date(request.form.get("meal_date"))
    if not verify_csrf_token():
        flash("Invalid form session. Please try again.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date))

    meal_type = request.form.get("meal_type", "").strip().lower()
    if meal_type not in Config.MEAL_TYPES:
        flash("Invalid meal type.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date))

    opt1 = request.form.get("option_1", "").strip()
    opt2 = request.form.get("option_2", "").strip()
    opt3 = request.form.get("option_3", "").strip()
    opt4 = request.form.get("option_4", "").strip()

    if not all([opt1, opt2, opt3, opt4]):
        flash(f"Please enter all 4 food options for {MEAL_LABELS[meal_type]}.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-options"))

    for opt in (opt1, opt2, opt3, opt4):
        if len(opt) > 120:
            flash("Each food option must be 120 characters or fewer.", "error")
            return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-options"))

    try:
        sb = get_supabase()
        payload = {
            "meal_type": meal_type,
            "option_1": opt1,
            "option_2": opt2,
            "option_3": opt3,
            "option_4": opt4,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        sb.table("meal_options").upsert(payload, on_conflict="meal_type").execute()
        flash(
            f"Food options for {MEAL_LABELS[meal_type]} have been updated successfully.",
            "success",
        )
    except RuntimeError as exc:
        flash(str(exc), "error")
    except Exception:
        flash("Could not save meal options. Please try again.", "error")

    return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-options"))


@app.route("/cook/records", methods=["POST"])
@login_required
@role_required("cook")
def save_meal_records():
    meal_date = parse_meal_date(request.form.get("meal_date"))
    if not verify_csrf_token():
        flash("Invalid form session. Please try again.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date))

    meal_type = request.form.get("meal_type", "").strip().lower()
    if meal_type not in Config.MEAL_TYPES:
        flash("Invalid meal type.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date))

    try:
        students_ate = int(request.form.get("students_ate", "").strip())
        plates_prepared = int(request.form.get("plates_prepared", "").strip())
        plates_wasted = int(request.form.get("plates_wasted", "").strip())
    except ValueError:
        flash("Please enter valid whole numbers for all meal record fields.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-records"))

    if students_ate < 0 or plates_prepared < 0 or plates_wasted < 0:
        flash("Meal record numbers cannot be negative.", "error")
        return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-records"))

    if plates_wasted > plates_prepared:
        flash(
            "Plates wasted cannot be greater than plates prepared.",
            "error",
        )
        return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-records"))

    plates_used = plates_prepared - plates_wasted

    try:
        sb = get_supabase()
        payload = {
            "meal_type": meal_type,
            "meal_date": meal_date,
            "students_ate": students_ate,
            "plates_prepared": plates_prepared,
            "plates_wasted": plates_wasted,
            "plates_used": plates_used,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        sb.table("meal_records").upsert(
            payload, on_conflict="meal_type,meal_date"
        ).execute()
        flash(
            f"{MEAL_LABELS[meal_type]} record saved! Plates Used calculated as {plates_used}.",
            "success",
        )
    except RuntimeError as exc:
        flash(str(exc), "error")
    except Exception:
        flash("Could not save meal record. Please try again.", "error")

    return redirect(url_for("cook_dashboard", date=meal_date, _anchor="section-records"))


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(_err):
    flash("The page you requested was not found.", "error")
    return redirect(url_for("index"))


@app.errorhandler(500)
def server_error(_err):
    flash("An internal server error occurred. Please try again.", "error")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
