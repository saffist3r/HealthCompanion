from __future__ import annotations

from datetime import date

from app.services.padel import normalize_workout, padel_stats


def test_unlabelled_watch_workouts_are_padel_walks_stay_walks() -> None:
    assert normalize_workout({"name": "Other", "durationMin": 40})["name"] == "Padel"
    assert normalize_workout({"name": "Workout 0", "durationMin": 40})["sportType"] == "padel"
    assert normalize_workout({"name": "Workout 79", "durationMin": 20})["name"] == "Walking"
    assert normalize_workout({"name": "Walking", "durationMin": 20})["sportType"] == "walking"
    # The aggregate catch-up row and unknown types are left alone
    assert normalize_workout({"name": "Other exercise", "durationMin": 22})["name"] == "Other exercise"
    assert normalize_workout({"name": "Workout 74", "durationMin": 22})["name"] == "Workout 74"


def test_sync_stores_padel_and_dashboard_counts_days_once(client, auth_headers) -> None:
    def sync(day: str, workouts: list[dict]) -> None:
        res = client.post(
            "/api/health-data/activity",
            json={"date": day, "steps": 5000, "workouts": workouts, "source": "samsung_health"},
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text

    # One evening split into two watch sessions, plus a walk
    sync("2026-05-04", [{"name": "Other", "durationMin": 50, "calories": 400}, {"name": "Other", "durationMin": 40}, {"name": "Walking", "durationMin": 30}])
    sync("2026-05-20", [{"name": "Workout 0", "durationMin": 90}])
    sync("2026-06-10", [{"name": "Other", "durationMin": 60}])
    # Logged by hand too, for a longer time than the watch saw: the larger one counts
    res = client.post(
        "/api/health-data/sport-matches",
        json={"date": "2026-06-10", "sport": "padel", "result": "win", "durationMin": 120},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text

    activity = client.get("/api/health-data/activity", params={"date": "2026-05-04"}, headers=auth_headers).json()
    assert [w["name"] for w in activity["activity"]["workouts"]] == ["Padel", "Padel", "Walking"]

    stats = client.get("/api/health-data/padel", headers=auth_headers).json()
    may = next(m for m in stats["months"] if m["month"] == "2026-05")
    june = next(m for m in stats["months"] if m["month"] == "2026-06")
    assert may["days"] == 2 and may["hours"] == 3.0  # 90 + 90 minutes, walk excluded
    assert may["kcal"] == 400
    assert june["days"] == 1 and june["hours"] == 2.0
    assert stats["summary"]["daysPlayed"] >= 3
    assert sum(stats["weekdays"]) == stats["summary"]["daysPlayed"]


def test_averages_skip_partial_first_and_running_month(client, auth_headers) -> None:
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        stats = padel_stats(db, ["test-device-0001"], today=date(2026, 8, 15))
    months = {m["month"]: m for m in stats["months"]}
    # May started on the 4th (partial) and August is running: June and July average
    expected = round((months["2026-06"]["hours"] + months["2026-07"]["hours"]) / 2, 1)
    assert stats["summary"]["avgHoursPerMonth"] == expected
