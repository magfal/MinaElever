from sqlalchemy import select

from app.extensions import db
from app.models import Badge, PointSetting, PointType


def ensure_point_settings():
    """Säkerställer en PointSetting och en Badge för varje PointType.

    Nya enum-värden skapar automatiskt nya inställningar.
    Befintliga inställningar och deras värden lämnas orörda.

    Funktionen flushar ändringarna men committar inte.
    Det görs av den anropande routen.
    """

    settings = db.session.scalars(
        select(PointSetting)
    ).all()

    settings_by_type = {
        setting.point_type: setting
        for setting in settings
    }

    for point_type in PointType:
        setting = settings_by_type.get(point_type)

        if setting is None:
            setting = PointSetting(
                point_type=point_type,
                xp=0
            )
            db.session.add(setting)
            settings_by_type[point_type] = setting

        if setting.badge is None:
            setting.badge = Badge()

    db.session.flush()

    # Returnera i samma ordning som PointType är definierad.
    return [
        settings_by_type[point_type]
        for point_type in PointType
    ]
