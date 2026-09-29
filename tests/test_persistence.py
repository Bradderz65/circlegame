"""Save files: accounts, scores and settings - including files from the original game."""

import base64
import hashlib
import json

from circleclicker import config as C
from circleclicker.game import difficulty as D
from circleclicker.progression import AccountStore, hash_password
from circleclicker.scores import Leaderboard, ScoreEntry
from circleclicker.settings import Settings
from circleclicker.util import load_json, save_json_atomic


def legacy_hash(password, salt_b64):
    """The original game's password hashing, reimplemented independently."""
    salt = base64.b64decode(salt_b64.encode("utf-8"))
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return base64.b64encode(dk).decode("utf-8")


def write(data_dir, name, data):
    (data_dir / name).write_text(json.dumps(data))


# ----------------------------------------------------------------------
# Accounts
# ----------------------------------------------------------------------
def test_legacy_account_signs_in_with_old_password_hash(data_dir):
    salt = base64.b64encode(b"0123456789abcdef").decode()
    write(data_dir, "users.json", {"brad": {"salt": salt, "password_hash": legacy_hash("hunter2", salt),
                                            "keys": 7, "created_at": 4622}})
    store = AccountStore()
    prof, err = store.verify("brad", "hunter2")
    assert err == "" and prof is not None
    assert prof.keys == 7
    assert store.verify("brad", "wrong")[0] is None
    # names are case-insensitive for signing in
    assert store.verify("BRAD", "hunter2")[0].name == "brad"


def test_hash_password_matches_original_algorithm():
    salt, digest = hash_password("pw")
    assert digest == legacy_hash("pw", salt)


def test_legacy_purchases_migrate_to_upgrades(data_dir):
    salt, digest = hash_password("x")
    write(data_dir, "users.json", {"old": {"salt": salt, "password_hash": digest, "keys": 3, "bonus_lives": 2,
                                           "double_damage": True, "click_radius_helper": True}})
    prof = AccountStore().get("old")
    assert prof.level("bonus_heart") == 2
    assert prof.is_active("double_damage")
    assert prof.is_active("click_helper")
    assert prof.bonus_hearts == 2


def test_new_saves_keep_legacy_fields_in_sync(data_dir):
    store = AccountStore()
    prof, _ = store.create("Mia", "pw")
    prof.add_keys(20)
    assert prof.purchase("bonus_heart")[0]
    assert prof.purchase("double_damage")[0]
    prof.set_active("double_damage", False)
    prof.save()
    raw = json.loads((data_dir / "users.json").read_text())["Mia"]
    assert raw["bonus_lives"] == 1
    assert raw["double_damage"] is False
    assert raw["keys"] == 20 - 2 - 6
    # and it round-trips
    again = AccountStore().get("mia")
    assert again.level("double_damage") == 1 and not again.is_active("double_damage")


def test_account_validation(data_dir):
    store = AccountStore()
    assert store.create("", "pw")[0] is None
    assert store.create("Alex", "")[0] is None
    assert store.create("Alex", "pw")[0] is not None
    prof, err = store.create("alex", "pw2")
    assert prof is None and "taken" in err.lower()


def test_corrupt_users_file_does_not_crash(data_dir):
    (data_dir / "users.json").write_text("{not json")
    store = AccountStore()
    assert store.names() == []
    (data_dir / "users.json").write_text(json.dumps({"a": "not a record", "b": None}))
    assert AccountStore().names() == []


def test_modify_keys_never_goes_negative(data_dir):
    store = AccountStore()
    store.create("Kai", "pw")
    store.modify_keys("kai", 5)
    store.modify_keys("kai", -50)
    assert store.get("Kai").keys == 0


def test_names_sorted_by_most_recent(data_dir):
    store = AccountStore()
    a, _ = store.create("A", "pw")
    b, _ = store.create("B", "pw")
    a.record["last_played"] = 100
    b.record["last_played"] = 200
    assert store.names() == ["B", "A"]


# ----------------------------------------------------------------------
# Leaderboard
# ----------------------------------------------------------------------
def test_legacy_high_scores_are_read(data_dir):
    write(data_dir, "high_scores.json", [
        {"name": "brad", "score": 5000, "round_reached": 12, "difficulty": "Hard (Timed) 60s",
         "click_radius_helper": True, "pipes_disabled": False, "spinners_disabled": False, "keys": 0},
        {"name": "steve", "score": 800, "round_reached": 4},  # oldest format: no difficulty at all
        {"name": "x", "score": "garbage"},
    ])
    lb = Leaderboard()
    assert len(lb.entries) == 2
    hard = lb.top("hard", D.TIMED, 60)
    assert hard[0].name == "brad" and hard[0].wave == 12 and "aim" in hard[0].assists
    assert lb.top("medium", D.ENDLESS)[0].name == "steve"


def test_saved_scores_stay_readable_by_the_original_game(data_dir):
    lb = Leaderboard()
    lb.submit(ScoreEntry(name="Ada", score=1234, wave=9, difficulty="nightmare", mode=D.TIMED, time_limit=120))
    raw = json.loads((data_dir / "high_scores.json").read_text())[0]
    for key in ("name", "score", "round_reached", "difficulty", "click_radius_helper", "pipes_disabled",
                "spinners_disabled"):
        assert key in raw
    assert raw["difficulty"] == "Nightmare (Timed) 120s"
    assert Leaderboard().top("nightmare", D.TIMED, 120)[0].score == 1234


def test_one_best_entry_per_player_per_category(data_dir):
    lb = Leaderboard()
    rank, best = lb.submit(ScoreEntry(name="Ada", score=100, wave=3))
    assert (rank, best) == (1, True)
    rank, best = lb.submit(ScoreEntry(name="ada", score=50, wave=2))
    assert best is False and rank == 1
    assert len(lb.top("medium", D.ENDLESS)) == 1
    lb.submit(ScoreEntry(name="Ada", score=300, wave=5))
    assert lb.top("medium", D.ENDLESS)[0].score == 300
    lb.submit(ScoreEntry(name="Bo", score=200, wave=5))
    assert [e.name for e in lb.top("medium", D.ENDLESS)] == ["Ada", "Bo"]
    # other categories are independent
    lb.submit(ScoreEntry(name="Ada", score=10, wave=1, difficulty="hard"))
    assert lb.personal_best("ada", "hard", D.ENDLESS).score == 10
    assert lb.personal_best("ada", "medium", D.ENDLESS).score == 300


def test_daily_scores_are_kept_per_day(data_dir):
    lb = Leaderboard()
    lb.submit(ScoreEntry(name="Ada", score=10, wave=1, mode=D.DAILY, daily="2026-01-01"))
    lb.submit(ScoreEntry(name="Ada", score=5, wave=1, mode=D.DAILY, daily="2026-01-02"))
    assert lb.top("medium", D.DAILY, daily="2026-01-01")[0].score == 10
    assert lb.top("medium", D.DAILY, daily="2026-01-02")[0].score == 5


def test_leaderboard_trims_each_category(data_dir):
    lb = Leaderboard()
    for i in range(40):
        lb.submit(ScoreEntry(name=f"p{i}", score=i * 10, wave=1))
    top = lb.top("medium", D.ENDLESS, limit=100)
    assert len(top) == 25 and top[0].score == 390


# ----------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------
def test_settings_import_legacy_accessibility_file(data_dir):
    write(data_dir, "accessibility_settings.json", {
        "accessibility": {"pipe_warning_flash": False, "dynamic_background": False, "disable_pipes": True,
                          "music_enabled": False},
        "click_radius": 55,
    })
    s = Settings.load()
    assert s.pipe_warning is False and s.dynamic_background is False and s.disable_pipes is True
    assert s.music_enabled is False and s.assist_radius == 55


def test_settings_round_trip_and_sanitize(data_dir):
    s = Settings.load()
    s.master_volume = 4.0
    s.fps_cap = 77
    s.assist_radius = 1000
    s.show_fps = True
    s.save()
    again = Settings.load()
    assert again.master_volume == 1.0 and again.fps_cap == 240 and again.assist_radius == 100
    assert again.show_fps is True


def test_settings_ignore_bad_values(data_dir):
    write(data_dir, "settings.json", {"master_volume": "loud", "vsync": 0, "unknown": 1})
    s = Settings.load()
    assert s.master_volume == Settings().master_volume
    assert s.vsync is False


def test_atomic_save_leaves_no_temp_files(data_dir):
    path = data_dir / "x.json"
    assert save_json_atomic(path, {"a": 1})
    assert load_json(path, None) == {"a": 1}
    assert [p.name for p in data_dir.iterdir()] == ["x.json"]


def test_data_dir_is_configurable(data_dir):
    assert C.data_path("users.json") == data_dir / "users.json"
