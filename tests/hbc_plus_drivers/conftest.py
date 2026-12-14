"""Tests of custom_components/hbc_plus_drivers with pytest-homeassistant-custom-component.

  pip install pytest-homeassistant-custom-component
  python -m pytest tests/hbc_plus_drivers -q        (from the repository root)
"""
import pytest

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
