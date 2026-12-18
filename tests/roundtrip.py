"""Use an on-disk database to prove concurrent booking exclusion and non-destructive recovery."""

import io
import os
import sys
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def run(work):
    source = work / "source"
    os.environ["DATA_DIR"] = str(source)
    import django

    django.setup()
    from django.contrib.auth.models import User
    from django.core.exceptions import ValidationError
    from django.core.management import call_command
    from django.db import connections

    from ops.snapshot import read_snapshot, write_snapshot
    from parking.models import Household, Property
    from parking.services import active, add_homes, home_hash, record, register

    call_command("migrate", interactive=False, verbosity=0)
    user = User.objects.create_user(username="operator@example.org", is_staff=True)
    site = Property.objects.create(name="Test", tz="UTC")
    zone = site.zones.create(name="Courtyard")
    rows = add_homes(site, ["One"], "Sample")
    home = site.homes.get()
    barrier = threading.Barrier(6)

    def claim(n):
        barrier.wait()
        try:
            register(
                home,
                {"plate": f"SYN{n}", "region": "WA", "request_id": uuid.uuid4(), "hours": 2},
                generation=1,
            )
            return True
        except ValidationError as e:
            assert "limit" in str(e)
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(claim, range(6))) == 1
    assert active(site).count() == 1
    print("Six concurrent requests, exactly one active permit.")
    record(
        site,
        user,
        {
            "plate": "FAKE4",
            "region": "WA",
            "zone": zone,
            "image": b"synthetic-evidence",
            "notes": "sample",
            "slip": "",
            "delivered": False,
            "reason": "permit",
            "request_id": uuid.uuid4(),
        },
        "incident",
    )
    stream = io.BytesIO()
    write_snapshot(source, stream)
    dest = work / "restored"
    stream.seek(0)
    read_snapshot(stream, dest)
    assert (source / "app.key").read_bytes() == (dest / "app.key").read_bytes()
    stream.seek(0)
    try:
        read_snapshot(stream, dest)
    except ValueError as exc:
        assert "Refusing" in str(exc)
    else:
        raise AssertionError("Restore should reject a nonempty destination")
    connections.close_all()
    connections["default"].settings_dict["NAME"] = dest / "parking.sqlite3"
    assert Household.objects.get(digest=home_hash(rows[0][1])).pk == home.pk
    assert active(site).count() == 1
    assert zone.checks.get().incident.image == b"synthetic-evidence"
    connections.close_all()
    print(
        "Backup recovered household access, permits and evidence on a fresh volume. Overwrite refused."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp))
