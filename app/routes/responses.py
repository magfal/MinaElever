from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select
from app.extensions import db
from app.models import (PointTransaction, PointSetting, PointType, Response, ResponseStatus, ResponseType)
from app.routes.students import get_selected_students
from app.services.auth import teacher_required
from app.services.utils import utc_now


responses_bp = Blueprint(
    "responses",
    __name__,
    url_prefix="/responses",
)


@responses_bp.route("/add_observation", methods=["GET", "POST"])
@teacher_required
def add_observation():
    """Visa formuläret och spara en observation för en eller flera elever."""

    if request.method == "GET":
        # Stöd både länken från en enskild elev och ett urval av flera elever.
        student_ids = request.args.getlist("student_ids")
        student_id = request.args.get("student_id")
        if student_id:
            student_ids.append(student_id)

        students = get_selected_students(student_ids)
        if not students:
            abort(400, description="Välj minst en elev.")

        return render_template(
            "responses/add_observation.html",
            students=students,
        )

    # POST: hämta eleverna på nytt och kontrollera lärarens behörighet.
    students = get_selected_students(request.form.getlist("student_ids"))
    if not students:
        abort(400, description="Välj minst en elev.")

    text = request.form.get("text", "").strip()
    if not text:
        flash("Skriv en observation innan du sparar.", "warning")
        return render_template(
            "responses/add_observation.html",
            students=students,
            text=text,
        ), 400

    xp_value = request.form.get("xp", "").strip()
    xp = None
    if xp_value:
        try:
            xp = int(xp_value)
        except ValueError:
            flash("XP måste anges som ett heltal.", "warning")
            return render_template(
                "responses/add_observation.html",
                students=students,
                text=text,
                xp_value=xp_value,
            ), 400

        if xp <= 0:
            flash("XP måste vara större än noll.", "warning")
            return render_template(
                "responses/add_observation.html",
                students=students,
                text=text,
                xp_value=xp_value,
            ), 400

    # Checkboxen är ikryssad som standard i formuläret.
    # Om den saknas i POST är observationen privat.
    is_private = request.form.get("visible") != "on"
    submitted_at = utc_now()
    point_setting = None

    if xp is not None:
        point_setting = db.session.scalar(
            select(PointSetting).where(
                PointSetting.point_type == PointType.TEACHER_REWARD
            )
        )

        if point_setting is None:
            abort(500, description="PointSetting för lärarbelöning saknas.")

    for student in students:
        response = Response(
            student=student,
            author_id=g.user.id,
            type=ResponseType.OBSERVATION,
            status=ResponseStatus.SAVED,
            answer={"text": text},
            is_private=is_private,
            submitted_at=submitted_at,
        )
        db.session.add(response)

        if xp is not None:
            db.session.add(
                PointTransaction(
                    student=student,
                    response=response,
                    point_setting=point_setting,
                    xp=xp,
                    earned_at=submitted_at,
                )
            )

    db.session.commit()

    if len(students) == 1:
        flash(f"Observationen har sparats för {students[0].name}.", "success")
    else:
        flash(f"Observationen har sparats för {len(students)} elever.", "success")

    return redirect(url_for("students.manage"))


@responses_bp.get("/add_note")
@teacher_required
def add_note():
    """Tillfällig kompatibilitetsroute tills kommentarsfunktionen byggs."""
    student_id = request.args.get("student_id", type=int)
    flash("Kommentarsfunktionen är ännu inte ombyggd.", "info")
    if student_id:
        return redirect(url_for("students.student_timeline", student_id=student_id))
    return redirect(url_for("students.manage"))
