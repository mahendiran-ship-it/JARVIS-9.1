"""Modular tool bootstrap for Mark-LIV.

This package registers the built-in productivity tools with the central
ToolRegistry without replacing the existing action loader or runtime.
"""

from __future__ import annotations


def load_builtin_tools() -> list[str]:
    """Import and register the built-in set of Mark-LIV productivity tools."""
    from tools.calendar.calendar_provider import calendar_create, calendar_list, calendar_search, tamil_calendar_read
    from tools.database.public_database import database_export, database_search
    from tools.datasets.analyzer import dataset_chart, dataset_filter, dataset_inspect, dataset_stats
    from tools.documents.pdf_tools import pdf_create, pdf_extract_text
    from tools.github.github_connector import github_read_issues, github_read_repo, github_search
    from tools.image.downloader import image_batch_download, image_download, image_search
    from tools.image.editor import image_convert, image_crop, image_filter, image_resize, image_rotate
    from tools.research.web_research import web_research
    from tools.tasks.task_manager import task_complete, task_create, task_list, task_update
    from tools.workflow.engine import workflow_run

    return [
        image_search.__name__,
        image_download.__name__,
        image_batch_download.__name__,
        image_crop.__name__,
        image_resize.__name__,
        image_rotate.__name__,
        image_convert.__name__,
        image_filter.__name__,
        web_research.__name__,
        database_search.__name__,
        database_export.__name__,
        pdf_extract_text.__name__,
        pdf_create.__name__,
        dataset_inspect.__name__,
        dataset_stats.__name__,
        dataset_filter.__name__,
        dataset_chart.__name__,
        github_search.__name__,
        github_read_repo.__name__,
        github_read_issues.__name__,
        calendar_list.__name__,
        calendar_search.__name__,
        calendar_create.__name__,
        tamil_calendar_read.__name__,
        task_list.__name__,
        task_create.__name__,
        task_complete.__name__,
        task_update.__name__,
        workflow_run.__name__,
    ]

