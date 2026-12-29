# Four readers

I have 240 lookups on one key and 720 on another. Does it matter
which connection gets the 240?

[Protocol](protocol.md) · [Inputs](inputs.json) · [Client](readers.c)

This uses the five servers from the [single reader test](../rules/README.md).
I keep the number of readers, calls and outstanding writes fixed.
I time the whole block, including waiting for the last reader.

## Run it

On the disposable Linux host, keep the installation from
[the earlier replay](../rules/README.md#run-it-again). Run the following
from this directory. Choose a new second directory.

```sh
bash run.sh /tmp/bt-rerun /tmp/bt-readers
```

The first ten clusters repeat two previous examples. [check.py](check.py)
checks the plans, the four response streams and the work per reader
before starting the twelve new cases. The new directory keeps both the
Workbench records and the analysis.
