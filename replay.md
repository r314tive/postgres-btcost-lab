# Run one of the original lookups

## Check the record

The example uses [t002854](snapshot/summaries/t002854.json). Choose any
`records/t*.json.gz` in the snapshot to check a different load.

```sh
cd snapshot
trial=records/t002854.json.gz
python3 -B replay.py "$trial"
```

This step runs offline. It reads the page size, fixture parameters and
build order. It checks hashes for the patches and five protocol files,
regenerates the SQL and checks the summary where available. To compare
the record itself with a trusted SHA-256, add `--sha256 HEX`. Otherwise
the script prints the digest. Preserve the LF endings from Git.

## Run the SQL

Use a disposable Linux x86-64 host as an unprivileged user. The build
needs Python 3.9 or later, Bash, Git, GCC, GNU Make, tar, patch, Perl,
Flex, Bison and headers for readline and zlib. Allow several GiB in
`/tmp` and execution from there.

If you have the [PostgreSQL revision](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
locally, set `repo` to that checkout. Otherwise fetch it into a new bare
repository.

```sh
rev=9a96fa1fb5bb237355a81ae9580365c4193bb0fe
repo=$(mktemp -d)
git init --bare "$repo"
git -C "$repo" fetch --no-tags --depth=1 https://github.com/postgres/postgres.git "$rev"
```

Still in `snapshot/`, choose a new output file.

```sh
python3 -B replay.py "$trial" --repo "$repo" \
    --out "$(basename "$trial" .json.gz).replay.json.gz"
```

The script checks the full commit ID and uses git archive in a temporary
HOME. It builds with the recorded block size. The temporary compile.sh
and guest.py copies adjust the archive location, create role lab and
set a 30-minute guest deadline. The cluster accepts local socket
connections only. Each patch starts from clean source. The base build
loads the data once, then the builds open the same cluster in the saved
order. Cleanup removes the temporary HOME and keeps your Git checkout.

## Compare

Read the original and new paths, root buffer counts and planner costs.
The valid field checks the required alternatives and at least two
different paths. Both files keep the full plans.

Check relation sizes, statistics, plans and counters first. ANALYZE
sampling and earlier reads can change later observations. The same
source hashes allow different compilers and libraries. Times also
depend on the machine and cache state.

The [original instructions](snapshot/replay.md) remain with the
checksummed notebooks. The [Workbench series](engine/README.md)
uses a different protocol with fresh clusters.
