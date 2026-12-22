import math
from flask import (
    Blueprint, 
    abort, flash, redirect, render_template, url_for,
    request
    )
from app.extensions import db
from app.services.auth import teacher_required
from app.services.gamification import ensure_point_settings

gamification_bp = Blueprint("gamification", __name__, url_prefix="/gamification")

def parse_integer(value, label, minimum=0, optional=False):
    """Validerar ett heltalsfält."""
    value = value.strip()

    if optional and not value:
        return None

    if not value:
        raise ValueError(f"{label} måste anges.")

    try:
        number = int(value)
    except ValueError:
        raise ValueError(f"{label} måste vara ett heltal.")

    if number < minimum:
        raise ValueError(
            f"{label} måste vara minst {minimum}."
        )

    return number


def parse_float(value, label, minimum=1.0, optional=False):
    """Validerar ett decimaltalsfält."""
    value = value.strip()

    if optional and not value:
        return None

    if not value:
        raise ValueError(f"{label} måste anges.")

    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"{label} måste vara ett tal.")

    if not math.isfinite(number) or number < minimum:
        raise ValueError(
            f"{label} måste vara minst {minimum}."
        )

    return number


@gamification_bp.route(
    "/manage",
    methods=["GET", "POST"]
)
@teacher_required
def manage_rules():

    settings = ensure_point_settings()
    db.session.commit()

    # -----------------------------------------------------
    # GET – visa spelreglerna
    # -----------------------------------------------------
    if request.method == "GET":
        return render_template(
            "gamification/manage.html",
            settings=settings
        )

    # -----------------------------------------------------
    # POST – kontrollera och spara spelreglerna
    # -----------------------------------------------------

    expected_ids = {
        str(setting.id)
        for setting in settings
    }

    submitted_ids = request.form.getlist("setting_ids")

    # Kontrollera att formuläret innehåller exakt
    # de inställningar som finns i databasen.
    if (
        len(submitted_ids) != len(expected_ids)
        or set(submitted_ids) != expected_ids
    ):
        abort(400)

    updates = []
    errors = []

    # -----------------------------------------------------
    # Validera samtliga rader innan något ändras
    # -----------------------------------------------------
    for setting in settings:
        setting_id = setting.id
        activity = setting.point_type.value

        try:
            xp = parse_integer(
                request.form.get(f"xp_{setting_id}", ""),
                f"{activity}: XP",
                minimum=0
            )

            streak = parse_integer(
                request.form.get(f"streak_{setting_id}", ""),
                f"{activity}: Streak",
                minimum=1,
                optional=True
            )

            badge_first = parse_integer(
                request.form.get(f"badge_first_{setting_id}", ""),
                f"{activity}: Första badge-nivån",
                minimum=1,
                optional=True
            )

            badge_growth = parse_float(
                request.form.get(f"badge_growth_{setting_id}", ""),
                f"{activity}: Tillväxtfaktor",
                minimum=1.0,
                optional=True
            )

            badge_icon = request.form.get(
                f"badge_icon_{setting_id}", ""
            ).strip()

            if len(badge_icon) > 100:
                raise ValueError(
                    f"{activity}: Badge-ikonen får vara högst 100 tecken."
                )

            # Badge-inställningarna måste anges tillsammans.
            if (badge_first is None) != (badge_growth is None):
                raise ValueError(
                    f"{activity}: Ange både första badge-nivån "
                    "och tillväxtfaktorn, eller lämna båda tomma."
                )

            updates.append({
                "setting": setting,
                "xp": xp,
                "streak": streak,
                "badge_first": badge_first,
                "badge_growth": badge_growth,
                "badge_icon": badge_icon or None,
            })

        except ValueError as error:
            errors.append(str(error))

    # -----------------------------------------------------
    # Avbryt om någon rad innehåller fel
    # -----------------------------------------------------
    if errors:
        for error in errors:
            flash(error, "danger")

        return redirect(url_for("gamification.manage_rules"))

    # -----------------------------------------------------
    # Spara samtliga inställningar
    # -----------------------------------------------------
    try:
        for update in updates:
            setting = update["setting"]

            setting.xp = update["xp"]
            setting.streak_max_gap_days = update["streak"]
            setting.badge_first_threshold = update["badge_first"]
            setting.badge_growth_factor = update["badge_growth"]
            setting.badge.icon = update["badge_icon"]

        db.session.commit()

    except Exception:
        db.session.rollback()
        raise

    flash("Spelreglerna har sparats.", "success")

    return redirect(url_for("gamification.manage_rules"))
