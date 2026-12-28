# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from countries import COUNTRIES

# DB_PATH = Path.home() / ".swimsql" / "swimsql.db"  # module-level constant
# BACKUP_FOLDER = Path.home() / "SwimSQL Backups"  # visible to the user

DB_PATH = Path.home() / ".swimsql-dev" / "swimsql-dev.db"  # development database
# Development backups stay apart, so they can never be restored into a real database.
BACKUP_FOLDER = Path.home() / ".swimsql-dev" / "backups"

# Kinds of backup: the last part of a backup's name.
USER_BACKUP = "user_backup"  # made from the menu
UPGRADE_BACKUP = "upgrade_backup"  # made automatically before an upgrade
RESTORE_BACKUP = "restore_backup"  # made automatically before a restore

# Tables that every version of SwimSQL has; a file without them is not a
# SwimSQL database.
SWIMSQL_TABLES = {
    "clubs",
    "swimmers",
    "meets",
    "performances_metres",
    "performances_yards",
}

# Shape of the database this code expects. Stored in the file as SQLite's
# user_version; 0 means a database from v1.1.0 or earlier, which never set it.
SCHEMA_VERSION = 4

# Without a licence, adding stops at this many performances (metres and yards
# together, relay entries included).
TRIAL_LIMIT = 20

# Medals a performance can record, as stored in the database. The performance
# tables refuse any other value; no medal is stored as NULL (None in Python).
MEDALS = ("gold", "silver", "bronze")

# Whether a valid licence key was found. Set by the app at startup, after the key
# check (licensing.py); False means trial mode.
licensed = False


class DatabaseTooNewError(Exception):
    """The database was created by a newer version of SwimSQL."""


class TrialLimitError(Exception):
    """Adding a performance would go beyond the trial limit."""


class NotASwimSQLDatabaseError(Exception):
    """The chosen file is not a SwimSQL database."""


# Setup
def get_schema_version(path):
    """
    Return the schema version stored in the database file at path.
    Opens the file read-only, so this check itself can never write to it.
    Returns 0 for a missing file (there is nothing to refuse).
    """
    if not Path(path).exists():
        return 0
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def backup_folder():
    """
    Return the backups folder, creating it first if it does not exist yet (for
    example on a new computer).
    """
    BACKUP_FOLDER.mkdir(parents=True, exist_ok=True)
    return BACKUP_FOLDER


def backup_database(kind):
    """
    Copy the database file into the backups folder and return the path of the
    copy. The name holds the date and time of the backup, the database's own
    name and the kind of backup (USER_BACKUP, UPGRADE_BACKUP or RESTORE_BACKUP),
    e.g. 20261217_184400_swimsql_user_backup.db.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_folder() / f"{timestamp}_{DB_PATH.stem}_{kind}.db"
    shutil.copy(DB_PATH, backup_path)
    return backup_path


def list_backups():
    """
    Return the paths of the .db files in the backups folder, sorted by name in
    reverse. SwimSQL's backup names start with the date and time, so this puts
    the newest backup first. Renamed files are listed too, sorted by their name.
    """
    if not BACKUP_FOLDER.is_dir():  # iterdir() fails on a missing folder
        return []
    db_files = [path for path in BACKUP_FOLDER.iterdir() if path.suffix == ".db"]
    return sorted(db_files, reverse=True)


def check_backup(path):
    """
    Check, read-only, that the file at path can be restored. Raises
    NotASwimSQLDatabaseError if it is not a SwimSQL database, and
    DatabaseTooNewError if a newer version of SwimSQL made it.
    """
    try:
        version = get_schema_version(path)
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            tables = {row[0] for row in rows}
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:  # not a database at all
        raise NotASwimSQLDatabaseError(
            "This file is not a SwimSQL database."
        ) from error
    if not SWIMSQL_TABLES <= tables:
        raise NotASwimSQLDatabaseError("This file is not a SwimSQL database.")
    if version > SCHEMA_VERSION:
        raise DatabaseTooNewError(
            "This backup was made by a newer version of SwimSQL. "
            "Please restore it with that version or a later one."
        )


def restore_database(path):
    """
    Replace the database with the backup at path. Checks the backup first and
    saves the current database as a restore backup, so a wrong choice can be
    undone; if either step fails, nothing is replaced. An older backup is
    upgraded at once. Returns the path of the restore backup.
    """
    check_backup(path)
    safety_copy = backup_database(RESTORE_BACKUP)
    # Replace the database in two moves, so it is never left half-copied: first
    # copy the backup into a temporary file next to the database, then give that
    # file the database's name. Renaming happens completely or not at all, even
    # if the disk is full or the power fails.
    temporary = DB_PATH.with_name(DB_PATH.name + ".restoring")
    try:
        shutil.copy(path, temporary)  # move 1: copy
        os.replace(temporary, DB_PATH)  # move 2: rename
    finally:  # whatever happened, remove the temporary file if it is left over
        if temporary.exists():
            os.remove(temporary)
    init_db()
    return safety_copy


def _has_tables(path):
    """
    Return True if the database file at path contains at least one table.
    A missing or empty file is a new database: it has none. Read-only.
    """
    if not Path(path).exists():
        return False
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'"
        ).fetchone()[0]
        return count > 0
    finally:
        conn.close()


def get_connection():
    """
    Open and return a configured connection to the SQLite database.
    Creates the directory if it does not exist.
    Rows are accessible by column name via sqlite3.Row.
    Foreign key constraints are enforced.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)

    # access rows by column name (Python-level)
    conn.row_factory = sqlite3.Row

    # PRAGMA sets SQLite configuration (SQLite-level)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """
    Create all tables if they do not exist.
    Seed reference data on first run.
    Refuses a database from a newer version of SwimSQL before touching it.
    Upgrades a database from an older version, after backing it up in the
    backups folder. Returns the path of that backup, or None if none was made.
    """
    stored_version = get_schema_version(DB_PATH)
    if stored_version > SCHEMA_VERSION:
        raise DatabaseTooNewError(
            "This database was created by a newer version of SwimSQL. "
            "Please open it with that version or a later one."
        )
    is_existing = _has_tables(DB_PATH)
    backup_path = None
    if is_existing and stored_version < SCHEMA_VERSION:
        backup_path = backup_database(UPGRADE_BACKUP)
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS pools(
                id INTEGER PRIMARY KEY,
                length INTEGER NOT NULL,
                unit TEXT NOT NULL,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS countries(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                code TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS disciplines_metres(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL, -- prebuilt display label "100m Freestyle (25m)"
                stroke TEXT NOT NULL,   -- used for filtering and querying
                distance INTEGER NOT NULL,
                pool_id INTEGER NOT NULL,
                is_relay INTEGER NOT NULL DEFAULT 0,
                CONSTRAINT fk_disciplines_metres_pools
                    FOREIGN KEY(pool_id)
                    REFERENCES pools(id)
            );

            CREATE TABLE IF NOT EXISTS disciplines_yards(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL, -- prebuilt display label "100y Freestyle"
                stroke TEXT NOT NULL,   -- used for filtering and querying
                distance INTEGER NOT NULL,
                is_relay INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS meets(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                date_start TEXT NOT NULL,   -- stored as YYYY-MM-DD
                date_end TEXT,   -- optional
                location TEXT,   -- optional
                country_id INTEGER NOT NULL,
                notes TEXT,  -- optional
                CONSTRAINT fk_meets_countries
                    FOREIGN KEY(country_id)
                    REFERENCES countries(id)
            );

            CREATE TABLE IF NOT EXISTS clubs(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                country_id INTEGER NOT NULL,
                CONSTRAINT fk_clubs_countries
                    FOREIGN KEY(country_id)
                    REFERENCES countries(id)
            );

            CREATE TABLE IF NOT EXISTS swimmers(
                id INTEGER PRIMARY KEY,
                first_name TEXT NOT NULL,
                middle_name TEXT,  -- optional
                last_name TEXT NOT NULL,
                date_of_birth TEXT NOT NULL, -- stored as YYYY-MM-DD
                gender TEXT NOT NULL,    -- M or F
                club_id INTEGER NOT NULL,
                country_id INTEGER NOT NULL,
                CONSTRAINT fk_swimmers_clubs
                    FOREIGN KEY(club_id)
                    REFERENCES clubs(id),
                CONSTRAINT fk_swimmers_countries
                    FOREIGN KEY(country_id)
                    REFERENCES countries(id)
            );

            CREATE TABLE IF NOT EXISTS performances_metres(
                id INTEGER PRIMARY KEY,
                swimmer_id INTEGER NOT NULL,
                meet_id INTEGER NOT NULL,
                discipline_metres_id INTEGER NOT NULL,
                time_cs INTEGER,  -- centiseconds; a relay entry's leg time, optional
                date TEXT NOT NULL, -- stored as YYYY-MM-DD
                session TEXT,   -- AM or PM, optional
                leg_number INTEGER,  -- 1-4 for a relay entry; optional without leg time
                is_mixed_mf INTEGER NOT NULL DEFAULT 0,  -- 1 if mixed gender relay
                team_time_cs INTEGER,  -- relay team's time in centiseconds, optional
                team_members TEXT,  -- relay teammates, free text, optional
                points INTEGER,  -- World Aquatics points (metres), optional
                notes TEXT,  -- optional
                medal TEXT  -- gold, silver or bronze, optional
                    CONSTRAINT chk_performances_metres_medal
                    CHECK (medal IN ('gold', 'silver', 'bronze')),
                CONSTRAINT fk_performances_metres_swimmers
                    FOREIGN KEY(swimmer_id)
                    REFERENCES swimmers(id),
                CONSTRAINT fk_performances_metres_meets
                    FOREIGN KEY(meet_id)
                    REFERENCES meets(id),
                CONSTRAINT fk_performances_metres_disciplines_metres
                    FOREIGN KEY(discipline_metres_id)
                    REFERENCES disciplines_metres(id),
                CONSTRAINT chk_performances_metres_time
                    CHECK (time_cs IS NOT NULL OR team_time_cs IS NOT NULL)
             );

             CREATE TABLE IF NOT EXISTS performances_yards(
                id INTEGER PRIMARY KEY,
                swimmer_id INTEGER NOT NULL,
                meet_id INTEGER NOT NULL,
                discipline_yards_id INTEGER NOT NULL,
                time_cs INTEGER,  -- centiseconds; a relay entry's leg time, optional
                date TEXT NOT NULL, -- stored as YYYY-MM-DD
                session TEXT,   -- AM or PM, optional
                leg_number INTEGER,  -- 1-4 for a relay entry; optional without leg time
                is_mixed_mf INTEGER NOT NULL DEFAULT 0,  -- 1 if mixed gender relay
                team_time_cs INTEGER,  -- relay team's time in centiseconds, optional
                team_members TEXT,  -- relay teammates, free text, optional
                points INTEGER,  -- USA Swimming Power Points (yards), optional
                notes TEXT,  -- optional
                medal TEXT  -- gold, silver or bronze, optional
                    CONSTRAINT chk_performances_yards_medal
                    CHECK (medal IN ('gold', 'silver', 'bronze')),
                CONSTRAINT fk_performances_yards_swimmers
                    FOREIGN KEY(swimmer_id)
                    REFERENCES swimmers(id),
                CONSTRAINT fk_performances_yards_meets
                    FOREIGN KEY(meet_id)
                    REFERENCES meets(id),
                CONSTRAINT fk_performances_yards_disciplines_yards
                    FOREIGN KEY(discipline_yards_id)
                    REFERENCES disciplines_yards(id),
                CONSTRAINT chk_performances_yards_time
                    CHECK (time_cs IS NOT NULL OR team_time_cs IS NOT NULL)
             );

        """)
        if is_existing:
            _upgrade(conn, stored_version)
        else:
            # a new database is created in the current shape: no steps to run
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        _seed_pools(conn)
        _seed_countries(conn)
        _seed_disciplines_metres(conn)
        _seed_disciplines_yards(conn)
    return backup_path


# Upgrade steps
def _upgrade_to_1(conn):
    """
    Version 0 (v1.1.0) to version 1: no change to tables or data. This step
    only marks an existing database as versioned.
    """


# Shape of the performance tables in schema version 2, used only by _upgrade_to_2.
# Never change it: init_db() creates new databases in the current shape, and
# later upgrade steps start from exactly this shape.
_PERFORMANCES_V2_SQL = """
    CREATE TABLE {table}(
        id INTEGER PRIMARY KEY,
        swimmer_id INTEGER NOT NULL,
        meet_id INTEGER NOT NULL,
        discipline_{unit}_id INTEGER NOT NULL,
        time_cs INTEGER,
        date TEXT NOT NULL,
        session TEXT,
        leg_number INTEGER,
        is_mixed_mf INTEGER NOT NULL DEFAULT 0,
        team_time_cs INTEGER,
        team_members TEXT,
        points INTEGER,
        notes TEXT,
        CONSTRAINT fk_performances_{unit}_swimmers
            FOREIGN KEY(swimmer_id)
            REFERENCES swimmers(id),
        CONSTRAINT fk_performances_{unit}_meets
            FOREIGN KEY(meet_id)
            REFERENCES meets(id),
        CONSTRAINT fk_performances_{unit}_disciplines_{unit}
            FOREIGN KEY(discipline_{unit}_id)
            REFERENCES disciplines_{unit}(id),
        CONSTRAINT chk_performances_{unit}_time
            CHECK (time_cs IS NOT NULL OR team_time_cs IS NOT NULL)
    )
"""


def _upgrade_to_2(conn):
    """
    Version 1 to version 2: a relay becomes one entry per swimmer, with a
    leg time and/or a team time. Both performance tables are rebuilt, then each
    swimmer's pairs of team result and leg are merged.
    """
    for unit in ("metres", "yards"):
        _rebuild_performances_v2(conn, unit)
        _merge_relay_pairs_v2(conn, unit)


def _rebuild_performances_v2(conn, unit):
    """
    Rebuild performances_<unit> in the version 2 shape. SQLite cannot make
    time_cs optional in place (it has no command to remove NOT NULL), so the
    rows move to a new table, which then replaces the old one. The new table
    has no is_relay_leg column. On the way, a team result (relay discipline,
    not a leg) moves its time from time_cs to team_time_cs.
    """
    table = f"performances_{unit}"
    conn.execute(_PERFORMANCES_V2_SQL.format(table=f"{table}_new", unit=unit))
    conn.execute(f"""
        INSERT INTO {table}_new (id, swimmer_id, meet_id, discipline_{unit}_id,
            time_cs, date, session, leg_number, is_mixed_mf, team_time_cs,
            team_members, points, notes)
        SELECT p.id, p.swimmer_id, p.meet_id, p.discipline_{unit}_id,
            CASE WHEN d.is_relay = 1 AND p.is_relay_leg = 0
                THEN NULL ELSE p.time_cs END,
            p.date, p.session, p.leg_number, p.is_mixed_mf,
            CASE WHEN d.is_relay = 1 AND p.is_relay_leg = 0
                THEN p.time_cs ELSE NULL END,
            NULL, p.points, p.notes
        FROM {table} AS p
        LEFT JOIN disciplines_{unit} AS d ON p.discipline_{unit}_id = d.id
    """)
    conn.execute(f"DROP TABLE {table}")
    conn.execute(f"ALTER TABLE {table}_new RENAME TO {table}")


def _merge_relay_pairs_v2(conn, unit):
    """
    Merge a team result and a leg into one entry where a swimmer has exactly one
    of each for the same meet, discipline, date and session. The leg entry keeps
    its leg time, leg number and mixed flag and receives the team time; points
    come from the team result if it has any, otherwise from the leg; notes are
    combined, leg first. The team result is then deleted. Any other group of
    relay entries stays as it is.
    """
    table = f"performances_{unit}"
    rows = conn.execute(f"""
        SELECT p.id, p.swimmer_id, p.meet_id, p.discipline_{unit}_id AS discipline,
            p.date, p.session, p.time_cs, p.team_time_cs, p.points, p.notes
        FROM {table} AS p
        JOIN disciplines_{unit} AS d ON p.discipline_{unit}_id = d.id
        WHERE d.is_relay = 1
        ORDER BY p.id
    """).fetchall()
    groups = {}
    for row in rows:
        key = (
            row["swimmer_id"],
            row["meet_id"],
            row["discipline"],
            row["date"],
            row["session"],
        )
        groups.setdefault(key, []).append(row)
    for group in groups.values():
        legs = [r for r in group if r["time_cs"] is not None]
        teams = [r for r in group if r["time_cs"] is None]
        if len(legs) != 1 or len(teams) != 1:
            continue  # not exactly one pair: leave the entries as they are
        leg, team = legs[0], teams[0]
        points = team["points"] if team["points"] is not None else leg["points"]
        notes = " / ".join(n for n in (leg["notes"], team["notes"]) if n) or None
        conn.execute(
            f"UPDATE {table} SET team_time_cs = ?, points = ?, notes = ? "
            "WHERE id = ?",
            (team["team_time_cs"], points, notes, leg["id"]),
        )
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (team["id"],))


def _upgrade_to_3(conn):
    """
    Version 2 to version 3: individual metres disciplines show the pool length
    instead of the pool's full name, e.g. "100m Freestyle (25m)" instead of
    "100m Freestyle (Short Course 25 Metres)". Relay names stay as they are.
    """
    conn.execute("""
        UPDATE disciplines_metres
        SET name = distance || 'm ' || stroke || ' ('
            || (SELECT length FROM pools WHERE pools.id = disciplines_metres.pool_id)
            || 'm)'
        WHERE is_relay = 0
    """)


def _upgrade_to_4(conn):
    """
    Version 3 to version 4: a performance can record a medal (gold, silver or
    bronze). Both performance tables get the new column at the end, where
    init_db() also puts it in a new database. Existing performances get no
    medal.
    """
    for unit in ("metres", "yards"):
        conn.execute(f"""
            ALTER TABLE performances_{unit} ADD COLUMN medal TEXT
                CONSTRAINT chk_performances_{unit}_medal
                CHECK (medal IN ('gold', 'silver', 'bronze'))
        """)


# One step per schema version, in order: UPGRADE_STEPS[0] upgrades a database
# from version 0 to 1, UPGRADE_STEPS[1] from 1 to 2, and so on. Never change or
# remove a released step: add a new one and raise SCHEMA_VERSION by one.
# A step receives the open connection and must not commit or use
# executescript() (which commits): _upgrade() commits each step as a whole.
UPGRADE_STEPS = [_upgrade_to_1, _upgrade_to_2, _upgrade_to_3, _upgrade_to_4]


def _upgrade(conn, stored_version):
    """
    Run the upgrade steps from stored_version up to SCHEMA_VERSION, in order.
    Each step and its new version number are committed together: if a step
    fails, its changes are undone and the database keeps its last version.
    """
    for version in range(stored_version + 1, SCHEMA_VERSION + 1):
        conn.execute("BEGIN")
        try:
            UPGRADE_STEPS[version - 1](conn)
            conn.execute(f"PRAGMA user_version = {version}")
            conn.commit()
        except Exception:
            conn.rollback()
            raise


# Seeding
def _seed_pools(conn):
    """
    Seed the pools table with standard competitive pool sizes on first run.
    """
    if conn.execute("SELECT COUNT(*) FROM pools").fetchone()[0] > 0:
        return  # already seeded
    conn.executemany(
        "INSERT INTO pools (length, unit, name) VALUES (?, ?, ?)",
        [
            (25, "metres", "Short Course 25 Metres"),
            (50, "metres", "Long Course 50 Metres"),
            (33, "metres", "Mid Course 33 Metres"),
            (25, "yards", "Short Course 25 Yards"),
        ],
    )


def _seed_countries(conn):
    """
    Seed the countries table with names and ISO alpha-3 codes from SwimSQL's
    own country list (countries.py). The World Aquatics codes in that list are
    not stored yet.
    """
    if conn.execute("SELECT COUNT(*) FROM countries").fetchone()[0] > 0:
        return  # already seeded
    conn.executemany(
        "INSERT INTO countries (name, code) VALUES (?, ?)",
        [(name, iso_code) for name, iso_code, _wa_code in COUNTRIES],
    )


def _seed_disciplines_metres(conn):
    """
    Seed the disciplines (meters) table with olympic and non-olympic events.
    """
    if conn.execute("SELECT COUNT(*) FROM disciplines_metres").fetchone()[0] > 0:
        return  # already seeded

    # Build pool name -> id and pool name -> length lookup dictionaries to avoid
    # repeated SQL queries
    pools = {}
    pool_lengths = {}
    for row in conn.execute("SELECT id, name, length FROM pools"):
        pools[row["name"]] = row["id"]
        pool_lengths[row["name"]] = row["length"]

    individual = [
        ("Freestyle", [25, 50, 100, 200, 400, 800, 1500]),
        ("Backstroke", [25, 50, 100, 200]),
        ("Breaststroke", [25, 50, 100, 200]),
        ("Butterfly", [25, 50, 100, 200]),
        ("Medley", [100, 200, 400]),
    ]

    disciplines = []
    for stroke, distances in individual:
        for distance in distances:
            # determine which pools apply
            if distance == 25:
                applicable_pools = ["Short Course 25 Metres"]
            elif distance == 50:
                applicable_pools = ["Short Course 25 Metres", "Long Course 50 Metres"]
            elif stroke == "Medley" and distance == 100:
                applicable_pools = ["Short Course 25 Metres"]
            else:
                applicable_pools = [
                    "Short Course 25 Metres",
                    "Long Course 50 Metres",
                    "Mid Course 33 Metres",
                ]

            for pool_name in applicable_pools:
                pool_id = pools[pool_name]
                name = f"{distance}m {stroke} ({pool_lengths[pool_name]}m)"
                disciplines.append((name, stroke, distance, pool_id, 0))

    # Relay events are hard-coded rather than generated programmatically
    relays = [
        ("4x25m Freestyle Relay", "Freestyle", 100, pools["Short Course 25 Metres"], 1),
        ("4x50m Freestyle Relay", "Freestyle", 200, pools["Short Course 25 Metres"], 1),
        (
            "4x100m Freestyle Relay",
            "Freestyle",
            400,
            pools["Short Course 25 Metres"],
            1,
        ),
        (
            "4x200m Freestyle Relay",
            "Freestyle",
            800,
            pools["Short Course 25 Metres"],
            1,
        ),
        ("4x50m Medley Relay", "Medley", 200, pools["Short Course 25 Metres"], 1),
        ("4x100m Medley Relay", "Medley", 400, pools["Short Course 25 Metres"], 1),
        ("4x50m Freestyle Relay", "Freestyle", 200, pools["Long Course 50 Metres"], 1),
        ("4x100m Freestyle Relay", "Freestyle", 400, pools["Long Course 50 Metres"], 1),
        ("4x200m Freestyle Relay", "Freestyle", 800, pools["Long Course 50 Metres"], 1),
        ("4x50m Medley Relay", "Medley", 200, pools["Long Course 50 Metres"], 1),
        ("4x100m Medley Relay", "Medley", 400, pools["Long Course 50 Metres"], 1),
        ("4x100m Freestyle Relay", "Freestyle", 400, pools["Mid Course 33 Metres"], 1),
        ("4x200m Freestyle Relay", "Freestyle", 800, pools["Mid Course 33 Metres"], 1),
        ("4x100m Medley Relay", "Medley", 400, pools["Mid Course 33 Metres"], 1),
    ]

    disciplines.extend(relays)

    conn.executemany(
        """INSERT INTO disciplines_metres (name, stroke, distance, pool_id, is_relay)
        VALUES (?, ?, ?, ?, ?)""",
        disciplines,
    )


def _seed_disciplines_yards(conn):
    """
    Seed the disciplines (yards) table.
    """
    if conn.execute("SELECT COUNT(*) FROM disciplines_yards").fetchone()[0] > 0:
        return  # already seeded

    individual = [
        ("Freestyle", [25, 50, 100, 200, 500, 1000, 1650]),
        ("Backstroke", [25, 50, 100, 200]),
        ("Breaststroke", [25, 50, 100, 200]),
        ("Butterfly", [25, 50, 100, 200]),
        ("Medley", [100, 200, 400]),
    ]

    disciplines = []
    for stroke, distances in individual:
        for distance in distances:
            name = f"{distance}y {stroke}"
            disciplines.append((name, stroke, distance, 0))

    # Relay events are hard-coded rather than generated programmatically
    relays = [
        ("4x25y Freestyle Relay", "Freestyle", 100, 1),
        ("4x50y Freestyle Relay", "Freestyle", 200, 1),
        ("4x100y Freestyle Relay", "Freestyle", 400, 1),
        ("4x200y Freestyle Relay", "Freestyle", 800, 1),
        ("4x25y Medley Relay", "Medley", 100, 1),
        ("4x50y Medley Relay", "Medley", 200, 1),
        ("4x100y Medley Relay", "Medley", 400, 1),
    ]

    disciplines.extend(relays)

    conn.executemany(
        """INSERT INTO disciplines_yards (name, stroke, distance, is_relay)
        VALUES (?, ?, ?, ?)""",
        disciplines,
    )


# Time helpers
def cs_to_time(cs):
    """
    Convert the performance time from centiseconds to minutes:seconds.hundredths of a
    second (MM:SS.cc format). An empty time (None), such as the leg time of a relay
    entry with only a team time, becomes an empty text.
    """
    if cs is None:
        return ""
    minutes, remainder = divmod(cs, 6000)
    seconds, hundredths = divmod(remainder, 100)
    if minutes > 0:
        return f"{minutes}:{seconds:02d}.{hundredths:02d}"
    return f"{seconds:02d}.{hundredths:02d}"


def time_to_cs(time_str):
    """
    Convert time from MM:SS.cc format to centiseconds.
    """
    try:
        if ":" in time_str:
            minutes_part, rest = time_str.split(":")
            seconds_part, hundredths_part = rest.split(".")
        else:
            seconds_part, hundredths_part = time_str.split(".")
        if len(hundredths_part) != 2:
            raise ValueError(
                "Centiseconds must be exactly two digits " "(e.g. 28.74 not 28.7)."
            )
        if ":" in time_str:
            cs = (
                int(minutes_part) * 6000
                + int(seconds_part) * 100
                + int(hundredths_part)
            )
            return cs
        cs = int(seconds_part) * 100 + int(hundredths_part)
        return cs
    except ValueError as e:
        if "Centiseconds" in str(e):
            raise  # re-raise the same message as above unchanged
        raise ValueError(
            f"Invalid time format '{time_str}'. Please use SS.cc or MM:SS.cc "
            "(e.g. 28.74 or 1:03.12)."
        )
    except (AttributeError, TypeError):
        raise ValueError(
            "Time cannot be None. Please enter a valid time in SS.cc or "
            "MM:SS.cc format (e.g. 28.74 or 1:03.12)."
        )


# Meets
def add_meet(name, date_start, country_id, date_end=None, location=None, notes=None):
    """
    Add a meet to the meets table.
    """
    meet = (name, date_start, country_id, date_end, location, notes)
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO meets (name, date_start, country_id, date_end, location,
        notes) VALUES (?, ?, ?, ?, ?, ?)""",
            meet,
        )
        return cursor.lastrowid


def list_meets():
    """
    List all meets with their country, ordered by date_start descending (most recent
    first).
    """
    with get_connection() as conn:
        listing = conn.execute("""
                SELECT
                    meets.id, meets.name, meets.date_start, meets.date_end,
                    meets.location, meets.country_id, meets.notes,
                    countries.name AS country
                FROM meets
                JOIN countries ON meets.country_id = countries.id
                ORDER BY date_start DESC
            """).fetchall()
        return listing


# Swimmers and clubs
def add_swimmer(
    first_name, middle_name, last_name, date_of_birth, gender, club_id, country_id
):
    """
    Add a swimmer to the swimmers table.
    """
    swimmer = (
        first_name,
        middle_name,
        last_name,
        date_of_birth,
        gender,
        club_id,
        country_id,
    )
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO swimmers (first_name, middle_name, last_name,
            date_of_birth, gender, club_id, country_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            swimmer,
        )
        return cursor.lastrowid


def add_club(name, country_id):
    """
    Add a club to the clubs table.
    """
    club = (name, country_id)
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO clubs (name, country_id) VALUES (?, ?)",
            club,
        )
        return cursor.lastrowid


def list_swimmers():
    """
    List all swimmers ordered by name.
    """
    with get_connection() as conn:
        listing = conn.execute("""
            SELECT swimmers.id, swimmers.first_name || ' ' ||
            COALESCE(swimmers.middle_name || ' ', '') || swimmers.last_name AS name,
            swimmers.first_name, swimmers.middle_name, swimmers.last_name,
            swimmers.date_of_birth, swimmers.gender, swimmers.club_id,
            swimmers.country_id, clubs.name AS club,
            countries.name AS nationality
            FROM swimmers
            JOIN clubs ON swimmers.club_id = clubs.id
            JOIN countries ON swimmers.country_id = countries.id
            ORDER BY swimmers.last_name, swimmers.first_name
            """).fetchall()
        return listing


# Performances
def add_performance_metres(
    swimmer_id,
    meet_id,
    discipline_metres_id,
    time_cs,
    date,
    session=None,
    leg_number=None,
    is_mixed_mf=0,
    team_time_cs=None,
    team_members=None,
    points=None,
    notes=None,
    medal=None,
):
    """
    Add a swimmer's performance to the performances_metres table. For a relay
    entry, time_cs is the swimmer's leg time and team_time_cs the team's time;
    either may be None, but not both. medal is one of MEDALS, or None; a relay
    entry records the team's medal.
    """
    _check_trial_limit()
    performance = (
        swimmer_id,
        meet_id,
        discipline_metres_id,
        time_cs,
        date,
        session,
        leg_number,
        is_mixed_mf,
        team_time_cs,
        team_members,
        points,
        notes,
        medal,
    )
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO performances_metres (swimmer_id, meet_id,
            discipline_metres_id, time_cs, date, session, leg_number, is_mixed_mf,
            team_time_cs, team_members, points, notes, medal)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            performance,
        )
        return cursor.lastrowid


def add_performance_yards(
    swimmer_id,
    meet_id,
    discipline_yards_id,
    time_cs,
    date,
    session=None,
    leg_number=None,
    is_mixed_mf=0,
    team_time_cs=None,
    team_members=None,
    points=None,
    notes=None,
    medal=None,
):
    """
    Add a swimmer's performance to the performances_yards table. For a relay
    entry, time_cs is the swimmer's leg time and team_time_cs the team's time;
    either may be None, but not both. medal is one of MEDALS, or None; a relay
    entry records the team's medal.
    """
    _check_trial_limit()
    performance = (
        swimmer_id,
        meet_id,
        discipline_yards_id,
        time_cs,
        date,
        session,
        leg_number,
        is_mixed_mf,
        team_time_cs,
        team_members,
        points,
        notes,
        medal,
    )
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO performances_yards (swimmer_id, meet_id,
            discipline_yards_id, time_cs, date, session, leg_number, is_mixed_mf,
            team_time_cs, team_members, points, notes, medal)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            performance,
        )
        return cursor.lastrowid


def list_performances_metres(swimmer_id=None, discipline_metres_id=None, year=None):
    """
    List a swimmer's performances in a 25, 33 and 50 metres pool.  Possibility to
    filter by swimmer, discipline and year.
    """
    with get_connection() as conn:
        query = """
        SELECT performances_metres.id, performances_metres.meet_id,
        swimmers.first_name || ' ' || COALESCE(swimmers.middle_name || ' ',
        '') || swimmers.last_name AS swimmer, meets.name AS meet, meets.date_start,
        disciplines_metres.name AS discipline, performances_metres.time_cs,
        performances_metres.points, performances_metres.date,
        performances_metres.session, performances_metres.notes,
        performances_metres.leg_number, performances_metres.is_mixed_mf,
        performances_metres.team_time_cs, performances_metres.team_members,
        disciplines_metres.is_relay,
        performances_metres.medal
        FROM performances_metres
        JOIN swimmers ON performances_metres.swimmer_id = swimmers.id
        JOIN meets ON performances_metres.meet_id = meets.id
        JOIN disciplines_metres ON performances_metres.discipline_metres_id =
        disciplines_metres.id
        WHERE 1=1
        """
        params = []
        if swimmer_id is not None:
            query += " AND performances_metres.swimmer_id = ?"
            params.append(swimmer_id)
        if discipline_metres_id is not None:
            query += " AND performances_metres.discipline_metres_id = ?"
            params.append(discipline_metres_id)
        if year is not None:
            query += " AND strftime('%Y', performances_metres.date) = ?"
            params.append(str(year))
        query += " ORDER BY performances_metres.date DESC"
        listing = conn.execute(query, params).fetchall()
        return listing


def list_all_performances_metres():
    """
    List all swimmers' performances in all metre sized pools.  No filter options.
    """
    with get_connection() as conn:
        query = """
        SELECT swimmers.first_name || ' ' || COALESCE(swimmers.middle_name || ' ',
        '') || swimmers.last_name AS swimmer, pools.name AS pool, meets.name AS meet,
        meets.date_start, disciplines_metres.name AS discipline,
        performances_metres.time_cs, performances_metres.points,
        performances_metres.date, performances_metres.session,
        performances_metres.notes, performances_metres.leg_number,
        performances_metres.is_mixed_mf, performances_metres.team_time_cs,
        performances_metres.team_members, disciplines_metres.is_relay,
        performances_metres.medal
        FROM performances_metres
        JOIN swimmers ON performances_metres.swimmer_id = swimmers.id
        JOIN meets ON performances_metres.meet_id = meets.id
        JOIN disciplines_metres ON performances_metres.discipline_metres_id =
        disciplines_metres.id
        JOIN pools ON disciplines_metres.pool_id = pools.id
        ORDER BY swimmers.last_name, swimmers.first_name,
        performances_metres.date DESC
        """
        listing = conn.execute(query).fetchall()
        return listing


def list_performances_yards(swimmer_id=None, discipline_yards_id=None, year=None):
    """
    List a swimmer's performances in a 25 yards pool. Possibility to filter by
    swimmer, discipline and year.
    """
    with get_connection() as conn:
        query = """
        SELECT performances_yards.id, performances_yards.meet_id,
        swimmers.first_name || ' ' || COALESCE(swimmers.middle_name || ' ',
        '') || swimmers.last_name AS swimmer, meets.name AS meet, meets.date_start,
        disciplines_yards.name AS discipline, performances_yards.time_cs,
        performances_yards.points, performances_yards.date,
        performances_yards.session, performances_yards.notes,
        performances_yards.leg_number, performances_yards.is_mixed_mf,
        performances_yards.team_time_cs, performances_yards.team_members,
        disciplines_yards.is_relay,
        performances_yards.medal
        FROM performances_yards
        JOIN swimmers ON performances_yards.swimmer_id = swimmers.id
        JOIN meets ON performances_yards.meet_id = meets.id
        JOIN disciplines_yards ON performances_yards.discipline_yards_id =
        disciplines_yards.id
        WHERE 1=1
        """
        params = []
        if swimmer_id is not None:
            query += " AND performances_yards.swimmer_id = ?"
            params.append(swimmer_id)
        if discipline_yards_id is not None:
            query += " AND performances_yards.discipline_yards_id = ?"
            params.append(discipline_yards_id)
        if year is not None:
            query += " AND strftime('%Y', performances_yards.date) = ?"
            params.append(str(year))
        query += " ORDER BY performances_yards.date DESC"
        listing = conn.execute(query, params).fetchall()
        return listing


def list_all_performances_yards():
    """
    List all swimmers' performances in a 25 yards pool.  No filter options.
    """
    with get_connection() as conn:
        query = """
        SELECT swimmers.first_name || ' ' || COALESCE(swimmers.middle_name || ' ',
        '') || swimmers.last_name AS swimmer, meets.name AS meet, meets.date_start,
        disciplines_yards.name AS discipline, performances_yards.time_cs,
        performances_yards.points, performances_yards.date,
        performances_yards.session, performances_yards.notes,
        performances_yards.leg_number, performances_yards.is_mixed_mf,
        performances_yards.team_time_cs, performances_yards.team_members,
        disciplines_yards.is_relay,
        performances_yards.medal
        FROM performances_yards
        JOIN swimmers ON performances_yards.swimmer_id = swimmers.id
        JOIN meets ON performances_yards.meet_id = meets.id
        JOIN disciplines_yards ON performances_yards.discipline_yards_id =
        disciplines_yards.id
        ORDER BY swimmers.last_name, swimmers.first_name, performances_yards.date DESC
        """
        listing = conn.execute(query).fetchall()
        return listing


def get_personal_bests_metres(swimmer_id=None, discipline_metres_id=None, pool_id=None):
    """
    Return swimmers' best performances in a 25, 33 and 50m pool.  Possibility to filter
    by swimmer, discipline and pool size.
    """
    with get_connection() as conn:
        query = """
        SELECT
            performances_metres.discipline_metres_id,
            disciplines_metres.name AS discipline,
            MIN(performances_metres.time_cs) AS best_cs,
            pools.name AS pool,
            performances_metres.date AS date,
            performances_metres.points AS points
        FROM performances_metres
        JOIN disciplines_metres ON
        performances_metres.discipline_metres_id = disciplines_metres.id
        JOIN pools ON disciplines_metres.pool_id = pools.id
        WHERE 1=1
        AND disciplines_metres.is_relay = 0
        """
        params = []
        if swimmer_id is not None:
            query += " AND performances_metres.swimmer_id = ?"
            params.append(swimmer_id)
        if discipline_metres_id is not None:
            query += " AND performances_metres.discipline_metres_id = ?"
            params.append(discipline_metres_id)
        if pool_id is not None:
            query += " AND disciplines_metres.pool_id = ?"
            params.append(pool_id)
        query += " GROUP BY performances_metres.discipline_metres_id"
        query += " ORDER BY pools.name, disciplines_metres.name"
        personal_bests = conn.execute(query, params).fetchall()
        return personal_bests


def get_all_personal_bests_metres():
    """
    Return all swimmers' best performances in a metre sized pool.
    No filtering options.
    """
    with get_connection() as conn:
        query = """
        SELECT
            swimmers.first_name || ' ' || COALESCE(swimmers.middle_name || ' ', '')
            || swimmers.last_name AS swimmer,
            performances_metres.discipline_metres_id,
            disciplines_metres.name AS discipline,
            MIN(performances_metres.time_cs) AS best_cs,
            pools.name AS pool,
            performances_metres.date AS date,
            performances_metres.points AS points
        FROM performances_metres
        JOIN swimmers ON performances_metres.swimmer_id = swimmers.id
        JOIN disciplines_metres ON
        performances_metres.discipline_metres_id = disciplines_metres.id
        JOIN pools ON disciplines_metres.pool_id = pools.id
        WHERE disciplines_metres.is_relay = 0
        GROUP BY performances_metres.swimmer_id,
            performances_metres.discipline_metres_id
        ORDER BY swimmers.last_name, swimmers.first_name, pools.name,
        disciplines_metres.name
        """
        all_personal_bests = conn.execute(query).fetchall()
        return all_personal_bests


def get_personal_bests_yards(swimmer_id=None, discipline_yards_id=None):
    """
    Return swimmers' best performances in a 25 yards pool.  Possibility to filter
    by swimmer and discipline.
    """
    with get_connection() as conn:
        query = """
        SELECT
            performances_yards.discipline_yards_id,
            disciplines_yards.name AS discipline,
            MIN(performances_yards.time_cs) AS best_cs,
            performances_yards.date AS date,
            performances_yards.points AS points
        FROM performances_yards
        JOIN disciplines_yards ON
        performances_yards.discipline_yards_id = disciplines_yards.id
        WHERE 1=1
        AND disciplines_yards.is_relay = 0
        """
        params = []
        if swimmer_id is not None:
            query += " AND performances_yards.swimmer_id = ?"
            params.append(swimmer_id)
        if discipline_yards_id is not None:
            query += " AND performances_yards.discipline_yards_id = ?"
            params.append(discipline_yards_id)
        query += " GROUP BY performances_yards.discipline_yards_id"
        query += " ORDER BY disciplines_yards.name"
        personal_bests = conn.execute(query, params).fetchall()
        return personal_bests


def get_all_personal_bests_yards():
    """
    Return all swimmers' best performances in a 25 yards pool.
    No filtering options.
    """
    with get_connection() as conn:
        query = """
        SELECT
            swimmers.first_name || ' ' || COALESCE(swimmers.middle_name || ' ', '')
            || swimmers.last_name AS swimmer,
            performances_yards.discipline_yards_id,
            disciplines_yards.name AS discipline,
            MIN(performances_yards.time_cs) AS best_cs,
            performances_yards.date AS date,
            performances_yards.points AS points
        FROM performances_yards
        JOIN swimmers ON performances_yards.swimmer_id = swimmers.id
        JOIN disciplines_yards ON
        performances_yards.discipline_yards_id = disciplines_yards.id
        WHERE disciplines_yards.is_relay = 0
        GROUP BY performances_yards.swimmer_id,
            performances_yards.discipline_yards_id
        ORDER BY swimmers.last_name, swimmers.first_name, disciplines_yards.name
        """
        all_personal_bests = conn.execute(query).fetchall()
        return all_personal_bests


def get_performance_by_time_metres(swimmer_id, discipline_metres_id, time_cs):
    """
    Retrieve the full performance row(s) for a specific time in a metres pool.
    Used to get meet, session and notes for a personal best.
    Multiple rows may be returned if the same time was achieved twice.
    """
    with get_connection() as conn:
        query = """
            SELECT
                performances_metres.time_cs,
                performances_metres.date,
                performances_metres.session,
                performances_metres.points,
                performances_metres.notes,
                meets.name AS meet,
                disciplines_metres.name AS discipline
            FROM performances_metres
            JOIN meets ON performances_metres.meet_id = meets.id
            JOIN disciplines_metres ON performances_metres.discipline_metres_id =
                disciplines_metres.id
            WHERE performances_metres.swimmer_id = ?
            AND performances_metres.discipline_metres_id = ?
            AND performances_metres.time_cs = ?
        """
        return conn.execute(
            query, (swimmer_id, discipline_metres_id, time_cs)
        ).fetchall()


def get_performance_by_time_yards(swimmer_id, discipline_yards_id, time_cs):
    """
    Retrieve the full performance row(s) for a specific time in a yards pool.
    Used to get meet, session and notes for a personal best.
    Multiple rows may be returned if the same time was achieved twice.
    """
    with get_connection() as conn:
        query = """
            SELECT
                performances_yards.time_cs,
                performances_yards.date,
                performances_yards.session,
                performances_yards.points,
                performances_yards.notes,
                meets.name AS meet,
                disciplines_yards.name AS discipline
            FROM performances_yards
            JOIN meets ON performances_yards.meet_id = meets.id
            JOIN disciplines_yards ON performances_yards.discipline_yards_id =
                disciplines_yards.id
            WHERE performances_yards.swimmer_id = ?
            AND performances_yards.discipline_yards_id = ?
            AND performances_yards.time_cs = ?
        """
        return conn.execute(
            query, (swimmer_id, discipline_yards_id, time_cs)
        ).fetchall()


# Lookup functions for cli.py
def list_countries():
    """
    List all countries ordered by their full name.
    """
    with get_connection() as conn:
        query = """
        SELECT *
        FROM countries
        ORDER BY name
        """
        listing = conn.execute(query).fetchall()
        return listing


def list_clubs():
    """
    List all clubs ordered by their full name.
    """
    with get_connection() as conn:
        query = """
        SELECT clubs.id, clubs.name, clubs.country_id, countries.name AS country
        FROM clubs
        JOIN countries ON clubs.country_id = countries.id
        ORDER BY clubs.name
        """
        listing = conn.execute(query).fetchall()
        return listing


def list_disciplines_metres():
    """
    List all disciplines in pool sizes 25, 33 and 50 metres, ordered by their full name.
    """
    with get_connection() as conn:
        query = """
        SELECT *
        FROM disciplines_metres
        ORDER BY name
        """
        listing = conn.execute(query).fetchall()
        return listing


def list_disciplines_yards():
    """
    List all disciplines in a 25 yards pool, ordered by their full name.
    """
    with get_connection() as conn:
        query = """
        SELECT *
        FROM disciplines_yards
        ORDER BY name
        """
        listing = conn.execute(query).fetchall()
        return listing


def list_pools_metres():
    """
    List all pool sizes in metres.
    """
    with get_connection() as conn:
        query = """
        SELECT *
        FROM pools
        WHERE unit = 'metres'
        ORDER BY id
        """
        listing = conn.execute(query).fetchall()
        return listing


# Counts for deletion safeguards
def count_performances_for_swimmer(swimmer_id):
    """
    Count all performances (metres and yards) linked to a swimmer.
    """
    with get_connection() as conn:
        row_m = conn.execute(
            "SELECT COUNT(*) FROM performances_metres WHERE swimmer_id = ?",
            (swimmer_id,),
        ).fetchone()
        row_y = conn.execute(
            "SELECT COUNT(*) FROM performances_yards WHERE swimmer_id = ?",
            (swimmer_id,),
        ).fetchone()
        return row_m[0] + row_y[0]


def count_performances_for_meet(meet_id):
    """
    Count all performances (metres or yards) linked to a meet.
    """
    with get_connection() as conn:
        row_m = conn.execute(
            "SELECT COUNT(*) FROM performances_metres WHERE meet_id = ?",
            (meet_id,),
        ).fetchone()
        row_y = conn.execute(
            "SELECT COUNT(*) FROM performances_yards WHERE meet_id = ?",
            (meet_id,),
        ).fetchone()
        return row_m[0] + row_y[0]


def count_swimmers_for_club(club_id):
    """
    Count all swimmers that are members of a given club.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM swimmers WHERE club_id = ?",
            (club_id,),
        ).fetchone()
        return row[0]


# Trial limit
def count_performances():
    """
    Count all performances (metres and yards), relay entries included.
    """
    with get_connection() as conn:
        row_m = conn.execute("SELECT COUNT(*) FROM performances_metres").fetchone()
        row_y = conn.execute("SELECT COUNT(*) FROM performances_yards").fetchone()
        return row_m[0] + row_y[0]


def trial_limit_reached():
    """
    Return True if there is no licence and the database holds TRIAL_LIMIT
    performances or more, so that no further performance may be added.
    """
    return not licensed and count_performances() >= TRIAL_LIMIT


def _check_trial_limit():
    """
    Refuse to add a performance when the trial limit is reached. A safety net:
    cli.py checks trial_limit_reached() before asking any question.
    """
    if trial_limit_reached():
        raise TrialLimitError(
            f"The trial version holds up to {TRIAL_LIMIT} performances."
        )


# Delete
def delete_swimmer(swimmer_id):
    """
    Delete a swimmer.
    Raises a ValueError if the swimmer has linked performances.
    """
    count = count_performances_for_swimmer(swimmer_id)
    if count > 0:
        raise ValueError(
            f"Cannot delete this swimmer: {count} performance(s) are linked. "
            "Delete those performances first."
        )
    with get_connection() as conn:
        conn.execute("DELETE FROM swimmers WHERE id = ?", (swimmer_id,))


def delete_performance_metres(performance_metres_id):
    """
    Delete a performance in a metres pool.
    """
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM performances_metres WHERE id = ?", (performance_metres_id,)
        )


def delete_performance_yards(performance_yards_id):
    """
    Delete a performance in a yards pool.
    """
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM performances_yards WHERE id = ?", (performance_yards_id,)
        )


def delete_meet(meet_id):
    """
    Delete a swim meet.
    Raises a ValueError if the meet has linked performances in metres or yards.
    """
    count = count_performances_for_meet(meet_id)
    if count > 0:
        raise ValueError(
            f"Cannot delete this meet: {count} performance(s) are linked. "
            "Delete or reassign those performances first."
        )
    with get_connection() as conn:
        conn.execute("DELETE FROM meets WHERE id = ?", (meet_id,))


def delete_club(club_id):
    """
    Delete a club.
    Raises a ValueError if the club has linked swimmers.
    """
    count = count_swimmers_for_club(club_id)
    if count > 0:
        raise ValueError(
            f"Cannot delete this club: {count} swimmer(s) are members. "
            "Delete or reassign those swimmers first."
        )
    with get_connection() as conn:
        conn.execute("DELETE FROM clubs WHERE id = ?", (club_id,))


# Update
def update_club(club_id, name, country_id):
    """
    Update the details of a club.
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE clubs SET name = ?, country_id = ? WHERE id = ?",
            (name, country_id, club_id),
        )


def update_meet(meet_id, name, date_start, country_id, date_end, location, notes):
    """
    Update the details of a meet.
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE meets SET name = ?, date_start = ?, country_id = ?, date_end = ?, "
            "location = ?, notes = ? WHERE id = ?",
            (name, date_start, country_id, date_end, location, notes, meet_id),
        )


def update_swimmer(
    swimmer_id,
    first_name,
    middle_name,
    last_name,
    date_of_birth,
    gender,
    club_id,
    country_id,
):
    """
    Update the details of a swimmer.
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE swimmers SET first_name = ?, middle_name = ?, last_name = ?, "
            "date_of_birth = ?, gender = ?, club_id = ?, country_id = ? WHERE id = ?",
            (
                first_name,
                middle_name,
                last_name,
                date_of_birth,
                gender,
                club_id,
                country_id,
                swimmer_id,
            ),
        )


def update_performance_metres(
    performance_metres_id,
    meet_id,
    time_cs,
    date,
    session,
    points,
    notes,
    leg_number,
    is_mixed_mf,
    team_time_cs,
    team_members,
    medal,
):
    """
    Update a performance in a metres pool: meet, time, date, session, points,
    notes, medal and, for a relay entry, leg number, mixed flag, team time and
    team members. All values are required, so that no relay detail is overwritten by
    accident. Swimmer and discipline are not editable: changing them would
    require re-running the full discipline cascade in cli.py, so a wrong entry
    is deleted and re-entered instead.
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE performances_metres SET meet_id = ?, time_cs = ?, date = ?, "
            "session = ?, points = ?, notes = ?, leg_number = ?, is_mixed_mf = ?, "
            "team_time_cs = ?, team_members = ?, medal = ? WHERE id = ?",
            (
                meet_id,
                time_cs,
                date,
                session,
                points,
                notes,
                leg_number,
                is_mixed_mf,
                team_time_cs,
                team_members,
                medal,
                performance_metres_id,
            ),
        )


def update_performance_yards(
    performance_yards_id,
    meet_id,
    time_cs,
    date,
    session,
    points,
    notes,
    leg_number,
    is_mixed_mf,
    team_time_cs,
    team_members,
    medal,
):
    """
    Update a performance in a yards pool: meet, time, date, session, points,
    notes, medal and, for a relay entry, leg number, mixed flag, team time and
    team members. All values are required, so that no relay detail is overwritten by
    accident. Swimmer and discipline are not editable: changing them would
    require re-running the full discipline cascade in cli.py, so a wrong entry
    is deleted and re-entered instead.
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE performances_yards SET meet_id = ?, time_cs = ?, date = ?, "
            "session = ?, points = ?, notes = ?, leg_number = ?, is_mixed_mf = ?, "
            "team_time_cs = ?, team_members = ?, medal = ? WHERE id = ?",
            (
                meet_id,
                time_cs,
                date,
                session,
                points,
                notes,
                leg_number,
                is_mixed_mf,
                team_time_cs,
                team_members,
                medal,
                performance_yards_id,
            ),
        )
