# Workbench records

Each archive contains the SQL, schedules and receipts for three
stages. I ran them in order on one guest with the same five servers.
The controls use earlier inputs and stay out of the comparison.

| Archive | Stages | Clusters | Blocks | Calls |
| --- | --- | ---: | ---: | ---: |
| [checks.tar.gz](checks.tar.gz) | wcheck, pcheck, scheck | 26 | 3,328 | 3,563,520 |
| [01.tar.gz](01.tar.gz) | w1, p1, s1 | 312 | 39,936 | 42,762,240 |
| [02.tar.gz](02.tar.gz) | w2, p2, s2 | 312 | 39,936 | 42,762,240 |
| [03.tar.gz](03.tar.gz) | w3, p3, s3 | 312 | 39,936 | 42,762,240 |
| [04.tar.gz](04.tar.gz) | w4, p4, s4 | 312 | 39,936 | 42,762,240 |
| [05.tar.gz](05.tar.gz) | w5, p5, s5 | 312 | 39,936 | 42,762,240 |
| [06.tar.gz](06.tar.gz) | w6, p6, s6 | 312 | 39,936 | 42,762,240 |

The width test comes first in each epoch, then placement at four
readers, then connection startup. To verify an archive, run the
following from [the parent directory](../README.md).

```sh
python3 -B rebuild.py --check checks
python3 -B rebuild.py --check 01
```

[Hashes](SHA256SUMS) · [Protocol](../protocol.md) · [Reproduction](../replay.md)
