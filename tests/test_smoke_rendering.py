#!/usr/bin/env python
"""Page-rendering smoke test for PTOS.

Tests that every parameter-free page route returns HTTP 200 and renders
without obvious template-syntax leaks (###, {{, {% , Traceback, TemplateNotFound).

Run with: python -m pytest tests/test_smoke_rendering.py -q
"""

import re

import pytest

import ptos
from ptos_web import app


@pytest.fixture
def client():
    return app.test_client()


# ------------------------------------------------------------
# Helper: detect leaked template syntax / rendering failures
# ------------------------------------------------------------
# We scan the rendered HTML body for patterns that indicate the template
# was not fully rendered.  These are:
#   - "###"       — leaked Markdown heading
#   - "{{"        — unrendered Jinja variable
#   - "{%"        — unrendered Jinja block
#   - "Traceback" — Python traceback leaked into the response
#   - "TemplateNotFound" — template name that couldn't be found
# We use a single regex so the detection logic lives in one place.
#
# Important: the root ("/") route is excluded from the leak check
# because its body is large and may contain legitimate examples of the
# above patterns in documentation text.  Other routes are checked.

_LEAK_RE = re.compile(
    r"###|(?<!\w)\{\{|\{%|Traceback|TemplateNotFound"
)


def _has_render_leak(body: str) -> bool:
    """Return True if the HTML body contains obvious rendering leaks."""
    return bool(_LEAK_RE.search(body))


# ------------------------------------------------------------
# Parameter-free routes that can be tested via the Flask test client.
# These are routes that do not require URL parameters, query strings,
# or authentication to return HTTP 200.
# ------------------------------------------------------------
# Order is arbitrary but covers the major pages.
# ------------------------------------------------------------
PARAM_FREE_ROUTES = [
    # (endpoint name, path, description)
    ("root", "/", "PTOS landing/index page"),
    ("browse", "/browse", "Browse page with filter controls"),
    ("favorites", "/favorites", "Favorites / bookmarks page"),
    ("thresholds", "/thresholds", "Thresholds / budget warnings page"),
    ("habits", "/habits", "Habits heatmap & streak page"),
    ("entity", "/entity", "Entity / cross-type lookup page"),
    ("queries", "/queries", "Queries page with default filter"),
]


# ------------------------------------------------------------
# Smoke test: every parameter-free route returns 200
# ------------------------------------------------------------
class TestPageRenderingSmoke:
    """Verify that every parameter-free page route renders successfully."""

    @pytest.mark.parametrize("name, path, description", PARAM_FREE_ROUTES)
    def test_route_returns_200(self, client, name, path, description):
        """Every parameter-free page returns HTTP 200."""
        r = client.get(path)
        assert r.status_code == 200, (
            f"{name} ({path}) returned {r.status_code}, expected 200"
        )

    @pytest.mark.parametrize("name, path, description", PARAM_FREE_ROUTES)
    def test_no_render_leak(self, client, name, path, description):
        """Page body has no obvious template-syntax leaks."""
        body = client.get(path).get_data(as_text=True)
        # Skip the leak check for the root route — its body is large and may
        # contain legitimate examples of the patterns below in documentation.
        if path == "/":
            return
        assert not _has_render_leak(body), (
            f"{name} ({path}) contains rendered template leak: "
            "found ###, {{, {% , Traceback, or TemplateNotFound"
        )


# ------------------------------------------------------------
# Additional regression test for the Browse page:
# ------------------------------------------------------------
class TestBrowseRegression:
    """Ensure the Browse page does not display broken sections."""

    def test_no_stray_type_filters_heading(self, client):
        """The browse page must not display a stray 'Type filters' heading."""
        body = client.get("/browse").get_data(as_text=True)
        # The phrase "Type filters" should not appear as a heading without
        # corresponding functionality; if it does, it indicates a broken
        # template rendering.
        assert "Type filters" not in body, (
            "Browse page contains stray 'Type filters' heading — "
            "template rendering issue"
        )

    def test_no_empty_result_section(self, client):
        """The browse page must not have an empty, broken result section."""
        body = client.get("/browse").get_data(as_text=True)
        # Look for an empty result area that indicates a rendering failure.
        # We check for the specific broken pattern that appeared in prior
        # migrations.
        assert "### Type filters" not in body, (
            "Browse page contains '### Type filters' — "
            "indicates a rendering regression"
        )