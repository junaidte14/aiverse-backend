"""
Pre-built Agent Templates
Ready-to-use agent configurations
"""

from typing import Dict, Any, List


def get_order_taking_template() -> Dict[str, Any]:
    """Order taking agent template"""
    return {
        "name": "Order Taking Agent",
        "agent_type": "order_taking",
        "description": "Collects customer orders step by step",
        "welcome_message": "Hi! I'm here to help you place an order. What's your name?",
        "completion_message": "Thank you for your order! We'll process it shortly and send you a confirmation email.",
        "config": {
            "steps": [
                {
                    "id": "step_1",
                    "name": "collect_name",
                    "prompt": "What's your name?",
                    "field": "customer_name",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 2, "max_length": 100},
                    "next_step": "step_2",
                    "ai_extract": True
                },
                {
                    "id": "step_2",
                    "name": "collect_email",
                    "prompt": "Great! What's your email address?",
                    "field": "email",
                    "field_type": "email",
                    "required": True,
                    "next_step": "step_3",
                    "ai_extract": True
                },
                {
                    "id": "step_3",
                    "name": "collect_phone",
                    "prompt": "And your phone number?",
                    "field": "phone",
                    "field_type": "phone",
                    "required": True,
                    "next_step": "step_4",
                    "ai_extract": True
                },
                {
                    "id": "step_4",
                    "name": "collect_items",
                    "prompt": "What would you like to order? (Please describe the items)",
                    "field": "order_items",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 5},
                    "next_step": "step_5",
                    "ai_extract": True
                },
                {
                    "id": "step_5",
                    "name": "collect_address",
                    "prompt": "Where should we deliver your order?",
                    "field": "delivery_address",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 10},
                    "next_step": None,  # Last step
                    "ai_extract": True
                }
            ],
            "actions": [
                {
                    "trigger": "on_completion",
                    "type": "send_email",
                    "enabled": True,
                    "config": {
                        "to": "{{email}}",
                        "subject": "Order Confirmation - {{customer_name}}",
                        "body": "Hi {{customer_name}},\n\nThank you for your order!\n\nOrder Details:\n{{order_items}}\n\nDelivery Address:\n{{delivery_address}}\n\nWe'll contact you at {{phone}} if needed.\n\nBest regards,\nYour Company",
                        "from_email": "orders@yourcompany.com",
                        "provider": "resend"
                    }
                },
                {
                    "trigger": "on_completion",
                    "type": "save_to_sheets",
                    "enabled": False,  # Disabled by default, user can enable
                    "config": {
                        "spreadsheet_id": "YOUR_SPREADSHEET_ID",
                        "sheet_name": "Orders",
                        "columns": ["Name", "Email", "Phone", "Items", "Address"]
                    }
                }
            ]
        }
    }


def get_appointment_booking_template() -> Dict[str, Any]:
    """Appointment booking agent template"""
    return {
        "name": "Appointment Booking Agent",
        "agent_type": "appointment_booking",
        "description": "Books appointments with customers",
        "welcome_message": "Hello! I can help you book an appointment. What's your name?",
        "completion_message": "Your appointment is confirmed! You'll receive a confirmation email shortly.",
        "config": {
            "steps": [
                {
                    "id": "step_1",
                    "name": "collect_name",
                    "prompt": "What's your name?",
                    "field": "customer_name",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 2},
                    "next_step": "step_2",
                    "ai_extract": True
                },
                {
                    "id": "step_2",
                    "name": "collect_email",
                    "prompt": "What's your email address?",
                    "field": "email",
                    "field_type": "email",
                    "required": True,
                    "next_step": "step_3",
                    "ai_extract": True
                },
                {
                    "id": "step_3",
                    "name": "collect_phone",
                    "prompt": "And your phone number?",
                    "field": "phone",
                    "field_type": "phone",
                    "required": True,
                    "next_step": "step_4",
                    "ai_extract": True
                },
                {
                    "id": "step_4",
                    "name": "collect_service",
                    "prompt": "What service are you interested in?",
                    "field": "service",
                    "field_type": "select",
                    "required": True,
                    "validation": {
                        "options": ["Consultation", "Follow-up", "New Patient", "Emergency"]
                    },
                    "next_step": "step_5",
                    "ai_extract": True
                },
                {
                    "id": "step_5",
                    "name": "collect_date",
                    "prompt": "When would you like to schedule your appointment? (Please provide a date)",
                    "field": "preferred_date",
                    "field_type": "date",
                    "required": True,
                    "next_step": "step_6",
                    "ai_extract": True
                },
                {
                    "id": "step_6",
                    "name": "collect_notes",
                    "prompt": "Any additional notes or special requests?",
                    "field": "notes",
                    "field_type": "text",
                    "required": False,
                    "next_step": None,
                    "ai_extract": True
                }
            ],
            "actions": [
                {
                    "trigger": "on_completion",
                    "type": "send_email",
                    "enabled": True,
                    "config": {
                        "to": "{{email}}",
                        "subject": "Appointment Confirmation - {{preferred_date}}",
                        "body": "Hi {{customer_name}},\n\nYour appointment is confirmed!\n\nService: {{service}}\nDate: {{preferred_date}}\nPhone: {{phone}}\n\nNotes: {{notes}}\n\nSee you soon!",
                        "from_email": "appointments@yourcompany.com",
                        "provider": "resend"
                    }
                },
                {
                    "trigger": "on_completion",
                    "type": "webhook",
                    "enabled": False,
                    "config": {
                        "url": "https://your-calendar-api.com/appointments",
                        "method": "POST",
                        "headers": {"Authorization": "Bearer YOUR_TOKEN"},
                        "body": {
                            "customer_name": "{{customer_name}}",
                            "email": "{{email}}",
                            "phone": "{{phone}}",
                            "service": "{{service}}",
                            "date": "{{preferred_date}}",
                            "notes": "{{notes}}"
                        }
                    }
                }
            ]
        }
    }


def get_support_ticket_template() -> Dict[str, Any]:
    """Support ticket creation agent template"""
    return {
        "name": "Support Ticket Agent",
        "agent_type": "support_ticket",
        "description": "Creates support tickets from customer issues",
        "welcome_message": "Hi! I'm here to help you create a support ticket. What's your name?",
        "completion_message": "Thank you! Your support ticket has been created. Our team will get back to you soon.",
        "config": {
            "steps": [
                {
                    "id": "step_1",
                    "name": "collect_name",
                    "prompt": "What's your name?",
                    "field": "customer_name",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 2},
                    "next_step": "step_2",
                    "ai_extract": True
                },
                {
                    "id": "step_2",
                    "name": "collect_email",
                    "prompt": "What's your email address?",
                    "field": "email",
                    "field_type": "email",
                    "required": True,
                    "next_step": "step_3",
                    "ai_extract": True
                },
                {
                    "id": "step_3",
                    "name": "collect_priority",
                    "prompt": "How urgent is your issue?",
                    "field": "priority",
                    "field_type": "select",
                    "required": True,
                    "validation": {
                        "options": ["Low", "Medium", "High", "Critical"]
                    },
                    "next_step": "step_4",
                    "ai_extract": True
                },
                {
                    "id": "step_4",
                    "name": "collect_category",
                    "prompt": "What category does your issue fall under?",
                    "field": "category",
                    "field_type": "select",
                    "required": True,
                    "validation": {
                        "options": ["Technical Issue", "Billing", "Feature Request", "Bug Report", "Other"]
                    },
                    "next_step": "step_5",
                    "ai_extract": True
                },
                {
                    "id": "step_5",
                    "name": "collect_description",
                    "prompt": "Please describe your issue in detail:",
                    "field": "description",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 20},
                    "next_step": None,
                    "ai_extract": True
                }
            ],
            "actions": [
                {
                    "trigger": "on_completion",
                    "type": "send_email",
                    "enabled": True,
                    "config": {
                        "to": "{{email}}",
                        "subject": "Support Ticket Created - {{category}}",
                        "body": "Hi {{customer_name}},\n\nYour support ticket has been created:\n\nPriority: {{priority}}\nCategory: {{category}}\nDescription: {{description}}\n\nWe'll get back to you shortly!\n\nSupport Team",
                        "from_email": "support@yourcompany.com",
                        "provider": "resend"
                    }
                },
                {
                    "trigger": "on_completion",
                    "type": "webhook",
                    "enabled": False,
                    "config": {
                        "url": "https://your-ticketing-system.com/api/tickets",
                        "method": "POST",
                        "headers": {"Authorization": "Bearer YOUR_TOKEN"},
                        "body": {
                            "customer_name": "{{customer_name}}",
                            "email": "{{email}}",
                            "priority": "{{priority}}",
                            "category": "{{category}}",
                            "description": "{{description}}"
                        }
                    }
                }
            ]
        }
    }


def get_lead_qualification_template() -> Dict[str, Any]:
    """Lead qualification agent template"""
    return {
        "name": "Lead Qualification Agent",
        "agent_type": "lead_qualification",
        "description": "Qualifies leads through conversation",
        "welcome_message": "Hello! I'd like to learn more about your needs. What's your name?",
        "completion_message": "Thank you! A member of our sales team will reach out to you soon.",
        "config": {
            "steps": [
                {
                    "id": "step_1",
                    "name": "collect_name",
                    "prompt": "What's your name?",
                    "field": "name",
                    "field_type": "text",
                    "required": True,
                    "next_step": "step_2",
                    "ai_extract": True
                },
                {
                    "id": "step_2",
                    "name": "collect_company",
                    "prompt": "What company do you work for?",
                    "field": "company",
                    "field_type": "text",
                    "required": True,
                    "next_step": "step_3",
                    "ai_extract": True
                },
                {
                    "id": "step_3",
                    "name": "collect_email",
                    "prompt": "What's your work email?",
                    "field": "email",
                    "field_type": "email",
                    "required": True,
                    "next_step": "step_4",
                    "ai_extract": True
                },
                {
                    "id": "step_4",
                    "name": "collect_company_size",
                    "prompt": "How many employees does your company have?",
                    "field": "company_size",
                    "field_type": "select",
                    "required": True,
                    "validation": {
                        "options": ["1-10", "11-50", "51-200", "201-500", "500+"]
                    },
                    "next_step": "step_5",
                    "ai_extract": True
                },
                {
                    "id": "step_5",
                    "name": "collect_budget",
                    "prompt": "What's your budget range?",
                    "field": "budget",
                    "field_type": "select",
                    "required": True,
                    "validation": {
                        "options": ["Under $1,000", "$1,000-$5,000", "$5,000-$10,000", "$10,000+"]
                    },
                    "next_step": "step_6",
                    "ai_extract": True
                },
                {
                    "id": "step_6",
                    "name": "collect_needs",
                    "prompt": "What are your main needs or pain points?",
                    "field": "needs",
                    "field_type": "text",
                    "required": True,
                    "validation": {"min_length": 10},
                    "next_step": None,
                    "ai_extract": True
                }
            ],
            "actions": [
                {
                    "trigger": "on_completion",
                    "type": "webhook",
                    "enabled": False,
                    "config": {
                        "url": "https://your-crm.com/api/leads",
                        "method": "POST",
                        "headers": {"Authorization": "Bearer YOUR_CRM_TOKEN"},
                        "body": {
                            "name": "{{name}}",
                            "company": "{{company}}",
                            "email": "{{email}}",
                            "company_size": "{{company_size}}",
                            "budget": "{{budget}}",
                            "needs": "{{needs}}",
                            "source": "Agent Qualification"
                        }
                    }
                },
                {
                    "trigger": "on_completion",
                    "type": "send_email",
                    "enabled": True,
                    "config": {
                        "to": "sales@yourcompany.com",
                        "subject": "New Qualified Lead - {{name}} from {{company}}",
                        "body": "New lead:\n\nName: {{name}}\nCompany: {{company}}\nEmail: {{email}}\nSize: {{company_size}}\nBudget: {{budget}}\nNeeds: {{needs}}",
                        "from_email": "leads@yourcompany.com",
                        "provider": "resend"
                    }
                }
            ]
        }
    }


def get_all_templates() -> List[Dict[str, Any]]:
    """Get all available templates"""
    return [
        {
            "id": "order_taking",
            "name": "Order Taking Agent",
            "description": "Collects customer orders step by step",
            "template": get_order_taking_template()
        },
        {
            "id": "appointment_booking",
            "name": "Appointment Booking Agent",
            "description": "Books appointments with customers",
            "template": get_appointment_booking_template()
        },
        {
            "id": "support_ticket",
            "name": "Support Ticket Agent",
            "description": "Creates support tickets from customer issues",
            "template": get_support_ticket_template()
        },
        {
            "id": "lead_qualification",
            "name": "Lead Qualification Agent",
            "description": "Qualifies leads through conversation",
            "template": get_lead_qualification_template()
        }
    ]