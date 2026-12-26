from unittest.mock import MagicMock, patch

import pytest
from kubernetes import client
from kubernetes.client.exceptions import ApiException

from robusta_krr.core.integrations.kubernetes import ClusterLoader


@pytest.mark.asyncio
async def test_list_hpa_falls_back_to_v1_when_v2_is_not_found():
    hpa = client.V1HorizontalPodAutoscaler(
        metadata=client.V1ObjectMeta(namespace="default", name="web-hpa"),
        spec=client.V1HorizontalPodAutoscalerSpec(
            scale_target_ref=client.V1CrossVersionObjectReference(kind="Deployment", name="web"),
            min_replicas=2,
            max_replicas=5,
            target_cpu_utilization_percentage=70,
        ),
        status=client.V1HorizontalPodAutoscalerStatus(current_replicas=3, desired_replicas=4),
    )

    with patch("robusta_krr.core.integrations.kubernetes.settings", max_workers=1, namespaces="*", selector=None):
        loader = ClusterLoader()
        loader.autoscaling_v2 = MagicMock()
        loader.autoscaling_v1 = MagicMock()
        loader.autoscaling_v2.list_horizontal_pod_autoscaler_for_all_namespaces.side_effect = ApiException(status=404)
        loader.autoscaling_v1.list_horizontal_pod_autoscaler_for_all_namespaces.return_value = (
            client.V1HorizontalPodAutoscalerList(items=[hpa])
        )

        hpas = await loader._ClusterLoader__list_hpa()

    loader.autoscaling_v2.list_horizontal_pod_autoscaler_for_all_namespaces.assert_called_once()
    result = hpas[("default", "Deployment", "web")]
    assert result.min_replicas == 2
    assert result.max_replicas == 5
    assert result.target_cpu_utilization_percentage == 70
