# Weather-aware truck routing

A web app that compares three truck routes and recommends the safest one, based on the weather the truck will meet along the way. The backend is Django, the frontend is React with TypeScript and MapLibre.

**Live app:** https://weather-truck-routing-yuk3.onrender.com (the first load can take a minute)

## How to run it

You do not need any API keys.

With Docker:

```bash
docker build -t truck-routing .
docker run -p 8000:8000 truck-routing
```

Then open http://localhost:8000

Without Docker you need Python 3.12 and Node 24, and two terminals.

Backend:

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py runserver
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

To run the tests:

```bash
cd backend
.venv/bin/python manage.py test
```

`render.yaml` is there to host it on Render (New > Blueprint).

## How it works

1. **Routes** (`routing.py`): Valhalla gives us truck routes. If it finds fewer than three, the app picks main roads to the left and right of the trip and asks for routes through those. Routes that are almost the same or much slower are skipped.
2. **Checkpoints** (`planner.py`): there is one every 10, 25 or 50 miles and one at the destination. For each one we work out when the truck gets there.
3. **Weather** (`weather.py` and `api.ts`): Open-Meteo gives us the hourly forecast for each checkpoint, and we use the hour when the truck arrives. The backend decides which forecasts it needs, the browser downloads them and sends them back.
4. **Risk** (`risk.py`): wind, rain and snow each get a level and the worst one counts. The load rules are part of the wind level.
5. **Recommendation** (`risk.py`): the routes are sorted by No Travel miles, Severe miles, High miles, average risk and then time.
6. **Heatmap** (`heatmap.py` and `heat.ts`): the backend sends the scores for all 48 hours at once. That way the slider does not have to wait for the server.

## Decisions I had to make

- Some ranges in the assessment overlap, for example 0.25 in/hr of rain is both Moderate and High. I use the higher level.
- No Travel miles count before Severe miles. If every route has some, the app says not to depart.
- Miles are rounded to whole numbers and the average risk to one decimal before comparing. Otherwise a tiny difference in risk could beat a route that is hours faster.
- Wind means the normal wind speed, not gusts.
- The heatmap slider starts at the departure time.
- The browser calls the place search (Photon) and the weather service. Free hosting shares its IP address with other apps, and those had already used up the free weather limit. It means the server trusts the weather the browser sends, which is fine here because it only changes that user's own result.

## Known limits

- Arrival times do not include breaks, fuel stops or driving hour limits.
- The free Valhalla server does not accept very long trips. Above 870 miles (in a straight line) the app uses OSRM, which only has car routes. The app shows a warning when this happens.
- Within one long stretch of road the truck is assumed to drive at the same speed. On coast to coast trips this can move a checkpoint's arrival time by some minutes.
- The free Open-Meteo plan allows about 600 locations per minute for each visitor. On very long trips, checkpoints that are close together share a forecast.
- You can plan up to 10 days ahead.

Data from OpenStreetMap contributors, Valhalla (FOSSGIS), OSRM, Photon, OpenFreeMap and Open-Meteo.
