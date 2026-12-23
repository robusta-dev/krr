import math

import pytest
from pydantic import ValidationError

from robusta_krr.core.abstract.strategies import ResourceRecommendation
from robusta_krr.core.models.config import Config
from robusta_krr.core.models.result import ResourceType
from robusta_krr.core.runner import Runner


def _config(**kwargs) -> Config:
    return Config(
        format="json",
        show_cluster_name=False,
        strategy="simple",
        log_to_stderr=False,
        other_args={},
        resources=[],
        **kwargs,
    )


def _set_config(
    *,
    cpu_min_value: int = 10,
    memory_min_value: int = 100,
    cpu_round_increment: int | None = None,
    memory_round_increment: int | None = None,
) -> None:
    Config.set_config(
        _config(
            cpu_min_value=cpu_min_value,
            memory_min_value=memory_min_value,
            cpu_round_increment=cpu_round_increment,
            memory_round_increment=memory_round_increment,
        )
    )


def test_default_cpu_rounds_to_millicore() -> None:
    _set_config(cpu_min_value=0)
    runner = Runner()
    assert runner._round_value(0.7141, ResourceType.CPU) == 0.715


def test_default_memory_rounds_to_mib() -> None:
    _set_config(memory_min_value=0)
    runner = Runner()
    value = 100.1 * (1024**2)
    assert runner._round_value(value, ResourceType.Memory) == 101 * (1024**2)


def test_cpu_round_increment_25() -> None:
    _set_config(cpu_min_value=0, cpu_round_increment=25)
    runner = Runner()
    assert runner._round_value(0.714, ResourceType.CPU) == 0.725
    assert runner._round_value(0.725, ResourceType.CPU) == 0.725
    assert runner._round_value(4.025, ResourceType.CPU) == 4.025


def test_cpu_min_snaps_to_round_increment() -> None:
    _set_config(cpu_min_value=10, cpu_round_increment=25)
    runner = Runner()
    assert runner._round_value(0.001, ResourceType.CPU) == 0.025


def test_cpu_min_on_round_grid_stays() -> None:
    _set_config(cpu_min_value=175, cpu_round_increment=25)
    runner = Runner()
    assert runner._round_value(0.001, ResourceType.CPU) == 0.175


def test_cpu_min_without_round_stays() -> None:
    _set_config(cpu_min_value=13)
    runner = Runner()
    assert runner._round_value(0.001, ResourceType.CPU) == 0.013


def test_cpu_min_zero_stays_zero_with_round() -> None:
    _set_config(cpu_min_value=0, cpu_round_increment=25)
    runner = Runner()
    assert runner._round_value(0.0, ResourceType.CPU) == 0.0


def test_memory_round_with_min_snap() -> None:
    _set_config(memory_min_value=100, memory_round_increment=256)
    runner = Runner()
    assert runner._round_value(50 * (1024**2), ResourceType.Memory) == 256 * (1024**2)
    assert runner._round_value(300 * (1024**2), ResourceType.Memory) == 512 * (1024**2)


def test_none_and_nan_pass_through() -> None:
    _set_config()
    runner = Runner()
    assert runner._round_value(None, ResourceType.CPU) is None
    assert math.isnan(runner._round_value(float("nan"), ResourceType.CPU))


def test_format_result_rounds_request_and_limit() -> None:
    _set_config(cpu_min_value=0, cpu_round_increment=25)
    runner = Runner()
    result = runner._format_result(
        {
            ResourceType.CPU: ResourceRecommendation(request=0.714, limit=0.801),
        }
    )
    assert result[ResourceType.CPU].request == 0.725
    assert result[ResourceType.CPU].limit == 0.825


@pytest.mark.parametrize("value", [0, -1, 0.5, 1.5])
def test_reject_invalid_cpu_round_increment(value: int | float) -> None:
    with pytest.raises(ValidationError):
        _config(cpu_round_increment=value)


@pytest.mark.parametrize("value", [0, -1, 0.5, 1.5])
def test_reject_invalid_memory_round_increment(value: int | float) -> None:
    with pytest.raises(ValidationError):
        _config(memory_round_increment=value)
