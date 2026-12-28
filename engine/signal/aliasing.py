"""Does a paid lookup of another heavily updated key trigger the same decision?

Both arms update 7, then 9, under one pin. They differ by one digit in the
prior U lookup. Equal counts imply neither equal page layouts nor equal work.
"""
import design
import seen_design


def cells() -> dict[str, bytes]:
    raw = design.matrix.build()["t002844-released-analyze.sql"]
    prior7 = seen_design.transform(raw, True)
    pin = b"PREPARE TRANSACTION 'bt_hold';\n"
    release = b"ROLLBACK PREPARED 'bt_hold';\n"
    if prior7.count(pin) != 1 or prior7.count(release) != 1:
        raise ValueError("unexpected transaction boundaries")
    updates = prior7.split(pin, 1)[1].split(release, 1)[0]
    if not (updates.startswith(b"DO $$\n") and updates.endswith(b"$$;\n")
            and updates.count(b"DO $$") == 1
            and updates.count(b"previous_ver int := 7;") == 1
            and updates.count(b"FOR i IN 1..1199 LOOP") == 1
            and updates.count(b"2000 + i") == 2):
        raise ValueError("unexpected t002844 update chain")

    # Original versions are 1..2000, then 2001..3199 for key 7.
    # Allocate 3200..4398 for key 9 so every UPDATE finds just its own row.
    extra = updates.replace(b"previous_ver int := 7;", b"previous_ver int := 9;")
    extra = extra.replace(b"2000 + i", b"3199 + i")
    same = prior7.replace(release, extra + release)
    lookup = b"SELECT * FROM acct WHERE code = 'account-code-with-long-name-%040d';\n"
    if same.count(lookup % 7) != 1:
        raise ValueError("expected one prior probe of key 7")
    alias = same.replace(lookup % 7, lookup % 9)
    return {"t002844-released-alias.sql": alias, "t002844-released-same.sql": same}
