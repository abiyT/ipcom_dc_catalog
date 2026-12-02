"""Print what a person sees and counts in a stack, to compare two stacks (S15 restore test).

docker compose -f compose.yaml exec -T app python manage.py shell -c \
    "exec(open('scripts/compare_stack.py').read())"
"""

import re

from django.contrib.auth import get_user_model
from django.test import Client

from apps.catalog.models import Change, Link, Port, Rack, Room

admin = get_user_model().objects.filter(role="administrator", is_active=True).order_by("pk")[0]
client = Client(HTTP_HOST="localhost")
client.force_login(admin)
page = client.get("/sites/DC01/", secure=True).content.decode()
stats = re.findall(r'data-stat="([^"]+)".*?stat-value">([^<]+)<', page, re.S)
latest = list(Change.objects.order_by("-pk").values_list("pk", "action", "subject")[:3])
print("COMPARE rooms", Room.objects.count(), "racks", Rack.objects.count())
print("COMPARE links", Link.objects.count(), "active", Link.objects.filter(status="active").count())
print("COMPARE ports", Port.objects.count(), "changes", Change.objects.count())
print("COMPARE overview", stats)
print("COMPARE latest", latest)
print("COMPARE history page", client.get("/history/", secure=True).status_code)
print("COMPARE export", client.get("/exports/links.csv", secure=True).status_code)
