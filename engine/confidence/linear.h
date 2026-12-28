/* Fit and calibration use ktrain only. Profit and costs in picoseconds. */
#define K_THRESHOLD 6000
static inline int64
k_net_lower(int u, int v)
{
	return INT64CONST(22356) * u - INT64CONST(70247) * v - INT64CONST(11059065);
}
static inline bool
k_worth_probe(int u)
{
	return u >= 384 && k_net_lower(u, 1) > 0;
}
static inline int
k_score(int u, int v)
{
	return (u >= 384 && v > 0 && v <= 128 && k_net_lower(u, v) > 0) ? 10000 : 0;
}
