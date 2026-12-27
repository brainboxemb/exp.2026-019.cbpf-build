"""
---
kind: test_support
component: commands
purpose: Create owner issue-comment events and shared example repository values.
subject: ci/tests
context:
  architecture: ci/docs/architecture/commands.md
---
"""

REPO = "owner/repo"
REV = "a" * 40


def event(body, *, user_id=42, user_type="User", action="created"):
    sender = {"id": user_id, "type": user_type, "login": "owner"}
    return {
        "repository": {"full_name": REPO, "owner": {"id": 42, "type": "User"}},
        "sender": sender,
        "action": action,
        "comment": {"body": body, "user": sender},
        "issue": {"number": 1},
    }
