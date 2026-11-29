"""Service adapters: reporting and export.

These modules accept structured, human-verified inspection data (see
``state.schemas.ReportPayload``) and never raw image bytes. Nothing here
reaches out to a network service; see ``reporting_adapter`` for the
documented provider-unavailable state.
"""
