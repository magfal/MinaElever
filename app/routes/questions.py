import re
from urllib.parse import urlparse
from datetime import date, timedelta
from flask import (
    Blueprint, 
    render_template, redirect, url_for, flash, abort,
    request, g
    )
from sqlalchemy import select, case
from sqlalchemy.orm import selectinload
from app.extensions import db
from app.models import (
    Media, Tag, Question, Template, Choice,
    TagType, QuestionType, QuestionTemplateLink, MediaType
    ) 
from app.services.auth import teacher_required
from app.services.utils import utc_now, utcify
from app.services.tags import get_selected_tags
from app.routes.assignments import assignment_status

questions_bp = Blueprint(
    "questions",
    __name__,
    url_prefix="/questions",
)

# -------------------------------------------------
# HJÄLPFUNKTIONER
# -------------------------------------------------

def question_action(question):
    if not question.template_links:
        return "new"
    for link in question.template_links:
        if any(
            assignment_status(assignment) == "Avslutad"
            for assignment in link.template.assignments
        ):
            return "locked"
    return "active"

def get_question_form_data():
    """Hämta data som behövs till frågeformuläret."""
    question_types = list(QuestionType)
    tag_types = list(TagType)
    tags = db.session.scalars(
        select(Tag).order_by(Tag.name)
        ).all()
    return question_types, tag_types, tags

def get_media_from_question_text(text):
    names = re.findall(r"\[([^\[\]:]+)(?::\d+)?\]", text)
    if not names:
        return []
    return (
        db.session.query(Media)
        .filter(
            Media.name.in_(names),
            Media.media_type == MediaType.IMAGE,
        )
        .all()
    )

def question_is_locked(question):
    now = utc_now()
    return any(
        assignment.end_time is not None
        and utcify(assignment.end_time) < now
        for link in question.template_links
        for assignment in link.template.assignments
    )

def get_safe_return_url(value, default):
    if not value:
        return url_for(default)
    parsed = urlparse(value)
    if (
        parsed.scheme
        or parsed.netloc
        or not value.startswith("/")
        or value.startswith("//")
    ):
        return url_for(default)
    return value

def populate_question_answer(question):
    question_type = question.question_type
    # --------------------------------
    # TEXT
    # --------------------------------
    if question_type == QuestionType.TEXT:
        answers = [
            answer.strip()
            for answer in request.form.getlist(
                "correct_answers"
            )
            if answer.strip()
        ]
        question.expected_answer = (
            {"answers": answers}
            if answers
            else None
        )
    # --------------------------------
    # NUMBER
    # --------------------------------
    elif question_type == QuestionType.NUMBER:
        value = request.form.get("correct_number", "").strip()
        mode = request.form.get("number_tolerance_mode", "exact")
        tolerance_text = request.form.get("number_tolerance_percent", "0").strip() or "0"
        if mode not in ("exact", "percent"):
            raise ValueError("Ogiltigt toleransläge.")
        try:
            from math import isfinite
            correct = float(value) if value else None
            tolerance = float(tolerance_text) if mode == "percent" else 0.0
            if (correct is not None and not isfinite(correct)) or not isfinite(tolerance):
                raise ValueError
            if tolerance < 0 or tolerance > 100:
                raise ValueError
            if mode == "percent" and correct == 0:
                raise ValueError("Procentuell tolerans kan inte användas med facit 0.")
        except ValueError:
            raise ValueError("Ange ett giltigt tal och tolerans mellan 0 och 100 procent.")
        question.expected_answer = ({
            "answer": correct,
            "tolerance": {"type": mode, "value": tolerance},
        } if correct is not None else None)
    # --------------------------------
    # BOOLEAN
    # --------------------------------
    elif question_type == QuestionType.BOOLEAN:
        value = request.form.get("correct_boolean")
        if value is not None:
            question.expected_answer = {
                "answer": value == "true"
            }
        else:
            question.expected_answer = None
    # --------------------------------
    # DATE
    # --------------------------------
    elif question_type == QuestionType.DATE:
        value = request.form.get(
            "correct_date",
            ""
        ).strip()
        if value:
            try:
                parsed_date = date.fromisoformat(value)
                question.expected_answer = {
                    "answer": parsed_date.isoformat()
                }
            except ValueError:
                raise ValueError(
                    "Ogiltigt datum."
                )
        else:
            question.expected_answer = None
    # --------------------------------
    # SLIDER
    # --------------------------------
    elif question_type == QuestionType.SLIDER:
        value = request.form.get(
            "correct_number",
            ""
        ).strip()
        if value:
            try:
                question.expected_answer = {
                    "answer": float(value)
                }
            except ValueError:
                raise ValueError(
                    "Rätt svar måste vara ett tal."
                )
        else:
            question.expected_answer = None
    # --------------------------------
    # SINGLE CHOICE
    # --------------------------------
    elif question_type == QuestionType.SINGLE_CHOICE:
        choice_options = [
            value.strip()
            for value in request.form.getlist(
                "choice_options"
            )
            if value.strip()
        ]
        correct_index = request.form.get(
            "correct_choice_index"
        )
        if correct_index is not None:
            try:
                correct_index = int(correct_index)
            except ValueError:
                correct_index = None
        question.choices.clear()
        for index, choice_text in enumerate(choice_options):
            question.choices.append(
                Choice(
                    text=choice_text,
                    is_correct=(
                        correct_index == index
                    )
                )
            )
        question.expected_answer = None
    # --------------------------------
    # MULTIPLE CHOICE
    # --------------------------------
    elif question_type == QuestionType.MULTIPLE_CHOICE:
        choice_options = [
            value.strip()
            for value in request.form.getlist(
                "choice_options"
            )
            if value.strip()
        ]
        correct_indexes = {
            int(value)
            for value in request.form.getlist(
                "correct_choice_indexes"
            )
            if value.isdigit()
        }
        question.choices.clear()
        for index, choice_text in enumerate(choice_options):
            question.choices.append(
                Choice(
                    text=choice_text,
                    is_correct=(
                        index in correct_indexes
                    )
                )
            )
        question.expected_answer = None
    # --------------------------------
    # FILE UPLOAD
    # --------------------------------
    elif question_type == QuestionType.FILE_UPLOAD:
        question.expected_answer = None

# -------------------------------------------------
# HANTERA FRÅGOR
# -------------------------------------------------
@questions_bp.get("/manage")
@teacher_required
def manage():
    search = request.args.get("search", "").strip()
    tag_type_name = request.args.get("tag_type", "").strip()
    question_type_name = request.args.get("question_type", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    media_id = request.args.get("media_id", type=int)
    tag_ids = request.args.getlist("tag_ids", type=int)

    page_mode = request.args.get("page_mode", "questions")
    template_id = request.args.get("template_id", type=int)

    # Hämta mall om vi befinner oss i redigeringsläge.
    template = None

    if page_mode == "template_edit":
        template = db.session.get(Template, template_id)

        if template is None:
            abort(404)

    elif page_mode not in ("questions", "template_new"):
        abort(400)

    # Bestäm aktuellt frågeurval.
    selection_submitted = (
        request.args.get("selection_submitted") == "1"
    )

    if selection_submitted:
        selected_question_ids = set(
            request.args.getlist(
                "selected_question_ids",
                type=int,
            )
        )
    elif page_mode == "template_edit":
        selected_question_ids = {
            link.question_id
            for link in template.question_links
        }
    else:
        selected_question_ids = set(
            request.args.getlist(
                "selected_question_ids",
                type=int,
            )
        )

    selected_tag_ids = [str(tag_id) for tag_id in tag_ids]

    # Grundfråga med relationer.
    query = (
        select(Question)
        .options(
            selectinload(Question.template_links)
            .selectinload(QuestionTemplateLink.template)
            .selectinload(Template.assignments),
        )
    )

    # Filter.
    if media_id:
        query = query.where(
            Question.media.any(Media.id == media_id)
        )

    for tag_id in tag_ids:
        query = query.where(
            Question.tags.any(Tag.id == tag_id)
        )

    if tag_type_name:
        try:
            tag_type = TagType[tag_type_name]
        except KeyError:
            tag_type = None

        if tag_type:
            query = query.where(
                Question.tags.any(Tag.tag_type == tag_type)
            )

    if question_type_name:
        try:
            question_type = QuestionType[question_type_name]
        except KeyError:
            question_type = None

        if question_type:
            query = query.where(
                Question.question_type == question_type
            )

    if date_from:
        try:
            date_from = date.fromisoformat(date_from)
        except ValueError:
            date_from = None

    if date_from:
        query = query.where(
            Question.created_at >= date_from
        )

    if date_to:
        try:
            date_to = date.fromisoformat(date_to)
        except ValueError:
            date_to = None

    if date_to:
        query = query.where(
            Question.created_at < date_to + timedelta(days=1)
        )

    if search:
        terms = [
            term.strip()
            for term in search.split()
            if len(term.strip()) >= 2
        ]

        if terms:
            score = sum(
                case(
                    (Question.text.ilike(f"%{term}%"), 1),
                    else_=0,
                )
                for term in terms
            )

            query = (
                query
                .where(score > 0)
                .order_by(score.desc())
                .limit(100)
            )
        else:
            query = query.limit(100)
    else:
        query = (
            query
            .order_by(Question.created_at.desc())
            .limit(100)
        )

    # Valda frågor hämtas oberoende av filtren.
    selected_questions = db.session.scalars(
        select(Question)
        .where(Question.id.in_(selected_question_ids))
        .order_by(Question.created_at.desc())
    ).all() if selected_question_ids else []

    # Tillgängliga frågor påverkas av filtren.
    available_questions = db.session.scalars(
        query.where(
            ~Question.id.in_(selected_question_ids)
        )
    ).all()

    # HTMX: returnera endast frågetabellerna.
    if request.headers.get("HX-Request"):
        return render_template(
            "questions/_questions_selection.html",
            page_mode=page_mode,
            template=template,
            selected_questions=selected_questions,
            available_questions=available_questions,
            selected_question_ids=selected_question_ids,
            question_action=question_action,
        )

    # Vanlig sidladdning.
    question_types, tag_types, tags = get_question_form_data()
    today = utc_now().strftime("%Y-%m-%d")

    return render_template(
        "questions/manage.html",
        page_mode=page_mode,
        template=template,
        selected_questions=selected_questions,
        available_questions=available_questions,
        selected_question_ids=selected_question_ids,
        tags=tags,
        tag_types=tag_types,
        question_types=question_types,
        today=today,
        selected_tag_ids=selected_tag_ids,
        tag_type_name=tag_type_name,
        question_type_name=question_type_name,
        date_from=date_from,
        date_to=date_to,
        search=search,
        media_id=media_id,
        question_action=question_action,
    )

# -------------------------------------------------
# NY FRÅGA
# -------------------------------------------------
@questions_bp.get("/new")
@teacher_required
def new_form():
    return_url = get_safe_return_url(
        request.args.get("return_url"),
        "questions.manage",
    )
    question_types, tag_types, tags = get_question_form_data()
    media = (
        db.session.query(Media)
        .filter(Media.media_type == MediaType.IMAGE)
        .order_by(Media.created_at.desc())
        .all()
    )

    media_tags = (
        db.session.query(Tag)
        .order_by(Tag.name)
        .all()
    )

    media_map = {
        item.name: item.id
        for item in media
    }

    return render_template(
        "questions/new.html",
        question=None,
        question_types=question_types,
        tags=tags,
        tag_types=tag_types,
        question_data=None,
        media=media,
        media_tags=media_tags,
        media_map=media_map,
        return_url=return_url,
    )

@questions_bp.post("/new")
@teacher_required
def create_question():
    return_url = get_safe_return_url(
        request.form.get("return_url"),
        "questions.manage",
    )
    text = request.form.get("text", "").strip() 
    question_type_name = request.form.get("question_type", QuestionType.TEXT.name).strip()    
    if not text:
        flash("Frågan måste innehålla text.", "warning")
        return redirect(url_for("questions.new_form", return_url=return_url)) 
    try:
        question_type = QuestionType[question_type_name]
    except KeyError:
        flash("Ogiltig svarstyp.", "danger")
        return redirect(url_for("questions.new_form", return_url=return_url)) 
    
    # -------------------------------------------------
    # SKAPA FRÅGA
    # -------------------------------------------------
    question = Question(
        text=text,
        question_type=question_type,
        author_id=g.user.id,
    )

    question.media = get_media_from_question_text(question.text)
    # -------------------------------------------------
    # TAGGAR
    # -------------------------------------------------
    question.tags = get_selected_tags()   
    try:
        populate_question_answer(question)
    except ValueError as error:
        flash(str(error), "danger")
        return redirect(url_for("questions.new_form", return_url=return_url)) 
    db.session.add(question)
    db.session.commit()
    flash(
        "Frågan har sparats.",
        "success"
    )
    return redirect(return_url)

# -------------------------------------------------
# KOPIERA FRÅGA
# -------------------------------------------------
@questions_bp.post("/copy/<int:question_id>")
@teacher_required
def copy_question(question_id):
    return_url = get_safe_return_url(
        request.form.get("return_url"),
        "questions.manage",
    )
    source = db.session.get(
        Question,
        question_id,
    )

    if source is None:
        abort(404)

    text = request.form.get(
        "text",
        "",
    ).strip()

    question_type_name = request.form.get(
        "question_type",
        "",
    ).strip()

    if not text:
        flash(
            "Frågan måste innehålla text.",
            "warning",
        )
        return redirect(
            url_for(
                "questions.edit_question",
                question_id=source.id,
                return_url=return_url,
            )
        )

    try:
        question_type = QuestionType[
            question_type_name
        ]
    except KeyError:
        flash(
            "Ogiltig svarstyp.",
            "danger",
        )
        return redirect(
            url_for(
                "questions.edit_question",
                question_id=source.id,
                return_url=return_url,
            )
        )

    # Ny fråga
    question = Question(
        text=text,
        question_type=question_type,
        author_id=g.user.id,
    )

    # Taggar från formuläret
    question.tags = get_selected_tags()

    # Facit och svarsalternativ från formuläret
    try:
        populate_question_answer(question)
    except ValueError as error:
        flash(
            str(error),
            "danger",
        )
        return redirect(
            url_for(
                "questions.edit_question",
                question_id=source.id,
                return_url=return_url,
            )
        )

    # Återanvänd samma Media-poster som originalfrågan
    question.media = get_media_from_question_text(question.text)
    db.session.add(question)
    db.session.commit()

    flash(
        "Frågan kopierades.",
        "success",
    )
    return redirect(return_url)

# -------------------------------------------------
# REDIGERA FRÅGA
# -------------------------------------------------
@questions_bp.get("/edit/<int:question_id>")
@teacher_required
def edit_question(question_id):
    return_url = get_safe_return_url(
        request.args.get("return_url"),
        "questions.manage",
    )
    question = db.session.get(Question, question_id)
    if question is None:
        abort(404)
    question_types, tag_types, tags = get_question_form_data()
    media = (
        db.session.query(Media)
        .filter(Media.media_type == MediaType.IMAGE)
        .order_by(Media.created_at.desc())
        .all()
    )
    media_tags = (
        db.session.query(Tag)
        .order_by(Tag.name)
        .all()
    )
    media_map = {
        item.name: item.id
        for item in media
    }
    return render_template(
        "questions/new.html",
        question=question,
        question_is_locked=question_is_locked(question),
        question_types=question_types,
        tags=tags,
        tag_types=tag_types,
        question_data={
            "expected_answer": question.expected_answer,
            "choices": [
                {
                    "text": choice.text,
                    "is_correct": choice.is_correct,
                }
                for choice in question.choices
            ],
        },
        media=media,
        media_tags=media_tags,
        media_map=media_map,
        return_url=return_url,
    )

@questions_bp.post("/edit/<int:question_id>")
@teacher_required
def update_question(question_id):
    return_url = get_safe_return_url(
        request.form.get("return_url"),
        "questions.manage",
    )
    question = db.session.get(
        Question,
        question_id,
    )
    if question is None:
        abort(404)
    if question_is_locked(question):
        abort(403)
    text = request.form.get("text", "").strip()
    question_type_name = request.form.get(
        "question_type",
        "",
    ).strip()
    if not text:
        flash("Frågan måste innehålla text.", "warning")
        return redirect(
            url_for(
                "questions.edit_question",
                question_id=question.id,
                return_url=return_url,
            )
        )
    try:
        question_type = QuestionType[
            question_type_name
        ]
    except KeyError:
        flash("Ogiltig svarstyp.", "danger")
        return redirect(
            url_for(
                "questions.edit_question",
                question_id=question.id,
                return_url=return_url,
            )
        )
    question.text = text
    question.media = get_media_from_question_text(text)
    question.question_type = question_type
    question.tags = get_selected_tags()
    try:
        populate_question_answer(question)
    except ValueError as error:
        flash(str(error), "danger")
        return redirect(
            url_for(
                "questions.edit_question",
                question_id=question.id,
                return_url=return_url,
            )
        )
    db.session.commit()
    flash("Frågan uppdaterades.", "success")
    return redirect(return_url)

# -------------------------------------------------
# REDIGERA FRÅGA
# -------------------------------------------------
@questions_bp.post("/delete_question/<int:question_id>")
@teacher_required
def delete_question(question_id):
    question = db.session.get(Question, question_id)
    if not question:
        flash("Frågan hittades inte.", "danger")
        return redirect(url_for("questions.manage"))
    if question.template_links:
        flash(
            "Frågan används i en mall och kan därför inte tas bort.",
            "danger"
        )
        return redirect(url_for("questions.manage"))
    if question.responses:
        flash(
            "Frågan har elevsvar och kan därför inte tas bort permanent.",
            "danger"
        )
        return redirect(url_for("questions.manage"))
    db.session.delete(question)
    db.session.commit()
    flash("Frågan togs bort permanent.", "success")
    return redirect(url_for("questions.manage"))
