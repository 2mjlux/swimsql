# SwimSQL

> SwimSQL v2.0.0: a free trial with licence keys, backups and restore from the menu, medals, coloured messages and a crash log. Ready-to-run versions and licence keys are available at [swimsql.com](https://swimsql.com).

A command-line tool for tracking swimming competition performances, built with Python and SQLite.


## What it does

SwimSQL records and shows the competition results of one or more swimmers, from the terminal. No internet connection, no account, no server: one database file on your computer.

**Features:**
- Meets and performances by discipline, with optional session, points, medal (gold, silver or bronze) and notes
- Relays as one entry per swimmer: leg time and/or team time, team members, mixed or not
- Performance listings filtered by discipline and year; personal bests in individual disciplines
- Word search to find swimmers, meets and performances
- Edit and delete, with safeguards against orphaned data
- Backups and restore from the menu
- Export to ODS or XLSX
- Coloured messages: green for done, yellow for important hints, red for not accepted

Disciplines are pre-loaded at first run and cover all standard individual events (Butterfly, Backstroke, Breaststroke, Freestyle, Medley) in 25, 50, and 33 metre pools and the 25 yard pool, plus relay events.


## Getting SwimSQL

- **Ready to run:** download it from [swimsql.com](https://swimsql.com), no Python needed.
- **From source:** see Installation below.

Either way, SwimSQL starts as a trial that holds up to 20 performances. A licence key, bought at [swimsql.com/buy](https://swimsql.com/buy) and entered with menu choice K, lifts the limit. The key is checked on your computer: SwimSQL never goes online.


## Architecture

SwimSQL follows a strict separation of responsibilities across its modules:

| Module | Responsibility |
|---|---|
| `db.py` | All database interaction: SQL queries, inserts, updates, deletes, schema creation, seeding |
| `countries.py` | SwimSQL's own country list (name, ISO 3166-1 alpha-3 code, World Aquatics code), used by `db.py` to seed the countries table |
| `cli.py` | All user interaction: menus, prompts, input validation |
| `export.py` | Export of results to ODS and XLSX formats |
| `licence.py` | Licence keys: checks a key offline, saves it and reports the trial status |
| `colour.py` | Coloured messages: green, yellow and red, switched off by `NO_COLOR` |
| `swimsql.py` | Entry point: welcome screen and main menu; exits cleanly on Ctrl+C and logs unexpected errors |
| `tools/make_licence_key.py` | Makes licence keys issued without a sale (own use, tests) |

The `keyserver/` folder holds a separate program: the licence key exchange behind the key page on swimsql.com, which runs on Cloudflare Workers. The app never imports it. See `keyserver/README.md`.

No SQL is written outside `db.py`. No user interaction happens outside `cli.py`, apart from the welcome screen and the crash message in `swimsql.py`. The modules communicate in a strict hierarchy:

```
swimsql.py
    │
    └── cli.py ──────────────────── db.py ── swimsql.db
            │                         │
            │                         ├── countries.py
            │                         │
            ├────── licence.py ───────┤
            │           │             │
            │    licence-key.txt      │
            │                         │
            └────── export.py ────────┘
                         │
                         └── swimsql.ods / swimsql.xlsx
```

`colour.py` is used by `swimsql.py` and `cli.py` for their messages.

### cli.py in a nutshell

`cli.py` contains two types of functions:

- **Helper functions**, which are reusable building blocks
- **Flow functions**, one per menu option

The `main()` function in `swimsql.py` ties everything together.

### Key principle

`cli.py` never writes SQL. `db.py` never asks the user anything.
They communicate in one direction:
```
cli.py collects input --> calls db.py functions --> db.py returns data --> cli.py displays it
```

### Deletion safeguards

Deletion is permanent, so `db.py` refuses any deletion that would leave other entries pointing at nothing:

| Deleting a... | Refused while... |
|---|---|
| club | swimmers are members of it |
| swimmer | performances are linked to them |
| meet | performances are linked to it |
| performance | never refused - nothing depends on a performance |

`cli.py` checks the same condition before asking for confirmation, so the user is never asked to confirm a deletion that cannot happen. The check in `db.py` remains as a safety net.


### export.py in a nutshell

`export.py` generates a complete snapshot of the database in ODS or XLSX
format. The export contains four sheets:

| Sheet | Contents |
|---|---|
| `Performances Metres` | All swimmers' metre-based performances |
| `Performances Yards` | All swimmers' yard-based performances |
| `Personal Bests Metres` | Best time per swimmer per metre discipline |
| `Personal Bests Yards` | Best time per swimmer per yard discipline |

Athletes, family and friends can filter and sort the data using Collabora Online, LibreOffice, OpenOffice, or Excel.

Relay entries are labelled in the export with the leg number when there is a leg time, and `mixed` for a mixed relay, for example `4x50m Medley Relay (leg 1, mixed)`. Team time and team members have their own columns.


## Licence key and trial

- **Trial:** without a valid key, adding a performance beyond `db.TRIAL_LIMIT` (20) is refused. Everything else keeps working: listing, editing, deleting, exporting and backups.
- **Key:** a text of the form `SWIMSQL-<payload>.<signature>`. The payload holds the format, the major version (2), the order's transaction ID and the buyer's email address; the signature is Ed25519. Details in [docs/licence-key-format.md](docs/licence-key-format.md).
- **Check:** `licence.py` verifies the signature with the public key written in the code, offline, and refuses keys for another major version. A valid key is saved in `licence-key.txt` next to the database and checked again at each start.
- **Making keys:** buyers get theirs from the key page on swimsql.com, run by `keyserver/` after Paddle confirms the purchase; keys without a sale come from `tools/make_licence_key.py`. Both need the private key, which never enters the repository.


## Database schema

SwimSQL uses a local SQLite database with the following structure:

| Table | Description |
|---|---|
| `countries` | Reference table of countries (ISO 3166-1 alpha-3 codes), seeded from `countries.py` |
| `clubs` | Swimming clubs, linked to a country |
| `swimmers` | Swimmers (first, middle, last name), linked to a club and a nationality |
| `pools` | Pool types (length and unit: metres or yards) |
| `disciplines_metres` | Metre-based events (stroke, distance, pool), pre-seeded at first run |
| `disciplines_yards` | Yard-based events (stroke, distance), pre-seeded at first run |
| `meets` | Competitions (name, start and end date, location, country) |
| `performances_metres` | Metre-based results linking swimmer, discipline, meet, date, session, time, optional medal and optional relay details |
| `performances_yards` | Yard-based results linking swimmer, discipline, meet, date, session, time, optional medal and optional relay details |

### Notes

- Times are stored as integers in **centiseconds** (hundredths of a second). A time of 1:23.45 is stored as 8345.
- Metres and yards events are stored in separate tables as they represent different measurement systems with different standard distances.
- A performance's `medal` is `gold`, `silver`, `bronze`, or empty for no medal; the database refuses any other value (a `CHECK` constraint). A relay entry records the team's medal.
- Metres discipline names include the pool length, e.g. `100m Freestyle (25m)`; relay names do not yet (see Known limitations).
- A relay is recorded as one entry per swimmer in `performances_metres` or `performances_yards`, with the relay fields described below. It is displayed with the leg number (if one is recorded) and `mixed` (for a mixed relay) in brackets, e.g. `4x50m Medley Relay (leg 1, mixed)`.

### Schema version and upgrades

The database records the version of its structure in SQLite's built-in `user_version` field. Databases created by v1.1.0 or earlier have version 0. At every start, `init_db()` compares the stored version with `SCHEMA_VERSION` in `db.py`:

- **Same version:** nothing to do.
- **Older database:** SwimSQL first copies it to a backup in the same folder, then runs the missing upgrade steps (`UPGRADE_STEPS`) in order. Each step and its new version number are committed together, so a failed step leaves the database at its last completed version. The welcome screen shows where the backup was saved.
- **Newer database** (created by a later version of SwimSQL): SwimSQL refuses to open it, changes nothing, and exits with a message.

A new database is created directly in the current structure and needs no upgrade.

The upgrade to schema version 4 (v2.0.0) adds the `medal` column to both performance tables; existing performances get no medal.

### Relationships (diagram)

```
pools <-- disciplines_metres <-- performances_metres --> meets --> countries
          disciplines_yards  <-- performances_yards  --> meets --> countries
                                        |
                      countries <-- swimmers --> clubs --> countries
```

### Relationships (prose)

- `clubs` belong to a `country`
- `swimmers` belong to a `club` and have a `country` (nationality)
- `disciplines_metres` reference a `pool`
- `disciplines_yards` reference no pool (25y is the only yards pool)
- `performances_metres` link a `swimmer`, `discipline_metres`, and `meet`
- `performances_yards` link a `swimmer`, `discipline_yards`, and `meet`
- `meets` take place in a `country`

### Relay fields in performances tables

A relay entry uses these fields of `performances_metres` or `performances_yards`:

- `time_cs` - the swimmer's leg time; optional for a relay entry
- `leg_number` - position in the relay (1-4); required with a leg time, optional without. Leg 1 = standing start (time may count as individual record), legs 2-4 = flying start (time cannot count for individual records)
- `is_mixed_mf` - 1 if mixed gender relay. Leg 1 of a non-mixed relay may count as an individual record. Leg 1 of a mixed relay cannot count for records under European Aquatics rules. Source: https://europeanaquatics.org/wp-content/uploads/2025/10/GENERAL-EVENT-RULES-sept-2025.pdf
- `team_time_cs` - the team's time; optional
- `team_members` - the swimmer's teammates, free text; optional

At least one of `time_cs` and `team_time_cs` is required: the database refuses an entry with neither (a `CHECK` constraint).

Databases from v1.1.0 recorded a team result and a leg as two separate performances. The upgrade to schema version 2 converts them: where a swimmer has exactly one team result and one leg for the same meet, discipline, date and session, the two become one entry (the team result's points, the notes of both); any other relay performance becomes an entry of its own.


## Known limitations

SwimSQL v1.2.0 supports the full set of create, read, update and delete operations (CRUD) for clubs, swimmers, meets and performances, with the following limitations:

**Editing**
- A performance's swimmer and discipline cannot be edited. To correct either, delete the performance and enter it again.
- An optional field (middle name, notes, session, end date, location, and a relay entry's leg time, team time and team members) cannot be cleared once it has a value; pressing Enter keeps the current value. The medal is the exception: typing `none` removes it.

**Input**
- Text prompts (names, dates, times) cannot be cancelled with `0`; only list selections can.
- Dates are checked for format (YYYY-MM-DD) only, so an impossible date such as `2026-02-30` is accepted. A performance's date is not checked against its meet's dates.
- Adding a swimmer with the same name and date of birth as an existing one gives no warning.

**Relays**
- Men's, women's and mixed relays share one discipline per relay event, although they are separate events under World Aquatics rules. Whether a relay was mixed is recorded on each performance instead.
- Relay discipline names do not include the pool size.
- Each swimmer's relay entry stands on its own: teammates are not linked. If two swimmers of the same relay are recorded, each gets an entry, with the team time entered for each.
- Only the standard relay events can be selected. An event that is not in the list, such as an 8x50m freestyle relay, is recorded under the relay with the same stroke and total distance (4x100m freestyle relay), with the team time only and the note `8x50m`.


## Testing

SwimSQL uses pytest. The automated tests cover what could go wrong unnoticed: the database layer, the licence check, and the decisions and side effects of the menus. Menus, prompts and messages are checked by hand, following a written test plan for each release that includes upgrading a copy of a real database.

Each test runs against its own temporary database and backups folder, so tests never touch real data and cannot affect one another.

### Test files

| File | Tests | What it covers |
|---|---|---|
| `test_db.py` | 142 | The database layer (list below) |
| `test_licence.py` | 49 | Key checking (valid, tampered, forged, another version, malformed), saving and loading the key, trial status, `tools/make_licence_key.py` |
| `test_cli.py` | 29 | Opening the backups folder, backing up and restoring from the menu, the medal questions when adding and editing |
| `test_colour.py` | 12 | When colours are on or off (terminal, `NO_COLOR`, Windows console) |
| `test_swimsql.py` | 11 | Clean exit on Ctrl+C and Ctrl+D, the crash message and error log, clearing the screen |
| `test_keyserver.py` | 10 | The key exchange makes the same keys as `tools/make_licence_key.py`, and the app accepts them |
| `test_export.py` | 2 | Both export formats, read back, with the medal under its own header |

### What is tested in the database layer

- **Time conversion** - `cs_to_time()` and `time_to_cs()` including edge cases (zero, invalid format, invalid centiseconds, None input)
- **Database seeding** - pools, countries, metres and yards disciplines
- **Repeated initialisation** - running `init_db()` on an existing database adds nothing, as happens on every launch after the first
- **Schema version** - a new database gets the current version; a missing file reads as version 0; a database from a newer version is refused and left byte for byte unchanged
- **Upgrades** - a v1.1.0-shaped database is backed up and upgraded with its data intact; new and current databases get no backup; only the missing steps run, in order; a failing step is undone and the database keeps its last completed version
- **Backups and restore** - copies identical to the database, in the backups folder, newest first; restore keeps a safety copy first, refuses a file that is not a SwimSQL database or comes from a newer version, and upgrades an older backup at once
- **Create and read** - meets, clubs, swimmers, performances (metres and yards)
- **Update** - every editable field of clubs, swimmers, meets and performances changed and read back, including empty fields given a value and performances moved to a different meet
- **Delete** - each entry type removed; performance deletion tested with two rows to prove only the selected one is removed
- **Deletion safeguards** - deleting a club with members, a swimmer with performances, or a meet with performances raises an error **and** leaves the entry in place
- **Dependency counts** - counts combine metres and yards performances, and are filtered to the requested club, swimmer or meet
- **Personal bests** - correct fastest time returned across multiple meets, including duplicate times at different meets
- **Filters** - discipline filter and year filter for list functions
- **Relay fields** - leg time, leg number, mixed flag, team time and team members stored, read back and updated; an entry with team time only; an entry with neither time refused, also by an update
- **Relay upgrade** - a v1.1.0 team result and leg merged into one entry (metres and yards); team results, legs and individual swims converted; entries that differ in swimmer, meet, discipline, date or session, or groups that are not exactly one pair, left separate; a failure during the upgrade undone completely
- **Discipline names** - a new database names the individual metres disciplines with the pool length; the upgrade to schema version 3 gives an older database exactly the same names and leaves relay names unchanged
- **Points** - stored and retrieved correctly, `None` when not entered
- **Trial limit** - adding refused at the limit without a licence and allowed with one; editing and deleting still allowed
- **Medals** - each medal stored, read back, changed and removed (metres and yards); any other value refused, also by an update; the upgrade to schema version 4 keeps existing performances, without a medal; both export formats show the medal under its own header
- **Swimmer names** - with and without middle name
- **Data integrity** - foreign key constraints enforced
- **Relay exclusion** - relay disciplines do not appear in personal bests

### Coverage

| Module | Statements run by the tests |
|---|---|
| `db.py`, `licence.py`, `keyserver/src/licence_key.py` | 100% |
| `export.py`, `tools/make_licence_key.py` | 96% |
| `colour.py` | 78% (the Windows console lines cannot run on Linux) |
| `swimsql.py` | 59% (`main()`: welcome screen and menu, checked by hand) |
| `cli.py` | 30% (menus and prompts, checked by hand) |

### Running tests

```bash
pytest                                        # run all tests
pytest -v                                     # verbose output
pytest --cov=. --cov-report=term-missing      # with coverage report
```


## Code style

Code is flake8 compliant with a line length of 88 (set in `setup.cfg`).


## Development database

When developing features that modify or delete data, point `DB_PATH` in `db.py` at a separate database so manual testing cannot touch real data:

```python
DB_PATH = Path.home() / ".swimsql" / "swimsql-dev.db"
```

`main()` in `swimsql.py` prints a warning at startup whenever the database filename contains "dev", so you always know which database you are using. **Revert the path before merging.**


## Requirements

- Python 3.10 or higher
- [tabulate](https://pypi.org/project/tabulate/) - terminal table formatting
- [odfpy](https://pypi.org/project/odfpy/) - ODS export
- [openpyxl](https://pypi.org/project/openpyxl/) - XLSX export

All other dependencies (SQLite, etc.) are included in Python's standard library.


## Installation

Clone the repository:

```bash
git clone https://github.com/2mjlux/swimsql.git
cd swimsql
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install runtime dependencies:

```bash
pip install -r requirements.txt
```

For development and testing, also install:

```bash
pip install -r requirements-dev.txt
```


## Usage

Start SwimSQL with `python swimsql.py`, or open the downloaded app. The welcome screen shows where your database is and the licence status; then the main menu:

```
=== SwimSQL v2.0.0 ===
  1. Add club
  2. Add swimmer
  3. Add meet
  4. Add performance
  5. List performances
  6. Personal bests
  7. Export
  8. Edit
  9. Delete
  B. Backups
  K. Activate your licence
  L. Lists
  X. Exit SwimSQL
```

- Type the number or letter of a menu choice. In a list, type words to search (e.g. `2026 100 free`) or a number; `0` cancels.
- When editing, Enter keeps the current value shown in brackets.
- Ctrl+C or Ctrl+D also exits SwimSQL.

### Recording relays

A relay is one entry per swimmer, under the relay discipline (the team's total distance; for a medley relay, the stroke `Medley`). Enter the swimmer's leg time and leg number (1-4) if known, the team time (required without a leg time), the team members (free text), whether the relay was mixed, and the team's points and medal, if any. All of these can be changed later in Edit.

Under European Aquatics rules, a standing-start leg 1 of a non-mixed relay may count as an individual time. To have it compete for a personal best, enter it again under the individual discipline swum (e.g. `50m Backstroke` for leg 1 of a medley relay), with a note. Legs 2-4 are flying starts and never count.

### Personal bests

Personal bests cover individual disciplines only: relay entries mix team times and leg splits, which cannot be compared.

### Data and backups

- **Database:** `.swimsql/swimsql.db` in your home folder, created at first run. The same folder holds `licence-key.txt` (your activated key) and `error.log` (written only after an unexpected error).
- **Backups (menu B):** back up now, open the backups folder, or restore a backup. All backups go to `SwimSQL Backups` in your home folder, named with their date, time and kind, e.g. `20261217_184400_swimsql_user_backup.db`:
  - `user_backup`: made from the menu
  - `upgrade_backup`: made automatically before a new version upgrades the database
  - `restore_backup`: your data just before a restore, so the restore can be undone
- **Restoring** replaces your data with the chosen backup; an older backup is upgraded at once.
- Keep a copy of the backups folder outside your computer (external drive, cloud storage).
- **New computer:** copy `swimsql.db` into `.swimsql` in your home folder there, and enter your licence key again.


## Issues

The issues are the author’s own work list. Creating issues and pull requests, and commenting, are limited to collaborators.


## License

SwimSQL is licensed under the [PolyForm Strict License 1.0.0](https://polyformproject.org/licenses/strict/1.0.0). The full text is in the [LICENSE](LICENSE) file.

In short: you may read the source code and use SwimSQL for any noncommercial purpose, such as personal use or use by a charitable organisation. You may not make changes or new works based on it, and you may not distribute it, whether free or paid. This summary is for convenience only; the licence text is what counts.

Versions up to and including 1.1.0 were released under the Mozilla Public License 2.0 (MPL 2.0). From 1.2.0, SwimSQL is licensed under the PolyForm Strict License 1.0.0.

Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
