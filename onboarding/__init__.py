from onboarding.auto_config import build_auto_config

__all__ = ["build_auto_config", "run_onboarding"]


def run_onboarding():
    """Lazy import to avoid pulling chainlit at module level."""
    from onboarding.flow import run_onboarding as _run

    return _run()
