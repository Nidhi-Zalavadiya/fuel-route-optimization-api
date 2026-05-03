import time
from django.conf import settings
from django.core.cache import cache
from rest_framework.views import APIView
from rest_framework.response import Response
from django.core.exceptions import ImproperlyConfigured
from rest_framework import status

from .ors_client import ORSClient
from .fuel_data import load_stations, stations_near_route, STATE_CENTROIDS
from .optimizer import select_fuel_stops
import os

_STATIONS = None

def get_stations():
    global _STATIONS
    if _STATIONS is None:
        csv_path = getattr(settings, 'FUEL_PRICE_CSV', None)
        if not csv_path or not os.path.exists(csv_path):
            raise ImproperlyConfigured("FUEL_PRICE_CSV setting is missing or file not found")
        _STATIONS = load_stations(csv_path)
    return _STATIONS

class RouteView(APIView):

    def get(self, request):
        return self._handle(request.query_params)

    def post(self, request):
        return self._handle(request.data)
    
    def _handle(self, params):
        t0 = time.time()
        try:
            stations = get_stations()  # ← call it here, not the global
        except ImproperlyConfigured as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


        start = str(params.get('start', '')).strip()
        end = str(params.get('end', '')).strip()

        if not start or not end:
            return Response(
                {"error": "Both 'start' and 'end' parameters are required."},
                status=status.HTTP_400_BAD_REQUEST
            )
        # check cache first - if we have a recent result for this start/end, return it immediately
        cache_key = "route:" + (start + end).lower().replace(" ", "_").replace(",", "")
        cached = cache.get(cache_key)

        if cached:
            cached['_cached'] = True
            return Response(cached)
        
        ors = ORSClient(settings.ORS_API_KEY)

        try:
            # geocode start and end locations to get their lat/lon coordinates
            start_location = ors.geocode(start)
            end_location = ors.geocode(end)

            # get the route geometry (list of lat/lon waypoints) from ORS
            route = ors.get_route(start_location, end_location)

        except Exception as e:
            return Response(
                {"error": f"Error geocoding locations or fetching route: {str(e)}"},
                status=status.HTTP_502_BAD_GATEWAY
            )
        
        def state_geocode(city, state):
            return STATE_CENTROIDS.get(state)
        
        # filter stations to those within 35 miles of the route, using haversine distance to check proximity
        candidates = stations_near_route(
            stations,
            route['waypoints'],
            corridor_miles=35,
            geocode_func=state_geocode
        )
        
        # select which stations to stop at for fuel, given the route waypoints and the candidate stations near the route
        fuel_plan = select_fuel_stops(
            route["distance_miles"],
            route['waypoints'],
            candidates,
        )

        bbox = route['bbox']
        payload = {
            "route" : {
                "start": start,
                "end": end,
                "distance_miles" : route["distance_miles"],
                "duration_hours" : round(route["duration_seconds"] / 3600, 2),
                "geometry_route": route['geometry_geojson'],
                "bbox" : bbox
            },
            "fuel_plan" : {
                **fuel_plan,
                "vehicle_range_miles" : 500,
                "mpg" : 10,
            },
            # include a map URL that shows the route and fuel stops, using OpenStreetMap's embed feature with the route's bounding box
            "map_url" : (
                f"https://www.openstreetmap.org/export/embed.html"
                f"?bbox={bbox[0]-0.3},{bbox[1]-0.3},{bbox[2]+0.3},{bbox[3]+0.3}"
                f"&layer=mapnik"
            ),
            "elapsed_ms" : int((time.time() - t0) * 1000),
        }

        cache.set(cache_key, payload, timeout=3600)  # Cache the result for 1 hour
        return Response(payload)

class HealthView(APIView):
    def get(self, request):
        try:
            stations = get_stations()
            return Response({
                "status": "ok",
                "stations_loaded": len(stations),
            })
        except ImproperlyConfigured as e:
            return Response({"status": "error", "detail": str(e)}, status=500)