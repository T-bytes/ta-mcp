import pytest

from ta_mcp.settings import Settings, settings_from


def test_bar_cap_defaults_to_ten_thousand():
    assert settings_from([], {}).max_bars == 10_000


def test_environment_sets_the_bar_cap():
    assert settings_from([], {"TA_MCP_MAX_BARS": "500"}).max_bars == 500


def test_flag_wins_over_environment():
    assert settings_from(["--max-bars", "50"], {"TA_MCP_MAX_BARS": "500"}).max_bars == 50


@pytest.mark.parametrize(
    ("argv", "environ"),
    [
        (["--max-bars", "0"], {}),
        (["--max-bars", "many"], {}),
        ([], {"TA_MCP_MAX_BARS": "-5"}),
        ([], {"TA_MCP_MAX_BARS": "lots"}),
    ],
)
def test_bar_cap_must_be_a_positive_integer(argv, environ):
    with pytest.raises(SystemExit):
        settings_from(argv, environ)


def test_step_cap_defaults_to_fifty():
    assert settings_from([], {}).max_steps == 50


def test_environment_sets_the_step_cap():
    assert settings_from([], {"TA_MCP_MAX_STEPS": "5"}).max_steps == 5


def test_step_cap_flag_wins_over_environment():
    settings = settings_from(["--max-steps", "2"], {"TA_MCP_MAX_STEPS": "5"})

    assert settings.max_steps == 2


def test_caps_resolve_independently():
    settings = settings_from(["--max-bars", "50"], {"TA_MCP_MAX_STEPS": "5"})

    assert settings == Settings(max_bars=50, max_steps=5)


@pytest.mark.parametrize(
    ("argv", "environ"),
    [
        (["--max-steps", "0"], {}),
        (["--max-steps", "many"], {}),
        ([], {"TA_MCP_MAX_STEPS": "-5"}),
        ([], {"TA_MCP_MAX_STEPS": "lots"}),
    ],
)
def test_step_cap_must_be_a_positive_integer(argv, environ):
    with pytest.raises(SystemExit):
        settings_from(argv, environ)
