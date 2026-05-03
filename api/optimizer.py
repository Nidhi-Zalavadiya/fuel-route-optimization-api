import math

MAX_RANGE = 500.0  # max distance truck can go on a full tank, in miles
MPG = 10.0  # miles per gallon
TANK_SIZE = MAX_RANGE / MPG  # gallons

def _haversine(lat1, lon1, lat2, lon2):
    '''
    Calculate the great circle distance in miles between two points
    on the Earth specified in decimal degrees. Returns miles.
    '''
    R = 3958.8  # Earth radius in miles
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

def _cumulative_distances(waypoints):
    '''
    Given a list of waypoints (lat, lon), calculate the cumulative distance at each waypoint.
    Returns a list where each element is the cumulative distance up to that waypoint.
    '''
    cum = [0.0]
    for i in range(1, len(waypoints)):
        d = _haversine(waypoints[i-1][0], waypoints[i-1][1],
                       waypoints[i][0], waypoints[i][1])
        cum.append(cum[-1] + d)
    return cum

def _mile_marker(station, waypoints, cum_distances):
    '''
    Given a station (with lat, lon) and a list of waypoints with their cumulative distances,
    find which point on the route is closest to the station
    Returns how many miles from the start that point is.
    '''
    if not station.get('latitude') or not station.get('longitude'):
        return None  # Can't calculate without coordinates
    min_dist = float('inf')
    best_i = 0
    for i, (wlat, wlon) in enumerate(waypoints):
        d = _haversine(station['latitude'], station['longitude'], wlat, wlon)
        if d < min_dist:
            min_dist = d
            best_i = i
    return cum_distances[best_i]

def select_fuel_stops(total_miles, waypoints, candidates):
    '''
    Given the total miles of the route, a list of waypoints (lat, lon), and a list of candidate stations,
    select which stations to stop at for fuel. Returns a list of stations with added 'mile_marker' field.
    '''
    cum_dist = _cumulative_distances(waypoints)
    actual_miles = cum_dist[-1] if cum_dist else total_miles

    #  tag every candidate station with its mile marker along the route
    tagged = []
    for station in candidates:
        mm = _mile_marker(station, waypoints, cum_dist)
        if mm is not None:
            tagged.append({**station, '_mm': mm})
    tagged.sort(key=lambda s: s['_mm'])  # sort by mile marker

    # short trip - fits within single tank range,   no stops needed, just estimate cost from nearby prices
    if actual_miles <= MAX_RANGE:
        avg_price = sum(s['price'] for s in tagged) / len(tagged) if tagged else 0
        return {
            "stops": [],
            "total_fuel_cost" : round((actual_miles / MPG) * avg_price, 2),
            "total_gallons" : round(actual_miles / MPG, 2),
            "total_miles" : round(actual_miles, 2),
            "note" : "Route under 500 miles, no stop needed. Cost estimated from nearby prices."
        }

    stops = []
    current_mile = 0.0
    remaining_range = MAX_RANGE # start with full tank

    for _ in range(500):  # safety limit to prevent infinite loops
        if current_mile + remaining_range >= actual_miles:
            break  # can reach destination without more stops

        deadline = current_mile + remaining_range

        # All stations we could reach with current fuel
        reachable = [s for s in tagged if current_mile < s['_mm'] <= deadline]

        if not reachable:
            # No stations in range - pick nearest one to current position to minimize detour
            ahead = [station for station in tagged if station['_mm'] > current_mile]
            if not ahead:
                break  # No more stations ahead, we're stuck
            reachable = [ahead[0]]  # Pick the nearest one ahead

        # Pick the station with the lowest price among reachable ones
        best = min(reachable, key=lambda s: s['price'])

        distance_to_stop = max(0.0, best['_mm'] - current_mile)
        remaining_range = max(0.0, remaining_range - distance_to_stop)  # reduce range by distance traveled
        gallons_remaining = remaining_range / MPG
        gallons_to_fill = round(TANK_SIZE - gallons_remaining, 3)  # fill up to full tank

        if gallons_to_fill < 0.01:
            current_mile = best['_mm']  # Move to the station even if we don't need to refuel, to avoid getting stuck
            continue

        stops.append({
            "order" : len(stops) + 1,
            "name": best['name'],
            "address" : best['address'],
            "city": best['city'],
            "state": best['state'],
            "price_per_gallon": round(best['price'], 4),
            "gallons_purchased": round(gallons_to_fill, 3),
            "cost_at_stop" : round(gallons_to_fill * best['price'], 2),
            "miles_from_route": round(best.get('distance_from_route', 0), 2),
            "latitude": best['latitude'],
            "longitude": best['longitude'],
            "mile_marker": round(best['_mm'], 1)
        })

        current_mile = best['_mm']
        remaining_range = MAX_RANGE # reset to full tank after refueling
    
    return {
        "stops" : stops,
        "total_fuel_cost" : round(sum(s['cost_at_stop'] for s in stops), 2),
        "total_gallons" : round(actual_miles / MPG, 2),
        "total_miles" : round(actual_miles, 2),
    }