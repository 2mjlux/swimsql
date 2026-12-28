# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

import os
import subprocess
import sys

import db
import export
import licensing
import colour
from tabulate import tabulate
from pathlib import Path
from datetime import datetime

# Number of matches search_from_list() lists without asking for more words.
MAX_SHOWN = 20


# Helper functions
def prompt(label, optional=False):
    """
    Ask the user for a single line of input.
    Returns None if optional and user pressed Enter without typing.
    """
    if optional:
        value = input(f"{label} (optional, press Enter to skip): ").strip()
    else:
        value = input(f"{label}: ").strip()
    return value if value else None


def prompt_time(label, optional=False):
    """
    Ask for a time in MM:SS.cc format and return it in centiseconds.
    Returns None if optional and the user pressed Enter without typing.
    """
    while True:
        time_str = prompt(label, optional=optional)
        if time_str is None:
            if optional:
                return None
            print(colour.red("  Time is required."))
            continue
        try:
            return db.time_to_cs(time_str)
        except ValueError as e:
            print(f"  {e}")


def prompt_leg_number(optional=False):
    """
    Ask for a relay leg number from 1 to 4. Returns None if optional and the
    user pressed Enter without typing.
    """
    while True:
        leg = prompt("Leg number (1-4)", optional=optional)
        if leg is None and optional:
            return None
        if leg and leg.isdigit() and 1 <= int(leg) <= 4:
            return int(leg)
        print(colour.red("  Please enter a number between 1 and 4."))


def prompt_medal(is_relay):
    """
    Ask whether the swimmer won a medal (for a relay entry: the team), and
    which one. Returns the medal as stored in the database (one of db.MEDALS),
    or None for no medal, also when the user cancels the list.
    """
    question = "Medal won by the team?" if is_relay else "Medal won?"
    if not confirm(question):
        return None
    return select_from_list(db.MEDALS, lambda m: m.capitalize(), "Select the medal")


def prompt_keep_medal(current):
    """
    Ask for a new medal, showing the current one in brackets. Accepts gold,
    silver or bronze in any case, and none to remove the medal; Enter keeps the
    current one. Returns the medal as stored in the database (one of
    db.MEDALS), or None for no medal.
    """
    display = current.capitalize() if current else "-"
    while True:
        typed = input(
            f'Medal (type "gold", "silver", "bronze" or "none") [{display}]: '
        ).strip()
        value = typed.lower()
        if not value:
            return current
        if value == "none":
            return None
        if value in db.MEDALS:
            return value
        print(colour.red(f'  "{typed}" is not a medal.'))


def _is_valid_date(value):
    """
    Return True if value is a date in YYYY-MM-DD format.
    """
    return (
        len(value) == 10
        and value[0:4].isdigit()
        and value[4] == "-"
        and value[5:7].isdigit()
        and value[7] == "-"
        and value[8:10].isdigit()
    )


def prompt_keep(label, current):
    """
    Ask for a new value, showing the current one in brackets.
    Returns the current value if the user presses Enter.
    An empty current value is shown as a dash.
    """
    display = current if current is not None else "-"
    value = input(f"{label} [{display}]: ").strip()
    return value if value else current


def prompt_keep_date(label, current):
    """
    Ask for a new date in YYYY-MM-DD format, showing the current one in brackets.
    Returns the current value if the user presses Enter.
    An empty current value is shown as a dash.
    """
    display = current if current is not None else "-"
    while True:
        value = input(f"{label} (YYYY-MM-DD) [{display}]: ").strip()
        if not value:
            return current
        if _is_valid_date(value):
            return value
        print(
            colour.red(
                "  Invalid date format. Please use YYYY-MM-DD (e.g. 2026-05-20)."
            )
        )


def prompt_keep_time(label, current_cs):
    """
    Ask for a new time in MM:SS.cc format, showing the current one in brackets.
    Returns the time in centiseconds, or the current value if the user presses Enter.
    An empty current time is shown as a dash.
    """
    display = db.cs_to_time(current_cs) if current_cs is not None else "-"
    while True:
        value = input(f"{label} (MM:SS.cc) [{display}]: ").strip()
        if not value:  # the user has pressed Enter
            return current_cs
        try:
            return db.time_to_cs(value)
        except ValueError as e:  # time entered by the user is not in the right format
            print(f"  {e}")


def prompt_keep_leg_number(current, optional):
    """
    Ask for a relay leg number from 1 to 4, showing the current one in brackets.
    Enter keeps the current value; if there is none, Enter is accepted only when
    the leg number is optional.
    """
    while True:
        value = prompt_keep("Leg number (1-4)", current)
        if value is None:
            if optional:
                return None
            print(
                colour.red(
                    "  A leg time needs a leg number. "
                    "Please enter a number from 1 to 4."
                )
            )
            continue
        if str(value).isdigit() and 1 <= int(value) <= 4:
            return int(value)
        print(colour.red("  Please enter a number between 1 and 4."))


def prompt_date(label, optional=False):
    """
    Ask the user for a date in YYYY-MM-DD format.
    Returns None if optional and user pressed Enter without typing.
    """
    while True:
        if optional:
            date = input(
                f"{label} (YYYY-MM-DD, optional - press Enter to skip): "
            ).strip()
            if not date:
                return None
        else:
            date = input(f"{label} (YYYY-MM-DD): ").strip()
        if _is_valid_date(date):
            return date
        print(
            colour.red(
                "  Invalid date format. Please use YYYY-MM-DD (e.g. 2026-05-20)."
            )
        )


def prompt_year(label, optional=False):
    """
    Ask the user for a year in YYYY format.
    Returns the year as an integer.
    Returns None if optional and user pressed Enter without typing.
    """
    while True:
        if optional:
            year = input(f"{label} (YYYY, optional - press Enter to skip): ").strip()
            if not year:
                return None
        else:
            year = input(f"{label} (YYYY): ").strip()
        if year.isdigit() and len(year) == 4:
            return int(year)
        print(colour.red("  Invalid year format.  Please use YYYY (e.g. 2026)."))


def full_name(first_name, middle_name, last_name):
    """
    Return a swimmer's full name, omitting the middle name when there is none.
    """
    return f"{first_name} {middle_name + ' ' if middle_name else ''}{last_name}"


def confirm(question):
    """
    Ask the user a yes/no question.  True means yes and False means no.
    Anything other than y, yes, n or no is rejected and the question repeated.
    """
    while True:
        answer = input(f"{question} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print(colour.red("  Please enter y or n."))


def confirm_keep(question, current):
    """
    Ask a yes/no question, showing the current answer in brackets. Returns True
    for yes and False for no; Enter keeps the current answer.
    """
    display = "y" if current else "n"
    while True:
        answer = input(f"{question} (y/n) [{display}]: ").strip().lower()
        if not answer:
            return bool(current)
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print(colour.red("  Please enter y or n."))


def select_from_list(items, label_fn, title):
    """
    Display a numbered list and return the item the users picks.
    Returns None if the user cancels with 0.
    """
    print(title)
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {label_fn(item)}")
    print("  0. Cancel")
    while True:
        choice = input("Enter number: ").strip()
        if choice == "0":
            return None  # selection cancelled
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            selection = items[int(choice) - 1]
            print(colour.green(f"  Selected: {label_fn(selection)}"))
            return selection
        print(colour.red("  Invalid choice, please try again."))


def search_from_list(items, label_fn, title, current=None, example=None):
    """
    Let the user pick an item by typing words. An item matches if its label
    contains every word typed, in any order and in any case. Up to MAX_SHOWN
    matches are listed for selection; one match is selected directly. With
    more, the user can press Enter to list them all, or type more words, which
    are searched for only within those matches; if that finds nothing, the next
    search covers all items again.
    Pressing Enter without typing lists all items, or, if a current value is
    available, keeps it and returns it unchanged. Returns None if the user
    cancels with 0. The optional example (e.g. "2026 100 free") is shown in
    the prompt.
    """
    print(title)
    hint = f" (e.g. {example})" if example else ""
    if current is not None:
        print(f"  Current: {label_fn(current)}")
    print("  0. Cancel")
    too_many = None  # matches of the last search, if there were too many to show
    while True:
        if too_many is not None:
            enter = "list them all"
        elif current is not None:
            enter = "keep"
        else:
            enter = "list all"
        search = input(
            f"Type words to search{hint}, press Enter to {enter}, or 0 to cancel: "
        ).strip().lower()
        if search == "0":
            return None  # selection cancelled
        if not search:
            if too_many is not None:
                return select_from_list(too_many, label_fn, title)
            if current is not None:
                print(colour.green(f"  Kept: {label_fn(current)}"))
                return current
            return select_from_list(items, label_fn, title)
        words = search.split()
        # after a too-broad search, the next one looks only within its matches
        searched = too_many if too_many is not None else items
        filtered = [
            item
            for item in searched
            if all(word in label_fn(item).lower() for word in words)
        ]
        too_many = None
        if not filtered:
            print("  Nothing contains all of those words.")
            # until the search ignores accents
            print(
                "  Type accented letters as in the name (e.g. é, ü, ñ), "
                "or type part of the name. Try again."
            )
        elif len(filtered) == 1:
            print(colour.green(f"  Selected: {label_fn(filtered[0])}"))
            return filtered[0]
        elif len(filtered) <= MAX_SHOWN:
            return select_from_list(filtered, label_fn, title)
        else:
            print(
                f"  {len(filtered)} results found. Add a word to narrow down, "
                "or press Enter to list them all."
            )
            too_many = filtered


def select_discipline_metres():
    """
    Guide the user through selecting a metres discipline via sub-menus.
    Steps: pool -> stroke -> distance -> individual/relay (if applicable).
    Return a disciplines_metres row or None if cancelled.
    """

    # Pick a pool
    pools = db.list_pools_metres()
    pool = select_from_list(pools, lambda p: p["name"], "Select pool size")
    if pool is None:
        return None  # selection cancelled

    # Note to user
    print()
    print(
        colour.yellow(
            "  Note to the user regarding RELAYS:\n"
            "  For relays, select the team's total distance (e.g. 400m for 4x100m).\n"
            "  To record a medley relay leg, select 'Medley' stroke.\n"
            "  Leg order: 1-Backstroke, 2-Breaststroke, 3-Butterfly, 4-Freestyle."
        )
    )
    print()

    # Pick a stroke
    disciplines = db.list_disciplines_metres()
    pool_disciplines = [d for d in disciplines if d["pool_id"] == pool["id"]]
    strokes = sorted(set(d["stroke"] for d in pool_disciplines))
    stroke = select_from_list(strokes, lambda s: s, "Select stroke")
    if stroke is None:
        return None  # selection cancelled

    # Pick a distance
    stroke_disciplines = [d for d in pool_disciplines if d["stroke"] == stroke]
    distances = sorted(set(d["distance"] for d in stroke_disciplines))
    distance = select_from_list(
        distances,
        lambda d: f"{d}m",
        "Select distance (for relays, select the team's total distance)",
    )
    if distance is None:
        return None  # selection cancelled

    # Check Individual or Relay
    ultimate = [d for d in stroke_disciplines if d["distance"] == distance]
    if len(ultimate) == 1:
        return ultimate[0]  # only one option, no need to ask
    options = ["Individual", "Relay"]
    selection = select_from_list(
        options, lambda o: o, "Is this an individual event or a relay event?"
    )
    if selection is None:
        return None  # selection cancelled
    individual = [d for d in ultimate if d["is_relay"] == 0]
    relay = [d for d in ultimate if d["is_relay"] == 1]
    return individual[0] if selection == "Individual" else relay[0]


def select_discipline_yards():
    """
    Guide the user through selecting a yards discipline via sub-menus.
    Steps: stroke -> distance -> individual/relay (if applicable).
    Return a disciplines_yards row or None if cancelled.
    """

    # Note to user
    print()
    print(
        colour.yellow(
            "  Note to the user regarding RELAYS:\n"
            "  For relays, select the team's total distance (e.g. 400y for 4x100y).\n"
            "  To record a medley relay leg, select 'Medley' stroke.\n"
            "  Leg order: 1-Backstroke, 2-Breaststroke, 3-Butterfly, 4-Freestyle."
        )
    )
    print()

    # Pick a stroke
    disciplines = db.list_disciplines_yards()
    strokes = sorted(set(d["stroke"] for d in disciplines))
    stroke = select_from_list(strokes, lambda s: s, "Select stroke")
    if stroke is None:
        return None  # selection cancelled

    # Pick a distance
    stroke_disciplines = [d for d in disciplines if d["stroke"] == stroke]
    distances = sorted(set(d["distance"] for d in stroke_disciplines))
    distance = select_from_list(
        distances,
        lambda d: f"{d}y",
        "Select distance (for relays, select the team's total distance)",
    )
    if distance is None:
        return None  # selection cancelled

    # Check Individual or Relay
    ultimate = [d for d in stroke_disciplines if d["distance"] == distance]
    if len(ultimate) == 1:
        return ultimate[0]  # only one option, no need to ask
    options = ["Individual", "Relay"]
    selection = select_from_list(
        options, lambda o: o, "Is this an individual event or a relay event?"
    )
    if selection is None:
        return None  # selection cancelled
    individual = [d for d in ultimate if d["is_relay"] == 0]
    relay = [d for d in ultimate if d["is_relay"] == 1]
    return individual[0] if selection == "Individual" else relay[0]


def discipline_label(row):
    """
    Return the discipline name, with relay information appended: the leg
    number if one is recorded, and "mixed" for a mixed relay.
    """
    label = row["discipline"]
    details = []
    if row["leg_number"] is not None:
        details.append(f"leg {row['leg_number']}")
    if row["is_relay"] and row["is_mixed_mf"]:
        details.append("mixed")
    if details:
        label = f"{label} ({', '.join(details)})"
    return label


def performance_time(row):
    """
    Return the time to show for a performance in selection lists and messages:
    the swimmer's own time, or the team time marked "team" for a relay entry
    without a leg time.
    """
    if row["time_cs"] is None and row["team_time_cs"] is not None:
        return f"team {db.cs_to_time(row['team_time_cs'])}"
    return db.cs_to_time(row["time_cs"])


# Flow functions
def flow_add_meet():
    """
    Function for the user to add a Meet.
    """
    print("--- Add Meet ---")
    while True:
        name = prompt("Name of Meet")
        if name:
            break
        print(colour.red("  Meet name is required."))
    date_start = prompt_date("Start date")
    date_end = prompt_date("End date", optional=True)
    location = prompt("City / venue", optional=True)
    country = search_from_list(
        db.list_countries(), lambda c: c["name"], "Select country"
    )
    if country is None:
        print("  Cancelled. No meet added.")
        return
    country_id = country["id"]
    notes = prompt("Notes", optional=True)
    db.add_meet(
        name=name,
        date_start=date_start,
        country_id=country_id,
        date_end=date_end,
        location=location,
        notes=notes,
    )
    print(colour.green(f"  Meet '{name}' successfully added!"))


def flow_add_swimmer():
    """
    Function for the user to add a swimmer.
    """
    print("--- Add Swimmer ---")
    # name
    while True:
        first_name = prompt("First name")
        if first_name:
            break
        print(colour.red("  First name is required."))

    middle_name = prompt("Middle name", optional=True)

    while True:
        last_name = prompt("Last name")
        if last_name:
            break
        print(colour.red("  Last name is required."))

    # DOB
    date_of_birth = prompt_date("Date of birth")

    # gender
    while True:
        gender = prompt("Gender of swimmer (enter M or F)")
        if gender and gender.upper() in ("M", "F"):
            gender = gender.upper()
            break
        print(colour.red("  Please enter M or F."))

    # club
    clubs = db.list_clubs()
    if not clubs:
        print("  No clubs found. You must add a club before adding a swimmer.")
        if confirm("  Would you like to add a club now?"):
            flow_add_club()
            clubs = db.list_clubs()
            if not clubs:
                print("  Cancelled. No swimmer added.")
                return  # user cancelled club addition
        else:
            print("  Cancelled. No swimmer added.")
            return
    club = search_from_list(clubs, lambda cl: cl["name"], "Select club")
    if club is None:
        print("  Cancelled. No swimmer added.")
        return
    club_id = club["id"]

    # nationality
    country = search_from_list(
        db.list_countries(), lambda c: c["name"], "Select country (nationality)"
    )
    if country is None:
        print("  Cancelled. No swimmer added.")
        return
    country_id = country["id"]

    # call
    db.add_swimmer(
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        date_of_birth=date_of_birth,
        gender=gender,
        club_id=club_id,
        country_id=country_id,
    )

    # confirmation message
    display_name = full_name(first_name, middle_name, last_name)
    print(colour.green(f"  Swimmer '{display_name}' successfully added!"))


def flow_add_club():
    """
    Function for the user to add a club.
    """
    print("--- Add Club ---")
    while True:
        name = prompt("Name of club")
        if name:
            break
        print(colour.red("  Club's name is required."))
    country = search_from_list(
        db.list_countries(), lambda c: c["name"], "Select country"
    )
    if country is None:
        print("  Cancelled. No club added.")
        return
    country_id = country["id"]
    db.add_club(name, country_id)
    print(colour.green(f"  Club '{name}' successfully added!"))


def flow_add_performance():
    """
    Function for the user to add a swimmer's performance.
    """
    print("--- Add Performance ---")
    swimmers = db.list_swimmers()
    if not swimmers:
        print("  No swimmers found. Add a swimmer first.")
        return
    meets = db.list_meets()
    if not meets:
        print("  No meets found. Add a meet first.")
        return
    if db.trial_limit_reached():
        print(
            colour.red(
                f"  The trial version holds up to {db.TRIAL_LIMIT} performances, "
                f"and this database has {db.count_performances()}."
            )
        )
        print(
            f"  To add more, buy a licence at {licensing.BUY_PAGE}, "
            "then choose K in the menu."
        )
        return
    swimmer = search_from_list(
        swimmers, lambda s: s["name"], "Select swimmer"
    )
    if swimmer is None:
        print("  Cancelled. No performance added.")
        return
    swimmer_id = swimmer["id"]
    units = ["Metres", "Yards"]
    unit = select_from_list(units, lambda u: u, "Select Metres or Yards")
    if unit is None:
        print("  Cancelled. No performance added.")
        return
    if unit == "Metres":
        discipline = select_discipline_metres()
        if discipline is None:
            print("  Cancelled. No performance added.")
            return
        discipline_metres_id = discipline["id"]
    else:
        discipline = select_discipline_yards()
        if discipline is None:
            print("  Cancelled. No performance added.")
            return
        discipline_yards_id = discipline["id"]

    meet = search_from_list(
        meets,
        lambda m: f"{m['date_start']} - {m['name']}",
        "Select meet",
        example="2026 open",
    )
    if meet is None:
        print("  Cancelled. No performance added.")
        return
    meet_id = meet["id"]
    print("  Type a date, or press Enter to accept the meet's start date in brackets.")
    date = prompt_keep_date("Date of performance", meet["date_start"])
    session = None
    if confirm("Add session (AM/PM)?"):
        sessions = ["AM", "PM"]
        session = select_from_list(
            sessions, lambda s: s, "Select 'AM' (morning) or 'PM' (afternoon/evening)"
        )
    leg_number = None
    is_mixed_mf = 0
    team_time_cs = None
    team_members = None
    if not discipline["is_relay"]:
        time_cs = prompt_time(
            "Enter time in MM:SS.cc format (minutes:seconds.centiseconds), "
            "e.g. 30.05 or 1:01.56"
        )
    else:
        print(
            colour.yellow(
                "  Relay: enter the swimmer's leg time, the team time, or both."
            )
        )
        time_cs = prompt_time("Leg time (MM:SS.cc)", optional=True)
        if time_cs is not None:
            leg_number = prompt_leg_number()
            team_time_cs = prompt_time("Team time (MM:SS.cc)", optional=True)
        else:
            leg_number = prompt_leg_number(optional=True)
            print(colour.yellow("  Without a leg time, the team time is required."))
            team_time_cs = prompt_time("Team time (MM:SS.cc)")
        team_members = prompt("Team members", optional=True)
        is_mixed_mf = 1 if confirm("Is this a mixed gender relay?") else 0
    points = None
    while True:
        point_str = prompt("Points (as published on result sheet)", optional=True)
        if point_str is None:
            break
        if point_str.isdigit():
            points = int(point_str)
            break
        print(
            colour.red(
                "  Points must be a positive whole number (integer). Please try again."
            )
        )
    medal = prompt_medal(discipline["is_relay"])
    notes = prompt("Here you can enter your notes", optional=True)
    if unit == "Metres":
        db.add_performance_metres(
            swimmer_id=swimmer_id,
            meet_id=meet_id,
            discipline_metres_id=discipline_metres_id,
            time_cs=time_cs,
            date=date,
            session=session,
            leg_number=leg_number,
            is_mixed_mf=is_mixed_mf,
            team_time_cs=team_time_cs,
            team_members=team_members,
            points=points,
            notes=notes,
            medal=medal,
        )
    else:
        db.add_performance_yards(
            swimmer_id=swimmer_id,
            meet_id=meet_id,
            discipline_yards_id=discipline_yards_id,
            time_cs=time_cs,
            date=date,
            session=session,
            leg_number=leg_number,
            is_mixed_mf=is_mixed_mf,
            team_time_cs=team_time_cs,
            team_members=team_members,
            points=points,
            notes=notes,
            medal=medal,
        )
    added = {"time_cs": time_cs, "team_time_cs": team_time_cs}
    print(colour.green(f"  Performance {performance_time(added)} successfully added!"))


def flow_list_performances():
    """
    List the performances of a swimmer, with discipline and year as optional filters.
    """
    print("--- List Performances ---")
    swimmer = search_from_list(
        db.list_swimmers(), lambda s: s["name"], "Select swimmer"
    )
    if swimmer is None:
        return
    swimmer_id = swimmer["id"]
    units = ["Metres", "Yards"]
    unit = select_from_list(units, lambda u: u, "Select Metres or Yards")
    if unit is None:
        return
    discipline_metres_id = None
    discipline_yards_id = None
    if confirm("Filter by discipline?"):
        if unit == "Metres":
            discipline = select_discipline_metres()
            if discipline is None:
                return
            discipline_metres_id = discipline["id"]
        else:
            discipline = select_discipline_yards()
            if discipline is None:
                return
            discipline_yards_id = discipline["id"]
    year = None
    if confirm("Filter by year?"):
        year = prompt_year("Year", optional=True)
    if unit == "Metres":
        results = db.list_performances_metres(swimmer_id, discipline_metres_id, year)
    else:
        results = db.list_performances_yards(swimmer_id, discipline_yards_id, year)
    if not results:
        print("  No performances found.")
        return
    rows = []
    for r in results:
        rows.append(
            [
                r["swimmer"],
                r["meet"],
                r["date"],
                discipline_label(r),
                db.cs_to_time(r["time_cs"]),
                db.cs_to_time(r["team_time_cs"]),
                r["medal"].capitalize() if r["medal"] else "",
                r["points"] if r["points"] is not None else "",
                r["session"] or "",
                r["team_members"] or "",
                r["notes"] or "",
            ]
        )

    headers = [
        "Swimmer",
        "Meet",
        "Date",
        "Discipline",
        "Time",
        "Team time",
        "Medal",
        "Points",
        "Session",
        "Team members",
        "Notes",
    ]
    print(
        tabulate(rows, headers=headers, tablefmt="github", disable_numparse=[4, 5])
    )


def flow_personal_bests():
    """
    List the best performances of a swimmer, with discipline and pool size (for metres
    only) as optional filters.
    """
    print("--- List Personal Bests ---")
    swimmer = search_from_list(
        db.list_swimmers(), lambda s: s["name"], "Select swimmer"
    )
    if swimmer is None:
        return
    swimmer_id = swimmer["id"]
    units = ["Metres", "Yards"]
    unit = select_from_list(units, lambda u: u, "Select Metres or Yards")
    if unit is None:
        return
    discipline_metres_id = None
    discipline_yards_id = None
    if confirm("Filter by discipline?"):
        if unit == "Metres":
            discipline = select_discipline_metres()
            if discipline is None:
                return
            discipline_metres_id = discipline["id"]
        else:
            discipline = select_discipline_yards()
            if discipline is None:
                return
            discipline_yards_id = discipline["id"]
    if unit == "Metres":
        pool_id = discipline["pool_id"] if discipline_metres_id else None
        bests = db.get_personal_bests_metres(swimmer_id, discipline_metres_id, pool_id)
    else:
        bests = db.get_personal_bests_yards(swimmer_id, discipline_yards_id)
    if not bests:
        print("  No performances found.")
        return
    rows = []
    if unit == "Metres":
        for best in bests:
            performances = db.get_performance_by_time_metres(
                swimmer_id, best["discipline_metres_id"], best["best_cs"]
            )
            for perf in performances:
                rows.append(
                    [
                        best["discipline"],
                        db.cs_to_time(best["best_cs"]),
                        best["points"] if best["points"] is not None else "",
                        perf["date"],
                        perf["session"] or "",
                        perf["meet"],
                        perf["notes"] or "",
                    ]
                )
    else:
        for best in bests:
            performances = db.get_performance_by_time_yards(
                swimmer_id, best["discipline_yards_id"], best["best_cs"]
            )
            for perf in performances:
                rows.append(
                    [
                        best["discipline"],
                        db.cs_to_time(best["best_cs"]),
                        best["points"] if best["points"] is not None else "",
                        perf["date"],
                        perf["session"] or "",
                        perf["meet"],
                        perf["notes"] or "",
                    ]
                )
    headers = ["Discipline", "Best Time", "Points", "Date", "Session", "Meet", "Notes"]
    print(tabulate(rows, headers=headers, tablefmt="github", disable_numparse=[1]))


def flow_list_swimmers():
    """
    List all swimmers with club and nationality.
    """
    print("--- List Swimmers ---")
    swimmers = db.list_swimmers()
    if not swimmers:
        print("  No swimmers found.")
        return
    rows = [
        [s["name"], s["date_of_birth"], s["gender"], s["club"], s["nationality"]]
        for s in swimmers
    ]
    headers = ["Swimmer", "Date of birth", "Gender", "Club", "Nationality"]
    print(tabulate(rows, headers=headers, tablefmt="github"))


def flow_list_clubs():
    """
    List all clubs with name and country.
    """
    print("--- List Clubs ---")
    clubs = db.list_clubs()
    if not clubs:
        print("  No clubs found.")
        return
    rows = [[c["name"], c["country"]] for c in clubs]
    headers = ["Club", "Country"]
    print(tabulate(rows, headers=headers, tablefmt="github"))


def flow_list_meets():
    """
    List all meets with name, start date, end date, location, country and notes.
    """
    print("--- List Meets ---")
    meets = db.list_meets()
    if not meets:
        print("  No meets found.")
        return
    rows = [
        [
            m["name"],
            m["date_start"],
            m["date_end"] or "",
            m["location"] or "",
            m["country"],
            m["notes"] or "",
        ]
        for m in meets
    ]
    headers = ["Meet", "Start date", "End date", "Location", "Country", "Notes"]
    print(tabulate(rows, headers=headers, tablefmt="github"))


def flow_lists_menu():
    """
    Show the lists submenu and dispatch to the chosen listing flow.
    """
    submenu = """
--- Lists ---
  1. List swimmers
  2. List clubs
  3. List meets
  0. Back to main menu
"""
    actions = {
        "1": flow_list_swimmers,
        "2": flow_list_clubs,
        "3": flow_list_meets,
    }
    while True:
        print(submenu)
        choice = input("  Enter the number of your menu choice: ").strip()
        if choice == "0":
            return
        action = actions.get(choice)
        if action:
            action()
            return
        print(colour.red("  Invalid menu choice, please try again."))


def flow_export():
    """
    Export the data of the SwimSQL database into sheets of a spreadsheet software.
    The user can choose between open document format (ods) or Microsoft Excel (xlsx).
    The sheets created are:
    - Performances Metres
    - Performances Yards
    - Personal Bests Metres
    - Personal Bests Yards
    """
    print("--- Export ---")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    items = ["Open Document Format (ODS)", "Microsoft Excel (XLSX)"]
    title = "Select export format (file will be saved to your home directory):"
    export_format = select_from_list(items, lambda e: e, title)
    if export_format is None:
        return  # export cancelled
    if export_format == "Open Document Format (ODS)":
        filepath = Path.home() / f"{timestamp}_swimsql_export.ods"
        export.export_ods(filepath)
    else:
        filepath = Path.home() / f"{timestamp}_swimsql_export.xlsx"
        export.export_xlsx(filepath)
    print(colour.green(f"  Export saved to: {filepath}"))


# Backups
def open_folder(folder):
    """
    Open the folder in the system's file manager: Explorer on Windows, Finder
    on macOS, the desktop's file manager on Linux. Return True if that worked,
    False if not. The path is passed as one whole argument, never as text that
    could be split at a space, so a name like "SwimSQL Backups" is safe.
    """
    try:
        if sys.platform == "win32":
            os.startfile(folder)
        else:
            command = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.run(
                [command, str(folder)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except (OSError, subprocess.CalledProcessError):
        return False
    return True


def show_backup_folder():
    """
    Open the backups folder in the file manager, creating it first if needed.
    If it cannot be opened, print its path instead, so the user can find it.
    """
    try:
        folder = db.backup_folder()
    except OSError as error:
        print(colour.red(f"  The backups folder could not be created: {error}"))
        return
    if open_folder(folder):
        print(f"  The backups folder is open in a separate window: {folder}")
    else:
        print("  The folder could not be opened here. Your backups are in:")
        print(f"  {folder}")


def flow_back_up_now():
    """
    Copy the database into the backups folder as a user backup, then offer to
    open that folder, so the user can copy the backup to a USB stick or a
    cloud folder.
    """
    print()
    print("--- Back up now ---")
    try:
        backup_path = db.backup_database(db.USER_BACKUP)
    except OSError as error:
        print(colour.red(f"  The backup could not be saved: {error}"))
        return
    print(colour.green("  Backup saved:"))
    print(colour.green(f"  {backup_path}"))
    print(
        "  Tip: copy it to a USB stick or cloud folder, "
        "in the event this computer fails."
    )
    if confirm("Open the backups folder now?"):
        show_backup_folder()


def flow_open_backup_folder():
    """
    Open the backups folder in the file manager.
    """
    print()
    print("--- Open the backups folder ---")
    show_backup_folder()


def flow_restore_backup():
    """
    Let the user choose a backup from the backups folder and restore it, after
    confirmation. The current data is saved as a restore backup first, so a
    wrong choice can be undone by restoring that copy.
    """
    print()
    print("--- Restore a backup ---")
    backups = db.list_backups()
    if not backups:
        print("  There are no backups in the backups folder yet.")
        return
    backup = select_from_list(backups, lambda path: path.name, "Select a backup:")
    if backup is None:
        print("  Cancelled. No changes made.")
        return
    print("  Your current data will be replaced by this backup.")
    print("  A copy of your current data is saved first.")
    if not confirm("Restore this backup?"):
        print("  Cancelled. No changes made.")
        return
    try:
        safety_copy = db.restore_database(backup)
    except (db.NotASwimSQLDatabaseError, db.DatabaseTooNewError) as error:
        print(colour.red(f"  {error} Nothing was changed."))
        return
    except OSError as error:
        print(colour.red(f"  The backup could not be restored: {error}"))
        return
    print(colour.green("  Backup restored. Your previous data was saved as:"))
    print(colour.green(f"  {safety_copy}"))


def flow_backups_menu():
    """
    Show the backups submenu and dispatch to the chosen backup flow.
    """
    submenu = """
--- Backups ---
  1. Back up now
  2. Open the backups folder
  3. Restore a backup
  0. Back to main menu
"""
    actions = {
        "1": flow_back_up_now,
        "2": flow_open_backup_folder,
        "3": flow_restore_backup,
    }
    while True:
        print(submenu)
        choice = input("  Enter the number of your menu choice: ").strip()
        if choice == "0":
            return
        action = actions.get(choice)
        if action:
            action()
            return
        print(colour.red("  Invalid menu choice, please try again."))


def flow_edit_club():
    """
    Function for the user to edit a club.
    """
    print("--- Edit Club ---")
    clubs = db.list_clubs()
    if not clubs:
        print("  No clubs found.")
        return
    club = search_from_list(clubs, lambda cl: cl["name"], "Select club")
    if club is None:  # case where the user cancelled
        print("  Cancelled. No changes made.")
        return
    print("  Press Enter to keep the current value shown in brackets.")
    name = prompt_keep("Club name", club["name"])
    countries = db.list_countries()
    current_country = next(c for c in countries if c["id"] == club["country_id"])
    country = search_from_list(
        countries, lambda c: c["name"], "Select country", current_country
    )
    if country is None:
        print("  Cancelled. No changes made.")
        return
    country_id = country["id"]
    if not confirm("Save these changes?"):
        print("  Cancelled. No changes made.")
        return
    db.update_club(club["id"], name, country_id)
    print(colour.green(f"  Club '{name}' successfully updated!"))


def flow_edit_swimmer():
    """
    Function for the user to edit a swimmer.
    """
    print("--- Edit Swimmer ---")
    swimmers = db.list_swimmers()
    if not swimmers:
        print("  No swimmers found.")
        return
    swimmer = search_from_list(swimmers, lambda s: s["name"], "Select swimmer")
    if swimmer is None:
        print("  Cancelled. No changes made.")
        return
    print("  Press Enter to keep the current value shown in brackets.")
    first_name = prompt_keep("First name", swimmer["first_name"])
    middle_name = prompt_keep("Middle name", swimmer["middle_name"])
    last_name = prompt_keep("Last name", swimmer["last_name"])
    date_of_birth = prompt_keep_date("Date of birth", swimmer["date_of_birth"])
    while True:
        gender = prompt_keep("Gender (M or F)", swimmer["gender"])
        if gender.upper() in ("M", "F"):
            gender = gender.upper()
            break
        print(colour.red("  Please enter M or F."))
    clubs = db.list_clubs()
    current_club = next(cl for cl in clubs if cl["id"] == swimmer["club_id"])
    club = search_from_list(clubs, lambda cl: cl["name"], "Select club", current_club)
    if club is None:
        print("  Cancelled. No changes made.")
        return
    club_id = club["id"]
    countries = db.list_countries()
    current_country = next(c for c in countries if c["id"] == swimmer["country_id"])
    country = search_from_list(
        countries,
        lambda c: c["name"],
        "Select country (nationality)",
        current_country,
    )
    if country is None:
        print("  Cancelled. No changes made.")
        return
    country_id = country["id"]
    if not confirm("Save these changes?"):
        print("  Cancelled. No changes made.")
        return
    db.update_swimmer(
        swimmer["id"],
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        date_of_birth=date_of_birth,
        gender=gender,
        club_id=club_id,
        country_id=country_id,
    )
    display_name = full_name(first_name, middle_name, last_name)
    print(colour.green(f"  Swimmer '{display_name}' successfully updated!"))


def flow_edit_meet():
    """
    Function for the user to edit a meet.
    """
    print("--- Edit Meet ---")
    meets = db.list_meets()
    if not meets:
        print("  No meets found.")
        return
    meet = search_from_list(
        meets,
        lambda m: f"{m['date_start']} - {m['name']}",
        "Select meet",
        example="2026 open",
    )
    if meet is None:
        print("  Cancelled. No changes made.")
        return
    print("  Press Enter to keep the current value shown in brackets.")
    name = prompt_keep("Name", meet["name"])
    date_start = prompt_keep_date("Start date", meet["date_start"])
    date_end = prompt_keep_date("End date", meet["date_end"])
    location = prompt_keep("City / venue", meet["location"])
    notes = prompt_keep("Notes", meet["notes"])
    countries = db.list_countries()
    current_country = next(c for c in countries if c["id"] == meet["country_id"])
    country = search_from_list(
        countries, lambda c: c["name"], "Select country", current_country
    )
    if country is None:
        print("  Cancelled. No changes made.")
        return
    country_id = country["id"]
    if not confirm("Save these changes?"):
        print("  Cancelled. No changes made.")
        return
    db.update_meet(
        meet["id"],
        name=name,
        date_start=date_start,
        country_id=country_id,
        date_end=date_end,
        location=location,
        notes=notes,
    )
    print(colour.green(f"  Meet '{name}' successfully updated!"))


def flow_edit_performance():
    """
    Function for the user to edit a performance, including the relay details of
    a relay entry. Swimmer and discipline are not editable: delete the
    performance and enter it again instead.
    """
    print("--- Edit Performance ---")
    swimmers = db.list_swimmers()
    if not swimmers:
        print("  No swimmers found.")
        return
    swimmer = search_from_list(swimmers, lambda s: s["name"], "Select swimmer")
    if swimmer is None:
        print("  Cancelled. No changes made.")
        return
    units = ["Metres", "Yards"]
    unit = select_from_list(units, lambda u: u, "Select Metres or Yards")
    if unit is None:
        print("  Cancelled. No changes made.")
        return
    if unit == "Metres":
        performances = db.list_performances_metres(swimmer["id"])
    else:
        performances = db.list_performances_yards(swimmer["id"])
    if not performances:
        print("  No performances found for this swimmer.")
        return
    performance = search_from_list(
        performances,
        lambda p: (
            f"{p['date']}  {discipline_label(p)}  "
            f"{performance_time(p)}  {p['meet']}"
        ),
        "Select performance",
        example="2026 100 free",
    )
    if performance is None:
        print("  Cancelled. No changes made.")
        return
    print("  Press Enter to keep the current value shown in brackets.")
    print("  To change swimmer or discipline, delete and re-enter instead.")
    leg_number = performance["leg_number"]
    is_mixed_mf = performance["is_mixed_mf"]
    team_time_cs = performance["team_time_cs"]
    team_members = performance["team_members"]
    if not performance["is_relay"]:
        time_cs = prompt_keep_time("Time", performance["time_cs"])
    else:
        time_cs = prompt_keep_time("Leg time", performance["time_cs"])
        leg_number = prompt_keep_leg_number(leg_number, optional=time_cs is None)
        team_time_cs = prompt_keep_time("Team time", team_time_cs)
        team_members = prompt_keep("Team members", team_members)
        is_mixed_mf = 1 if confirm_keep("Mixed gender relay?", is_mixed_mf) else 0
    date = prompt_keep_date("Date", performance["date"])
    while True:
        session = prompt_keep("Session (AM or PM)", performance["session"])
        if session is None or session.upper() in ("AM", "PM"):
            session = session.upper() if session else None
            break
        print(colour.red("  Please enter AM or PM."))
    while True:
        point_str = prompt_keep("Points", performance["points"])
        if point_str is None:
            points = None
            break
        if str(point_str).isdigit():
            points = int(point_str)
            break
        print(
            colour.red(
                "  Points must be a positive whole number (integer). Please try again."
            )
        )
    medal = prompt_keep_medal(performance["medal"])
    notes = prompt_keep("Notes", performance["notes"])
    meets = db.list_meets()
    current_meet = next(m for m in meets if m["id"] == performance["meet_id"])
    meet = search_from_list(
        meets,
        lambda m: f"{m['date_start']} - {m['name']}",
        "Select meet",
        current_meet,
        example="2026 open",
    )
    if meet is None:
        print("  Cancelled. No changes made.")
        return
    if not confirm("Save these changes?"):
        print("  Cancelled. No changes made.")
        return
    if unit == "Metres":
        db.update_performance_metres(
            performance["id"],
            meet_id=meet["id"],
            time_cs=time_cs,
            date=date,
            session=session,
            points=points,
            notes=notes,
            leg_number=leg_number,
            is_mixed_mf=is_mixed_mf,
            team_time_cs=team_time_cs,
            team_members=team_members,
            medal=medal,
        )
    else:
        db.update_performance_yards(
            performance["id"],
            meet_id=meet["id"],
            time_cs=time_cs,
            date=date,
            session=session,
            points=points,
            notes=notes,
            leg_number=leg_number,
            is_mixed_mf=is_mixed_mf,
            team_time_cs=team_time_cs,
            team_members=team_members,
            medal=medal,
        )
    updated = {"time_cs": time_cs, "team_time_cs": team_time_cs}
    print(
        colour.green(f"  Performance {performance_time(updated)} successfully updated!")
    )


def flow_edit_menu():
    """
    Show the edit submenu and dispatch to the chosen edit flow.
    """
    submenu = """
--- Edit ---
  1. Edit club
  2. Edit swimmer
  3. Edit meet
  4. Edit performance
  0. Back to main menu
"""
    actions = {
        "1": flow_edit_club,
        "2": flow_edit_swimmer,
        "3": flow_edit_meet,
        "4": flow_edit_performance,
    }
    while True:
        print(submenu)
        choice = input("  Enter the number of your menu choice: ").strip()
        if choice == "0":
            return
        action = actions.get(choice)
        if action:
            action()
            return
        print(colour.red("  Invalid menu choice, please try again."))


def flow_delete_club():
    """
    Function for the user to delete a club.
    A club with members cannot be deleted.
    """
    print("--- Delete Club ---")
    clubs = db.list_clubs()
    if not clubs:
        print("  No clubs found.")
        return
    club = search_from_list(
        clubs,
        lambda cl: f"{cl['name']} ({cl['country']})",
        "Select club",
    )
    if club is None:
        print("  Cancelled. No club deleted.")
        return
    members = db.count_swimmers_for_club(club["id"])
    if members > 0:
        print(
            colour.red(f"  Cannot delete this club: {members} swimmer(s) are members.")
        )
        print("  Delete or reassign those swimmers first.")
        return
    if not confirm("Delete this club? This cannot be undone."):
        print("  Cancelled. No club deleted.")
        return
    try:
        db.delete_club(club["id"])
    except ValueError as e:
        print(f"  {e}")
        return
    print(
        colour.green(f"  Club {club['name']} ({club['country']}) successfully deleted!")
    )


def flow_delete_swimmer():
    """
    Function for the user to delete a swimmer.
    A swimmer with performances cannot be deleted.
    """
    print("--- Delete Swimmer ---")
    swimmers = db.list_swimmers()
    if not swimmers:
        print("  No swimmers found.")
        return
    swimmer = search_from_list(
        swimmers,
        lambda s: f"{s['name']} (born {s['date_of_birth']}, {s['nationality']})",
        "Select swimmer",
    )
    if swimmer is None:
        print("  Cancelled. No swimmer deleted.")
        return
    performances = db.count_performances_for_swimmer(swimmer["id"])
    if performances > 0:
        print(
            colour.red(
                f"  Cannot delete this swimmer: {performances} "
                "performance(s) are linked."
            )
        )
        print("  Delete those performances first.")
        return
    print(
        f"  {swimmer['name']} ({swimmer['gender']}, born "
        f"{swimmer['date_of_birth']}, {swimmer['nationality']}, "
        f"{swimmer['club']})"
    )
    if not confirm("Delete this swimmer? This cannot be undone."):
        print("  Cancelled. No swimmer deleted.")
        return
    try:
        db.delete_swimmer(swimmer["id"])
    except ValueError as e:
        print(f"  {e}")
        return
    print(colour.green(f"  Swimmer {swimmer['name']} successfully deleted!"))


def flow_delete_meet():
    """
    Function for the user to delete a meet.
    A meet with performances cannot be deleted.
    """
    print("--- Delete Meet ---")
    meets = db.list_meets()
    if not meets:
        print("  No meets found.")
        return
    meet = search_from_list(
        meets,
        lambda m: f"{m['date_start']} - {m['name']}",
        "Select meet",
        example="2026 open",
    )
    if meet is None:
        print("  Cancelled. No meet deleted.")
        return
    performances = db.count_performances_for_meet(meet["id"])
    if performances > 0:
        print(
            colour.red(
                f"  Cannot delete this meet: {performances} performance(s) are linked."
            )
        )
        print("  Delete or reassign those performances first.")
        return
    if not confirm("Delete this meet? This cannot be undone."):
        print("  Cancelled. No meet deleted.")
        return
    try:
        db.delete_meet(meet["id"])
    except ValueError as e:
        print(f"  {e}")
        return
    print(
        colour.green(
            f"  Meet {meet['date_start']} - {meet['name']} successfully deleted!"
        )
    )


def flow_delete_performance():
    """
    Function for the user to delete a performance.
    """
    print("--- Delete Performance ---")
    swimmers = db.list_swimmers()
    if not swimmers:
        print("  No swimmers found.")
        return
    swimmer = search_from_list(swimmers, lambda s: s["name"], "Select swimmer")
    if swimmer is None:
        print("  Cancelled. No performance deleted.")
        return
    units = ["Metres", "Yards"]
    unit = select_from_list(units, lambda u: u, "Select Metres or Yards")
    if unit is None:
        print("  Cancelled. No performance deleted.")
        return
    if unit == "Metres":
        performances = db.list_performances_metres(swimmer["id"])
    else:
        performances = db.list_performances_yards(swimmer["id"])
    if not performances:
        print("  No performances found for this swimmer.")
        return
    performance = search_from_list(
        performances,
        lambda p: (
            f"{p['date']}  {discipline_label(p)}  "
            f"{performance_time(p)}  {p['meet']}"
        ),
        "Select performance",
        example="2026 100 free",
    )
    if performance is None:
        print("  Cancelled. No performance deleted.")
        return
    print(f"  Swimmer: {swimmer['name']}")
    if not confirm("Delete this performance? This cannot be undone."):
        print("  Cancelled. No performance deleted.")
        return
    if unit == "Metres":
        db.delete_performance_metres(performance["id"])
    else:
        db.delete_performance_yards(performance["id"])
    print(
        colour.green(
            f"  Performance {discipline_label(performance)} "
            f"{performance_time(performance)} successfully deleted!"
        )
    )


def flow_delete_menu():
    """
    Show the delete submenu and dispatch to the chosen delete flow.
    """
    submenu = """
--- Delete ---
  1. Delete club
  2. Delete swimmer
  3. Delete meet
  4. Delete performance
  0. Back to main menu
"""
    actions = {
        "1": flow_delete_club,
        "2": flow_delete_swimmer,
        "3": flow_delete_meet,
        "4": flow_delete_performance,
    }
    while True:
        print(submenu)
        choice = input("  Enter the number of your menu choice: ").strip()
        if choice == "0":
            return
        action = actions.get(choice)
        if action:
            action()
            return
        print(colour.red("  Invalid menu choice, please try again."))


def flow_activate_licence():
    """
    Show the licence status, then let the user paste a licence key. A valid key
    is saved and lifts the trial limit at once; a refused key is explained and
    the user may try again. 0 cancels without changes.
    """
    print()
    print("--- Activate your licence ---")
    print(f"  - {licensing.status_line(licensing.load_saved_key())}")
    print("  - Your key is checked on this computer. SwimSQL never goes online.")
    print(f"  - Lost your key? Get it again at {licensing.KEY_PAGE}")
    print()
    while True:
        text = input("Paste your licence key, or 0 to cancel: ").strip()
        if text == "0":
            print("  Cancelled. No changes made.")
            return
        if not text:
            print(colour.red("  No key pasted."))
            continue
        try:
            email = licensing.save_key(text)
        except licensing.InvalidKeyError as error:
            print(colour.red(f"  {error}"))
            continue
        db.licensed = True
        print(colour.green(f"  Licence activated. Licensed to {email}."))
        return
