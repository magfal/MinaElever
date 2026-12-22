import secrets
from flask import Blueprint
from flask import (
    Blueprint, 
    render_template, redirect, url_for, abort, jsonify,
    request, session, g)
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import SQLAlchemyError
from app.extensions import db
from app.models import (
    Question, Assignment, Response, Teacher, Student,
    ResponseType, QuestionType, QuestionTemplateLink, ResponseStatus
    )
from app.services.utils import utc_now

student_bp = Blueprint("student", __name__, url_prefix="/student")

def get_autosave_csrf_token():
    """Skapa eller återanvänd en CSRF-token för sessionen."""

    token = session.get("autosave_csrf_token")

    if not token:
        token = secrets.token_urlsafe(32)
        session["autosave_csrf_token"] = token

    return token


def validate_autosave_csrf():
    """Kontrollera att sparbegäran kommer från rätt session."""

    expected = session.get("autosave_csrf_token")
    received = request.form.get("csrf_token")

    return bool(
        expected
        and received
        and secrets.compare_digest(expected, received)
    )


def get_student(student_id):
    if isinstance(g.user, Teacher):
        student = db.session.get(Student, student_id)
        if student is None:
            abort(404)
        return student
    if isinstance(g.user, Student):
        if g.user.id != student_id:
            abort(403)
        return g.user
    abort(403)

def get_active_assignments(student_id):
    """
    Hämtar elevens aktiva uppgifter.

    Varje Assignment returneras endast en gång,
    oavsett hur många frågor den innehåller.
    """

    now = utc_now()

    assignments = db.session.scalars(
        select(Assignment)
        .join(
            Response,
            Response.assignment_id == Assignment.id
        )
        .options(
            joinedload(Assignment.template)
        )
        .where(
            Response.student_id == student_id,
            Response.type == ResponseType.ASSIGNMENT,
            Response.status.in_([
                ResponseStatus.PREPARED,
                ResponseStatus.SAVED
            ]),
            (
                Assignment.start_time.is_(None)
                | (Assignment.start_time <= now)
            ),
            (
                Assignment.end_time.is_(None)
                | (Assignment.end_time > now)
            )
        )
        .distinct()
        .order_by(Assignment.end_time)
    ).all()

    return assignments

def can_edit_assignment(student, assignment, responses):

    # Uppgiften måste innehålla frågesvar
    if not responses:
        return False

    # Alla svar måste vara redigerbara
    if not all(
        response.status in (
            ResponseStatus.PREPARED,
            ResponseStatus.SAVED
        )
        for response in responses
    ):
        return False

    # Eleven får redigera sin egen uppgift
    if isinstance(g.user, Student):
        return g.user.id == student.id

    # Läraren får redigera egna tilldelningar
    if isinstance(g.user, Teacher):
        return assignment.author_id == g.user.id

    return False

def validate_answer(question, answer):
    """Kontrollerar att svaret passar frågetypen."""

    question_type = question.question_type

    if question_type == QuestionType.TEXT:
        return isinstance(answer, str) and len(answer) <= 20000

    if question_type == QuestionType.NUMBER:
        return (
            isinstance(answer, (int, float))
            and not isinstance(answer, bool)
        )

    if question_type == QuestionType.BOOLEAN:
        return isinstance(answer, bool) or answer is None

    if question_type == QuestionType.DATE:
        if answer is None or answer == "":
            return True

        if not isinstance(answer, str):
            return False

        from datetime import date

        try:
            date.fromisoformat(answer)
            return True
        except ValueError:
            return False

    if question_type == QuestionType.SLIDER:
        return (
            isinstance(answer, (int, float))
            and not isinstance(answer, bool)
            and 0 <= answer <= 10
        )

    if question_type == QuestionType.SINGLE_CHOICE:
        valid_ids = {choice.id for choice in question.choices}
        return answer is None or (
            type(answer) is int and answer in valid_ids
        )

    if question_type == QuestionType.MULTIPLE_CHOICE:
        valid_ids = {choice.id for choice in question.choices}

        return (
            isinstance(answer, list)
            and all(type(item) is int for item in answer)
            and len(answer) == len(set(answer))
            and all(item in valid_ids for item in answer)
        )

    return False

@student_bp.route("/")
def index():
    if not isinstance(g.user, Student):
        abort(403)
    return redirect(url_for(
        "student.student_view",
        student_id=g.user.id)
    )

@student_bp.route("/student_view/<int:student_id>")
def student_view(student_id):
    student = get_student(student_id)
    teacher_view = isinstance(g.user, Teacher)
    assignments = get_active_assignments(student.id)
    return render_template(
        "student/dashboard.html",
        student=student,
        assignments=assignments,
        teacher_view=teacher_view
    )

@student_bp.route("/questions/<int:student_id>")
def questions(student_id):
    return redirect(
        url_for("responses.question_list", student_id=student_id)
    )

@student_bp.route("/old_assignments/<int:student_id>")
def old_assignments(student_id):
    return redirect(url_for(
        "student.index")
    )
@student_bp.route("/xp/<int:student_id>")
def xp(student_id):
    return redirect(url_for(
        "student.index")
    )

@student_bp.route("/assignment/<int:assignment_id>/<int:student_id>")
def assignment(assignment_id, student_id):

    student = get_student(student_id)
    teacher_view = isinstance(g.user, Teacher)

    # ----------------------------------------
    # Hämta uppgiften
    # ----------------------------------------

    assignment = db.session.scalar(
        select(Assignment)
        .options(
            joinedload(Assignment.template)
        )
        .where(
            Assignment.id == assignment_id
        )
    )

    if assignment is None:
        abort(404)

    # Lärare får endast öppna egna uppgifter
    if teacher_view and assignment.author_id != g.user.id:
        abort(403)

    # ----------------------------------------
    # Hämta elevens frågesvar
    # ----------------------------------------

    responses = db.session.scalars(
        select(Response)
        .where(
            Response.student_id == student.id,
            Response.assignment_id == assignment.id,
            Response.type == ResponseType.ASSIGNMENT
        )
    ).all()

    # Eleven måste ha fått uppgiften tilldelad
    if not responses:
        abort(404)

    # ----------------------------------------
    # Hämta frågorna i rätt ordning
    # ----------------------------------------

    if assignment.template_id is not None:

        questions = db.session.scalars(
            select(Question)
            .join(
                QuestionTemplateLink,
                QuestionTemplateLink.question_id == Question.id
            )
            .where(
                QuestionTemplateLink.template_id ==
                assignment.template_id
            )
            .order_by(
                QuestionTemplateLink.order_index
            )
        ).all()

    elif assignment.question_id is not None:

        question = db.session.get(
            Question,
            assignment.question_id
        )

        questions = [question] if question else []

    else:
        questions = []

    # ----------------------------------------
    # Koppla svar till frågor
    # ----------------------------------------

    responses_by_question = {
        response.question_id: response
        for response in responses
    }

    saved_answers = {
        response.question_id: response.answer
        for response in responses
    }

    # ----------------------------------------
    # Kontrollera redigeringsbehörighet
    # ----------------------------------------

    can_edit = can_edit_assignment(
        student,
        assignment,
        responses
    )

    # ----------------------------------------
    # Visa uppgiftssidan
    # ----------------------------------------

    return render_template(
        "student/assignment.html",
        assignment=assignment,
        student=student,
        questions=questions,
        responses_by_question=responses_by_question,
        saved_answers=saved_answers,
        teacher_view=teacher_view,
        can_edit=can_edit,
        csrf_token=get_autosave_csrf_token()
    )

@student_bp.route("/assignment/<int:assignment_id>/<int:student_id>/save", methods=["POST"])
def save_assignment_answer(assignment_id, student_id):
    # 1. Kontrollera CSRF
    if not validate_autosave_csrf():
        abort(403)
    # 2. Kontrollera användaren
    student = get_student(student_id)
    # 3. Hämta uppgiften
    assignment = db.session.get(
        Assignment,
        assignment_id
    )
    if assignment is None:
        abort(404)
    # Lärare får endast redigera egna uppgifter
    if isinstance(g.user, Teacher):
        if assignment.author_id != g.user.id:
            abort(403)
    # 4. Hämta elevens uppgift
    responses = db.session.scalars(
        select(Response)
        .where(
            Response.student_id == student.id,
            Response.assignment_id == assignment.id,
            Response.type == ResponseType.ASSIGNMENT
        )
    ).all()
    # 5. Kontrollera redigeringsbehörighet
    if not can_edit_assignment(
        student,
        assignment,
        responses
    ):
        abort(403)
    # 6. Läs formulärdata
    question_id = request.form.get(
        "question_id",
        type=int
    )
    if question_id is None:
        abort(400)
    answer = request.form.get("answer", "")
    # Begränsa svarslängden
    if len(answer) > 20000:
        return "Svaret är för långt.", 400
    # 7. Kontrollera att frågan tillhör uppgiften
    question = db.session.scalar(
        select(Question)
        .join(
            QuestionTemplateLink,
            QuestionTemplateLink.question_id == Question.id
        )
        .where(
            Question.id == question_id,
            QuestionTemplateLink.template_id == assignment.template_id
        )
    )
    if question is None:
        abort(404)
    # Denna första version hanterar textfrågor
    if question.question_type.name != "TEXT":
        return "Frågetypen stöds inte ännu.", 400
    # 8. Hämta befintligt svar
    response = db.session.scalar(
        select(Response)
        .where(
            Response.student_id == student.id,
            Response.assignment_id == assignment.id,
            Response.question_id == question.id,
            Response.type == ResponseType.ASSIGNMENT
        )
    )
    now = utc_now()
    # 9. Skapa eller uppdatera svaret
    if response is None:
        return (
            "Frågesvaret saknas i databasen.",
            404
        )
    response.answer = answer
    response.author_id = g.user.id
    response.status = ResponseStatus.SAVED
    response.last_activity_at = now
    # 11. Spara i databasen
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return "Kunde inte spara svaret.", 500
    # 12. Returnera sparstatus till HTMX
    return render_template(
        "student/partials/save_status.html",
        saved_at=now
    )