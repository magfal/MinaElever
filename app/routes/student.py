import secrets
from flask import Blueprint
from flask import (
    Blueprint, 
    render_template, redirect, url_for, abort, jsonify,
    request, session, g, send_file)
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.exc import SQLAlchemyError
from app.extensions import db
from app.models import (
    Question, Assignment, Response, Teacher, Student,
    ResponseType, QuestionType, QuestionTemplateLink, ResponseStatus, Media, MediaType, PointSetting, PointTransaction, PointType, AssignmentType
    )
from app.services.utils import utc_now, save_image
from app.services.auto_grading import grade_answer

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

def get_student_assignments(student_id, category="current"):
    now = utc_now()
    response_type = ResponseType.PRACTICE if category == "practice" else ResponseType.ASSIGNMENT
    query = (select(Assignment).join(Response, Response.assignment_id == Assignment.id)
        .options(joinedload(Assignment.template))
        .where(Response.student_id == student_id, Response.type == response_type)
        .distinct())
    if category == "practice":
        query = query.where(Assignment.type == AssignmentType.PRACTICE)
    else:
        query = query.where(Assignment.type == AssignmentType.SUBMISSION)
        if category == "previous":
            query = query.where(Assignment.end_time.is_not(None), Assignment.end_time <= now)
        else:
            query = query.where(
                (Assignment.start_time.is_(None) | (Assignment.start_time <= now)),
                (Assignment.end_time.is_(None) | (Assignment.end_time > now)))
    return db.session.scalars(query.order_by(Assignment.id.desc())).all()

def get_active_assignments(student_id):
    return get_student_assignments(student_id, "current")


def submitted_assignment_ids(student_id, assignments):
    ids = [a.id for a in assignments if a.type == AssignmentType.SUBMISSION]
    if not ids:
        return set()
    rows = db.session.execute(select(Response.assignment_id, Response.status).where(
        Response.student_id == student_id, Response.assignment_id.in_(ids),
        Response.type == ResponseType.ASSIGNMENT)).all()
    grouped = {}
    for assignment_id, status in rows:
        grouped.setdefault(assignment_id, []).append(status)
    return {aid for aid, statuses in grouped.items() if statuses and all(
        status in (ResponseStatus.SUBMITTED, ResponseStatus.ASSESSED) for status in statuses)}


def can_edit_assignment(student, assignment, responses):

    from app.services.utils import utcify
    if assignment.type != AssignmentType.SUBMISSION:
        return False
    if assignment.end_time is not None and utcify(assignment.end_time) <= utc_now():
        return False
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
    # En inlämning räknas som klar först när samtliga frågesvar är inlämnade.
    submitted_ids = set()
    for item in assignments:
        if item.type == AssignmentType.SUBMISSION:
            statuses = db.session.scalars(select(Response.status).where(
                Response.student_id == student.id,
                Response.assignment_id == item.id,
                Response.type == ResponseType.ASSIGNMENT
            )).all()
            if statuses and all(status in (ResponseStatus.SUBMITTED, ResponseStatus.ASSESSED) for status in statuses):
                submitted_ids.add(item.id)
    return render_template(
        "student/dashboard.html",
        student=student,
        assignments=assignments,
        submitted_ids=submitted_ids,
        teacher_view=teacher_view,
        csrf_token=get_autosave_csrf_token()
    )

@student_bp.route("/questions/<int:student_id>")
def questions(student_id):
    return redirect(
        url_for("responses.question_list", student_id=student_id)
    )

@student_bp.route("/old_assignments/<int:student_id>")
def old_assignments(student_id):
    student = get_student(student_id)
    assignments = get_student_assignments(student.id, "previous")
    return render_template("student/dashboard.html", student=student,
        assignments=assignments, submitted_ids=submitted_assignment_ids(student.id, assignments),
        previous=True, page_title="Tidigare uppgifter",
        teacher_view=isinstance(g.user, Teacher))

@student_bp.route("/practice/<int:student_id>")
def practice(student_id):
    student = get_student(student_id)
    assignments = get_student_assignments(student.id, "practice")
    return render_template("student/practice_list.html", student=student,
        assignments=assignments, teacher_view=isinstance(g.user, Teacher))

@student_bp.route("/xp/<int:student_id>")
def xp(student_id):
    from app.models import StudentBadge, Badge
    student = get_student(student_id)
    transactions = db.session.scalars(select(PointTransaction)
        .options(joinedload(PointTransaction.point_setting))
        .where(PointTransaction.student_id == student.id)
        .order_by(PointTransaction.earned_at.desc(), PointTransaction.id.desc())).all()
    badges = db.session.scalars(select(StudentBadge)
        .options(joinedload(StudentBadge.badge).joinedload(Badge.point_setting))
        .where(StudentBadge.student_id == student.id)).all()
    return render_template("student/progress.html", student=student,
        transactions=transactions, earned_badges=badges,
        total_xp=sum(item.xp for item in transactions),
        teacher_view=isinstance(g.user, Teacher))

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

    from app.routes.responses import can_view_question
    threads = db.session.scalars(select(Response).where(
        Response.assignment_id == assignment.id,
        Response.type == ResponseType.QUESTION,
        Response.parent_response_id.is_not(None))).all()
    visible_threads = {}
    answer_question_ids = {r.id: r.question_id for r in responses}
    for t in threads:
        if can_view_question(t, g.user) and t.parent_response_id in answer_question_ids:
            qid = answer_question_ids[t.parent_response_id]
            visible_threads[qid] = visible_threads.get(qid, 0) + 1

    # ----------------------------------------
    # Visa uppgiftssidan
    # ----------------------------------------

    return render_template(
        "student/assignment.html",
        assignment=assignment,
        student=student,
        questions=questions,
        responses_by_question=responses_by_question,
        visible_threads=visible_threads,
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
    raw_answer = request.form.get("answer", "")
    if len(raw_answer) > 20000:
        return "Svaret är för långt.", 400
    # 7. Kontrollera att frågan tillhör uppgiften
    if assignment.template_id is not None:
        question = db.session.scalar(
            select(Question)
            .join(QuestionTemplateLink, QuestionTemplateLink.question_id == Question.id)
            .where(
                Question.id == question_id,
                QuestionTemplateLink.template_id == assignment.template_id
            )
        )
    elif assignment.question_id == question_id:
        question = db.session.get(Question, question_id)
    else:
        question = None
    if question is None:
        abort(404)
    # Normalisera inkommande formulärvärde till rätt JSON-typ.
    kind = question.question_type
    try:
        if kind == QuestionType.TEXT:
            answer = raw_answer
        elif kind in (QuestionType.NUMBER, QuestionType.SLIDER):
            import math
            answer = None if raw_answer == "" else float(raw_answer.replace(",", "."))
            if answer is not None and not math.isfinite(answer):
                return "Ogiltigt tal.", 400
        elif kind == QuestionType.BOOLEAN:
            answer = None if raw_answer == "" else raw_answer == "true"
            if raw_answer not in ("", "true", "false"):
                return "Ogiltigt val.", 400
        elif kind == QuestionType.DATE:
            answer = raw_answer or None
        elif kind == QuestionType.SINGLE_CHOICE:
            answer = int(raw_answer) if raw_answer else None
        elif kind == QuestionType.MULTIPLE_CHOICE:
            answer = [int(value) for value in request.form.getlist("answer")]
        elif kind == QuestionType.FILE_UPLOAD:
            return "Använd bilduppladdningen för den här frågan.", 400
        else:
            return "Frågetypen stöds inte.", 400
    except ValueError:
        return "Ogiltigt svarsvärde.", 400
    if not validate_answer(question, answer):
        return "Svaret passar inte frågetypen.", 400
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


@student_bp.post("/assignment/<int:assignment_id>/<int:student_id>/image")
def upload_assignment_image(assignment_id, student_id):
    if not validate_autosave_csrf():
        abort(403)
    student = get_student(student_id)
    assignment = db.session.get(Assignment, assignment_id)
    if assignment is None:
        abort(404)
    if isinstance(g.user, Teacher) and assignment.author_id != g.user.id:
        abort(403)
    responses = db.session.scalars(select(Response).where(
        Response.student_id == student.id,
        Response.assignment_id == assignment_id,
        Response.type == ResponseType.ASSIGNMENT
    )).all()
    if not can_edit_assignment(student, assignment, responses):
        abort(403)
    question_id = request.form.get("question_id", type=int)
    response = next((item for item in responses if item.question_id == question_id), None)
    if response is None:
        abort(404)
    if len(response.media) >= 4:
        return "Högst fyra bilder per svar.", 400
    file = request.files.get("image")
    if file is None or not file.filename:
        return "Välj en bild.", 400
    if file.mimetype not in ("image/png", "image/jpeg", "image/webp"):
        return "Endast PNG, JPEG och WebP stöds.", 400
    file.stream.seek(0, 2)
    size = file.stream.tell()
    file.stream.seek(0)
    if size > 25 * 1024 * 1024:
        return "Originalbilden får vara högst 25 MB.", 400
    try:
        metadata = save_image(file, subfolder="student_answers")
    except (ValueError, OSError) as exc:
        return str(exc), 400
    if metadata is None:
        return "Ingen bild kunde sparas.", 400
    media = Media(**metadata, media_type=MediaType.IMAGE)
    response.media.append(media)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        from pathlib import Path
        Path(metadata["filepath"]).unlink(missing_ok=True)
        return "Bilden kunde inte registreras.", 500
    return redirect(url_for("student.assignment", assignment_id=assignment_id, student_id=student_id) + "#question-" + str(question_id), code=303)


@student_bp.get("/assignment/<int:assignment_id>/<int:student_id>/image/<int:media_id>")
def assignment_image(assignment_id, student_id, media_id):
    student = get_student(student_id)
    assignment = db.session.get(Assignment, assignment_id)
    if assignment is None:
        abort(404)
    if isinstance(g.user, Teacher) and assignment.author_id != g.user.id:
        abort(403)
    response = db.session.scalar(select(Response).where(
        Response.student_id == student.id,
        Response.assignment_id == assignment_id,
        Response.type == ResponseType.ASSIGNMENT,
        Response.media.any(Media.id == media_id)
    ))
    if response is None:
        abort(404)
    media = db.session.get(Media, media_id)
    if media is None or media.media_type != MediaType.IMAGE:
        abort(404)
    return send_file(media.filepath, mimetype=media.mime_type)


@student_bp.post("/assignment/<int:assignment_id>/<int:student_id>/image/<int:media_id>/delete")
def delete_assignment_image(assignment_id, student_id, media_id):
    if not validate_autosave_csrf():
        abort(403)
    student = get_student(student_id)
    assignment = db.session.get(Assignment, assignment_id)
    if assignment is None:
        abort(404)
    if isinstance(g.user, Teacher) and assignment.author_id != g.user.id:
        abort(403)
    responses = db.session.scalars(select(Response).where(
        Response.student_id == student.id,
        Response.assignment_id == assignment_id,
        Response.type == ResponseType.ASSIGNMENT
    )).all()
    if not can_edit_assignment(student, assignment, responses):
        abort(403)
    question_id = request.form.get("question_id", type=int)
    response = next((item for item in responses if item.question_id == question_id), None)
    if response is None:
        abort(404)
    media = next((item for item in response.media if item.id == media_id), None)
    if media is None:
        abort(404)
    response.media.remove(media)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return "Kunde inte ta bort bilagan.", 500
    # Ta endast bort kopplingen. En Media-post kan återanvändas;
    # fysisk rensning görs separat när inga referenser återstår.
    return redirect(url_for("student.assignment", assignment_id=assignment_id, student_id=student_id) + "#question-" + str(question_id), code=303)


@student_bp.post("/assignment/<int:assignment_id>/<int:student_id>/submit")
def submit_assignment(assignment_id, student_id):
    """Lås elevens svar och registrera automatiskt förtjänade XP."""
    if not validate_autosave_csrf():
        abort(403)
    if not isinstance(g.user, Student) or g.user.id != student_id:
        abort(403)
    student = get_student(student_id)
    assignment = db.session.get(Assignment, assignment_id)
    if assignment is None:
        abort(404)
    if assignment.type != AssignmentType.SUBMISSION:
        abort(400, description="Övningar lämnas inte in här.")
    from app.services.utils import utcify
    if assignment.end_time is not None and utcify(assignment.end_time) <= utc_now():
        abort(403, description="Uppgiftens deadline har passerat.")
    try:
        # SQLite kan serialisera skrivningar; FOR UPDATE ger radlås där databasen stöder det.
        responses = db.session.scalars(
            select(Response)
            .options(selectinload(Response.question).selectinload(Question.choices))
            .where(
                Response.student_id == student.id,
                Response.assignment_id == assignment.id,
                Response.type == ResponseType.ASSIGNMENT
            ).with_for_update()
        ).all()
        if not responses:
            abort(404)
        if all(r.status == ResponseStatus.SUBMITTED for r in responses):
            from flask import flash
            flash("Uppgiften är redan inlämnad.", "info")
            return redirect(url_for("student.student_view", student_id=student.id), code=303)
        if not all(r.status in (ResponseStatus.PREPARED, ResponseStatus.SAVED) for r in responses):
            abort(409, description="Uppgiften har redan behandlats.")

        setting = db.session.scalar(select(PointSetting).where(PointSetting.point_type == PointType.CORRECT_ANSWER))
        if setting is None:
            abort(503, description="Spelregeln för rätt svar saknas.")
        now = utc_now()
        for response in responses:
            if grade_answer(response.question, response.answer) is True:
                already = db.session.scalar(
                    select(PointTransaction.id)
                    .join(PointTransaction.point_setting)
                    .where(PointTransaction.response_id == response.id,
                           PointSetting.point_type == PointType.CORRECT_ANSWER)
                    .limit(1)
                )
                if already is None:
                    db.session.add(PointTransaction(
                        student_id=student.id,
                        response=response,
                        point_setting=setting,
                        xp=setting.xp,
                        earned_at=now
                    ))
            response.status = ResponseStatus.SUBMITTED
            response.submitted_at = now
            response.last_activity_at = now
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    from flask import flash
    flash("Uppgiften har lämnats in. Eventuella XP har registrerats!", "success")
    return redirect(url_for("student.student_view", student_id=student.id), code=303)
