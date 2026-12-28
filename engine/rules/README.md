# Do I need the confidence table?

I can open the other index when the unique one returns at least 384
TIDs and keep it for 1 to 128 matches. What does fitting a rule add?

I kept the same allocator, statistics check, probe limit and transaction
hints in all three versions. I changed the two functions that decide
when to start V and when to continue with it.

[Protocol](protocol.md) · [Inputs](inputs.json) · [Earlier client test](../confidence/README.md)
