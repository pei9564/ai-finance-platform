"""Service-local logging and request correlation scope."""
import logging
from contextvars import ContextVar

from finance_common.observability import Observability as _Observability

request_id_var = ContextVar("request_id", default="")


class Observability(_Observability):
    def __init__(self, service: str):
        super().__init__(service, request_id_var, logging.getLogger(__name__))
