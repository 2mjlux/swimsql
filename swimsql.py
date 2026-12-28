# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

import sys
import os
import traceback
from datetime import datetime
import db
import cli
import licensing
import colour

VERSION = "2.0.0-dev"

WELCOME_TITLE = f"""
Welcome to SwimSQL v{VERSION}!"""

WELCOME = f"""
SwimSQL is a tool for athletes and parents to build their own database of
competition swimming performances.

You own your database, which is saved on your computer at:
{db.DB_PATH}

If you wish, you can export your data to a spreadsheet (LibreOffice, Collabora,
OpenOffice, or Microsoft Excel).

SwimSQL is menu-driven and easy to use:
- Type the number or letter of your menu choice
- Respond to prompts with your keyboard
- No mouse required

You can edit or delete entries when needed. Note that SwimSQL will not delete a club,
swimmer or meet that other entries still depend on.

Happy swimming!

Michael
developer-swimmer-parent


Licensed under the PolyForm Strict License 1.0.0
Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
"""

# Shown in yellow, as an important hint, just before the menu
TIP = """Tip: if a table's lines wrap, widen the window or make the text smaller
(Ctrl and -, or Ctrl and the mouse wheel; Cmd and - on a Mac)."""

MENU = f"""
=== SwimSQL v{VERSION} ===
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
"""


def clear_screen():
    """
    Clear the terminal with the system's own command: cls on Windows, clear on
    Linux and macOS. Python has no built-in way to do it.
    """
    os.system("cls" if os.name == "nt" else "clear")


def main():
    colour.init()
    clear_screen()
    if "dev" in db.DB_PATH.name:
        print(f"  *** DEVELOPMENT DATABASE: {db.DB_PATH} ***\n")
    try:
        backup_path = db.init_db()
    except db.DatabaseTooNewError as error:
        print(colour.red(f"  {error}"))
        print(f"  Database: {db.DB_PATH}\n")
        input("  Press Enter to exit...")
        return
    email = licensing.load_saved_key()
    db.licensed = email is not None
    print(WELCOME_TITLE)
    print(f"  {licensing.status_line(email)}")
    print(WELCOME)
    if backup_path is not None:
        print(colour.green("  Your database was upgraded for this version of SwimSQL."))
        print(colour.green("  A backup of the previous database was saved as:"))
        print(colour.green(f"  {backup_path}"))
        print()
    print(colour.yellow(TIP))
    print()
    input("  Press Enter to continue...")
    clear_screen()  # clear again before showing menu

    actions = {
        "1": cli.flow_add_club,
        "2": cli.flow_add_swimmer,
        "3": cli.flow_add_meet,
        "4": cli.flow_add_performance,
        "5": cli.flow_list_performances,
        "6": cli.flow_personal_bests,
        "7": cli.flow_export,
        "8": cli.flow_edit_menu,
        "9": cli.flow_delete_menu,
        "B": cli.flow_backups_menu,
        "K": cli.flow_activate_licence,
        "L": cli.flow_lists_menu,
    }

    while True:
        print(MENU)
        choice = (
            input("  Enter the number or letter of your menu choice: ").strip().upper()
        )
        if choice == "X":
            print("  Goodbye!")
            sys.exit(0)
        action = actions.get(choice)
        if action:
            action()
        else:
            print(colour.red("  Invalid menu choice, please try again."))


def error_log_path():
    """Return the path of the error log, which is next to the database."""
    return db.DB_PATH.parent / "error.log"


def log_error(error):
    """
    Add the error's details at the end of the error log, under a line with the
    date, the time and the SwimSQL version. Return the log's path, or None if
    the log could not be written.
    """
    path = error_log_path()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    details = "".join(traceback.format_exception(error))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as log:  # "a": add at the end
            log.write(f"=== {now}  SwimSQL {VERSION} ===\n")
            log.write(details)
            log.write("\n")
    except OSError:
        return None
    return path


def report_crash(error):
    """Log the error, tell the user, and keep the window open until Enter."""
    path = log_error(error)
    print()
    print(colour.red("  Something went wrong and SwimSQL has to stop."))
    print("  Your data is safe.")
    if path is None:
        print("  The details could not be saved.")
    else:
        print("  The details were written to:")
        print(f"  {path}")
    print("  Starting SwimSQL again normally solves the problem.")
    print()
    try:
        input("  Press Enter to close...")
    except (KeyboardInterrupt, EOFError):
        pass  # the user is leaving anyway


def run():
    """
    Run SwimSQL. Say goodbye if the user leaves with a key press, and report
    any other error instead of closing the window at once.
    """
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        # KeyboardInterrupt: Ctrl+C on every system.
        # EOFError, "end of input": Ctrl+D on Linux and macOS,
        # Ctrl+Z then Enter on Windows.
        print()  # the key press leaves the cursor at the end of a prompt
        print("  Goodbye!")
    except Exception as error:
        # Must come after the line above: EOFError is a kind of Exception too.
        report_crash(error)
        sys.exit(1)  # 1 tells the system that SwimSQL ended with an error


if __name__ == "__main__":
    run()
