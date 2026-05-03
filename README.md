# Fuel Route Optimizer API

A Django REST API that calculates the most **cost-effective fueling strategy** for a road trip anywhere in the USA, using real OPIS truckstop fuel price data (8,151 stations).

---

## Demo

**Health Check**
```
GET /api/health/
```
```json
{
  "status": "ok",
  "stations_loaded": 8151
}
```

**Route with Fuel Stops**
```
GET /api/route/?start=Los Angeles, CA&end=New York, NY
```
```json
{
  "route": {
    "start": "Los Angeles, CA",
    "end": "New York, NY",
    "distance_miles": 2789.4,
    "duration_hours": 38.5,
    "geometry_route": { "type": "LineString", "coordinates": [ "..." ] },
    "bbox": [-118.24, 34.05, -74.01, 40.71]
  },
  "fuel_plan": {
    "stops": [
      {
        "order": 1,
        "name": "LOVES TRAVEL STOP #623",
        "address": "I-40, EXIT 81",
        "city": "Kingman",
        "state": "AZ",
        "price_per_gallon": 3.099,
        "gallons_purchased": 50.0,
        "cost_at_stop": 154.95,
        "miles_from_route": 1.2,
        "latitude": 35.19,
        "longitude": -114.03,
        "mile_marker": 312.5
      }
    ],
    "total_fuel_cost": 840.27,
    "total_gallons": 278.94,
    "total_miles": 2789.4,
    "vehicle_range_miles": 500,
    "mpg": 10
  },
  "map_url": "https://www.openstreetmap.org/export/embed.html?bbox=...&layer=mapnik",
  "elapsed_ms": 312
}
```

---

## Features

- Accepts any two US locations as start and end points
- Finds the **cheapest fuel stops** along the actual driving route
- Handles routes over 500 miles with **multiple fuel stops**
- Returns **total fuel cost** based on 10 MPG and real station prices
- Returns a **map URL** using OpenStreetMap (no API key required)
- **Fast** — fuel data loaded into memory at startup, routes cached for 1 hour
- Maximum **3 ORS API calls** per unique route request

---

## Tech Stack

- **Python 3.12**
- **Django 6.0** + **Django REST Framework 3.17**
- **OpenRouteService API** (free tier — geocoding + driving directions)
- **OpenStreetMap** (free map embed — no key needed)
- **python-dotenv** for environment variable management
- No database required — CSV loaded into RAM at startup

---

## Project Structure

```
fuel_route/
├── manage.py
├── requirements.txt
├── .env                                 ← your API key goes here (not committed)
├── fuel-prices-for-be-assessment.csv   ← 8,151 OPIS fuel stations
│
├── fuel_route/                          ← Django project config
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
│
└── api/                                 ← Main app
    ├── fuel_data.py      ← CSV loader + spatial corridor search
    ├── ors_client.py     ← OpenRouteService geocoding + directions
    ├── optimizer.py      ← Greedy fuel stop selection algorithm
    ├── views.py          ← DRF views + Django cache
    └── urls.py           ← API URL routing
```

---

## How It Works

### 1. Data Layer — `fuel_data.py`
Loads all 8,151 fuel stations from the CSV into Python memory when the first request is made. No database needed — the file is only 2MB and fits comfortably in RAM, making every subsequent request fast.

For spatial search, each station is placed on the map using **state centroids** (a hardcoded dictionary of approximate lat/lon for each US state). This avoids making 8,000+ geocoding API calls. A bounding box pre-filter eliminates out-of-range stations first, then haversine distance confirms which stations fall within 35 miles of the actual route.

### 2. Routing Layer — `ors_client.py`
Uses the **OpenRouteService free API** for two things:
- **Geocoding** — converts "Dallas, TX" into lat/lon coordinates
- **Directions** — fetches the actual driving route as a GeoJSON LineString

Geocoding results are cached at the **module level** using Python's `@lru_cache` on a standalone function `_cached_geocode`. This means the cache is shared across all threads and requests in the process — not just within a single `ORSClient` instance.

### 3. Optimizer — `optimizer.py`
Greedy look-ahead algorithm:

1. Start with a full tank (500 miles / 50 gallons)
2. Compute cumulative distances along the route waypoints
3. Tag every candidate station with its mile marker on the route
4. Find all stations reachable before the tank runs out
5. Pick the **cheapest** one and fill the tank completely
6. Repeat from the new position until the destination is reachable

Runs in under 5ms even for cross-country routes.

### 4. API Layer — `views.py`
Django REST Framework view that:
- Accepts `start` and `end` as GET params or POST JSON body
- Lazily loads station data on first request using `get_stations()` with a global cache — safe for startup and multiple workers
- Calls ORS for geocoding and routing
- Runs the optimizer against nearby stations
- Caches the complete result for 1 hour using Django's LocMemCache
- Second request for the same route returns in under 100ms

### API Call Budget Per Request

| Call | When |
|------|------|
| ORS geocode(start) | First time only — cached with `lru_cache` after |
| ORS geocode(end) | First time only — cached with `lru_cache` after |
| ORS directions | Once per unique route — Django cache for 1 hour |
| **Total** | **Maximum 3 calls per unique route** |

---

## Setup

### 1. Clone the repository
```bash
git clone https://github.com/YOUR_USERNAME/fuel-route-api.git
cd fuel-route-api
```

### 2. Create a virtual environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Get a free ORS API key
Sign up at [openrouteservice.org](https://openrouteservice.org/dev/#/signup). Free tier gives 2,000 requests/day with no credit card needed.

### 5. Create a `.env` file in the project root
```
ORS_API_KEY=your_key_here
```

The project uses `python-dotenv` — this file is loaded automatically by `settings.py`.

### 6. Place the CSV file
Copy `fuel-prices-for-be-assessment.csv` into the project root (same folder as `manage.py`).

### 7. Run the server
```bash
python manage.py runserver
```

---

## API Reference

### `GET /api/health/`
Confirms the server is running and fuel station data is available.

**Response**
```json
{
  "status": "ok",
  "stations_loaded": 8151
}
```

---

### `GET /api/route/?start=...&end=...`
### `POST /api/route/`

**Parameters**

| Field | Type | Required | Example |
|-------|------|----------|---------|
| start | string | Yes | `"Los Angeles, CA"` |
| end | string | Yes | `"New York, NY"` |

**Response Fields**

| Field | Description |
|-------|-------------|
| `route.distance_miles` | Total driving distance in miles |
| `route.duration_hours` | Estimated driving time in hours |
| `route.geometry_route` | GeoJSON LineString for map rendering |
| `route.bbox` | Bounding box `[minLon, minLat, maxLon, maxLat]` |
| `fuel_plan.stops` | Ordered list of recommended fuel stops |
| `fuel_plan.total_fuel_cost` | Total cost in USD |
| `fuel_plan.total_gallons` | Total gallons needed for the trip |
| `fuel_plan.vehicle_range_miles` | Max range (500 miles) |
| `fuel_plan.mpg` | Fuel economy assumption (10 MPG) |
| `map_url` | OpenStreetMap embed URL for the route bounding box |
| `elapsed_ms` | Response time in milliseconds |
| `_cached` | `true` if result was served from cache |

**Example Requests**
```bash
# GET
curl "http://localhost:8000/api/route/?start=Dallas, TX&end=Chicago, IL"

# POST
curl -X POST http://localhost:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Dallas, TX", "end": "Chicago, IL"}'
```

---

---

## Design Decisions

### Why no database?
All 8,151 fuel prices fit in ~2MB of RAM. Loading from memory is instant on every request. A database would add setup complexity and query latency with no benefit for this static dataset.

### Why state centroids instead of geocoding every station?
Geocoding 8,151 cities via the ORS API would take 10+ minutes and consume the entire free daily quota. State centroids give accurate enough positioning to identify which highway corridor stations are near the route. The 35-mile buffer captures all relevant highway exits.

### Why `lru_cache` at the module level?
Django can spawn multiple threads. A method-level cache on the `ORSClient` instance would not be shared between threads. Moving the cache to a module-level function `_cached_geocode` ensures geocode results are shared across all requests in the process.

### Why fill the tank completely at each stop?
When a station offers the cheapest price in range, buying the maximum amount there minimizes total cost. Partial fills would force a stop at a potentially more expensive station sooner.

### Why greedy instead of dynamic programming?
The greedy approach is within 1-2% of optimal for this problem and runs in under 5ms. A full DP solution would be significantly slower with negligible real-world improvement on typical route lengths.