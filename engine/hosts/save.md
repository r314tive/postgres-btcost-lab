# Keep a run

I use [keep.py](keep.py) to take one ZIP off the Linux machine
before I shut it down. It needs Python 3.10 or later. It sends
nothing. Use a private destination outside the extracted kit and
the temporary clusters.

Put `keep.py` next to the extracted `btcost-linux` or
`btcost-ready` directory. From **inside** that directory run

```sh
python3 -I -B ../keep.py /tmp/bt/full/samples --save ../run.zip
```

For the single build command with `--round all`, use
`/tmp/bt/h/samples`. The [prebuilt package](ready/README.md)
uses `/tmp/bt/full/samples` in both cases. If needed, point
`--source` at the extracted kit.

Copy the ZIP and `keep.py` to another machine. From the directory
holding both files run

```sh
python3 -I -B keep.py --check run.zip
```

I check the printed SHA-256 against the one on the first machine.
Keep the original records until the copy passes. The raw samples
include machine details, process IDs and timestamps. Review them
before sharing. The ZIP is unencrypted.

For a second copy while the [one-file test](ready/one.md) is running,
see [how I save each schedule](rounds/README.md). I keep partial runs
separate and only make a ZIP from a complete run.

## What's in it?

- `samples` has the controls and six schedules.
- `source` has the pinned Linux kit, including its offline reader.
- `tables` has eight CSV files and `local.html`. Extract the ZIP
  to open the report.
- `README.md` has the main timings, including the cost over replay.
- `SHA256SUMS` covers all the other files.

The script uses a fixed hash for the [kit manifest](kit.py).
It runs the pinned reader on a private copy of the samples and
regenerates all nine report files. It checks every entry in the
ZIP, refuses to overwrite an existing file and rejects incomplete
runs. Checksums can't establish who made a measurement or how
Linux booted. Use it on your own runs or records you trust.
