from uuid import UUID

from routecast.application.errors import TripNotFoundError
from routecast.domain.trip import TripPlan
from routecast.ports import TripRepository


def get_trip(repository: TripRepository, trip_id: UUID) -> TripPlan:
    plan = repository.get(trip_id)
    if plan is None:
        raise TripNotFoundError(str(trip_id))
    return plan
