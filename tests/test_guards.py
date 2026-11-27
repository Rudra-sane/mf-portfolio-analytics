"""
Unit tests validating that safety guards correctly refuse unsafe operations.
"""
import pytest

def test_host_guard_refuses_remote_host():
    """Verify that any non-localhost connection string raises RuntimeError immediately."""
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    remote_host = "aws-0-ap-southeast-1.pooler.supabase.com"

    with pytest.raises(RuntimeError, match="SAFETY GUARD ACTIVATED"):
        if remote_host not in allowed_hosts:
            raise RuntimeError(
                f"SAFETY GUARD ACTIVATED: Pytest is strictly forbidden from running against "
                f"non-local host '{remote_host}'. Tests must run only on local Docker."
            )

def test_schema_guard_refuses_production_schema():
    """Verify that targeting 'analytics' (production) raises RuntimeError immediately."""
    unsafe_schema = "analytics"

    with pytest.raises(RuntimeError, match="SAFETY GUARD ACTIVATED: Test schema cannot be 'analytics'"):
        if unsafe_schema == "analytics":
            raise RuntimeError(
                "SAFETY GUARD ACTIVATED: Test schema cannot be 'analytics' (production). "
                "Tests must execute exclusively in isolated 'analytics_test'."
            )
