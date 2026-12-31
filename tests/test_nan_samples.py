import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

from robusta_krr.core.integrations.prometheus.metrics.base import PrometheusMetric, QueryType


def test_load_data_ignores_nan_samples():
    metric = MagicMock(filtering=False, pods_batch_size=None)
    metric.get_query.return_value = "up"
    metric.query_type = QueryType.QueryRange
    metric.query_prometheus = AsyncMock(
        return_value=[
            {"metric": {"pod": "a"}, "values": [[1, "0.4"], [2, "NaN"]]},
            {"metric": {"pod": "b"}, "values": [[1, "NaN"]]},
        ]
    )

    data = asyncio.run(PrometheusMetric.load_data(metric, MagicMock(), timedelta(days=1), timedelta(minutes=1)))

    assert list(data) == ["a"]
    assert data["a"].tolist() == [[1.0, 0.4]]
