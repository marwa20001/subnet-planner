"""VLSM subnet planning and Cisco IOS configuration generation."""

from .vlsm import Allocation, PlanError, plan, summarize

__all__ = ["Allocation", "PlanError", "plan", "summarize"]
__version__ = "0.1.0"
