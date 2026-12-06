#!/usr/bin/env bash
# Example pre_backup command: dump the Immich PostgreSQL database to stdout (gzipped) for the hook's `output` file.
#
# Usage: immich-db-dump.sh [CONTAINER]      (default container: immich_postgres)
#
# The database user comes from the running container, so no password is needed here. Needs the service user to be
# in the `docker` group (that group is root-equivalent: grant it knowingly). To restore, gunzip the dump and feed
# it to psql in a fresh, empty database container, as Immich's documentation describes.

set -uo pipefail

CONTAINER=${1:-immich_postgres}

command -v docker > /dev/null 2>&1 || { echo "docker is not installed" >&2; exit 1; }
[[ $(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2> /dev/null) == true ]] \
    || { echo "container $CONTAINER is not running (or docker is not usable by this user)" >&2; exit 1; }

DB_USER=$(docker exec "$CONTAINER" printenv POSTGRES_USER) && [[ -n $DB_USER ]] \
    || { echo "could not read POSTGRES_USER from $CONTAINER" >&2; exit 1; }

# pipefail makes a failing pg_dumpall fail the script, so a broken dump never replaces the last good one.
docker exec "$CONTAINER" pg_dumpall --clean --if-exists --username="$DB_USER" | gzip
