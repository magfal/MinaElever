# app/config.py
#
# Samlar konstanter och konfigurationsvärden som används
# på flera ställen i applikationen.
#
# Här ska värden som påverkar applikationens beteende ligga,
# men inte själva Flask-konfigurationen.
#
# Exempel:
# - säkerhetsgränser
# - tidsgränser
# - standardvärden
#
# Miljöberoende värden (databasadress, hemliga nycklar osv)
# bör istället läsas från miljövariabler i __init__.py.

from datetime import timedelta

# Remembertoken
MAX_TOKENS_PER_STUDENT = 5

# Aktivitetsregistrering
ACTIVITY_COUNT_WINDOW = timedelta(hours=24)

# Uppladdningar
MAX_CONTENT_LENGTH = 20 * 1024 * 1024
MAX_UPLOAD_FILE_SIZE = 5 * 1024 * 1024
MAX_RESPONSE_IMAGES = 4
MAX_QUESTION_IMAGES = 4
MAX_IMAGE_PIXELS = 20_000_000