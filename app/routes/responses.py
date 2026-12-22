from pathlib import Path
from uuid import uuid4

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from sqlalchemy import select

from app.extensions import db
from app.models import (
    Student,
    Teacher,
    Assignment,
    Media,
    MediaType,
    QuestionVisibility,
    PointTransaction,
    PointSetting,
    PointType,
    Response,
    ResponseStatus,
    ResponseType,
)

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select
from app.extensions import db
from app.models import (Student, Teacher, Assignment, Media, MediaType, QuestionVisibility, PointTransaction, PointSetting, PointType, Response, ResponseStatus, ResponseType)
from app.routes.students import get_selected_students
from app.services.auth import teacher_required
from app.services.utils import utc_now
from pathlib import Path
from uuid import uuid4
from flask import send_file
from app.services.utils import save_image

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

MAX_QUESTION_IMAGES = 4


def can_view_question(question, viewer):
    """Avgör om användaren får se frågan och hela dess tråd."""

    if isinstance(viewer, Teacher):
        return True

    if not isinstance(viewer, Student):
        return False

    # Frågeställaren får alltid se sin egen fråga.
    if viewer.id == question.student_id:
        return True

    if question.visibility == QuestionVisibility.TEACHERS:
        return False

    if question.visibility == QuestionVisibility.ASSIGNMENT:
        if question.assignment_id is None:
            return False

        return db.session.scalar(
            select(Response.id).where(
                Response.student_id == viewer.id,
                Response.assignment_id == question.assignment_id,
                Response.type == ResponseType.ASSIGNMENT,
            ).limit(1)
        ) is not None

    if question.visibility == QuestionVisibility.GROUP:
        return (
            question.student.group_id is not None
            and viewer.group_id == question.student.group_id
        )

    if question.visibility == QuestionVisibility.TEAM:
        if question.team_id is None:
            return False

        return any(team.id == question.team_id for team in viewer.teams)

    return False


def get_question_or_404(question_id):
    question = db.session.get(Response, question_id)

    if question is None or question.type != ResponseType.QUESTION:
        abort(404)

    return question


def save_response_images(response):
    """Sparar uppladdade bilder och kopplar dem till ett Response."""

    files = [
        file for file in request.files.getlist("images")
        if file and file.filename
    ]

    if len(files) > MAX_QUESTION_IMAGES:
        raise ValueError(
            f"Du kan bifoga högst {MAX_QUESTION_IMAGES} bilder."
        )

    for file in files:
        image_data = save_image(file, subfolder="responses")

        if image_data is None:
            continue

        media = Media(
            name=f"{uuid4().hex}_{image_data['name']}",
            filepath=image_data["filepath"],
            media_type=MediaType.IMAGE,
            mime_type=image_data["mime_type"],
            size_bytes=image_data["size_bytes"],
        )

        response.media.append(media)


@responses_bp.route("/questions/<int:student_id>", methods=["GET", "POST"])
def question_list(student_id):
    if not isinstance(g.user, (Student, Teacher)):
        abort(403)

    if isinstance(g.user, Student) and g.user.id != student_id:
        abort(403)

    student = db.session.get(Student, student_id)
    if student is None:
        abort(404)

    if request.method == "POST":
        if not isinstance(g.user, Student):
            abort(403)

        text = request.form.get("text", "").strip()
        if not text:
            flash("Skriv en fråga innan du skickar.", "warning")
            return redirect(url_for("responses.question_list", student_id=student.id))

        assignment_id = request.form.get("assignment_id", type=int)
        visibility_value = request.form.get("visibility", "")
        team_id = request.form.get("team_id", type=int)

        try:
            visibility = QuestionVisibility[visibility_value]
        except KeyError:
            abort(400, description="Ogiltig synlighetsinställning.")

        if assignment_id is not None:
            # Frågan måste gälla en uppgift som eleven har fått.
            has_assignment = db.session.scalar(
                select(Response.id).where(
                    Response.student_id == student.id,
                    Response.assignment_id == assignment_id,
                    Response.type == ResponseType.ASSIGNMENT,
                ).limit(1)
            )

            if not has_assignment:
                abort(403)

            if visibility not in (
                QuestionVisibility.TEACHERS,
                QuestionVisibility.ASSIGNMENT,
            ):
                abort(400)

            team_id = None

        else:
            if visibility not in (
                QuestionVisibility.TEACHERS,
                QuestionVisibility.GROUP,
                QuestionVisibility.TEAM,
            ):
                abort(400)

            if visibility == QuestionVisibility.GROUP:
                if student.group_id is None:
                    abort(400, description="Eleven tillhör ingen klass.")
                team_id = None

            elif visibility == QuestionVisibility.TEAM:
                if team_id is None or not any(
                    team.id == team_id for team in student.teams
                ):
                    abort(400, description="Välj ett team du tillhör.")

            else:
                team_id = None
        now = utc_now()
        question = Response(
            student_id=student.id,
            author_id=g.user.id,
            assignment_id=assignment_id,
            team_id=team_id,
            visibility=visibility,
            type=ResponseType.QUESTION,
            status=ResponseStatus.SAVED,
            answer={"text": text},
            submitted_at=now,
            last_activity_at=now,
        )

        db.session.add(question)

        try:
            save_response_images(question)
            db.session.commit()
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "warning")
            return redirect(url_for("responses.question_list", student_id=student.id))

        flash("Frågan har skickats.", "success")
        return redirect(url_for("responses.question_list", student_id=student.id))

    questions = db.session.scalars(
        select(Response)
        .where(Response.type == ResponseType.QUESTION)
        .order_by(Response.last_activity_at.desc(), Response.created_at.desc())
    ).all()

    visible_questions = [
        question for question in questions
        if can_view_question(question, g.user)
    ]

    assignments = []
    teams = []

    if isinstance(g.user, Student):
        assignments = db.session.scalars(
            select(Assignment)
            .join(
                Response,
                Response.assignment_id == Assignment.id
            )
            .where(
                Response.student_id == student.id,
                Response.type == ResponseType.ASSIGNMENT,
            )
            .distinct()
            .order_by(Assignment.id.desc())
        ).all()

        teams = student.teams

    return render_template(
        "responses/questions.html",
        student=student,
        questions=visible_questions,
        assignments=assignments,
        teams=teams,
        teacher_view=isinstance(g.user, Teacher),
    )


@responses_bp.route("/question/<int:question_id>", methods=["GET"])
def question_detail(question_id):
    question = get_question_or_404(question_id)

    if not can_view_question(question, g.user):
        abort(403)

    comments = db.session.scalars(
        select(Response)
        .where(
            Response.parent_response_id == question.id,
            Response.type == ResponseType.ANSWER,
        )
        .order_by(Response.created_at.asc())
    ).all()

    return render_template(
        "responses/question.html",
        question=question,
        comments=comments,
        student=question.student,
    )


@responses_bp.route("/question/<int:question_id>/comment", methods=["POST"])
def add_question_comment(question_id):
    question = get_question_or_404(question_id)

    if not can_view_question(question, g.user):
        abort(403)

    text = request.form.get("text", "").strip()
    if not text:
        flash("Skriv en kommentar innan du skickar.", "warning")
        return redirect(url_for(
            "responses.question_detail",
            question_id=question.id,
        ))

    comment = Response(
        student_id=question.student_id,
        author_id=g.user.id,
        parent_response_id=question.id,
        type=ResponseType.ANSWER,
        status=ResponseStatus.SAVED,
        answer={"text": text},
        submitted_at=utc_now(),
    )

    db.session.add(comment)

    try:
        save_response_images(comment)
        question.last_activity_at = utc_now()
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "warning")

    return redirect(url_for(
        "responses.question_detail",
        question_id=question.id,
    ))


@responses_bp.route(
    "/question/<int:question_id>/image/<int:media_id>",
    methods=["GET"],
)
def question_image(question_id, media_id):
    question = get_question_or_404(question_id)

    if not can_view_question(question, g.user):
        abort(403)

    # Bilden måste vara kopplad till själva frågan eller en kommentar
    # i just den här tråden.
    response_ids = [question.id]
    response_ids.extend(
        db.session.scalars(
            select(Response.id).where(
                Response.parent_response_id == question.id,
                Response.type == ResponseType.ANSWER,
            )
        ).all()
    )

    media = db.session.scalar(
        select(Media)
        .join(Media.responses)
        .where(
            Media.id == media_id,
            Response.id.in_(response_ids),
            Media.media_type == MediaType.IMAGE,
        )
    )

    if media is None:
        abort(404)

    filepath = Path(media.filepath)
    if not filepath.is_file():
        abort(404)

    return send_file(filepath, mimetype=media.mime_type)