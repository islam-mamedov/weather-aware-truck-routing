# Weather-aware truck routing

A React + Django web app that helps a truck driver choose the safest of three
routes, based on the weather forecast at the time the truck reaches each point,
the load weight, and the travel time.

- **Hosted app:** https://weather-aware-truck-routing-umber-six.vercel.app
- **Walkthrough video:** _link added when recorded_

## What it does

The driver enters where from, where to, when, and how heavy the load is. The
app then:

- finds up to three distinct truck routes (TomTom, truck mode)
- samples the weather every 10, 25 or 50 miles along each one, for the hour
  the truck is expected to reach each checkpoint (Open-Meteo)
- rates every checkpoint with the brief's wind, rain, snow and load rules
- recommends a route by the brief's order: fewest Severe miles, then fewest
  High miles, then lowest average risk, then shortest travel time
- shows the routes, checkpoints, risk levels, arrival times and a summary of
  each route on a map, with a table of every checkpoint beside it
- shades the weather risk around the routes for any hour from departure to 48
  hours later, with a slider, a play button and a marker for where the truck
  is at that hour

The section "Assumptions and decisions" records how each open point of the
brief was settled.

## Stack

| Part     | Choice                                                    |
| -------- | --------------------------------------------------------- |
| Backend  | Python 3.12, Django 6.1, Django REST Framework            |
| Frontend | React 19, TypeScript, Vite                                |
| Map      | MapLibre GL JS, with OpenFreeMap tiles (no key needed)    |
| Weather  | Open-Meteo forecast API (decisions 2 and 8)               |
| Routing  | TomTom Routing API v1, truck mode (decisions 11 and 12)   |
| Checks   | ruff + pytest (backend); oxlint, prettier, tsc and vitest |
| Hosting  | Vercel: the page from its CDN, Django as a function       |

The API is stateless: no database, sessions or accounts.

## Run locally

Backend, on http://127.0.0.1:8000:

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py runserver
```

Routing needs a TomTom API key in `backend/.env` as `TOMTOM_API_KEY`. A free
key (no card) comes from https://my.tomtom.com/keys. The key is only used by
the backend and never reaches the browser. The tests do not need it.

Frontend, on http://localhost:5173 (it proxies `/api` to the backend):

```bash
cd frontend
npm install
npm run dev
```

## Hosting

The hosted app is one [Vercel](https://vercel.com) project on the free plan,
deployed from this repository. `vercel.json` describes its two parts, which
share one address:

| Part   | Folder      | Served as                                      |
| ------ | ----------- | ---------------------------------------------- |
| `page` | `frontend/` | the built page, from Vercel's CDN              |
| `api`  | `backend/`  | Django, as a Python function, for `/api/` only |

Requests under `/api/` reach Django with their path unchanged; every other
request gets the page. Because both are on one address, no cross-origin setup
is needed. Every push to `main` deploys again.

To deploy a copy: import the repository in Vercel, add these variables, and
deploy.

| Variable               | Value         | Purpose                                            |
| ---------------------- | ------------- | -------------------------------------------------- |
| `TOMTOM_API_KEY`       | your key      | routing and place search; never in the repository  |
| `DJANGO_ALLOWED_HOSTS` | `.vercel.app` | the host names the API answers to                  |
| `DJANGO_HTTPS`         | `true`        | tells browsers to keep using HTTPS                 |
| `DJANGO_NUM_PROXIES`   | `1`           | request limits count the real caller (decision 24) |

`DJANGO_SECRET_KEY` is optional. The app signs nothing (no sessions, cookies
or tokens), so without one it makes a random key at each start.

### As one server

The same code also runs as a single server on any host that runs a Python web
process. Django then serves the built page itself (WhiteNoise), so nothing but
the two commands below is needed. `build.sh` installs the backend, builds the
page and compresses it; `backend/gunicorn.conf.py` sets one process with eight
threads. This is how the production build was tested before hosting it. To run
it on your own machine, at http://127.0.0.1:8010:

```bash
./build.sh
cd backend
DJANGO_DEBUG=false DJANGO_ALLOWED_HOSTS=127.0.0.1 gunicorn --bind 127.0.0.1:8010 config.wsgi:application
```

## API

All addresses are under `/api/`. Times are ISO 8601; answers are in UTC.

`POST /api/plan/` takes a trip and returns its route options:

```json
{
  "origin": { "lat": 41.14, "lon": -104.82 },
  "destination": { "lat": 40.76, "lon": -111.89 },
  "departure": "2026-12-23T06:00:00-07:00",
  "load_lb": 42000,
  "interval_miles": 25
}
```

`interval_miles` is optional (10, 25 or 50). The answer repeats the interval
that was used; `interval_widened_from` is the interval asked for when the trip
was too long for it (decision 6), and `null` otherwise. For each route the
answer holds:
its length, driving time and arrival; its checkpoints with arrival time,
weather and risk (overall and per condition); its `stretches`, which are the
pieces of road each checkpoint stands for, with a risk level and a line for the
map; and the miles at each risk level. `recommendation` names the best route,
the full ranking, and which rule decided between the top two.

`POST /api/heatmap/` takes the same trip (without `interval_miles`) and returns
the weather risk around its routes for each hour from departure to 48 hours
later:

```json
{
  "departure": "2026-12-23T13:00:00Z",
  "load_lb": 42000,
  "hours": 48,
  "cell_degrees": 0.5,
  "cells": [{ "lat": 41.0, "lon": -105.0, "scores": [0.4, 0.6, 1.2, null] }]
}
```

Each cell is one point of a grid `cell_degrees` apart. `scores` has 49 entries,
hour 0 first; an entry is `null` when there is no forecast for that hour. A
score's whole part is the risk level (0 Low to 4 No Travel) and its fraction is
how far through that level's band the weather is, so 1.5 is the middle of
Moderate (decision 19).

`GET /api/places/?q=chey` returns up to five matching places with coordinates.

`GET /api/health/` returns `{"status": "ok"}`.

Every failure has one shape, `{"error": {"code": "...", "message": "..."}}`,
with a `fields` object added when the request itself was invalid. Codes:
`invalid_request` (400), `no_route` (422), `throttled` (429),
`routing_unavailable`, `weather_unavailable` and `places_unavailable` (503).

## Checks

The same commands run in CI (`.github/workflows/ci.yml`).

```bash
# backend/
ruff check . && ruff format --check . && pytest

# frontend/
npm run lint && npm run format:check && npm run typecheck && npm test && npm run build
```

## Layout

```
backend/
  config/     Django settings and root URLs
  gunicorn.conf.py
              how the app runs as one server
  planner/    the API app
    domain/   the rules, as pure Python with no Django or network:
              risk levels, route risk, recommendation, route geometry,
              checkpoints and arrival times, forecast hours, telling routes apart,
              the heatmap's grid and its risk score
    routing/  the routing provider: one interface (base), the TomTom
              adapter, and the search for three distinct routes (options)
    weather/  the weather provider: one interface (base), the Open-Meteo
              adapter, and the forecast cache
    plan.py   joins routes, weather and the rules into one trip plan
    heatmap.py
              rates the weather on a grid around the routes, hour by hour
    views.py, serializers.py, presenters.py, errors.py, middleware.py
              the HTTP layer: endpoints, input checks, JSON output, errors,
              and the answer to the host's health check
    providers.py, places.py
              the outside services the views use, and the place search
  tests/      pytest tests; tests/domain/ covers every threshold and rule.
              No test uses the network: provider answers are faked.
frontend/
  src/api/         typed API client and the shapes of its answers
  src/lib/         plain functions: risk names and colours, formatting,
                   turning a plan into map lines and points, painting the
                   heatmap, placing the truck at a time
  src/hooks/       the requests for a plan and its heatmap, with cancelling
  src/components/  the form, place search, route cards, recommendation,
                   checkpoint table, legend, hour slider and map
  src/App.tsx      the page: which route and checkpoint are in view
                   Tests sit beside the files they cover (*.test.ts, *.test.tsx).
vercel.json   the hosted project: which folder is the page, which is the API,
              and the headers the page is sent
build.sh      the build for running the app as one server
```

## Assumptions and decisions

The brief leaves several points open. Each one is decided here so the logic is
predictable and testable.

### Risk classification

1. **Units.** Wind in mph, rain and snow in inches per hour, distance in miles,
   load in pounds.
2. **Wind means gusts.** Wind is classified on the forecast gust speed, not the
   sustained speed, because gusts are what tip a trailer. This is the more
   cautious reading. The sustained speed is shown alongside for information.
3. **Band edges.** A band includes its lower edge and excludes its upper edge,
   so a value on a boundary takes the higher risk. The one exception is the
   last column, which the brief writes as "more than" for rain and snow.

   | Condition    | Low    | Moderate      | High          | Severe      | No Travel |
   | ------------ | ------ | ------------- | ------------- | ----------- | --------- |
   | Wind (mph)   | < 25   | 25 – < 35     | 35 – < 45     | 45 – < 55   | ≥ 55      |
   | Rain (in/hr) | < 0.10 | 0.10 – < 0.25 | 0.25 – < 0.50 | 0.50 – 1.00 | > 1.00    |
   | Snow (in/hr) | < 0.5  | 0.5 – < 1.0   | 1.0 – < 2.0   | 2.0 – 3.0   | > 3.0     |

4. **Load rules raise the wind level; they never lower it.** They are applied
   exactly as written in the brief, with "more than" read strictly:
   - wind 45 – < 55 mph and load > 30,000 lb → No Travel (otherwise Severe)
   - wind 35 – < 45 mph and load > 40,000 lb → Severe (otherwise High)
5. **A checkpoint's risk is its worst condition:** the highest of the wind
   level (after the load rules), the rain level and the snow level.

### Checkpoints and time

6. **Sampling interval.** The user picks 10, 25 or 50 miles. The default
   depends on route length: 10 miles up to 150 miles, 25 up to 500, 50 beyond.
   All routes of a trip use one interval so they are compared like for like;
   the default follows the shortest route, so no option is sampled more
   coarsely than a trip of that length deserves.
   The origin and the destination are always checkpoints. A regular
   checkpoint that would fall within one mile of the destination is left out,
   because the destination itself is sampled.
   A plan has at most 400 checkpoints, because each is one weather call
   (see Limitations). A trip too long for its interval is sampled at the next
   wider one, and the page says so: Los Angeles to New York at 10 miles would
   need about 840 checkpoints, so it is sampled every 25 miles.
7. **Arrival time.** A checkpoint's ETA is the departure time plus the routing
   provider's driving time to that point. TomTom reports the distance and time
   at marks along each route (roughly every few miles), and checkpoints between
   two marks are placed by distance. So a slow mountain stretch delays the
   checkpoints after it; the trip is not assumed to run at one even speed. The
   departure time is also sent to TomTom, which then uses typical traffic for
   that time. Rest stops and driving-hour limits are not modelled (see
   Limitations).
8. **Weather at arrival.** Each checkpoint uses the hourly forecast for the hour
   that contains its ETA. Open-Meteo labels an hourly value with the end of its
   hour (the value at 14:00 is the rain and snow total, and the strongest gust,
   from 13:00 to 14:00), so an arrival at 13:36 reads the value labelled 14:00.
   Rain is Open-Meteo's `rain` plus `showers`; `precipitation` is not used
   because it also counts melted snow. Units are requested as mph and inches,
   and an answer in any other unit is refused. A checkpoint with no forecast
   for its hour is marked "no forecast"; it is never assumed to be Low. Its
   miles count toward no risk level and are reported separately, and a route
   with no forecast at all is never recommended.
9. **Time zones.** The API works in UTC. The departure time is entered and
   shown in the browser's local time, with the zone stated. A departure time
   sent without a time zone is refused instead of guessed. A trip that crosses
   time zones is still shown in one zone, the viewer's.
10. **Trip limits.** The departure can be from one hour ago to seven days
    ahead; further out a forecast is too uncertain to plan on. The load can be
    0 to 100,000 lb.

### Routes and recommendation

11. **Three routes.** TomTom is asked for its best route and two alternatives.
    No provider guarantees three, so the result is checked and topped up:
    - Two routes are the same option when each runs within 1 mile of the other
      for at least 90% of its length. The weather along them is the same, so
      only the first is kept.
    - A missing route is generated by closing a square of road on each known
      route (where it runs furthest from the others) and asking TomTom again.
      This gives a route that really differs, without the out-and-back spurs
      that forced waypoints produce.
    - A generated route more than twice as slow as the fastest one is dropped.
    - If fewer than three distinct routes exist, the app shows what exists and
      says so. Key West to Miami is an example: there is one road.
12. **Truck routing and weight.** Routes use TomTom's truck travel mode for a
    commercial vehicle. The driver enters the load weight, but road weight
    limits apply to the whole vehicle, so 35,000 lb (a typical empty tractor
    with a 53-foot trailer) is added before the weight is sent. Vehicle height,
    width and length are not sent.
13. **Risk miles.** Each checkpoint stands for the stretch of road reaching
    halfway to its neighbours, so "Severe miles" is a real distance and the
    stretches add up to the route length.
14. **Ranking.** Routes are compared in this order, and a later rule is used
    only to break a tie on the earlier ones:
    1. fewest No Travel miles
    2. fewest Severe miles
    3. fewest High miles
    4. lowest average risk (distance-weighted, Low = 0 … No Travel = 4)
    5. shortest travel time

    The brief's list starts at Severe. No Travel is ranked ahead of it because
    it is the worse outcome. A route with any No Travel checkpoint is flagged
    as unsafe, and if every route has one, the app says not to travel instead
    of recommending one.

    Values are compared at the precision the app shows: miles to 0.1, average
    risk to 0.01, time to the minute. A difference too small to display is a
    tie, so the next rule decides. Routes that tie on everything keep the
    routing provider's order.

### The page

15. **Route names.** Routes are named A, B and C in the routing service's own
    order, so A is its usual best. The cards list them best first, which can
    be a different order. A name stays with its route whichever is selected.
16. **Reading the map.** Every route is drawn in the colour of its risk, piece
    by piece; the selected route is wider with a dark outline. Clicking a
    route, its letter or its card selects it. Each checkpoint shows its
    weather on hover; clicking one, or its table row, pins the details and
    marks the same checkpoint in both places.
17. **Colour.** The five risk colours and the grey for "no forecast" were
    checked with a colour-blindness simulation: every pair stays apart for the
    three common kinds. A level is never shown by colour alone; its name is
    always beside it, and the checkpoint table gives everything on the map as
    text.
18. **A recommended route can still be rough.** The rules pick the least bad
    route even when it has Severe or High miles, so the recommendation says
    how many it still has. Only No Travel conditions stop a recommendation.

### Heatmap

19. **What it shows.** Weather risk, not raw weather: the brief's own rules,
    for the load weight entered, applied to the forecast on a grid of points
    around the routes. The shading therefore uses the same colours as the
    routes and answers the same question, "how bad is it for this truck".
    To shade smoothly it uses a score, not the five bare levels: the whole part
    is the level and the fraction is how far through that level's band the
    weather is (30 mph gusts are 1.5, the middle of Moderate). A level's
    colour sits at the middle of its band and blends toward its neighbours at
    the edges. Low risk is shaded faintly so trouble stands out.
20. **Slider.** Hour 0 is the departure time, not the current time, so the
    heatmap always matches the trip. Each hour is rated as a checkpoint
    reached at that moment would be (decision 8). All 49 hours load in one
    request after the plan; moving the slider makes no network request, and
    one hour blends into the next.
21. **Routes and heatmap show different times.** A route's colours are the
    risk when the truck gets to each place; the heatmap is the whole area at
    the slider's hour. They agree at one place: where the truck is at that
    hour, which the map marks on the selected route. Dragging the slider
    moves that marker along the route, so the weather can be followed as the
    truck would meet it.
22. **The corridor.** The grid covers everything within reach of a route (three
    quarters of a grid step, and at least 20 miles) and all the country the
    route options enclose between them. Grid points sit on whole multiples of
    the step, so trips through one region share stored forecasts. The step is
    the finest of 0.1 to 4 degrees that needs at most 120 points, because
    every point is one weather call: 0.1 degrees for a trip across town, 0.5
    for Denver to Kansas City, 2 for coast to coast.

### Caching and limits

23. **Caching.** Forecasts are kept for 30 minutes per place (rounded to 0.01
    degrees, about half a mile, which is finer than any forecast grid), route
    options for 10 minutes per trip, and place searches for a day. The cache is
    in memory, so it needs no extra service and empties on restart. Repeating
    a plan takes about 0.04 seconds against about 3 seconds fresh. Route
    options are large (up to about 5 MB for a coast-to-coast trip), so they
    have a cache of their own that holds 24 trips at most.
24. **Request limits.** One client address can ask for 20 plans, 20 heatmaps
    and 120 place searches a minute. Each plan spends routing and weather
    quota, and the address is public, so this keeps one visitor from using it
    all up. When hosted, the caller's address is the one the host's proxy
    reports (`DJANGO_NUM_PROXIES`), not whatever the caller wrote in an
    `X-Forwarded-For` header, so the limit cannot be dodged by making one up.

### Hosting

25. **One address, two parts.** On Vercel the page's files come from its CDN
    and only requests under `/api/` reach Django. Both sit on one address, so
    there are no cross-origin rules to keep. The app can also serve the page
    itself, so it still runs as a single server anywhere else.
26. **Memory belongs to one running copy.** Stored forecasts, stored routes
    and the counts behind the request limits live in the API's memory. Vercel
    keeps a copy of the API running between requests and lets it answer
    several at once, so a repeated trip is normally answered from memory. It
    may also start a second copy when busy, or a fresh one after a quiet
    spell, and each starts empty. Nothing breaks when that happens: a miss
    costs one more routing or weather call, and the request limits count per
    copy. A shared store such as Redis would remove this, at the price of one
    more service to run; for an app of this size it was left out. Run as one
    server, the app uses one process with eight threads for the same reason.
27. **What the browser may load.** A content security policy limits the page
    to its own files and the map tile host, with no inline scripts. Django
    sends it with every answer; on Vercel the page does not pass through
    Django, so `vercel.json` repeats it, and a test fails if the two differ.
    The TomTom key stays on the server: it is never sent to the browser, and
    it is kept out of error messages and logs.
28. **Health check.** `GET /api/health/` is answered before the request's host
    name is checked, so the host's own probe works whatever address it uses.

## Limitations

- ETAs assume continuous driving. Mandatory breaks and daily driving limits
  would push later checkpoints into a different forecast hour.
- Forecast accuracy falls with lead time; the app does not show uncertainty.
- Very long trips are slow to plan. Los Angeles to New York took 18 to 32
  seconds, most of it TomTom finding the alternatives, against 1 to 5 seconds
  for trips under 1,000 miles.
- On the hosted app the API's stored forecasts, stored routes and request
  counts are per running copy and are lost when Vercel replaces the copy
  (decision 26). After a quiet spell the first request also waits for a new
  copy to start, which took about 4 seconds when measured.
- Open-Meteo's limits count per calling address, and a hosted app shares its
  outgoing addresses with other apps on the same host. If one of them has used
  the allowance, the app reports that the weather service is busy.
- Open-Meteo's free service counts every place as one call and allows 600 a
  minute, 5,000 an hour and 10,000 a day per address. A fresh trip from
  Cheyenne to Salt Lake City uses 151 (67 checkpoints and 84 heatmap points),
  so the service allows about three new trips a minute and sixty a day;
  repeats within 30 minutes cost nothing. Past the limit the app says the
  weather service is busy. If only the heatmap fails, the routes and the
  recommendation still show, and the heatmap can be retried on its own.
- The heatmap is a coarse picture. It samples the forecast every 0.1 to 4
  degrees and blends between the samples, so a narrow band of weather between
  two grid points can be missed or smeared. The checkpoints, not the heatmap,
  decide the recommendation.
- The map needs WebGL. Without it the page says so, and the form, route cards
  and checkpoint table still work.
- The map itself has no automated tests, because the test browser has no
  WebGL. The data it is given is tested; its drawing, clicks and popups were
  checked by hand in a browser, including a production build.
- The page has a light theme only.
- Routes do not cross the 180° meridian; the distance shortcuts assume
  North American road trips.

## Data sources

- Routes and place search: [TomTom](https://developer.tomtom.com/) Routing and
  Search APIs.
- Weather: [Open-Meteo](https://open-meteo.com/) forecast API, under CC BY 4.0.
- Base map: [OpenFreeMap](https://openfreemap.org/) tiles, built from
  [OpenStreetMap](https://www.openstreetmap.org/copyright) data.
