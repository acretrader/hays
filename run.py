import argparse
import os

import dlt
from dlt.common.configuration.specs import AwsCredentials
from dlt.common.storages.configuration import FilesystemConfiguration
from dlt.destinations.impl.ducklake.configuration import DuckLakeCredentials

from stripe_source import stripe


# build ducklake destination for prod, these varaibles are passed via Kubernetes
def ducklake_destination():
    
    env = os.environ
    storage = FilesystemConfiguration(
        bucket_url=env["DUCKLAKE_BUCKET_URL"],
        credentials=AwsCredentials(
            aws_access_key_id=env["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=env["AWS_SECRET_ACCESS_KEY"],
            endpoint_url=env.get("S3_ENDPOINT_URL"),  # optional, only for non-AWS S3
        ),
    )
    credentials = DuckLakeCredentials(
        ducklake_name=env["DUCKLAKE_NAME"],
        catalog=env["DUCKLAKE_CATALOG"],
        storage=storage,
    )
    return dlt.destinations.ducklake(credentials=credentials)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="load one page per resource and start fresh")
    args = parser.parse_args()

    # DESTINATION=ducklake for prod; defaults to local duckdb for testing
    #if os.environ.get("DESTINATION", "duckdb") == "ducklake":
    #    destination = ducklake_destination()
    #else:
    #    destination = "duckdb"

    pipeline = dlt.pipeline(pipeline_name="stripe_ingest", destination='duckdb', dataset_name="stripe")

    source = stripe()
    refresh = None

    if args.test:
        # one page of 100 per resource, and drop old tables and watermarks
        source = source.add_limit(1)
        refresh = "drop_sources"

    # print LoadInfo to get some info on the pipeline post-run
    print(pipeline.run(source, refresh=refresh, loader_file_format="parquet"))


if __name__ == "__main__":
    main()


# view data
#dlt pipeline stripe show
#duckdb duckdb.duckdb -c "select * from stripe.charges limit 10"
