# Weather-Aware Truck Routing

Compares three truck routes and recommends the safest one, based on the forecast at the time the
truck reaches each point, the load weight and the travel time. React and Leaflet in front, Django
behind. No API keys are needed.

## Run it

```bash
# Backend, http://127.0.0.1:8000
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
DJANGO_DEBUG=1 python manage.py runserver

# Frontend, http://localhost:5173 (proxies /api to Django)
cd frontend
npm install
npm run dev
```

Or run both as one service: `docker build -t truck . && docker run -p 8000:8000 truck`

Tests: `python manage.py test` in `backend`, `npm test` in `frontend`. They run offline.

## How it works

1. **Routes.** Valhalla returns truck routes that respect the gross weight. When it offers fewer than
   three, OSRM sketches detours to either side of the main route and Valhalla drives them as a truck.
   Routes that share more than 85% of their path are dropped.
2. **Checkpoints.** Every 10, 25 or 50 miles, plus the destination. The ETA comes from Valhalla's time
   for each maneuver, so city streets and interstates count differently.
3. **Weather.** The server lists the points and dates it needs, the browser downloads them from
   Open-Meteo and sends them back. Each checkpoint uses the forecast for its ETA. Wind is
   interpolated between hours. Rain and snow use the hour that contains the ETA.
4. **Risk.** The worst of wind, rain and snow sets the level, after applying the load rules.
5. **Recommendation.** Fewest No Travel miles, then Severe, then High, then lowest average risk, then
   shortest time. If every route has No Travel miles, the app advises against departing.
6. **Heatmap.** A grid along the corridor with 49 hourly values per cell, sent once. The slider only
   repaints a canvas, so it needs no network.

| File | Role |
| --- | --- |
| `backend/planner/risk.py` | Thresholds and load rules, pure functions |
| `backend/planner/routing.py` | Three distinct truck routes |
| `backend/planner/weather.py` | Forecast by place and time |
| `frontend/src/forecast.ts` | Forecast download, batching and cache |
| `backend/planner/service.py` | Checkpoints, ranking, corridor grid |
| `frontend/src/HeatmapLayer.ts` | Canvas heatmap |

## Decisions where the brief was open

- **Bands are continuous.** 34.6 mph is Moderate, because High starts at 35.
- **Wind means sustained wind.** Gusts are shown but do not change the level.
- **Each checkpoint stands for the road halfway to its neighbours.** That is how miles per level add up
  to the full trip.
- **Average risk is compared to one decimal**, so a negligible weather difference does not beat a
  clearly faster route.
- **The 0-48 hour slider starts at departure**, so the truck marker and the weather share one clock.
- **The browser calls the weather and place search services.** Their free tiers are counted per IP
  address, and cloud hosts share theirs with other apps, so calls from the server were refused. All
  the routing, risk and ranking logic stays in Django.
- **Departure is in the origin's local time**, whatever the browser's time zone.

## Limits

- Driving time excludes rest stops and hours-of-service rules.
- The routing servers are public demos with fair-use limits. For production, point `VALHALLA_URL` and
  `OSRM_URL` at your own instances.
- Weather lookups are capped at about 500 points per plan to stay within Open-Meteo's free tier. On
  long trips at 10 miles, neighbouring checkpoints can share a forecast point.
- Trips must end within 15 days, the forecast horizon used.

Map data by OpenStreetMap contributors. Weather by Open-Meteo.
