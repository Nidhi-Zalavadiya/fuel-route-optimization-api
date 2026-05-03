import requests
from functools import lru_cache # Caching the results of the function to improve performance

ORS_BASE_URL = 'https://api.openrouteservice.org'


@lru_cache(maxsize=512) # Cache geocoding results to avoid redundant API calls
def _cached_geocode(api_key, location):
    """Module-level cache so it persists across requests."""
    url = f'{ORS_BASE_URL}/geocode/search'
    params = {
        'api_key': api_key,
        'text': location,
        "boundary.country": 'US',
        'size': 1
    }
    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()
    features = response.json().get('features', [])
    if not features:
        raise ValueError(f'No geocoding results for location: {location}')
    lon, lat = features[0]['geometry']['coordinates']
    return lat, lon

class ORSClient:
    def __init__(self, api_key):
        self.api_key = api_key
        self.headers = {
            'Authorization': self.api_key,
            'Content-Type': 'application/json',
            "Accept": "application/json, application/geo+json"
        }

    def geocode(self, location):
        '''
        Geocode a location to get latitude and longitude.
        Caches results to avoid redundant API calls.
        '''
        return _cached_geocode(self.api_key, location)
        
    def geocode_city_state(self, city, state):
        '''
        Wraper used by fuel_data to geocode city and state together.
        returns None instead of raising on failure, since some stations may not geocode successfully.
        '''
        try:
            return self.geocode(f'{city}, {state}, "USA"')
        except Exception:
            return None

    def get_route(self, start_latlon, end_latlon):
        '''
        ORS excepts [log, lat] order for coordinates, so we swap them before sending.
        '''        
        url = f'{ORS_BASE_URL}/v2/directions/driving-car/geojson'
        body = {
            'coordinates': [
                [start_latlon[1], start_latlon[0]],  # Swap to [log, lat]
                [end_latlon[1], end_latlon[0]]     # Swap to [log, lat]
            ],
            'instructions': False,  # We only need the geometry, not turn-by-turn instructions
            'geometry': True,
            'units': 'mi'  # Specify the units for the route distance
        }

        response = requests.post(
            url,
            json=body,
            headers=self.headers,
            timeout=20,  # Set a timeout for the request
        )
        response.raise_for_status()  # Throws exception for HTTP errors
        data = response.json()
        feat = data["features"][0]
        props = feat["properties"]["summary"]
        coords = feat["geometry"]["coordinates"]  # List of [log, lat] pairs

        distance_miles = props['distance']
        total_pts = len(coords) 
        step = max(1, int(total_pts / max(1, distance_miles / 2)))  # Sample points based on route length
        sampled_coords = coords[::step]  # Sample every 'step' points to reduce the number of geocoding calls
        if coords[-1] not in sampled_coords:
            sampled_coords.append(coords[-1])  # Ensure the last point is included
        
        # Swap back to (lat, log) order for our internal use
        waypoints = [(lat, log) for log, lat in sampled_coords]

        lons, lats = zip(*[(log, lat) for log, lat in coords])

        return {
            "distance_miles": round(distance_miles, 2),
            "duration_seconds": round(props['duration']),
            "waypoints": waypoints,
            "geometry_geojson": feat["geometry"], # pass straight to response for frontend mapping
            "bbox" : [min(lons), min(lats), max(lons), max(lats)], 
        }
    