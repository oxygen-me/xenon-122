"""Tests for the summary metric card."""

import pytest

from xenon.gui.components.metric_card import MetricCard


@pytest.fixture
def metric_card(qt_app):
    card = MetricCard("active tasks")

    yield card

    card.close()
    card.deleteLater()


def test_default_value(metric_card):
    assert metric_card.value == "0"


def test_label(metric_card):
    assert metric_card._label.text() == "active tasks"


def test_update_value(metric_card):
    metric_card.set_value("12")

    assert metric_card.value == "12"


def test_custom_initial_value(qt_app):
    card = MetricCard(
        "availability",
        value="available",
    )

    try:
        assert card.value == "available"

    finally:
        card.close()
        card.deleteLater()