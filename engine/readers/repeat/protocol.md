# Four readers, same order

I decided to run the [same test](../protocol.md) twice while the
first series was still running. A block ends with the slowest reader.
I wanted to see how much the result changed between two runs.

Use the same VM, five server binaries, client, SQL and order. After the
first run finishes, start again with a new directory and fresh clusters.
Include the ten checks again. Apply the same comparison to each run
separately. Keep both results, including a tie or a reversal.
