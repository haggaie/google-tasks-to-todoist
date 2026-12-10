import argparse
import logging
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .converter import ExportOptions, convert_google_tasks_to_todoist

def main():
    parser = argparse.ArgumentParser(description="Convert Google Tasks JSON to Todoist CSV.")
    parser.add_argument("input_file", help="Path to the Google Tasks JSON file.")
    parser.add_argument("--starred-priority", type=int, default=2, help="Priority for starred tasks (1-4).")
    parser.add_argument("--non-starred-priority", type=int, default=4, help="Priority for non-starred tasks (1-4).")
    parser.add_argument("--include-completed", action="store_true", help="Include completed tasks in the export.")
    parser.add_argument("--use-deadlines", action="store_true", help="Export Google due dates as Todoist deadlines (requires Todoist Pro or Business).")
    parser.add_argument("--timezone", help="IANA timezone for task dates, e.g. Europe/Berlin (default: system timezone).")
    
    args = parser.parse_args()

    timezone = None
    if args.timezone:
        try:
            timezone = ZoneInfo(args.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            parser.error(f"unknown timezone: {args.timezone}")

    logging.basicConfig(format='%(levelname)s: %(message)s', level=logging.WARNING)

    options = ExportOptions(
        starred_priority=args.starred_priority,
        non_starred_priority=args.non_starred_priority,
        include_completed=args.include_completed,
        timezone=timezone,
        use_deadlines=args.use_deadlines,
    )
    convert_google_tasks_to_todoist(args.input_file, options)

if __name__ == "__main__":
    main()
