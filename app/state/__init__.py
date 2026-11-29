"""Session-state and schema layer for MarineGuard AI.

Nothing in this package calls the model. It only defines the shapes of
data that move between the inference layer, the review workflow, and the
UI, and manages how that data lives in ``st.session_state``.
"""
