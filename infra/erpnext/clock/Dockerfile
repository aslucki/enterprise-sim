# ERPNext that can be told what time it is, for experiments on a past period (see opslab/clock.py).
FROM frappe/erpnext:v16.63.0
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libfaketime && rm -rf /var/lib/apt/lists/*
USER frappe
