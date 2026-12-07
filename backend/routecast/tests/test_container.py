from collections.abc import Iterator

import pytest

from routecast import container
from routecast.adapters.alternatives import AlternativeFillingRouter
from routecast.adapters.cache import CachedForecaster, CachedGeocoder
from routecast.adapters.django_repository import DjangoTripRepository
from routecast.application.build_heatmap import BuildHeatmap
from routecast.application.plan_trip import PlanTrip
from routecast.ports import ProviderError


@pytest.fixture(autouse=True)
def fresh_container() -> Iterator[None]:
    factories = (
        container.router,
        container.forecaster,
        container.geocoder,
        container.trip_repository,
        container.plan_trip,
        container.build_heatmap,
    )
    for factory in factories:
        factory.cache_clear()
    yield
    for factory in factories:
        factory.cache_clear()


def test_wires_decorated_adapters(settings):
    settings.TOMTOM_API_KEY = "test-key"
    assert isinstance(container.router(), AlternativeFillingRouter)
    assert isinstance(container.forecaster(), CachedForecaster)
    assert isinstance(container.geocoder(), CachedGeocoder)
    assert container.router() is container.router()  # built once
    assert container.http_client() is container.http_client()


def test_missing_key_fails_on_first_use_not_at_startup(settings):
    settings.TOMTOM_API_KEY = ""
    with pytest.raises(ProviderError, match="TOMTOM_API_KEY"):
        container.router()
    with pytest.raises(ProviderError, match="TOMTOM_API_KEY"):
        container.geocoder()
    assert isinstance(container.forecaster(), CachedForecaster)  # needs no key


def test_wires_use_cases(settings):
    settings.TOMTOM_API_KEY = "test-key"
    assert isinstance(container.trip_repository(), DjangoTripRepository)
    assert isinstance(container.plan_trip(), PlanTrip)
    assert isinstance(container.build_heatmap(), BuildHeatmap)
