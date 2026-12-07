"""HTTP endpoints. Views only translate HTTP <-> use cases (PLAN §4.3)."""

from __future__ import annotations

from uuid import UUID

from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from routecast import container
from routecast.api.presenters import present_heatmap, present_place, present_trip
from routecast.api.serializers import (
    GeocodeQuerySerializer,
    GeocodeResponseSerializer,
    HeatmapSerializer,
    ProblemSerializer,
    TripCreateSerializer,
    TripSerializer,
)
from routecast.application.get_trip import get_trip

# Plans and heatmaps are immutable snapshots, so browsers may reuse them.
SNAPSHOT_CACHE_CONTROL = "private, max-age=3600"

_PROBLEMS = {
    400: OpenApiResponse(ProblemSerializer, description="Invalid request"),
    404: OpenApiResponse(ProblemSerializer, description="Trip not found"),
    422: OpenApiResponse(ProblemSerializer, description="No route between the locations"),
    429: OpenApiResponse(ProblemSerializer, description="Too many requests"),
    502: OpenApiResponse(ProblemSerializer, description="Provider error"),
    503: OpenApiResponse(ProblemSerializer, description="Provider temporarily unavailable"),
}


@extend_schema(
    responses=inline_serializer("Health", fields={"status": serializers.CharField()}),
)
@api_view(["GET"])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


class GeocodeView(APIView):
    throttle_scope = "geocode"

    @extend_schema(
        summary="Search places (autocomplete)",
        parameters=[GeocodeQuerySerializer],
        responses={200: GeocodeResponseSerializer, **_PROBLEMS},
    )
    def get(self, request: Request) -> Response:
        query = GeocodeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        places = container.geocoder().search(
            query.validated_data["q"], query.validated_data["limit"]
        )
        return Response({"results": [present_place(p) for p in places]})


class TripCreateView(APIView):
    throttle_scope = "trip_plan"

    @extend_schema(
        summary="Plan a trip",
        description=(
            "Fetches up to 3 truck routes, samples weather at each checkpoint for the "
            "truck's ETA there, classifies risk with the load rules and ranks the routes."
        ),
        request=TripCreateSerializer,
        responses={201: TripSerializer, **_PROBLEMS},
    )
    def post(self, request: Request) -> Response:
        body = TripCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        plan = container.plan_trip()(body.to_trip_request())
        return Response(
            present_trip(plan),
            status=status.HTTP_201_CREATED,
            headers={"Location": f"/api/trips/{plan.id}/"},
        )


class TripDetailView(APIView):
    @extend_schema(summary="Get a planned trip", responses={200: TripSerializer, **_PROBLEMS})
    def get(self, request: Request, trip_id: UUID) -> Response:
        plan = get_trip(container.trip_repository(), trip_id)
        return Response(present_trip(plan), headers={"Cache-Control": SNAPSHOT_CACHE_CONTROL})


class TripHeatmapView(APIView):
    @extend_schema(
        summary="Weather-risk heatmap along the trip corridor (0-48 h from departure)",
        responses={200: HeatmapSerializer, **_PROBLEMS},
    )
    def get(self, request: Request, trip_id: UUID) -> Response:
        heatmap = container.build_heatmap()(trip_id)
        return Response(
            present_heatmap(trip_id, heatmap), headers={"Cache-Control": SNAPSHOT_CACHE_CONTROL}
        )
