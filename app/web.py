from __future__ import annotations

from fastapi.templating import Jinja2Templates

from app.config import settings
from app.constants import IssueType, TAG_FIT_LABELS, TRACK_STATUS_LABELS


STATUS_CLASS_MAP = {
    "new": "neutral",
    "novice_pending": "info",
    "novice_scoring": "info",
    "expert_pending": "warning",
    "expert_scored": "warning",
    "approved": "success",
    "rejected": "danger",
    "review_pending": "review",
    "file_missing": "danger",
}

ROLE_LABELS = {
    "novice": "普通用户",
    "expert": "专家",
    "admin": "管理员",
}


class Templates:
    def __init__(self, directory: str) -> None:
        self._templates = Jinja2Templates(directory=directory)
        self.env = self._templates.env

    def TemplateResponse(self, name: str, context: dict, status_code: int = 200):
        request = context["request"]
        return self._templates.TemplateResponse(request, name, context, status_code=status_code)


templates = Templates(directory="app/templates")
templates.env.globals["status_label"] = lambda status: TRACK_STATUS_LABELS.get(status, status)
templates.env.globals["status_class"] = lambda status: STATUS_CLASS_MAP.get(status, "neutral")
templates.env.globals["role_label"] = lambda role: ROLE_LABELS.get(role, role)
templates.env.globals["tag_fit_label"] = lambda tag_fit: TAG_FIT_LABELS.get(tag_fit, tag_fit or "-")
templates.env.globals["issue_types"] = list(IssueType)
templates.env.globals["static_version"] = settings.app.version
