from __future__ import annotations

import pytest

from hookstorm.investigation_playbooks import (
    available_investigation_templates,
    build_investigation_playbook,
)


def test_all_six_investigation_playbooks_are_available() -> None:
    templates = available_investigation_templates()

    assert [item["id"] for item in templates] == [
        "invalid_signature",
        "duplicate_payment_order",
        "missed_acknowledgement",
        "ordering",
        "timeout",
        "downstream_failure",
    ]


@pytest.mark.parametrize(
    "template_id",
    [
        "invalid_signature",
        "duplicate_payment_order",
        "missed_acknowledgement",
        "ordering",
        "timeout",
        "downstream_failure",
    ],
)
def test_playbook_is_operator_selected_and_contains_actionable_checklist(
    template_id: str,
) -> None:
    playbook = build_investigation_playbook(template_id)

    assert playbook is not None
    assert playbook["id"] == template_id
    assert playbook["selection"] == "operator_selected"
    assert playbook["diagnosis"] == "not_inferred"
    assert playbook["read_only"] is True
    assert len(playbook["questions"]) >= 3
    assert len(playbook["evidence_to_collect"]) >= 3
    assert len(playbook["safe_next_steps"]) >= 2


def test_playbook_does_not_invent_a_template_when_none_is_selected() -> None:
    assert build_investigation_playbook(None) is None
    assert build_investigation_playbook("") is None


def test_unknown_playbook_is_rejected() -> None:
    with pytest.raises(ValueError, match="investigation_template must be one of"):
        build_investigation_playbook("payment_failure_guess")
