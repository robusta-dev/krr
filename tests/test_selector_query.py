import pytest
from kubernetes.client.models import V1LabelSelector, V1LabelSelectorRequirement

from robusta_krr.core.integrations.kubernetes import ClusterLoader
from robusta_krr.utils.object_like_dict import ObjectLikeDict

EXPRESSIONS = [
    ({"key": "app", "operator": "In", "values": ["api", "worker"]}, "app in (api,worker)"),
    ({"key": "app", "operator": "NotIn", "values": ["api"]}, "app notin (api)"),
    ({"key": "app", "operator": "Exists"}, "app"),
    ({"key": "app", "operator": "DoesNotExist"}, "!app"),
]


@pytest.mark.parametrize("expression, query", EXPRESSIONS)
def test_match_expressions(expression, query):
    selector = V1LabelSelector(match_expressions=[V1LabelSelectorRequirement(**expression)])
    assert ClusterLoader._build_selector_query(selector) == query


@pytest.mark.parametrize("expression, query", EXPRESSIONS)
def test_match_expressions_of_a_custom_resource(expression, query):
    # Custom resources, such as Argo Rollouts, keep the names of the Kubernetes API
    selector = ObjectLikeDict({"matchLabels": {"team": "a"}, "matchExpressions": [expression]})
    assert ClusterLoader._build_selector_query(selector) == f"team=a,{query}"
