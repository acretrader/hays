# acrelab-hays

Data ingest pipelines for internal analytics.

```
Data Sources (Stripe, RevenueCat, etc.)
    ↓
acrelab-hays (dlt pipelines, data transformations)
    ↓
Storage (MinIO, DuckLake, ...)
```

Right now there is one pipeline: **Stripe → data lake**.


## What the pipeline does

It pulls these Stripe objects and loads them into tables:

| Table           | Source                                   |
|-----------------|------------------------------------------|
| `charges`       | Stripe charges                           |
| `customers`     | Stripe customers + customer update events |
| `invoices`      | Stripe invoices + invoice update events  |
| `subscriptions` | Stripe subscriptions + update events     |
| `coupons`       | Stripe coupons + coupon update events    |

Discounts have no list endpoint in Stripe, so they are pulled inside invoices
and subscriptions. They land in child tables such as `invoices__discounts`.

Files:

- `stripe_source.py`: what to pull from Stripe.
- `run.py`: where to load it and how to run it.


## Why dlt

We use [dlt](https://dlthub.com) because:

- **It builds the tables for us.** dlt reads the Stripe JSON and creates the
  columns. If Stripe adds a field, dlt adds the column.
- **It handles nested data.** Lists inside an object (like discounts) become
  their own child tables, linked to the parent row.
- **Same code, any destination.** We load to a local DuckDB file for testing
  and to DuckLake for production, with no code change in the source.
- **It has a built-in dashboard** to look at the loaded data.


## Regular data vs. events

The pipeline pulls data in two ways. Both write to the same tables.

**Regular data** (charges, customers, invoices, subscriptions, coupons)

- Lists each object from Stripe, filtered by its `created` time.
- Only picks up objects **created** since the last run.
- It does **not** see changes to old objects. A customer created last month and
  updated today will not be pulled again.

**Events** (example: `customer.updated`)

- Lists Stripe *events*, filtered by the event's `created` time.
- Each event holds a full copy of the object after the change. We save that copy
  into the matching table (for example, a `customer.updated` event goes into
  `customers`).
- This is how we capture **updates** to existing objects.
- Event rows have three extra columns: `_event_id`, `_event_created`,
  `_event_type`. On regular rows these are empty.

**What this means when you query**

- Tables are append-only. The same `id` can appear more than once: one row from
  when it was created, and one row per update.
- To get the latest version of an object, take the row with the newest
  `_event_created` for each `id` (fall back to the regular row if there are no
  events).
- `charges` has no update events, so it only has regular rows.

Note: Stripe only keeps events for 30 days.

## Run it locally

### 1. Set up

Needs Python 3.14 and [uv](https://docs.astral.sh/uv/).

```bash
uv venv
source .venv/bin/activate
uv pip install -r pyproject.toml
```

### 2. Set your Stripe key

```bash
export STRIPE_API_KEY=sk_...
```

### 3. Run a test load

```bash
python run.py --test
```

`--test` does two things:

- Pulls only **one page (100 rows)** per table, so it is fast.
- **Starts fresh**: it drops the old tables and forgets where it left off.

Data goes into a local file, `stripe_ingest.duckdb`.


This pulls everything since the last run. The first run pulls all history.


## View data in the dlt dashboard

After a run, open the dashboard:

```bash
dlt pipeline stripe_ingest show
```

To see all local pipelines at once, run `dlt dashboard`.

Other useful commands:

```bash
dlt pipeline stripe_ingest info         # last run summary
dlt pipeline stripe_ingest trace        # step-by-step timing of the last run
dlt pipeline stripe_ingest failed-jobs  # errors from failed loads
```



## Deployment: Docker and Kubernetes

In production the pipeline runs as a Docker container on Kubernetes.

### Docker

Build and run it locally:

```bash
docker build -t stripe_ingest .
docker run --rm -e STRIPE_API_KEY stripe_ingest
```

### Kubernetes

Kubernetes runs the image on a schedule and gives it its credentials.

### Passing credentials in Kubernetes

Credentials are stored in a Kubernetes **Secret** and passed to the container as
**environment variables**. `run.py` and `stripe_source.py` read them from the
environment.

Variables the pipeline needs:

| Variable                | What it is                                      | Required |
|-------------------------|-------------------------------------------------|----------|
| `STRIPE_API_KEY`        | Stripe secret key                               | yes      |
| `DUCKLAKE_NAME`         | Name of the DuckLake                            | yes      |
| `DUCKLAKE_CATALOG`      | Connection string for the DuckLake catalog      | yes      |
| `DUCKLAKE_BUCKET_URL`   | S3 bucket where data files are stored           | yes      |
| `ACCESS_KEY`     | S3 access key                                   | yes      |
| `SECRET_KEY` | S3 secret key                                   | yes      |
| `S3_ENDPOINT_URL`       | S3 endpoint. Only needed for non-AWS S3 (MinIO) | no       |


### Local DuckDB vs. production DuckLake

- **Local:** data goes to a DuckDB file on your machine.
- **Production:** data goes to DuckLake (catalog + parquet files in S3/MinIO),
  using the variables above. `ducklake_destination()` in `run.py` builds this.


