"""How the app runs as one server. Gunicorn reads this file when started in this folder."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"

# One process, many threads. Stored forecasts, stored routes and the request
# counts behind the rate limits live in the process's memory, so a second
# process would not see them. The work is waiting on the routing and weather
# services, which threads do well.
workers = 1
threads = 8

# A coast-to-coast trip with alternatives took the routing service about 20 seconds.
timeout = 60

accesslog = "-"
# The default line, minus the query string: place searches hold what people type.
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(M)sms'
