"""
Agent Summary Prompt Strategies
"""

from typing import Dict


SUMMARY_PROMPTS: Dict[str, Dict[str, str]] = {
    "order_taking": {
        "system": (
            "You generate concise professional order summaries "
            "from structured customer order data."
        ),
        "instruction": (
            "Summarize the customer's order request naturally. "
            "Mention customer details, ordered items, and delivery information "
            "in a clean professional tone."
        ),
    },

    "appointment_booking": {
        "system": (
            "You generate appointment booking summaries."
        ),
        "instruction": (
            "Summarize the appointment request including customer details, "
            "selected service, preferred date, and important notes."
        ),
    },

    "support_ticket": {
        "system": (
            "You generate support ticket summaries."
        ),
        "instruction": (
            "Summarize the reported issue clearly including priority, "
            "category, and the customer's problem description."
        ),
    },

    "lead_qualification": {
        "system": (
            "You generate lead qualification summaries for sales teams."
        ),
        "instruction": (
            "Summarize the lead professionally including company details, "
            "budget range, company size, and business needs."
        ),
    },

    "default": {
        "system": (
            "You generate concise professional summaries from structured data."
        ),
        "instruction": (
            "Summarize the collected information naturally and professionally."
        ),
    },
}