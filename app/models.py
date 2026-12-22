from __future__ import annotations
import enum
from typing import Any
from datetime import datetime
from sqlalchemy import JSON, Column, Table, String, Enum, Boolean, Text, ForeignKey, DateTime, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base
from .services.utils import utc_now

# -------------------------------------------------
# ENUMS
# -------------------------------------------------

class QuestionType(enum.Enum):
    TEXT = "Text"
    NUMBER = "Tal"
    BOOLEAN = "Sant/Falskt"
    DATE = "Datum"
    SLIDER = "Slider"
    SINGLE_CHOICE = "Enkelvalsvar"
    MULTIPLE_CHOICE = "Flervalssvar"
    FILE_UPLOAD = "Filuppladdning"

class TagType(enum.Enum):
    SUBJECT = "Ämne"
    AREA = "Område"
    DECK = "Kortlek"
    OTHER = "Etikett"

class MediaType(enum.Enum):
    IMAGE = "Bild"
    VIDEO = "Video"
    AUDIO = "Ljud"
    DOCUMENT = "Dokument"

class AssignmentType(enum.Enum):
    SUBMISSION = "Inlämning"
    PRACTICE = "Övning"

class AssignmentStatus(enum.Enum):
    DRAFT = "Utkast"
    SCHEDULED = "Planerad"
    OPEN = "Öppen"
    CLOSED = "Stängd"
    ARCHIVED = "Arkiverad"

class ResponseType(enum.Enum):
    ASSIGNMENT = "Uppgift"          # Inlämning av uppgift från elev till lärare (en per fråga)
    PRACTICE = "Övning"             # Övning från elev till lärare (en per assignment)
    ASSESSMENT = "Bedömning"        # Bedömning från lärare till elev (en per assignment)
    QUESTION = "Fråga"              # Fråga från elev till lärare eller kamrat
    ANSWER = "Svar"                 # Svar från lärare eller kamrat till elev
    OBSERVATION = "Observation"     # Observation från lärare eller kamrat till elev

class ResponseStatus(enum.Enum):
    PREPARED = "Skapad"
    SAVED = "Sparad"
    SUBMITTED = "Inlämnad"
    ASSESSED = "Bedömd"

class PointType(enum.Enum):
    CORRECT_ANSWER = "Rätt svar"
    ASSIGNMENT_SUBMITTED = "Inlämnad uppgift"
    EARLY_SUBMISSION = "Tidig inlämning"
    WRITTEN_QUESTION = "Skrivit en fråga"
    ANSWERED_QUESTION = "Svarat på en fråga"
    PRACTICE_COMPLETED = "Övat på flashcard"
    TEACHER_REWARD = "Lärare"
    TEACHER_REVIEW = "Lärarbedömning"
    USE_CONCEPTS = "Begrepp"
    DEVELOP = "Utveckla"
    COMMUNICATION = "Kommunikation"
    FOCUS = "Fokus"

class QuestionVisibility(enum.Enum):
    TEACHERS = "Bara lärare"
    ASSIGNMENT = "Alla med samma uppgift"
    GROUP = "Hela klassen"
    TEAM = "Ett team"

# -------------------------------------------------
# ASSOCIATION + JOINT ENTITY TABLES 
# -------------------------------------------------
teacher_group_link = Table(
    "teacher_group_link",
    Base.metadata,
    Column("group_id", ForeignKey("groups.id"), primary_key=True),
    Column("teacher_id", ForeignKey("teachers.id"), primary_key=True),
)

student_team_link = Table(
    "student_team_link",
    Base.metadata,
    Column("team_id", ForeignKey("teams.id"), primary_key=True),
    Column("student_id", ForeignKey("students.id"), primary_key=True),
)

tag_question_link = Table(
    "tag_question_link",
    Base.metadata,
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
    Column("question_id", ForeignKey("questions.id"), primary_key=True),
)

tag_template_link = Table(
    "tag_template_link",
    Base.metadata,
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
    Column("template_id", ForeignKey("templates.id"), primary_key=True),
)

tag_media_link = Table(
    "tag_media_link",
    Base.metadata,
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
    Column("media_id", ForeignKey("media.id"), primary_key=True),
)

question_media_link = Table(
    "question_media_link",
    Base.metadata,
    Column("question_id", ForeignKey("questions.id"), primary_key=True),
    Column("media_id", ForeignKey("media.id"), primary_key=True),
)

response_media_link = Table(
    "response_media_link",
    Base.metadata,
    Column("response_id", ForeignKey("responses.id"), primary_key=True),
    Column("media_id", ForeignKey("media.id"), primary_key=True),
)

class QuestionTemplateLink(Base):
    __tablename__ = "question_template_link"
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), primary_key=True)
    order_index: Mapped[int] = mapped_column(default=0)
    required: Mapped[bool] = mapped_column(default=True)
    extra_data: Mapped[dict|None] = mapped_column(JSON)
    # Relationer
    template: Mapped["Template"] = relationship(back_populates="question_links")
    question: Mapped["Question"] = relationship(back_populates="template_links")

class ResponseRecipient(Base):
    __tablename__ = "response_recipients"
    response_id: Mapped[int] = mapped_column(ForeignKey("responses.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Relationer
    response: Mapped["Response"] = relationship(back_populates="recipients")
    user: Mapped["User"] = relationship(back_populates="received_responses")

# ------------------------------------------------------
# CORE TABLES (QUESTION, TEMPLATE, ASSIGNMENT, RESPONSE
# ------------------------------------------------------

class Question(Base):
    __tablename__ = 'questions'
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    text: Mapped[str] = mapped_column(Text)
    question_type: Mapped[QuestionType] = mapped_column(Enum(QuestionType), default=QuestionType.TEXT, nullable=False)
    expected_answer: Mapped[dict|None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)    
    # Relationer
    author: Mapped[User] = relationship(back_populates="questions_created", foreign_keys=[author_id])
    choices: Mapped[list["Choice"]] = relationship(back_populates="question", cascade="all, delete-orphan")
    template_links: Mapped[list["QuestionTemplateLink"]] = relationship(back_populates="question", cascade="all, delete-orphan")
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="question")
    responses: Mapped[list["Response"]] = relationship(back_populates="question")
    tags: Mapped[list[Tag]] = relationship(secondary=tag_question_link, back_populates="questions")
    media: Mapped[list[Media]] = relationship(secondary=question_media_link, back_populates="questions")

class Template(Base):
    __tablename__ = "templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str|None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Relationer
    author: Mapped[User] = relationship(back_populates="templates_created", foreign_keys=[author_id])
    question_links: Mapped[list["QuestionTemplateLink"]] = relationship(back_populates="template", cascade="all, delete-orphan")
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="template")
    tags: Mapped[list["Tag"]] = relationship(secondary=tag_template_link, back_populates="templates")

class Assignment(Base):
    __tablename__ = "assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id"), nullable=True)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("templates.id"), nullable=True)
    type: Mapped[AssignmentType] = mapped_column(Enum(AssignmentType),  default=AssignmentType.SUBMISSION, nullable=False)
    status: Mapped[AssignmentStatus] = mapped_column(Enum(AssignmentStatus), default=AssignmentStatus.DRAFT, nullable=False)
    label: Mapped[str | None] = mapped_column(String(20))
    start_time: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Relationer
    author: Mapped[User] = relationship(back_populates="assignments_created", foreign_keys=[author_id])
    question: Mapped["Question | None"] = relationship(back_populates="assignments")
    template: Mapped["Template | None"] = relationship(back_populates="assignments")
    responses: Mapped[list["Response"]] = relationship(back_populates="assignment")
    # Constraint
    __table_args__ = (CheckConstraint(
            "(question_id IS NOT NULL AND template_id IS NULL) OR "
            "(question_id IS NULL AND template_id IS NOT NULL)",
            name="ck_assignment_question_or_template"),)

class Response(Base):
    __tablename__ = "responses"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), nullable=False, index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id"), nullable=True)
    assignment_id: Mapped[int | None] = mapped_column(ForeignKey("assignments.id"), nullable=True)
    parent_response_id: Mapped[int | None] = mapped_column(ForeignKey("responses.id"), nullable=True)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    visibility: Mapped[QuestionVisibility | None] = mapped_column(Enum(QuestionVisibility), nullable=True)
    type: Mapped[ResponseType] = mapped_column(Enum(ResponseType), nullable=False)
    status: Mapped[ResponseStatus] = mapped_column(Enum(ResponseStatus), default=ResponseStatus.PREPARED, nullable=False)
    answer: Mapped[Any | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ip_address: Mapped[str | None] = mapped_column(String(100))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    # Relationer
    student: Mapped[Student] = relationship(back_populates="responses", foreign_keys=[student_id])
    author: Mapped[User] = relationship(back_populates="responses_created", foreign_keys=[author_id])
    team: Mapped[Team | None] = relationship(back_populates="responses", foreign_keys=[team_id])
    assignment: Mapped[Assignment | None] = relationship(back_populates="responses")
    question: Mapped[Question | None] = relationship(back_populates="responses")
    media: Mapped[list[Media]] = relationship(secondary=response_media_link, back_populates="responses")
    point_transactions: Mapped[list["PointTransaction"]] = relationship(back_populates="response")
    parent: Mapped[Response | None] = relationship("Response", remote_side="Response.id", back_populates="children")
    children: Mapped[list[Response]] = relationship("Response", back_populates="parent")
    recipients: Mapped[list["ResponseRecipient"]] = relationship(back_populates="response", cascade="all, delete-orphan")

# -------------------------------------------------
# INDIVIDS
# -------------------------------------------------
class Group(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #Relationer
    author: Mapped[User] = relationship(back_populates="groups_created",foreign_keys=[author_id])
    students: Mapped[list[Student]] = relationship(back_populates="group", foreign_keys="Student.group_id", order_by="Student.name")
    teachers: Mapped[list[Teacher]] = relationship(secondary=teacher_group_link, back_populates="groups")

class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)    
    name: Mapped[str] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(String(120))
    # Relationer
    author: Mapped[User] = relationship(back_populates="teams_created", foreign_keys=[author_id])
    students: Mapped[list[Student]] = relationship(secondary=student_team_link, back_populates="teams")
    responses: Mapped[list["Response"]] = relationship(back_populates="team")
    # Contraint
    __table_args__ = (UniqueConstraint("author_id", "name", name="uq_team_author_name"),)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    login_code: Mapped[str] = mapped_column(String(20), unique=True)
    last_seen: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    # Relationer
    remember_tokens: Mapped[list[RememberToken]] = relationship(back_populates="user", cascade="all, delete-orphan")
    groups_created: Mapped[list[Group]] = relationship(back_populates="author", foreign_keys="Group.author_id")
    teams_created: Mapped[list[Team]] = relationship(back_populates="author", foreign_keys="Team.author_id")
    questions_created: Mapped[list[Question]] = relationship(back_populates="author", foreign_keys="Question.author_id")
    templates_created: Mapped[list[Template]] = relationship(back_populates="author", foreign_keys="Template.author_id")
    assignments_created: Mapped[list[Assignment]] = relationship(back_populates="author", foreign_keys="Assignment.author_id")
    responses_created: Mapped[list[Response]] = relationship(back_populates="author", foreign_keys="Response.author_id")
    received_responses: Mapped[list["ResponseRecipient"]] = relationship(back_populates="user")
    # Arv
    __mapper_args__ = {"polymorphic_identity": "user", "polymorphic_on": type}

class Teacher(User):
    __tablename__ = "teachers"
    id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    # Relationer
    groups: Mapped[list["Group"]] = relationship(secondary=teacher_group_link, back_populates="teachers")
    # Arv
    __mapper_args__ = {"polymorphic_identity": "teacher"}

class Student(User):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    group_id: Mapped[int|None] = mapped_column(ForeignKey("groups.id"), nullable=True)  
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Relationer
    group: Mapped["Group|None"] = relationship(back_populates="students", foreign_keys=[group_id])  
    teams: Mapped[list[Team]] = relationship(secondary=student_team_link, back_populates="students")
    responses: Mapped[list[Response]] = relationship(back_populates="student", foreign_keys="Response.student_id")
    point_transactions: Mapped[list[PointTransaction]] = relationship(back_populates="student",cascade="all, delete-orphan")
    student_badges: Mapped[list["StudentBadge"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    # Arv
    __mapper_args__ = {"polymorphic_identity": "student"}
    __table_args__ = (UniqueConstraint("group_id", "name"),)

# -------------------------------------------------
# GAMIFICATION TABLES
# -------------------------------------------------
class PointSetting(Base):
    __tablename__ = "point_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    point_type: Mapped[PointType] = mapped_column(Enum(PointType), unique=True, nullable=False)
    xp: Mapped[int] = mapped_column(default=0, nullable=False)
    streak_max_gap_days: Mapped[int | None]
    badge_first_threshold: Mapped[int | None]
    badge_growth_factor: Mapped[float | None]
    # Relationer
    point_transactions: Mapped[list["PointTransaction"]] = relationship(back_populates="point_setting")
    badge: Mapped["Badge | None"] = relationship(back_populates="point_setting", uselist=False, cascade="all, delete-orphan")
    # Constraints
    __table_args__ = (
        CheckConstraint("xp >= 0", name="ck_point_setting_xp"),
        CheckConstraint(
            "streak_max_gap_days IS NULL OR streak_max_gap_days > 0",
            name="ck_point_setting_streak"
        ),
        CheckConstraint(
            "(badge_first_threshold IS NULL AND badge_growth_factor IS NULL) OR "
            "(badge_first_threshold IS NOT NULL AND badge_growth_factor IS NOT NULL)",
            name="ck_point_setting_badge_pair"
        ),
        CheckConstraint(
            "badge_first_threshold IS NULL OR badge_first_threshold > 0",
            name="ck_point_setting_badge_threshold"
        ),
        CheckConstraint(
            "badge_growth_factor IS NULL OR badge_growth_factor > 1",
            name="ck_point_setting_badge_growth"
        ),
    )

class PointTransaction(Base):
    __tablename__ = "point_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"),  nullable=False, index=True)
    response_id: Mapped[int|None] = mapped_column(ForeignKey("responses.id"), nullable=True)
    point_setting_id: Mapped[int] = mapped_column(ForeignKey("point_settings.id"),nullable=False)
    xp: Mapped[int] = mapped_column(default=0, nullable=False)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Relationer
    student: Mapped[Student] = relationship(back_populates="point_transactions")
    response: Mapped[Response|None] = relationship(back_populates="point_transactions")
    point_setting: Mapped["PointSetting"] = relationship(back_populates="point_transactions")
    # Constraints
    __table_args__ = (CheckConstraint("xp >= 0", name="ck_point_transaction_xp"),)

class Badge(Base):
    __tablename__ = "badges"
    id: Mapped[int] = mapped_column(primary_key=True)
    point_setting_id: Mapped[int] = mapped_column(ForeignKey("point_settings.id"), unique=True, nullable=False)
    icon: Mapped[str|None] = mapped_column(String(100))
    # Relationer
    point_setting: Mapped["PointSetting"] = relationship(back_populates="badge")
    student_badges: Mapped[list["StudentBadge"]] = relationship(back_populates="badge", cascade="all, delete-orphan")

class StudentBadge(Base):
    __tablename__ = "student_badges"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    badge_id: Mapped[int] = mapped_column(ForeignKey("badges.id"), primary_key=True)
    level: Mapped[int] = mapped_column(default=1, nullable=False)
    awarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Relationer
    student: Mapped["Student"] = relationship(back_populates="student_badges")
    badge: Mapped["Badge"] = relationship(back_populates="student_badges")

# -------------------------------------------------
# OTHER TABLES
# -------------------------------------------------

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    tag_type: Mapped[TagType] = mapped_column(Enum(TagType), nullable=False)
    # Relationer
    questions: Mapped[list["Question"]] = relationship(secondary=tag_question_link, back_populates="tags")
    media: Mapped[list["Media"]] = relationship(secondary=tag_media_link, back_populates="tags")
    templates: Mapped[list["Template"]] = relationship(secondary=tag_template_link, back_populates="tags")

class Choice(Base):
    __tablename__ = 'choices'
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey('questions.id'))
    text: Mapped[str] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(default=0)
    is_correct: Mapped[bool] = mapped_column(default=False)
    # Relationer
    question: Mapped["Question"] = relationship(back_populates="choices")

class RememberToken(Base):
    __tablename__ = "remember_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"),index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    ip_address: Mapped[str | None] = mapped_column(String(100))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    # Relationer
    user: Mapped[User] = relationship(back_populates="remember_tokens")

class Media(Base):
    __tablename__ = "media"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    filepath: Mapped[str] = mapped_column(String(500), nullable=False)
    media_type: Mapped[MediaType] = mapped_column(Enum(MediaType))
    mime_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Relationer
    questions: Mapped[list[Question]] = relationship(secondary=question_media_link, back_populates="media")
    responses: Mapped[list[Response]] = relationship(secondary=response_media_link, back_populates="media")
    tags: Mapped[list["Tag"]] = relationship(secondary=tag_media_link, back_populates="media")