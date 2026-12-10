import csv
import json
import os
from dataclasses import dataclass, field
from datetime import date, tzinfo

from .dates import format_todoist_date, format_todoist_day, get_task_dates
from .recurring_tasks import TaskPlan, plan_recurring_tasks


@dataclass
class ExportOptions:
    """
    Options for converting Google Tasks to Todoist tasks.

    Attributes:
        starred_priority (int): Priority for starred tasks.
        non_starred_priority (int): Priority for non-starred tasks.
        include_completed (bool): Whether to include completed tasks.
        timezone (tzinfo): Timezone for task dates; the system timezone when None.
        use_deadlines (bool): Export Google due dates as Todoist deadlines (a
            Todoist Pro feature) instead of noting them in the description.
        today (date): The current date, deciding which recurring tasks have ended.
    """
    starred_priority: int = 2
    non_starred_priority: int = 4
    include_completed: bool = False
    timezone: tzinfo | None = None
    use_deadlines: bool = False
    today: date = field(default_factory=date.today)


LINK_TYPE_NAMES = {'keep': 'Google Keep', 'email': 'Email'}


def append_note(description, note):
    """Adds a paragraph to a task description."""
    return f'{description}\n\n{note}' if description else note


def links_note(task):
    """
    Describes the task's `links` (e.g. the Google Keep note it was created
    from), one per line, or returns '' if it has none.
    """
    lines = []
    for link in task.get('links', []):
        if not link.get('link'):
            continue
        name = LINK_TYPE_NAMES.get(link.get('type'), 'Link')
        desc = (link.get('desc') or '').strip()
        if desc and desc != link['link']:
            name = f'{name} ({desc})'
        lines.append(f"{name}: {link['link']}")
    return '\n'.join(lines)


def map_google_tasks_to_todoist_tasks(tasks_data, options, recurrences=()):
    """
    Maps Google Tasks data to a list of Todoist task dictionaries.

    Args:
        tasks_data (list): A list of Google Tasks.
        options (ExportOptions): How to convert the tasks.
        recurrences (list): The task list's Google Tasks recurrence rules.

    Returns:
        list: A list of dictionaries, where each dictionary represents a Todoist task.
    """
    tasks_to_export = []
    
    # Create a dictionary for quick parent lookup
    task_dict = {task['id']: task for task in tasks_data}
    
    # Add parent field to each task
    for task in tasks_data:
        if 'parent' not in task and task.get('id') in task_dict:
            for potential_parent in tasks_data:
                if 'items' in potential_parent and task['id'] in [t['id'] for t in potential_parent['items']]:
                    task['parent'] = potential_parent['id']
                    break
    
    # A dictionary to store the indent level of each task
    indent_levels = {}
    
    # First, identify top-level tasks and assign indent level 1
    for task in tasks_data:
        if 'parent' not in task:
            indent_levels[task['id']] = 1

    # Then, iteratively determine the indent level for subtasks
    def get_indent_level(task_id):
        if task_id in indent_levels:
            return indent_levels[task_id]
        
        task = task_dict.get(task_id)
        if not task or 'parent' not in task:
            # Should not happen if the logic is correct, but as a fallback
            return 1
        
        parent_indent = get_indent_level(task['parent'])
        indent_levels[task_id] = parent_indent + 1
        return indent_levels[task_id]

    recurring = plan_recurring_tasks(tasks_data, recurrences, options.today, options.timezone)

    for task in tasks_data:
        if task['id'] in recurring.dropped:
            continue
        plan = recurring.plans.get(task['id'], TaskPlan())
        if (task['id'] not in recurring.plans and not options.include_completed
                and task.get('status') == 'completed'):
            continue

        content = task.get('title', '')
        description = task.get('notes', '')
        links = links_note(task)
        if links:
            description = append_note(description, links)
        priority = options.starred_priority if task.get('starred') else options.non_starred_priority
        
        indent = get_indent_level(task['id'])

        scheduled, due = get_task_dates(task)
        todoist_date = format_todoist_date(scheduled, options.timezone) if scheduled is not None else ''

        deadline = ''
        if due is not None:
            due_day = format_todoist_day(due, options.timezone)
            if options.use_deadlines:
                deadline = due_day
            else:
                description = append_note(description, f'Google due date: {due_day}')

        if plan.date is not None:
            todoist_date = plan.date
        if plan.label:
            content = f'{content} @{plan.label}'
        if plan.note:
            description = append_note(description, plan.note)

        tasks_to_export.append({
            'TYPE': 'task',
            'CONTENT': content,
            'DESCRIPTION': description,
            'PRIORITY': priority,
            'INDENT': indent,
            'AUTHOR': '',
            'RESPONSIBLE': '',
            'DATE': todoist_date,
            'DATE_LANG': 'en',
            'TIMEZONE': '',
            'DURATION': '',
            'DURATION_UNIT': '',
            'DEADLINE': deadline,
            'DEADLINE_LANG': 'en' if deadline else ''
        })
    return tasks_to_export

def convert_google_tasks_to_todoist(input_file, options):
    """
    Converts a Google Tasks JSON export to Todoist CSV files.

    Args:
        input_file (str): Path to the Google Tasks JSON file.
        options (ExportOptions): How to convert the tasks.
    """
    output_dir = os.path.dirname(input_file)

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    for task_list in data.get('items', []):
        list_title = task_list.get('title', 'Untitled')
        csv_filename = os.path.join(output_dir, f"{list_title}.csv")

        tasks = task_list.get('items', [])
        tasks_to_export = map_google_tasks_to_todoist_tasks(tasks, options, task_list.get('recurrences', []))

        if tasks_to_export:
            with open(csv_filename, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['TYPE', 'CONTENT', 'DESCRIPTION', 'PRIORITY', 'INDENT', 'AUTHOR', 'RESPONSIBLE', 'DATE', 'DATE_LANG', 'TIMEZONE', 'DURATION', 'DURATION_UNIT', 'DEADLINE', 'DEADLINE_LANG']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                writer.writeheader()
                writer.writerows(tasks_to_export)
