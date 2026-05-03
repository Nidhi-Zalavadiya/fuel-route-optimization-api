import csv
import math

# State centroids — approximate lat/lon for each US state
# Used to place stations on the map without making 8000 API calls
STATE_CENTROIDS = {
    "AL": (32.8, -86.8), "AK": (61.4, -152.4), "AZ": (33.7, -111.4),
    "AR": (34.9, -92.4), "CA": (36.1, -119.7), "CO": (39.1, -105.3),
    "CT": (41.6, -72.8), "DE": (39.3, -75.5), "FL": (27.8, -81.7),
    "GA": (33.0, -83.6), "HI": (21.1, -157.5), "ID": (44.2, -114.5),
    "IL": (40.3, -89.0), "IN": (39.8, -86.3), "IA": (42.0, -93.2),
    "KS": (38.5, -96.7), "KY": (37.7, -84.7), "LA": (31.2, -91.9),
    "ME": (44.7, -69.4), "MD": (39.1, -76.8), "MA": (42.2, -71.5),
    "MI": (43.3, -84.5), "MN": (45.7, -93.9), "MS": (32.7, -89.7),
    "MO": (38.5, -92.3), "MT": (46.9, -110.5), "NE": (41.1, -98.3),
    "NV": (38.3, -117.1), "NH": (43.5, -71.6), "NJ": (40.3, -74.5),
    "NM": (34.8, -106.2), "NY": (42.2, -74.9), "NC": (35.6, -79.8),
    "ND": (47.5, -99.8), "OH": (40.4, -82.8), "OK": (35.6, -96.9),
    "OR": (44.6, -122.1), "PA": (40.6, -77.2), "RI": (41.7, -71.5),
    "SC": (33.9, -80.9), "SD": (44.3, -99.4), "TN": (35.7, -86.7),
    "TX": (31.1, -97.6), "UT": (40.2, -111.9), "VT": (44.0, -72.7),
    "VA": (37.8, -78.2), "WA": (47.4, -121.5), "WV": (38.5, -81.0),
    "WI": (44.3, -89.6), "WY": (42.8, -107.3), "DC": (38.9, -77.0),
}

def load_stations(filename):
    '''
    Load fuel station data from a CSV file.
    CSV is only 2MB, much faster than DB queries.
    runs once at startup and keeps all stations in RAM for fast access.
    '''
    stations = []
    with open(filename, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            try:
                price = float(row['Retail Price'])
            except ValueError:
                continue  # Skip rows with invalid price
            stations.append({
                'name': row['Truckstop Name'].strip(),
                'address': row['Address'].strip(),
                'city': row['City'].strip(),
                'state': row['State'].strip(),
                'price': price,
                'latitude': None,  # will be filled later by geocoding
                'longitude': None  
            })
    return stations


def haversine(lat1, lon1, lat2, lon2):
    '''
    Calculate the great circle distance in miles between two points
    on the Earth specified in decimal degrees. Returns miles.
    check "is this station close to route?"
    '''
    R = 3958.8  # Earth radius in miles
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

def stations_near_route(stations, waypoints, corridor_miles, geocode_func):
    '''
    Filter stations to those within corridor_miles of any point on the route.
    Uses haversine distance to check proximity.
    '''
    if not waypoints:
        return []  # No waypoints, no stations
    
    lat_values, lon_values = zip(*waypoints)

    # divide by 69 converts miles to degrees latitude (1 degree lat ≈ 69 miles)
    lat_min = min(lat_values) - corridor_miles / 69.0  # Approx degrees per mile
    lat_max = max(lat_values) + corridor_miles / 69.0
    # divide by 52 converts miles to degrees longitude (approximate for USA)
    lon_min = min(lon_values) - corridor_miles / 52.0  
    lon_max = max(lon_values) + corridor_miles / 52.0

    results = []
    for station in stations:
        if station['latitude'] is None or station['longitude'] is None:
            coord = geocode_func(station['city'], station['state'])
            if coord:
                station['latitude'], station['longitude'] = coord
            if station['latitude'] is None:
                continue  # Skip if geocoding failed

        if not (lat_min <= station['latitude'] <= lat_max and lon_min <= station['longitude'] <= lon_max):
            continue  # Skip if outside bounding box

        # Calculate the minimum distance from the station to any waypoint on the route
        min_distance = min(haversine(station['latitude'], station['longitude'], lat, lon) for lat, lon in waypoints)
        if min_distance <= corridor_miles:
            station['distance_from_route'] = round(min_distance, 2)
            results.append(station)
    
    # Sort results by price, lowest first
    results.sort(key=lambda x: x['price'])
    return results