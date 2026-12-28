/* Deliberately coarse control. No trained probabilities. The Boolean,
 * printed as 0 or 10000 by the common tracer, denotes rejection/acceptance. */
#define K_THRESHOLD 6000
static inline bool
k_worth_probe(int u)
{
	return u >= 384;
}

static inline int
k_score(int u, int v)
{
	return (u >= 384 && v > 0 && v <= 128) ? 10000 : 0;
}
