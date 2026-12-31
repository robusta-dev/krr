import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from click.testing import Result
from typer.testing import CliRunner

from robusta_krr.core.runner import CriticalRunnerException, Runner
from robusta_krr.main import app, load_commands

runner = CliRunner(mix_stderr=False)
load_commands()


@pytest.mark.parametrize(
    "args, expected_exit_code",
    [
        (["--exclude-severity", "-f", "csv"], 0),
        (["--exclude-severity", "-f", "table"], 2),
        (["--exclude-severity"], 2),
    ],
)
def test_exclude_severity_option(args: list[str], expected_exit_code: int) -> None:
    result: Result = runner.invoke(app, ["simple", *args])
    assert result.exit_code == expected_exit_code


def test_collect_result_handles_missing_prometheus_loader() -> None:
    """When Prometheus is not found, _collect_result should not raise AttributeError on None loader."""
    krr_runner = object.__new__(Runner)
    krr_runner._k8s_loader = MagicMock()
    krr_runner._k8s_loader.list_clusters = AsyncMock(return_value=["dev"])
    krr_runner._k8s_loader.list_scannable_objects = AsyncMock(return_value=[MagicMock()])
    krr_runner._check_data_availability = AsyncMock(return_value=None)
    krr_runner._get_prometheus_loader = MagicMock(return_value=None)
    krr_runner._gather_object_allocations = AsyncMock(return_value=None)

    with pytest.raises(CriticalRunnerException, match="No successful scans were made"):
        asyncio.run(krr_runner._collect_result())
